"""Content intake, the fixed media steps for a video or image drop: fetch, probe, audio, transcript, frames,
slides, metadata.

Run:  python -I fetch.py <link or local file> [--out DIR] [--model small] [--ffmpeg PATH] [--yt-dlp PATH]
                         [--whisper-python PATH]

--out is the evidence folder (default: a new temp folder). It gets transcript.txt (only when there is an
audio stream), audio.wav (same), frames/, contact-sheet.jpg and metadata.json. A silent clip's frames are
saved full size; a clip with sound gets small ones. An image post or carousel gets slides/ instead of
frames/: every slide, full size, in post order. A downloaded media file goes to its own temp folder, never
into --out, so it can never reach git. The last line printed is the evidence line: "Evidence: <level>
(runtime m:ss | slides N of M). Failed: <what failed, or none>." Exit 0 unless nothing was retrieved.

No cookies, signed links or tokens are used or saved: yt-dlp runs with its config ignored and no cookies,
its raw JSON stays in memory, slide images are fetched from links held only in memory, metadata.json keeps
only allowlisted keys with URL queries removed, and any value the credential scan still flags is replaced
before the file is written.
"""
import argparse
import functools
import importlib.util
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

def _load_hq_paths():
    import importlib.util
    here = Path(__file__).resolve().parent
    for folder in (here, *here.parents):
        cand = folder / "hq_paths.py"
        if cand.is_file():
            spec = importlib.util.spec_from_file_location("hq_paths", cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("hq_paths.py is missing; keep it in the plugin skills/ folder, or copy it beside this script")


hq_paths = _load_hq_paths()

HERE = Path(__file__).resolve().parent

# The evidence levels this script can reach, best first. The skill text quotes them as they are.
FULL = "full media and transcript"
SILENT = "full media, silent (no audio stream)"
NO_TRANSCRIPT = "full media, no transcript"
CAPTION = "caption and page text only"
NOTHING = "nothing retrieved"
IMAGES = "all images"                       # every slide of an image post or carousel
SOME_IMAGES = "some images (slides missing)"

COLS = 4            # contact sheet columns
FRAME_W = 360       # frame width (px) on the sheet, and of a clip with sound's saved frames
CELL = (360, 450)   # a slide's cell on the sheet: 4:5, Instagram's tallest shape; other shapes are padded
MAX_IMAGE = 30_000_000
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
# yt-dlp's error for a post with images and no video: expected for an image post, not a failed download
NO_VIDEO = re.compile(r"(?i)no video formats found|there is no video in this post")
INFO_KEYS = [       # the only yt-dlp keys that reach metadata.json
    "id", "title", "description", "uploader", "uploader_id", "uploader_url", "channel", "channel_id",
    "channel_url", "creator", "upload_date", "timestamp", "release_date", "view_count", "like_count",
    "comment_count", "repost_count", "tags", "categories", "extractor_key", "webpage_url", "original_url",
    "language", "age_limit", "availability", "live_status", "duration",
]
KEEP_QUERY = {"v"}  # the only URL query key kept (YouTube's video id); all others can carry tokens


def _machines_check_path():
    """The machines checker: $HQ_ROOT/machines/check.py, a cwd walk-up, or this plugin's vendored copy."""
    return hq_paths.hq_script("machines", "check.py", vendored=hq_paths.vendored_machines_check())


@functools.lru_cache(maxsize=None)
def _load_machines_check():
    """Secret lint from the vendored machines checker. scan() uses its find_secrets and shown."""
    spec = importlib.util.spec_from_file_location("machines_check", _machines_check_path())
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# Signed media links and cookies; machines/check.py's find_secrets covers keys, tokens and IP addresses.
_SIGNED = re.compile(
    r"(?i)\b(?:set-)?cookie\s*:"
    r"|\b(?:sessionid|csrftoken|ds_user_id|sapisid|ssid|hsid|__secure-[\w-]+)\s*="
    r"|[?&](?:oh|oe|sig|signature|token|access_token|expires|key|policy|key-pair-id|_nc_sid|_nc_ohc)="
    r"|\bx-amz-(?:signature|credential|security-token)\b")


def scan(text):
    """[(line_no, kind, shown)] for every credential-like string in text. Empty means clean."""
    mc = _load_machines_check()
    found = mc.find_secrets(text)
    for n, line in enumerate(text.splitlines(), 1):
        m = _SIGNED.search(line)
        if m:
            found.append((n, "signed link or cookie", mc.shown(m.group(0))))
    return found


def clean_url(url):
    """The URL without its fragment and without any query key except KEEP_QUERY."""
    base, _, rest = url.partition("?")
    base = base.split("#")[0]
    kept = [kv for kv in rest.split("#")[0].split("&") if kv.split("=")[0] in KEEP_QUERY]
    return base + ("?" + "&".join(kept) if kept else "")


_URL = re.compile(r"https?://[^\s\"'<>)\]]+")


def clean_text(text):
    return _URL.sub(lambda m: clean_url(m.group(0)), text)


def clean_metadata(info):
    """Allowlisted, query-free copy of yt-dlp's info dict. A value the scan still flags is replaced."""
    out = {}
    for k in INFO_KEYS:
        v = info.get(k)
        if v in (None, "", []):
            continue
        k = "extractor_duration_s" if k == "duration" else k  # never mistaken for the probed runtime
        if isinstance(v, str):
            v = clean_text(v)
            if scan(v):
                v = "[removed by the credential scan]"
        elif isinstance(v, list):
            v = [clean_text(x) if isinstance(x, str) else x for x in v]
            v = [x for x in v if not (isinstance(x, str) and scan(x))]
        out[k] = v
    return out


def find_tool(name, arg=None, env=None, near=None):
    """arg, else $env, else next to `near` (ffprobe beside ffmpeg), else PATH. None when not found."""
    for c in (arg, os.environ.get(env) if env else None):
        if c and Path(c).is_file():
            return c
    if near:
        for c in Path(near).parent.glob(name + "*"):
            if c.stem == name:
                return str(c)
    return shutil.which(name)


def find_whisper_python(arg=None):
    """A Python that has faster-whisper: arg, else $INTAKE_WHISPER_PYTHON, else ~/.venvs/whisperx, else this one."""
    for c in (arg, os.environ.get("INTAKE_WHISPER_PYTHON")):
        if c and Path(c).is_file():
            return c
    # shortcut: ~/.venvs/whisperx is the PC's transcription venv (machines/pc.md); set the env var elsewhere
    for c in (Path.home() / ".venvs/whisperx/Scripts/python.exe", Path.home() / ".venvs/whisperx/bin/python"):
        if c.is_file():
            return str(c)
    return sys.executable if importlib.util.find_spec("faster_whisper") else None


def run(cmd, timeout=600):
    """The finished command; a timeout comes back as a failed result, so every step still reports."""
    cmd = [str(c) for c in cmd]
    # A caller (Hermes's code tool) may leak its own Python paths; yt-dlp is a Python launcher that reads them
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "VIRTUAL_ENV")}
    try:
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              stdin=subprocess.DEVNULL, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, -1, "", f"timed out after {timeout} s")


def why(r):
    """The last "ERROR:" line of a failed command's error output (else its last line), with URL queries
    removed. Never stdout: for yt-dlp that is the raw JSON."""
    lines = (r.stderr or "").strip().splitlines()
    errors = [x for x in lines if x.startswith("ERROR:")]  # yt-dlp can add advice after it, as for DRM
    return clean_text((errors or lines or [f"exit {r.returncode}"])[-1])[-200:]


def download(url, ytdlp, ffmpeg, failed):
    """(media path or None, info dict). The raw JSON stays in memory; nothing but the media is written."""
    if not ytdlp:
        failed.append("download: yt-dlp not found")
        return None, {}
    base = [ytdlp, "--ignore-config", "--no-cookies", "--no-cookies-from-browser", "--no-playlist",
            "--no-progress", "--encoding", "utf-8", "--ffmpeg-location", ffmpeg]
    media_dir = Path(tempfile.mkdtemp(prefix="intake-media-"))
    # res:720 caps the shorter side, not the height, so a vertical clip is 720 wide: a silent clip is read from frames
    r = run(base + ["--no-simulate", "-j", "-f", "bv*+ba/b", "-S", "res:720",
                    "--merge-output-format", "mp4", "-o", media_dir / "media.%(ext)s", url])
    media = next((p for p in media_dir.glob("media.*") if p.suffix not in (".part", ".ytdl")), None)
    if not r.returncode and media:
        return media, _last_json(r)
    failed.append("download: " + (why(r) if r.returncode else "no media file came back"))
    shutil.rmtree(media_dir, ignore_errors=True)  # an image post always lands here; leave no empty temp folder
    # page text and caption, if the site still gives them; for an image post, also each slide's image links
    r = run(base + ["-J", "--skip-download", "--ignore-no-formats-error", url], 120)
    if r.returncode:
        failed.append("page text: " + why(r))
        return None, {}
    return None, _last_json(r)


def _last_json(r):
    lines = r.stdout.strip().splitlines()
    return json.loads(lines[-1]) if lines else {}


def probe(ffprobe, media):
    r = run([ffprobe, "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,channels,sample_rate",
             "-of", "json", media], 60)
    if r.returncode:
        raise RuntimeError(why(r))
    data = json.loads(r.stdout)
    return float(data["format"]["duration"]), data.get("streams", [])


def sheet_plan(runtime):
    """(frame count, columns): one frame per 4 s, at least 4 and at most 16."""
    n = min(16, max(4, math.ceil(runtime / 4)))
    return n, min(COLS, n)


def tile(ffmpeg, pattern, count, cell_filter, out, failed):
    """contact-sheet.jpg from count numbered images, COLS wide, with as many rows as they need, so the last
    row is never cut off (ffmpeg's tile filter fills a short last row with black)."""
    cols = min(COLS, count)
    r = run([ffmpeg, "-y", "-loglevel", "error", "-i", pattern, "-vf",
             f"{cell_filter},tile={cols}x{math.ceil(count / cols)}", "-frames:v", "1", "-q:v", "4",
             out / "contact-sheet.jpg"], 120)
    if r.returncode:
        failed.append("contact sheet: " + why(r))


def frames_and_sheet(ffmpeg, media, runtime, out, failed, full_size=False):
    """Evenly spaced frames in out/frames (full size for a silent clip, which is read from them), then the
    sheet."""
    fdir = out / "frames"
    fdir.mkdir(exist_ok=True)
    n, _ = sheet_plan(runtime)
    size = ["-q:v", "2"] if full_size else ["-vf", f"scale={FRAME_W}:-2", "-q:v", "4"]
    got = 0
    for i in range(n):
        dest = fdir / f"frame-{got + 1:02d}.jpg"
        run([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{runtime * (i + 0.5) / n:.3f}", "-i", media,
             "-frames:v", "1", *size, dest], 60)
        if dest.is_file() and dest.stat().st_size > 0:
            got += 1
        else:
            dest.unlink(missing_ok=True)  # an empty file would break the sheet's numbered input
    if not got:
        failed.append("frames: none could be read")
        return 0
    if got < n:
        failed.append(f"frames: {n - got} of {n} could not be read")
    tile(ffmpeg, fdir / "frame-%02d.jpg", got, f"scale='min({FRAME_W},iw)':-2", out, failed)
    return got


def image_ext(data):
    """The file extension the bytes' signature shows, or None if they are not an image ffmpeg reads.
    Never the link's own extension: Instagram serves JPEG bytes under a .heic name."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return next((ext for sig, ext in ((b"\xff\xd8\xff", ".jpg"), (b"\x89PNG", ".png"), (b"GIF8", ".gif"))
                 if data.startswith(sig)), None)


def get_image(url):
    """The bytes at an image link. The link is signed, so it is held in memory only. No cookies are sent."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
        data = r.read(MAX_IMAGE + 1)
    if len(data) > MAX_IMAGE:  # a cut-off image must not pass as the whole slide
        raise ValueError(f"image over {MAX_IMAGE // 1_000_000} MB")
    return data


def best_image(entry):
    """The largest image link yt-dlp lists for one slide, or None."""
    thumbs = [t for t in entry.get("thumbnails") or [] if t.get("url")]
    if not thumbs:
        return entry.get("thumbnail")
    # ties go to the later one: yt-dlp lists its preferred image last
    return max(enumerate(thumbs), key=lambda it: ((it[1].get("width") or 0) * (it[1].get("height") or 0), it[0]))[1]["url"]


def slides(info, ffmpeg, out, failed, local=False):
    """Every slide of an image post or carousel, full size and in post order, in out/slides; then the sheet.
    Returns (slide files saved, slides saved in full, slides in the post)."""
    entries = info.get("entries") if info.get("_type") == "playlist" else [info]
    entries = sorted(entries or [], key=lambda e: e.get("playlist_index") or 0)  # stable: list order if none
    in_post = max(len(entries), info.get("playlist_count") or 0)
    sdir = out / "slides"
    sdir.mkdir(exist_ok=True)
    full, saved = 0, []
    for n, e in enumerate(entries, 1):
        url = best_image(e)
        try:
            # a site's link must be a web link; a file: link is only the dropped local image's own
            ok = bool(url) and url.startswith(("https://", "http://", *(["file:"] if local else [])))
            data = get_image(url) if ok else b""
        except Exception as ex:  # one blocked slide must not lose the rest
            # a local file's error names its path, and no local path is saved
            failed.append(f"slide {n}: " + ("could not read the file" if local else
                                            clean_text(str(getattr(ex, "reason", ex)))[-160:]))
            continue
        ext = image_ext(data)
        if not ext:
            failed.append(f"slide {n}: " + ("not an image" if ok else "no web link to its image"))
            continue
        saved.append(sdir / f"slide-{n:02d}{ext}")
        saved[-1].write_bytes(data)
        if e.get("formats") or e.get("duration"):
            # shortcut: a video slide keeps only its cover; fetch the slide's video when mixed carousels matter
            failed.append(f"slide {n}: a video, only its cover image was saved")
        else:
            full += 1
    if not saved:
        sdir.rmdir()  # empty: the rerun cleanup already removed any old slides
    if len(entries) < in_post:
        failed.append(f"slides: the post has {in_post}, the extractor listed {len(entries)}")
    if saved and ffmpeg:
        # slides can differ in shape and type, so each becomes a same-size JPEG cell before tiling
        cells = Path(tempfile.mkdtemp(prefix="intake-cells-"))
        w, h, made = *CELL, 0
        for s in saved:
            dest = cells / f"cell-{made + 1:02d}.jpg"  # numbered by success: a gap would end the sheet early
            run([ffmpeg, "-y", "-loglevel", "error", "-i", s, "-vf", f"scale={w}:{h}:force_original_aspect_ratio="
                 f"decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2", "-frames:v", "1", dest], 60)
            if dest.is_file() and dest.stat().st_size > 0:
                made += 1
            else:
                failed.append(f"contact sheet: {s.stem} could not be drawn")
        if made:
            tile(ffmpeg, cells / "cell-%02d.jpg", made, "null", out, failed)
        shutil.rmtree(cells, ignore_errors=True)
    return len(saved), full, in_post


def transcribe(ffmpeg, whisper_py, media, out, model, failed):
    """audio.wav and transcript.txt. Returns (word count, language)."""
    r = run([ffmpeg, "-y", "-loglevel", "error", "-i", media, "-vn", "-ac", "1", "-ar", "16000",
             out / "audio.wav"], 600)
    if r.returncode:
        failed.append("audio: " + why(r))
        return 0, None
    if not whisper_py:
        failed.append("transcript: no Python with faster-whisper (set INTAKE_WHISPER_PYTHON)")
        return 0, None
    # -I: the venv ignores PYTHON* variables a caller's environment may leak into it
    r = run([whisper_py, "-I", HERE / "transcribe.py", out / "audio.wav", out / "transcript.txt", model], 3600)
    if r.returncode:
        failed.append("transcript: " + why(r))
        return 0, None
    words = len((out / "transcript.txt").read_text(encoding="utf-8").split())
    if not words:
        failed.append("transcript: no speech found in the audio")
    return words, (r.stdout.strip().splitlines() or [None])[-1]


def mmss(s):
    return f"{int(s // 60)}:{int(s % 60):02d}"


def intake(source, out, model="small", ffmpeg=None, ytdlp=None, whisper_py=None):
    """Run every step; return the metadata dict (also written to out/metadata.json)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    # a rerun into the same folder must not leave an earlier run's outputs behind (a silent clip has no audio)
    for old in ["audio.wav", "transcript.txt", "contact-sheet.jpg", "metadata.json",
                *out.glob("frames/frame-*.jpg"), *out.glob("slides/slide-*")]:
        (out / old).unlink(missing_ok=True)
    failed, meta, info = [], {}, {}
    ffmpeg = find_tool("ffmpeg", ffmpeg, "INTAKE_FFMPEG")
    ffprobe = find_tool("ffprobe", None, "INTAKE_FFPROBE", near=ffmpeg)
    if not (ffmpeg and ffprobe):
        failed.append("ffmpeg or ffprobe not found")
    image_post = local = False
    if Path(source).is_file():
        local = True
        media, meta["source"] = Path(source), Path(source).name  # a file name only: no local path is saved
        with open(source, "rb") as f:
            if image_ext(f.read(16)):  # a local image is a one-slide image post
                media, image_post, info = None, True, {"thumbnail": Path(source).resolve().as_uri()}
    else:
        meta["source"] = clean_url(source)
        media, info = download(source, find_tool("yt-dlp", ytdlp, "INTAKE_YTDLP"), ffmpeg, failed) \
            if ffmpeg else (None, {})
        meta.update(clean_metadata(info))
        # yt-dlp also says "no video formats" for a video it could not get; that has a duration, an image has not
        image_post = not media and any(NO_VIDEO.search(f) for f in failed) and (
            info.get("_type") == "playlist" or bool(info) and not (info.get("duration") or info.get("formats")))
    level = CAPTION if meta.get("title") or meta.get("description") else NOTHING
    if image_post:
        saved, meta["slides"], meta["slides_in_post"] = slides(info, ffmpeg, out, failed, local)
        if saved:
            failed = [f for f in failed if not NO_VIDEO.search(f)]  # expected for images, not a failure
            level = IMAGES if meta["slides"] == meta["slides_in_post"] else SOME_IMAGES
    if media and ffprobe:
        try:
            runtime, streams = probe(ffprobe, media)
        except Exception as e:
            failed.append(f"probe: {clean_text(str(e))[-200:]}")
            runtime, streams = None, []
        if runtime:
            meta["runtime_s"] = round(runtime, 2)
            video = [s for s in streams if s.get("codec_type") == "video"]
            audio = [s for s in streams if s.get("codec_type") == "audio"]
            meta["video_stream"] = video[0] if video else None
            meta["audio_stream"] = audio[0] if audio else None
            meta["frames"] = frames_and_sheet(ffmpeg, media, runtime, out, failed, full_size=not audio) \
                if video else 0
            if not video:
                failed.append("frames: no video stream")
            if audio:
                meta["transcript_words"], meta["language"] = transcribe(
                    ffmpeg, find_whisper_python(whisper_py), media, out, model, failed)
                level = FULL if meta["transcript_words"] else NO_TRANSCRIPT
            else:
                level = SILENT
    # an error message can hold an IP address or a token; it is replaced, not allowed to stop the write
    meta["evidence"], meta["failed"] = level, [f if not scan(f) else "[removed by the credential scan]" for f in failed]
    text = json.dumps(meta, indent=2, ensure_ascii=False)
    if scan(text):  # clean_metadata should have caught it; never write a flagged file
        raise SystemExit("metadata failed the credential scan; nothing written")
    (out / "metadata.json").write_text(text + "\n", encoding="utf-8")
    meta["media_path"] = str(media) if media else None  # printed for the agent, never saved
    return meta


def evidence_line(meta):
    rt = f" (runtime {mmss(meta['runtime_s'])})" if meta.get("runtime_s") else \
        f" (slides {meta['slides']} of {meta['slides_in_post']})" if "slides_in_post" in meta else ""
    return f"Evidence: {meta['evidence']}{rt}. Failed: {'; '.join(meta['failed']) or 'none'}."


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source", help="a link, or a local media file")
    ap.add_argument("--out", help="evidence folder (default: a new temp folder)")
    ap.add_argument("--model", default="small", help="faster-whisper model (default small)")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--yt-dlp", dest="ytdlp")
    ap.add_argument("--whisper-python")
    a = ap.parse_args(argv)
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix="intake-"))
    meta = intake(a.source, out, a.model, a.ffmpeg, a.ytdlp, a.whisper_python)
    print(f"Evidence folder: {out}")
    if meta["media_path"]:
        print(f"Media (temp, not for git): {meta['media_path']}")
    print(evidence_line(meta))
    return 1 if meta["evidence"] == NOTHING else 0


if __name__ == "__main__":
    sys.exit(main())


