"""Walkthrough video mode, assembly side: timing rules, speed-up plan, ffmpeg, caption list."""
import os
import shutil
import subprocess
from pathlib import Path

SPEEDUP = 8.0      # quiet stretches play this many times faster (sped up, never cut)
QUIET_MIN = 1.5    # a wait/expect longer than this (s) has a quiet stretch
QUIET_LEAD = 0.6   # ...which starts this long after the step began, so the viewer sees it start
CRF = "20"
VOICE_PAD = 0.4    # a voiced step holds this long after its clip ends
LOUDNESS = "loudnorm=I=-16:TP=-1.5:LRA=11"


def find_ffmpeg(arg=None):
    """--ffmpeg arg, else $WALKTHROUGH_FFMPEG, else PATH. None when not found."""
    for c in (arg, os.environ.get("WALKTHROUGH_FFMPEG")):
        if c and Path(c).is_file():
            return c
    return shutil.which("ffmpeg")


def reading_time(caption):
    """Silent reading time (a voiced step holds longer, see VOICE_PAD): 1.2 s + 0.06 s per character, between 2 and 8 s."""
    return min(8.0, max(2.0, 1.2 + 0.06 * len(caption or "")))


def hold(step):
    """Final-timeline seconds a step stays up: its reading time, or its voice clip plus a pad if that is longer."""
    clip = step.get("_clip_len")
    return max(reading_time(step.get("caption")), clip + VOICE_PAD if clip else 0.0)


def segments(quiet, total):
    """Raw-time plan [(start, end, factor)] covering 0..total; quiet spans get SPEEDUP."""
    plan, t = [], 0.0
    for a, b in sorted(quiet):
        a, b = max(a, t), min(b, total)
        if b - a < 0.2:
            continue
        if a > t:
            plan.append((t, a, 1.0))
        plan.append((a, b, SPEEDUP))
        t = b
    if total > t:
        plan.append((t, total, 1.0))
    return plan


def to_final(t, plan):
    """Map a raw time onto the final (sped-up) timeline."""
    out = 0.0
    for a, b, f in plan:
        if t >= b:
            out += (b - a) / f
        else:
            return out + max(0.0, t - a) / f
    return out


def assemble(ffmpeg, raw, plan, mp4, clips=()):
    """The one ffmpeg step: speed segments + concat + libx264. clips [(wav, final_start_s)] are mixed in at their
    start times (never sped up) and loudness-normalized."""
    parts = [f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=(PTS-STARTPTS)/{f}[v{i}]" for i, (a, b, f) in enumerate(plan)]
    graph = ";".join(parts) + ";" + "".join(f"[v{i}]" for i in range(len(plan))) + f"concat=n={len(plan)}:v=1:a=0[v]"
    inputs, audio = ["-i", str(raw)], []
    for n, (wav, at) in enumerate(clips, 1):
        inputs += ["-i", str(wav)]
        audio.append(f"[{n}:a]adelay={int(at * 1000)}:all=1[a{n}]")
    if clips:
        mix = "".join(f"[a{n}]" for n in range(1, len(clips) + 1))
        graph += ";" + ";".join(audio) + f";{mix}amix=inputs={len(clips)}:normalize=0,{LOUDNESS}[a]"
    cmd = [ffmpeg, "-y", "-loglevel", "error", *inputs, "-filter_complex", graph, "-map", "[v]",
           *(["-map", "[a]", "-c:a", "aac", "-ar", "44100"] if clips else []),
           "-c:v", "libx264", "-crf", CRF, "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", "25",
           "-movflags", "+faststart", str(mp4)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise OSError(f"ffmpeg failed: {r.stderr.strip()[-400:]}")


def stamp(s):
    return f"{int(s // 60)}:{s % 60:04.1f}"


def write_captions(out, entries):
    """entries: [{index, caption, start, end}] on the FINAL timeline."""
    import json
    (out / "captions.json").write_text(json.dumps(entries, indent=2), encoding="utf-8")
    (out / "captions.txt").write_text(
        "".join(f"{stamp(e['start'])} - {stamp(e['end'])}  {e['caption']}\n" for e in entries), encoding="utf-8")
