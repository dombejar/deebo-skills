"""Pictures of every screen before and after a ticket, and the screens that changed (ticket 200).
It holds UI and UX line T4.

    python -I pictures.py --project <app folder> --before <folder or URL> --after <folder or URL> --out <dir>
                          [--diff <changed files>] [--repo <repo root>] [--app phone|desk] [--mask X Y W H]

The screens and their pages come from the project file (ui-ux.json, `screens`). --before is the app at the
integration tip and --after is the app on the ticket branch: a running app's URL, or the folder that holds the
screen pages, which this command serves on 127.0.0.1. Each screen's url is read from there. Each screen is taken at the app's size (the walkthrough's phone or desk size), with
reduced motion, through the walkthrough's own browser run. Elements marked data-wt-mask and each --mask box
are painted as solid black blocks before the picture. The pictures are compared pixel by pixel with the
standard library. With --diff, a changed screen the diff does not touch says so.

Run it on a stand-in app with made-up data only. Exit 0 when every screen was taken, 1 when one was not,
2 when the input is bad. It writes only under --out, which must be missing, empty, or an earlier run's
folder (one that holds pictures.json).
"""
import argparse
import contextlib
import functools
import http.server
import io
import json
import shutil
import struct
import sys
import threading
import zlib
from pathlib import Path
from urllib.parse import urljoin

HERE = Path(__file__).resolve().parent
WALK = HERE.parent / "walkthrough"
for _folder in (HERE, WALK):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import tier  # noqa: E402
import project as projectfile  # noqa: E402

SIDES = ("before", "after")
SIZE_NAMES = {"phone": "phone", "desk": "desktop"}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@contextlib.contextmanager
def served(where):
    """A URL for a running app, or a folder served on 127.0.0.1 while the block runs."""
    if where.startswith(("http://", "https://")):
        yield where if where.endswith("/") else where + "/"
        return
    folder = Path(where)
    if not folder.is_dir():
        raise ValueError("%s is not a folder or a URL" % where)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder)))
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:%d/" % srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


def read_png(path):
    """(width, height, rows): each row is width*4 bytes of RGBA. 8-bit, not interlaced, as a browser saves it."""
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("%s is not a PNG" % path)
    at, head, idat = 8, None, []
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + size]
        at += 12 + size
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"IEND":
            break
    if head is None:
        raise ValueError("%s has no IHDR" % path)
    width, height, depth, color, _comp, _filt, interlace = head
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color)
    if depth != 8 or channels is None or interlace:
        raise ValueError("%s is a PNG this reader does not take (depth %d, color %d, interlace %d)"
                         % (path, depth, color, interlace))
    raw = zlib.decompress(b"".join(idat))
    stride = width * channels
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(height):
        kind, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - channels] if x >= channels else 0
            b = prev[x]
            c = prev[x - channels] if x >= channels else 0
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
            elif kind != 0:
                raise ValueError("%s has a row filter %d" % (path, kind))
        rows.append(_rgba(bytes(line), channels))
        prev = line
    return width, height, rows


def _rgba(line, channels):
    if channels == 4:
        return line
    out = bytearray()
    for x in range(0, len(line), channels):
        px = line[x:x + channels]
        if channels == 3:
            out += px + b"\xff"
        elif channels == 2:
            out += bytes((px[0], px[0], px[0], px[1]))
        else:
            out += bytes((px[0], px[0], px[0], 255))
    return bytes(out)


def compare(before, after):
    """None when the two pictures match pixel for pixel. Else what changed: pixels and the box, or the size."""
    bw, bh, brows = read_png(before)
    aw, ah, arows = read_png(after)
    if (bw, bh) != (aw, ah):
        return {"size": "%dx%d to %dx%d" % (bw, bh, aw, ah)}
    count, box = 0, None
    for y, (b, a) in enumerate(zip(brows, arows)):
        if b == a:
            continue
        for x in range(bw):
            if b[4 * x:4 * x + 4] != a[4 * x:4 * x + 4]:
                count += 1
                box = [x, y, x, y] if box is None else [min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y)]
    if not count:
        return None
    return {"pixels": count, "box": [box[0], box[1], box[2] - box[0] + 1, box[3] - box[1] + 1]}


def shoot(base, url, shot, size, boxes):
    """One picture through the walkthrough's browser run. None when it was taken, else the reason."""
    import argparse as _ap
    import walkthrough
    work = shot.with_suffix("")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    report = {"passed": False, "mode": "test", "start": url, "launch_pid": None, "steps": [], "summary": ""}
    ns = _ap.Namespace(start=urljoin(base, url), mode="test", step_timeout=10, state=None, auth=None,
                       masks=boxes, cover_marked=True, shot=str(shot), size_info=size,
                       reduced_motion=True, frames=False)
    try:
        with contextlib.redirect_stdout(io.StringIO()):  # the walkthrough prints its own pass line
            code = walkthrough.browse(ns, [], work, report)
    except ValueError as exc:
        return str(exc)
    if code != 0 or not shot.is_file():
        return report.get("summary") or "no picture"
    return None


def touched_screens(diff, app, repo, spec):
    paths = tier.changed_paths(Path(diff).read_text(encoding="utf-8"))
    inside, _outside = tier._relative(paths, Path(app), Path(repo) if repo else Path(app))
    return {screen for path in inside for kind, screen in [spec.kind(path)] if screen}


def out_problem(out):
    """Why --out cannot be used, or None. It must be missing, empty, or a folder an earlier run wrote
    (it holds pictures.json). The run clears its before and after folders, so it never takes another folder."""
    out = Path(out)
    if not out.exists():
        return None
    if not out.is_dir():
        return "--out %s is not a folder" % out
    if (out / "pictures.json").is_file() or not any(out.iterdir()):
        return None
    return "--out %s is not empty and holds no pictures.json from an earlier run; name an empty folder" % out


def run(a):
    import driver
    import walkthrough
    why = out_problem(a.out)
    if why:
        raise ValueError(why)
    app = Path(a.project)
    path = projectfile.find(app, None)
    if path is None:
        raise ValueError("no project file (%s) in %s, so no screens to take" % (projectfile.NAME, app))
    try:
        proj = projectfile.read(path, tier._line_ids())
    except projectfile.ProjectError as exc:
        raise ValueError(str(exc))
    if not proj.screens:
        raise ValueError("the project file names no screens")
    kind = (a.app or proj.app or "").lower()
    if kind not in SIZE_NAMES:
        raise ValueError('name the kind of app with --app phone or --app desk, or set "app" in the project file')
    size = walkthrough.parse_size(SIZE_NAMES[kind])
    boxes = driver.mask_boxes(a.mask)
    spec = tier.Spec(screens=proj.screens, look=proj.look, shared=proj.shared)
    named = touched_screens(a.diff, app, a.repo, spec) if a.diff else None
    out = Path(a.out)
    if (out / "pictures.json").is_file():  # a run that fails later must not leave an old summary behind
        (out / "pictures.json").unlink()
    for side in SIDES:
        if (out / side).exists():
            shutil.rmtree(out / side)
        (out / side).mkdir(parents=True)
    failed = {}
    for side, where in zip(SIDES, (a.before, a.after)):
        with served(where) as base:
            for name, screen in proj.screens.items():
                why = shoot(base, screen["url"], out / side / ("%s.png" % name), size, boxes)
                if why:
                    failed.setdefault(name, []).append("%s: %s" % (side, why))
    rows = []
    for name in proj.screens:
        row = {"screen": name, "before": "before/%s.png" % name, "after": "after/%s.png" % name}
        if name in failed:
            row.update(state="not taken", why="; ".join(failed[name]))
        else:
            change = compare(out / "before" / ("%s.png" % name), out / "after" / ("%s.png" % name))
            row["state"] = "changed" if change else "same"
            if change:
                row["change"] = change
                if named is not None and name not in named:
                    row["untouched"] = True
        rows.append(row)
    changed = [r["screen"] for r in rows if r["state"] == "changed"]
    lines = ["Pictures: %d screens at %dx%d, %d changed" % (len(rows), size["width"], size["height"], len(changed))]
    for r in rows:
        if r["state"] == "same":
            lines.append("- %s: same" % r["screen"])
        elif r["state"] == "not taken":
            lines.append("- %s: not taken (%s)" % (r["screen"], r["why"]))
        else:
            ch = r["change"]
            text = ("size %s" % ch["size"]) if "size" in ch else ("%d pixels in %d,%d %dx%d" % (ch["pixels"], *ch["box"]))
            lines.append("- %s: changed, %s%s" % (r["screen"], text,
                                                   " (the diff does not touch this screen)" if r.get("untouched") else ""))
    lines.append("Changed: " + (", ".join(changed) if changed else "none"))
    summary = {"size": "%dx%d" % (size["width"], size["height"]), "screens": rows, "changed": changed}
    (out / "pictures.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", required=True, help="the app folder on the ticket branch: ui-ux.json is at its root")
    ap.add_argument("--before", required=True, help="the app at the integration tip: a URL, or a folder to serve")
    ap.add_argument("--after", required=True, help="the app on the ticket branch: a URL, or a folder to serve")
    ap.add_argument("--out", required=True, help="where the pictures and pictures.json go")
    ap.add_argument("--diff", help="git diff --name-only --no-renames saved to a file, or the ticket's diff")
    ap.add_argument("--repo", help="the repo root the diff's paths start from; default: the app folder")
    ap.add_argument("--app", help="phone or desk; default: the project file's app")
    ap.add_argument("--mask", nargs=4, type=int, action="append", metavar=("X", "Y", "W", "H"),
                    help="solid black block, in page pixels")
    a = ap.parse_args(argv)
    try:
        return run(a)
    except (ValueError, OSError) as exc:
        print("pictures.py: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
