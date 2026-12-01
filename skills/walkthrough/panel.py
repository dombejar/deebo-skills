"""Walkthrough browser-panel mode: record the Claude browser pane (a real, signed-in site) with ffmpeg screen
capture, log what the agent does as marks, then assemble with the same video.py / review_pack.py as video mode.
The overlay (caption, pointer, click ring) is overlay.js, injected into the page by the agent: see SKILL.md.

    panel.py frame --out f.png [--size W H]       one half-size frame of the primary monitor, to find the pane
    panel.py start --dir work --rect X Y W H [--mask X Y W H]...
    panel.py mark  --dir work "caption" [--wait | --cut]
    panel.py still --dir work                     this moment is the current step's contact-sheet tile
    panel.py stop  --dir work
    panel.py assemble --dir work --out out_dir    -> walkthrough.mp4, captions.*, contact-sheet.png, report.json
    panel.py tile --video out_dir/walkthrough.mp4 --out tiles [--at T]... [--crop X Y W H]
                                                  every frame of the second around each page change, one picture each
    panel.py gate "button text or url"            exit 3 = the click is the user's, stop and ask
    panel.py overlay                              prints overlay.js, to paste into the pane's JavaScript tool

Windows (gdigrab). Nothing here is specific to any project.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_pack  # noqa: E402
import video  # noqa: E402

MAX_SECONDS = 600  # the recorder stops itself after this, so a forgotten one cannot run all night
GDIGRAB = ["-f", "gdigrab", "-framerate", "20", "-draw_mouse", "0", "-i", "desktop"]  # the overlay draws the pointer
# Clicks that stay the user's: sign-in, permission grants, anything with a card or a paid plan.
HIS = re.compile(r"sign[ -]?in|sign[ -]?up|log[ -]?in|password|passcode|verification|2fa|authenticat|authori[sz]e|oauth|"
                 r"\ballow\b|grant|permission|consent|install|\bsso\b|accounts\.google|card|payment|billing|checkout|"
                 r"\bpay\b|purchase|subscribe|upgrade|free trial|\bbuy\b|credit", re.I)


def is_his_click(text):
    return bool(HIS.search(text or ""))


def even_rect(x, y, w, h):
    """yuv420p needs an even width and height: round those down (the origin stays, so masks line up), refuse an empty box."""
    w, h = int(w) // 2 * 2, int(h) // 2 * 2
    if w <= 0 or h <= 0:
        raise ValueError("rectangle needs a positive width and height")
    return int(x), int(y), w, h


def rec_cmd(ffmpeg, rect, out, masks=(), source=None, seconds=None):
    """ffmpeg command for one screen rectangle. Masks are solid black boxes (recorded pixels, relative to the
    rectangle) drawn BEFORE encoding, so the covered pixels never reach the file. `source` replaces the screen
    input (tests)."""
    x, y, w, h = even_rect(*rect)
    src = source or (GDIGRAB[:6] + ["-offset_x", str(x), "-offset_y", str(y), "-video_size", f"{w}x{h}"] + GDIGRAB[6:])
    vf = ",".join(f"drawbox=x={mx}:y={my}:w={mw}:h={mh}:color=black:t=fill" for mx, my, mw, mh in masks)
    return [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *src, "-t", str(seconds or MAX_SECONDS),
            *(["-vf", vf] if vf else []), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
            str(out)]


def _rec(d):
    """The recorder wrapper (runs detached): ffmpeg until a `stop` file appears, then 'q' so the file is closed properly."""
    d = Path(d)
    beat = d / "rec.beat"  # touched while recording: "is it recording" is this file, never a PID that could be reused
    # the wrapper has no console, so without CREATE_NO_WINDOW Windows opens a new console window for ffmpeg, over the pane
    proc = subprocess.Popen(json.loads((d / "rec-cmd.json").read_text()), stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    (d / "rec-start.txt").write_text(f"{time.time():.3f}")  # the clock marks use (ffmpeg's first frame follows within ~0.3 s)
    while proc.poll() is None:
        beat.touch()
        if (d / "stop").exists():
            try:
                proc.stdin.write(b"q")
                proc.stdin.flush()
            except OSError:
                pass
            for _ in range(300):  # keep the heartbeat while ffmpeg closes the file, so stop cannot return early
                beat.touch()
                if proc.poll() is not None:
                    break
                time.sleep(0.1)
            else:
                proc.kill()  # our own child, by handle
            proc.wait()
            break
        time.sleep(0.1)
    try:  # also when ffmpeg ended by itself (the time limit): stop and assemble still work
        if not (d / "rec-total.txt").exists():
            (d / "rec-total.txt").write_text(f"{time.time() - float((d / 'rec-start.txt').read_text()):.2f}")
    except (OSError, ValueError):
        pass
    beat.unlink(missing_ok=True)
    return 0


def recording(d):
    try:  # one read, no exists-then-stat: the recorder deletes rec.beat when it ends
        return time.time() - (Path(d) / "rec.beat").stat().st_mtime < 5
    except FileNotFoundError:
        return False


def start(ffmpeg, d, rect, masks=(), source=None):
    """Start the recorder in the background; return its PID once it is running. The recorder writes rec-start.txt
    (epoch seconds, the clock marks use)."""
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    if recording(d):
        raise ValueError("already recording in this folder: stop it first")
    for old in ("marks.jsonl", "rec-total.txt", "rec.beat", "rec-start.txt"):
        (d / old).unlink(missing_ok=True)
    raw = d / "raw.mkv"
    raw.unlink(missing_ok=True)
    flags = (subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == "nt" else 0
    (d / "stop").unlink(missing_ok=True)
    (d / "rec-cmd.json").write_text(json.dumps(rec_cmd(ffmpeg, rect, raw, masks, source)))
    # a small wrapper owns ffmpeg so it can be stopped cleanly (a killed ffmpeg loses the end of the file)
    proc = subprocess.Popen([sys.executable, "-I", str(Path(__file__).resolve()), "_rec", str(d)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
                            start_new_session=(os.name != "nt"))
    (d / "rec.pid").write_text(str(proc.pid))  # for a human to find the recorder; never used to decide anything
    for _ in range(100):  # wait until the recorder has started its clock
        if (d / "rec-start.txt").exists() and recording(d):
            time.sleep(1.0)  # ffmpeg dies within a second on a bad rectangle or missing gdigrab
            if not recording(d):
                raise OSError("recorder exited at start: check the rectangle and that ffmpeg has gdigrab")
            return proc.pid
        if proc.poll() is not None:
            raise OSError("recorder exited at start")
        time.sleep(0.1)
    raise OSError("recorder did not start in 10 s")


def _now(d):
    d = Path(d)
    if not recording(d):
        raise ValueError("not recording in this folder: run start first")
    return time.time() - float((d / "rec-start.txt").read_text())


def mark(d, caption, wait=False, cut=False):
    """Log one step BEFORE doing it. wait: a quiet stretch (build, save), sped up. cut: dropped from the video."""
    t = round(_now(d), 2)
    with open(Path(d) / "marks.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": t, "caption": caption, "wait": wait, "cut": cut}) + "\n")
    return t


def still(d):
    """Log the moment the current step's contact-sheet tile should show (default: the step's midpoint)."""
    t = round(_now(d), 2)
    with open(Path(d) / "marks.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({"t": t, "still": True}) + "\n")
    return t


def stop(d):
    d = Path(d)
    """Ask the recorder to finish the file (it stops its own ffmpeg: nothing is killed by name or guessed PID)."""
    if not recording(d):
        if (d / "rec-total.txt").exists():  # it already ended by itself (time limit): nothing to do
            return float((d / "rec-total.txt").read_text())
        raise ValueError("not recording in this folder: run start first")
    total = _now(d)
    (d / "rec-total.txt").write_text(f"{total:.2f}")
    (d / "stop").write_text("")
    for _ in range(400):
        if not recording(d):
            break
        time.sleep(0.1)
    else:
        raise OSError("the recorder did not stop in 40 s: close it from Task Manager by the PID in rec.pid")
    (d / "stop").unlink(missing_ok=True)
    return total


def timeline(marks, total):
    """Marks -> {spans: captioned steps (raw s), quiet: sped-up stretches, plan: [(a, b, speed)] to keep}.
    A step runs from its mark to the next mark (or the end). Time before the first mark and cut steps are dropped."""
    spans, quiet, cuts = [], [], []
    for m, nxt in zip(marks, [m["t"] for m in marks[1:]] + [total]):
        a, b = m["t"], max(m["t"], nxt)
        if m.get("cut"):
            cuts.append((a, b))
            continue
        if m.get("caption"):
            spans.append({"caption": m["caption"], "start": a, "end": b})
        if m.get("wait") and b - a > video.QUIET_MIN:
            quiet.append((a + video.QUIET_LEAD, b))
    keep_from = marks[0]["t"] if marks else 0.0
    plan = []
    for a, b, f in video.segments(quiet, total):
        a = max(a, keep_from)
        pieces = [(a, b)]
        for ca, cb in cuts:  # subtract each cut from every piece
            pieces = [p for lo, hi in pieces for p in ((lo, min(hi, ca)), (max(lo, cb), hi)) if p[1] - p[0] > 0.01]
        plan += [(lo, hi, f) for lo, hi in pieces]
    return {"spans": spans, "quiet": quiet, "plan": plan}


def assemble(ffmpeg, d, out):
    """raw.mkv + marks.jsonl -> walkthrough.mp4, captions.json/txt, contact sheet, report.json (same files as video mode)."""
    d, out = Path(d), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    marks = [json.loads(l) for l in (d / "marks.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    stills = [m["t"] for m in marks if m.get("still")]
    marks = [m for m in marks if not m.get("still")]  # a still is a moment inside a step, not a step
    if not marks:
        raise ValueError("no marks: log each step with mark before doing it")
    total = float((d / "rec-total.txt").read_text())
    tl = timeline(marks, total)
    if not tl["plan"]:
        raise ValueError("nothing left to assemble: every stretch was cut")
    for old in ("walkthrough.mp4", "captions.json", "captions.txt", *review_pack.FILES):
        (out / old).unlink(missing_ok=True)
    mp4 = out / "walkthrough.mp4"
    video.assemble(ffmpeg, d / "raw.mkv", tl["plan"], mp4)
    caps, warn = [], []
    for n, s in enumerate(tl["spans"], 1):
        a, b = video.to_final(s["start"], tl["plan"]), video.to_final(s["end"], tl["plan"])
        caps.append({"index": n, "caption": s["caption"], "start": round(a, 2), "end": round(b, 2)})
        st = [t for t in stills if s["start"] <= t < s["end"]]
        if st:
            caps[-1]["still"] = round(video.to_final(st[0], tl["plan"]), 2)
        if b - a < video.reading_time(s["caption"]) - 0.01:
            warn.append(f"short caption: step {n} shows {b - a:.1f}s, needs {video.reading_time(s['caption']):.1f}s")
    video.write_captions(out, caps)
    report = {"passed": True, "mode": "panel", "video": mp4.name, "captions_json": "captions.json",
              "captions_txt": "captions.txt", "raw_seconds": round(total, 2),
              "final_seconds": round(sum((b - a) / f for a, b, f in tl["plan"]), 2), "warnings": warn,
              "steps": [{"index": c["index"], "do": "panel", "caption": c["caption"], "status": "pass"} for c in caps],
              "summary": f"{len(caps)} steps recorded in the browser panel"}
    pack = review_pack.build(ffmpeg, mp4, caps, out)
    if pack:
        report["review_pack"] = pack
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


SCENE = 0.05  # ffmpeg scene score of a page change or a scroll; a caption or pointer move stays below it
TILE_COLS = 5  # video.assemble writes 25 fps (-r 25), so one second is a 5 x 5 tile; change both together


def cover(ts):
    """Tile centres whose back-to-back 1 s windows cover t - 0.5 to t + 0.5 for every t, with no gap and no overlap."""
    out, covered = [], float("-inf")
    for t in sorted(ts):
        while covered < t + 0.5 - 1e-6:
            a = max(t - 0.5, covered)
            out.append(a + 0.5)  # no rounding: a rounded centre can drop the edge frame
            covered = a + 1.0
    return out


def moments(ffmpeg, mp4):
    """Final-video seconds to tile: the second around every caption start and every big screen change."""
    caps = Path(mp4).with_name("captions.json")
    ts = [c["start"] for c in json.loads(caps.read_text(encoding="utf-8"))] if caps.exists() else []
    r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(mp4), "-vf", f"select='gt(scene,{SCENE})',showinfo",
                        "-f", "null", "-"], capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise OSError(f"ffmpeg failed: {r.stderr.strip()[-400:]}")
    ts += [float(x) for x in re.findall(r"pts_time:([0-9.]+)", r.stderr)]
    if not ts:
        raise ValueError("no step starts and no screen changes found: name the moments with --at")
    return cover(ts)


def tile(ffmpeg, mp4, t, out, crop=None):
    """Every frame from t - 0.5 s to t + 0.5 s in one picture, 5 per row, in time order, 320 px wide each.
    crop (X Y W H, video pixels) shows only that part, unscaled, for small text. Returns the first frame's time."""
    a = max(0.0, t - 0.5)
    vf = (f"crop={crop[2]}:{crop[3]}:{crop[0]}:{crop[1]}:exact=1" if crop else "scale=320:-2") + \
        f",tile={TILE_COLS}x{TILE_COLS}:padding=4:color=red"
    Path(out).unlink(missing_ok=True)  # an old tile must not pass for a new one when ffmpeg writes nothing
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{t + 0.5 - a:.3f}",
                        "-i", str(mp4), "-vf", vf, "-frames:v", "1", str(out)], capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not Path(out).exists():
        raise OSError(f"ffmpeg failed: {r.stderr.strip()[-400:] or 'no frames at that time'}")
    return a


def frame(ffmpeg, out, size=None):
    """One half-size frame of the whole desktop (all monitors). It shows everything on screen: read it, take the
    pane's page-area coordinates, double them, ADD the returned origin (a monitor left of the main one has negative
    x), then delete the frame. Returns (origin_x, origin_y, width, height) in screen pixels."""
    if size:  # shortcut: an explicit size means one monitor at 0,0; use it on a scaled display
        box = (0, 0, size[0], size[1])
    else:
        import ctypes
        u = ctypes.windll.user32
        u.SetProcessDPIAware()  # physical pixels, not scaled ones
        box = tuple(u.GetSystemMetrics(i) for i in (76, 77, 78, 79))  # virtual screen x, y, w, h
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "gdigrab", "-framerate", "1",
                        "-offset_x", str(box[0]), "-offset_y", str(box[1]), "-video_size", f"{box[2]}x{box[3]}", "-i", "desktop",
                        "-frames:v", "1",
                        "-vf", "scale=iw/2:-1", str(out)], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise OSError(f"ffmpeg failed: {r.stderr.strip()[-400:]}")
    return box


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("frame")
    f.add_argument("--out", required=True)
    f.add_argument("--size", nargs=2, type=int, metavar=("W", "H"), help="the real resolution on a scaled display")
    s = sub.add_parser("start")
    s.add_argument("--dir", required=True)
    s.add_argument("--rect", nargs=4, type=int, required=True, metavar=("X", "Y", "W", "H"), help="the pane's page area, screen pixels")
    s.add_argument("--mask", nargs=4, type=int, action="append", default=[], metavar=("X", "Y", "W", "H"),
                   help="solid box in recorded pixels (relative to --rect), burned in at capture; repeatable")
    m = sub.add_parser("mark")
    m.add_argument("--dir", required=True)
    m.add_argument("caption")
    m.add_argument("--wait", action="store_true", help="a quiet stretch (build, save): sped up")
    m.add_argument("--cut", action="store_true", help="drop this stretch from the video")
    sub.add_parser("still").add_argument("--dir", required=True)
    t = sub.add_parser("stop")
    t.add_argument("--dir", required=True)
    a = sub.add_parser("assemble")
    a.add_argument("--dir", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--ffmpeg")
    a.add_argument("--keep-raw", action="store_true", help="keep raw.mkv (default: deleted after a good assemble)")
    k = sub.add_parser("tile")
    k.add_argument("--video", required=True, help="the assembled walkthrough.mp4")
    k.add_argument("--out", required=True, help="a scratch folder for the tiles")
    k.add_argument("--at", type=float, action="append", help="final-video seconds; repeatable. Default: every "
                   "caption start and every big screen change")
    k.add_argument("--crop", nargs=4, type=int, metavar=("X", "Y", "W", "H"), help="tile only this part, unscaled")
    k.add_argument("--ffmpeg")
    g = sub.add_parser("gate")
    g.add_argument("text")
    sub.add_parser("overlay")
    sub.add_parser("_rec").add_argument("dir")  # internal: the recorder wrapper
    args = ap.parse_args(argv)
    try:
        if args.cmd == "_rec":
            return _rec(args.dir)
        if args.cmd == "gate":
            if is_his_click(args.text):
                print(f"STOP: {args.text!r} looks like the user's click (sign-in, permission, card or paid plan). Ask them to do it.")
                return 3
            print("ok")
            return 0
        if args.cmd == "overlay":
            sys.stdout.write(Path(__file__).with_name("overlay.js").read_text(encoding="utf-8"))
            return 0
        if args.cmd == "mark":
            print(f"marked at {mark(args.dir, args.caption, args.wait, args.cut)}s")
            return 0
        if args.cmd == "still":
            print(f"still at {still(args.dir)}s")
            return 0
        if args.cmd == "stop":
            print(f"stopped after {stop(args.dir):.1f}s")
            return 0
        ff = video.find_ffmpeg(getattr(args, "ffmpeg", None))
        if not ff:
            print("ffmpeg not found: put it on PATH or set WALKTHROUGH_FFMPEG")
            return 2
        if args.cmd == "frame":
            x0, y0, w, h = frame(ff, args.out, args.size)
            print(f"desktop {w}x{h}, origin ({x0},{y0}); {args.out} is half size: screen x = 2*frame x + {x0}, "
                  f"screen y = 2*frame y + {y0}")
        elif args.cmd == "tile":
            Path(args.out).mkdir(parents=True, exist_ok=True)
            for t in args.at or moments(ff, args.video):
                p = Path(args.out) / f"tile-{t:07.2f}s.png"
                print(f"{p}: frames from {tile(ff, args.video, t, p, args.crop):.2f}s, 0.04 s apart")
        elif args.cmd == "start":
            print(f"recording, pid {start(ff, args.dir, args.rect, [tuple(x) for x in args.mask])}")
        else:
            rep = assemble(ff, args.dir, args.out)
            print(f"{rep['summary']}: {Path(args.out) / rep['video']} ({rep['final_seconds']}s)")
            print("\n".join(rep["warnings"]))
            if not args.keep_raw:
                (Path(args.dir) / "raw.mkv").unlink(missing_ok=True)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        print(f"panel: {e}")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
