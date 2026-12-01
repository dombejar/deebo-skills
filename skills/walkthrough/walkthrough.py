"""Walkthrough: click through an app like a person. --mode test reports pass/fail per step;
--mode video also records an mp4 with captions, pointer, click rings (needs ffmpeg; no video if a step fails).
--mode map runs the feature-map entries a ticket names by calling driver.py (the same command the builder runs).
--mode test can run a chart path the same way, with --chart, --bindings and --path.
--mode explainer can draw a chart with --chart, so the stations are the chart's states.

    py -3.12 walkthrough.py run --mode map --map FEATURE-MAP.md --entries id,id --out out_dir --start URL
    py -3.12 walkthrough.py review --out out_dir [--codex]   (after a video run: writes review-brief.md)
    py -3.12 walkthrough.py panel frame|start|mark|stop|assemble|tile|gate|overlay ...   (browser-panel mode: panel.py)
    py -3.12 walkthrough.py run --steps steps.json --out out_dir --mode test|video
        (--start URL | --launch "cmd" --start READY_URL) [--step-timeout 5] [--ready-timeout 60] [--auth SITE]
    py -3.12 walkthrough.py login --site SITE --start SIGN_IN_URL   (visible window: sign in, close it; run --auth reuses it)
    py -3.12 walkthrough.py logout --site SITE   (deletes the saved sign-in)

Exit code: 0 all steps passed, 1 a step failed, 2 the app never became ready / bad input.
Step format and requirements: see SKILL.md. Nothing here is specific to any project.
"""
import argparse
import contextlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import explainer  # noqa: E402
import review_pack  # noqa: E402
import video  # noqa: E402
import voice  # noqa: E402

VIEW = {"width": 1440, "height": 900}
ACTIONS = ("goto", "click", "fill", "press", "expect", "wait")
TARGET = ("role", "text", "selector")
NEEDS = {"goto": (), "click": TARGET, "fill": TARGET, "press": ("key",), "expect": ("text",), "wait": ("text",)}
AUTH_DIR = "~/.walkthrough-auth"  # $WALKTHROUGH_AUTH_DIR overrides it (tests use a scratch folder)


def auth_path(site):
    """The saved sign-in file for a site name. Refuses odd names and any folder inside a git repo."""
    windows_device = re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", site or "", re.I)  # nul.json goes nowhere
    if windows_device or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", site or ""):
        raise ValueError(f"site name {site!r}: use letters, digits, dot, dash or underscore")
    path = Path(os.environ.get("WALKTHROUGH_AUTH_DIR") or AUTH_DIR).expanduser().resolve() / f"{site}.json"
    repo = next((d for d in path.parents if (d / ".git").exists()), None)  # .git is a file in a worktree
    if repo:
        raise ValueError(f"refusing to keep a sign-in inside the git repo {repo}: set WALKTHROUGH_AUTH_DIR outside any repo")
    return path


def relogin(site):
    return f"sign in again: walkthrough.py login --site {site} --start <sign-in URL>"


def load_auth(site):
    """Playwright storage state saved by `login`, or one plain sentence when it is missing or expired."""
    path = auth_path(site)
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        cookies = state.get("cookies") or []
        expired = all(0 <= c.get("expires", -1) < time.time() for c in cookies)  # -1 = session cookie
        expired = expired and not state.get("origins")  # nothing live left: no cookie in date, no local storage
    except FileNotFoundError:
        raise ValueError(f"no saved sign-in for {site}: walkthrough.py login --site {site} --start <sign-in URL>")
    except (OSError, ValueError, AttributeError, TypeError):  # unreadable or not a saved sign-in
        raise ValueError(relogin(site))
    if expired:
        raise ValueError(relogin(site))
    return state


def login(site, start, person=None, headless=False):
    """Open a visible browser at `start`; the person signs in and closes the window; the sign-in is saved.
    `person` and `headless` are for tests only: a scripted stand-in that gets the page, signs in and closes it."""
    path = auth_path(site)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise ValueError("Playwright is not installed for this Python; see SKILL.md Requirements")
    state = None
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=headless)
        except Exception as e:
            raise ValueError(f"cannot start Chromium ({str(e).splitlines()[0] if str(e) else e!r}); see SKILL.md Requirements")
        try:
            ctx = browser.new_context(no_viewport=True)
            page = ctx.new_page()
            try:
                page.goto(start)
            except Exception as e:
                raise ValueError(f"could not open {start}: {str(e).splitlines()[0] if str(e) else e!r}")
            print(f"Sign in to {site} in the browser window, then close the window.", flush=True)
            if person:
                person(page)
            while True:  # snapshot until the window closes: once it is gone, the context can no longer be read
                try:
                    state = ctx.storage_state()
                except Exception:
                    break
                if not ctx.pages:
                    break
                time.sleep(0.5)
        finally:
            with contextlib.suppress(Exception):
                browser.close()
    if not state or not (state.get("cookies") or state.get("origins")):
        raise ValueError(f"nothing saved for {site}: sign in before you close the window")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # shortcut: 0o600 only sets read-only bits on Windows; there the user-profile ACL keeps the file private
    tmp = path.with_suffix(".tmp")  # a failed write must not wipe the last good sign-in
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, path)
    print(f"saved the sign-in for {site} ({len(state.get('cookies', []))} cookies); run with --auth {site}")
    return 0


def logout(site):
    path = auth_path(site)
    if path.exists():
        path.unlink()
        print(f"deleted the saved sign-in for {site}")
    else:
        print(f"no saved sign-in for {site}")
    return 0


def pid_alive(pid):
    if os.name == "nt":
        import ctypes  # tasklist takes ~7s here; ask the OS directly
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        k.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def stop(proc):
    """Stop the launched app (and its children) by PID, never by name."""
    if proc.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        else:
            os.killpg(proc.pid, signal.SIGTERM)  # launched in its own process group
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def wait_ready(url, proc, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(url, timeout=2).close()
            return True
        except Exception as e:  # an HTTP error page still means the server is answering
            if getattr(e, "code", 500) < 500:
                return True
        time.sleep(0.3)
    return False


def locate(page, step):
    if "role" in step:
        return page.get_by_role(step["role"], name=step.get("name"))
    if "text" in step:
        return page.get_by_text(step["text"], exact=True)
    if "selector" in step:
        return page.locator(step["selector"])
    raise ValueError("step needs role(+name), text or selector")


def do_step(page, step, base, timeout_ms):
    kind = step["do"]
    if kind == "goto":
        page.goto(urljoin(base, step.get("url", "")), timeout=timeout_ms)
    elif kind == "click":
        locate(page, step).click(timeout=timeout_ms)
    elif kind == "fill":
        locate(page, step).fill(step["value"], timeout=timeout_ms)
    elif kind == "press":
        page.keyboard.press(step["key"])
    elif kind == "beat":  # explainer mode: draw this beat's shapes on the page
        page.evaluate("(n) => __ex.beat(n)", step["n"])
    elif kind in ("expect", "wait"):  # both wait up to the timeout for the text to be visible
        # substring, case-insensitive; the first *visible* match counts
        page.get_by_text(step["text"]).locator("visible=true").first.wait_for(timeout=timeout_ms)
    else:
        raise ValueError(f"unknown action {kind!r}; use one of {ACTIONS}")


def load_steps(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    steps = data.get("steps") if isinstance(data, dict) else data
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps must be a non-empty list (or {\"steps\": [...]})")
    for i, s in enumerate(steps, 1):
        if not isinstance(s, dict) or s.get("do") not in ACTIONS:
            raise ValueError(f"step {i}: needs 'do', one of {ACTIONS}")
        need = NEEDS[s["do"]]
        if need and not any(k in s for k in need):
            raise ValueError(f"step {i} ({s['do']}): needs {' or '.join(need)}")
        if s["do"] == "fill" and "value" not in s:
            raise ValueError(f"step {i} (fill): needs value")
    return steps


def write_report(out, report):
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    lines = [f"{'PASS' if report['passed'] else 'FAIL'}: {report['summary']}"]
    for s in report["steps"]:
        lines.append(f"  {s['index']}. [{s['status']}] {s['caption']}" + (f" -- {s['error']}" if s.get("error") else ""))
    (out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def run(args):
    chartish = bool(getattr(args, "chart", None) or getattr(args, "bindings", None) or getattr(args, "path", None))
    if args.mode == "map" or (args.mode == "test" and chartish):  # one driver; test mode does not keep a second runner
        if args.mode == "test" and args.steps:
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            report = {"passed": False, "mode": "test", "start": args.start, "launch_pid": None, "steps": [],
                      "summary": "a chart path does not take --steps"}
            write_report(out, report)
            return 2
        if args.mode == "test" and getattr(args, "auth", None) is not None:
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            try:
                args.state = load_auth(args.auth)
            except (ValueError, OSError) as exc:
                report = {"passed": False, "mode": "test", "start": args.start, "launch_pid": None, "steps": [],
                          "summary": str(exc)}
                write_report(out, report)
                return 2
        import driver
        return driver.run(driver.from_walk(args))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {"passed": False, "mode": args.mode, "start": args.start, "launch_pid": None, "steps": [], "summary": ""}
    explain = args.mode == "explainer"
    try:
        if explain:
            if args.start or args.launch or args.auth:
                raise ValueError("explainer mode serves its own page: drop --start, --launch and --auth")
            if args.bindings or args.path:
                raise ValueError("explainer mode draws the whole chart; a path needs --mode test")
            if args.chart:
                if args.script:
                    raise ValueError("explainer mode takes a chart or a script")
                import driver
                script = explainer.from_chart(driver.load_chart(args.chart))
                (out / "script.json").write_text(json.dumps(script, indent=2) + "\n", encoding="utf-8", newline="\n")
                steps = explainer.steps(script)
            else:
                steps = explainer.steps(script := explainer.load_script(args.script))
            args.mode = "video"  # recorded exactly like video mode; report["mode"] stays "explainer"
        else:
            if not args.steps:
                raise ValueError("need --steps steps.json")
            steps = load_steps(args.steps)
    except (OSError, ValueError, KeyError, TypeError) as e:
        label = "chart" if explain and getattr(args, "chart", None) else ("script" if explain else "steps")
        report["summary"] = f"bad {label} file: {e}"
        write_report(out, report)
        return 2
    try:  # before voice credits, old-video cleanup or the app start
        args.state = load_auth(args.auth) if args.auth is not None else None
    except (ValueError, OSError) as e:
        report["summary"] = str(e)
        write_report(out, report)
        return 2
    if args.voice and args.mode != "video":
        report["summary"] = "--voice only works with --mode video"
        write_report(out, report)
        return 2
    if args.mode == "video":
        for old in ("walkthrough.mp4", "captions.json", "captions.txt", *review_pack.FILES):  # never leave a stale video next to a new report
            (out / old).unlink(missing_ok=True)
        args.ffmpeg_path = video.find_ffmpeg(args.ffmpeg)
        if not args.ffmpeg_path:
            report["summary"] = "ffmpeg not found: put it on PATH, set WALKTHROUGH_FFMPEG, or pass --ffmpeg"
            write_report(out, report)
            return 2
        if args.voice:
            report["voice"] = voice.prepare(steps, args, Path(args.voice_cache or out.parent / "voice-cache"))
    proc = srv = None
    try:
        if explain:
            page = explainer.render_page(script)
            (out / "explainer.html").write_text(page, encoding="utf-8")
            srv, args.start = explainer.serve(page)
            report["start"] = args.start
        if args.launch:
            if not args.start:
                raise ValueError("--launch needs --start (the URL that answers when the app is ready)")
            # shell=True so .cmd shims like `npm` resolve; stop() kills the shell and its children by PID
            proc = subprocess.Popen(args.launch, shell=True, start_new_session=(os.name != "nt"))
            report["launch_pid"] = proc.pid
            if not wait_ready(args.start, proc, args.ready_timeout):
                report["summary"] = f"app never answered at {args.start}"
                write_report(out, report)
                return 2
        if not args.start:
            raise ValueError("need --start URL")
        return browse(args, steps, out, report)
    except (ValueError, OSError) as e:  # bad input, or the launch command could not start
        report["summary"] = str(e)
        write_report(out, report)
        return 2
    finally:
        if proc:
            stop(proc)
        if srv:
            srv.shutdown()
            srv.server_close()
            srv._tmp.cleanup()


def play(page, step, base, timeout_ms, clock, quiet):
    """Video mode: one step with caption, gliding pointer, click ring, optional zoom, and a reading-time hold.
    Returns (start, end) on the raw recording clock; waits that stay quiet are added to `quiet`."""
    cap, kind = step.get("caption", ""), step["do"]
    if kind == "goto":  # the page is replaced, so the caption goes up after it loads
        do_step(page, step, base, timeout_ms)
    box = None
    if kind in ("click", "fill"):
        loc = locate(page, step)
        loc.scroll_into_view_if_needed(timeout=timeout_ms)
        box = loc.bounding_box(timeout=timeout_ms)
        z = step.get("zoom")
        if z:
            page.evaluate("([r, z]) => __wt.zoom(r, z)", [box, 1.6 if z is True else float(z)])
            page.wait_for_timeout(600)
            box = loc.bounding_box(timeout=timeout_ms)  # moved by the zoom
    page.evaluate("([t, r]) => __wt.caption(t, r)", [cap, box])
    start = clock()
    if box:
        page.evaluate("([x, y]) => __wt.move(x, y, 700)", [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2])
        page.wait_for_timeout(800)
        page.evaluate("(r) => __wt.click(r)", box)
    saved = 0.0  # seconds the sped-up wait will take off this step in the final video
    if kind != "goto":
        t = clock()
        do_step(page, step, base, timeout_ms)
        if kind in ("expect", "wait") and clock() - t > video.QUIET_MIN:
            quiet.append((t + video.QUIET_LEAD, clock()))
            saved = (clock() - t - video.QUIET_LEAD) * (1 - 1 / video.SPEEDUP)
    left = start + video.hold(step) + saved - clock()  # hold in final time, not raw time
    if left > 0:
        page.wait_for_timeout(int(left * 1000))
    end = clock()
    if step.get("zoom"):
        page.evaluate("() => __wt.zoom(null)")
        page.wait_for_timeout(600)
    return start, end


def finish_video(args, out, report, steps, raw, spans, quiet, total):
    plan = video.segments(quiet, total)
    mp4 = out / "walkthrough.mp4"
    clips = [(s["_clip"], video.to_final(a, plan)) for s, (a, _) in zip(steps, spans) if s.get("_clip")]
    video.assemble(args.ffmpeg_path, raw, plan, mp4, clips)
    caps = [{"index": r["index"], "caption": r["caption"], "start": round(video.to_final(a, plan), 2),
             "end": round(video.to_final(b, plan), 2)} for r, (a, b) in zip(report["steps"], spans) if r["caption"]]
    video.write_captions(out, caps)
    report.update(video=mp4.name, captions_json="captions.json", captions_txt="captions.txt",
                  raw_seconds=round(total, 2), final_seconds=round(video.to_final(total, plan), 2))
    try:
        pack = review_pack.build(args.ffmpeg_path, mp4, caps, out)
    except OSError as e:  # the video is good; a missing pack must not fail the run
        pack = None
        report["review_pack_error"] = (str(e).splitlines() or [repr(e)])[0]
    if pack:
        report["review_pack"] = pack



_MASK_JS = """(spec) => {
    document.querySelectorAll("[data-wt-driver-mask]").forEach((n) => n.remove());
    const rects = [];
    const paint = (x, y, w, h, why) => {
        const d = document.createElement("div");
        d.setAttribute("data-wt-driver-mask", "");
        d.style.position = "fixed";
        d.style.left = x + "px";
        d.style.top = y + "px";
        d.style.width = w + "px";
        d.style.height = h + "px";
        d.style.margin = "0";
        d.style.background = "#000";
        d.style.zIndex = "2147483647";
        d.style.pointerEvents = "none";
        document.documentElement.appendChild(d);
        rects.push({x: x, y: y, w: w, h: h, why: why});
    };
    for (const b of spec.boxes) paint(b[0], b[1], b[2], b[3], "mask");
    if (spec.cover) {
        document.querySelectorAll("[data-wt-mask]").forEach((el) => {
            const r = el.getBoundingClientRect();
            el.style.color = "#000";
            el.style.background = "#000";
            if (r.width > 0 && r.height > 0) paint(r.x, r.y, r.width, r.height, "data-wt-mask");
        });
    }
    return rects;
}"""


def _wants_cover(args):
    return bool(getattr(args, "masks", None) or getattr(args, "cover_marked", False) or getattr(args, "shot", None))


def _needs_mask(args):
    return bool(getattr(args, "masks", None) or getattr(args, "cover_marked", False))


def cover(page, args, report):
    """Solid black blocks on the live page, then the entry still. The expect already ran, so the words were checked first.

    A test or video run that sets none of these leaves the page alone.
    A mask that does not apply raises, and this saves no still.
    """
    if not _wants_cover(args):
        return
    masks = [list(b) for b in (getattr(args, "masks", None) or [])]
    try:
        raw = page.evaluate(_MASK_JS, {"boxes": masks, "cover": bool(getattr(args, "cover_marked", False))}) or []
        rects = [{"x": float(r["x"]), "y": float(r["y"]), "w": float(r["w"]), "h": float(r["h"]),
                  "why": r.get("why") or "mask"} for r in raw]
    except Exception as exc:
        report["masks"] = []
        report["mask_error"] = (str(exc).splitlines() or [repr(exc)])[0]
        if _needs_mask(args):
            raise ValueError("the solid block was not painted") from exc
        return
    report["masks"] = rects
    shot = getattr(args, "shot", None)
    if not shot:
        return
    try:
        page.screenshot(path=str(shot))
    except Exception as exc:
        report["mask_error"] = (str(exc).splitlines() or [repr(exc)])[0]
        if _needs_mask(args):
            raise ValueError("the solid block was not painted") from exc


def save_fail(page, args, report, path):
    """Save a failure still only after the masks are on the page. A mask error saves nothing."""
    cover(page, args, report)
    if not path:
        return
    try:
        page.screenshot(path=str(path))
    except Exception:
        return


def browse(args, steps, out, report):
    from playwright.sync_api import sync_playwright
    timeout_ms = int(args.step_timeout * 1000)
    vid = args.mode == "video"
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows may still hold the .webm on failure
    spans, quiet = [], []
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:  # Chromium missing for this Python: report, never download
            raise ValueError(f"cannot start Chromium ({str(e).splitlines()[0] if str(e) else e!r}); see SKILL.md Requirements")
        opts = dict(record_video_dir=tmp.name, record_video_size=VIEW) if vid else {}
        # bypass_csp: the overlay's <style> would be blocked by a strict app CSP; affects only this headless browser
        ctx = browser.new_context(viewport=VIEW, bypass_csp=vid, storage_state=args.state, **opts)
        if vid:
            ctx.add_init_script(path=str(Path(__file__).with_name("overlay.js")))
        page = ctx.new_page()
        t0 = time.monotonic()
        clock = lambda: time.monotonic() - t0  # noqa: E731
        try:
            try:
                page.goto(args.start, timeout=timeout_ms)  # steps may begin with a click
            except Exception as e:
                raise ValueError(f"could not open {args.start}: {str(e).splitlines()[0] if str(e) else e!r}")
            for i, step in enumerate(steps, 1):
                rec = {"index": i, "do": step["do"], "caption": step.get("caption", ""), "status": "pass"}
                report["steps"].append(rec)
                try:
                    if vid:
                        spans.append(play(page, step, args.start, timeout_ms, clock, quiet))
                        rec["overlay_ok"] = page.evaluate("() => __wt.ok()")
                    else:
                        do_step(page, step, args.start, timeout_ms)
                except Exception as e:
                    shot = f"fail-step-{i}.png"
                    rec.update(status="fail", error=(str(e).splitlines() or [repr(e)])[0])
                    try:
                        save_fail(page, args, report, out / shot)
                        rec["screenshot"] = shot if (out / shot).is_file() else None
                    except ValueError as mask_exc:
                        if "solid block" not in str(mask_exc):
                            raise
                        rec["screenshot"] = None
                    report["summary"] = f"stopped at step {i} of {len(steps)}: {rec['caption'] or step['do']}"
                    try:  # a password box on screen means the saved sign-in no longer works
                        if args.auth and page.locator("input[type=password]:visible").count():
                            report["summary"] = relogin(args.auth)
                    except Exception:
                        pass
                    write_report(out, report)
                    return 1
            cover(page, args, report)
            if vid:
                page.wait_for_timeout(800)  # let the last frame sit
                total = clock()
                ctx.close()  # finalizes the recording
                finish_video(args, out, report, steps, page.video.path(), spans, quiet, total)
        finally:
            browser.close()
            tmp.cleanup()
    report["passed"] = True
    report["summary"] = f"all {len(steps)} steps passed"
    write_report(out, report)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--steps", help="steps file (test and video modes)")
    r.add_argument("--script", help="explainer script: title + beats (explainer mode)")
    r.add_argument("--out", required=True)
    r.add_argument("--mode", default="test", choices=["test", "video", "explainer", "map"])
    r.add_argument("--map", help="map mode: the app's FEATURE-MAP.md")
    r.add_argument("--entries", help="map mode: comma-separated entry ids the ticket names")
    r.add_argument("--chart", help="a chart file. Test mode also needs --bindings and --path. Explainer mode draws it.")
    r.add_argument("--bindings", help="test mode: per-app file, each event one click or one fill")
    r.add_argument("--path", help="test mode: chart id, then state, move, state, and so on")
    r.add_argument("--mask", nargs=4, type=int, action="append", metavar=("X", "Y", "W", "H"),
                   help="a solid black block, in page pixels")
    r.add_argument("--ffmpeg", help="path to ffmpeg (video mode); default: $WALKTHROUGH_FFMPEG, then PATH")
    r.add_argument("--voice", action="store_true", help="video mode: speak each step's caption (or its `say`)")
    r.add_argument("--voice-provider", default="hf", choices=["hf", "elevenlabs", "fake"],
                   help="hf = Higgsfield CLI (credits); elevenlabs = direct API, key in $ELEVENLABS_API_KEY; fake = test tones")
    r.add_argument("--eleven-voice", help=f"elevenlabs voice id; default {voice.EL_VOICE} (Matilda)")
    r.add_argument("--eleven-model", help=f"elevenlabs model id; default {voice.EL_MODEL}")
    r.add_argument("--voice-fallback", default="captions", choices=["captions", "sapi"])
    r.add_argument("--voice-cache", help="clip cache folder; default: voice-cache next to the out dir")
    r.add_argument("--hf", help="path to the Higgsfield CLI; default: $WALKTHROUGH_HF, then PATH")
    r.add_argument("--start", help="URL to open (with --launch: the URL that answers when ready)")
    r.add_argument("--launch", help="command that starts the app; stopped when the run ends")
    r.add_argument("--step-timeout", type=float, default=5)
    r.add_argument("--ready-timeout", type=float, default=60)
    r.add_argument("--auth", help="test and video modes: start signed in, with the sign-in saved by `login --site`")
    li = sub.add_parser("login", help="sign in once in a visible window; `run --auth SITE` then runs hidden")
    li.add_argument("--site", required=True, help="a short name for the sign-in, e.g. github")
    li.add_argument("--start", required=True, help="the site's sign-in page")
    lo = sub.add_parser("logout", help="delete a saved sign-in")
    lo.add_argument("--site", required=True)
    v = sub.add_parser("review", help="prepare the blind review pass for a finished video run")
    v.add_argument("--out", required=True)
    v.add_argument("--codex", action="store_true", help="also ask codex for a text-only second opinion")
    rest = sys.argv[1:] if argv is None else argv
    if rest[:1] == ["panel"]:  # browser-panel mode has its own CLI (panel.py)
        import panel
        return panel.main(rest[1:])
    args = ap.parse_args(argv)
    if args.cmd in ("login", "logout"):
        try:
            return login(args.site, args.start) if args.cmd == "login" else logout(args.site)
        except (ValueError, OSError) as e:
            print(e, file=sys.stderr)
            return 2
        except KeyboardInterrupt:
            print(f"stopped: nothing saved for {args.site}", file=sys.stderr)
            return 2
    return review_pack.review_cmd(args) if args.cmd == "review" else run(args)


if __name__ == "__main__":
    sys.exit(main())


