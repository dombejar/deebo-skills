"""Walkthrough voice (--voice): one WAV clip per step line, cached by hash of (text, voice, model).

Providers: hf (the signed-in Higgsfield CLI, elevenlabs_v4; costs credits; the CLI holds its own sign-in),
elevenlabs (direct API; key from $ELEVENLABS_API_KEY at run time only; costs characters), fake (tone via ffmpeg;
tests), sapi (Windows speech; only with --voice-fallback sapi).
"""
import hashlib
import http.client
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

HF_MODEL = "elevenlabs_v4"
HF_VOICE = "d198dc0b-c4e5-5198-aa1d-ecf5ca0927c4"  # "Faye"
EL_URL = "https://api.elevenlabs.io"  # tests point this at a local fake server
EL_KEY = "ELEVENLABS_API_KEY"  # read from the environment only
EL_MODEL = "eleven_v4"  # elevenlabs.io/docs/overview/models, 2026-11-17: the narration pick; eleven_flash_v2_5 is half price
EL_VOICE = "XrExE9yKIg1WjnnlVkGX"  # "Matilda", a premade voice on the account, until Dom names the default
MADE = []  # texts actually voiced this process (tests count these: a cache hit never appends)


class VoiceError(Exception):
    pass


def find_hf(arg=None):
    """--hf arg, else $WALKTHROUGH_HF, else `hf`/`higgsfield` on PATH. The npm shim is a .cmd that mangles the
    JSON argument's quotes, so a shim resolves to the hf.exe the package bundles next to it."""
    for c in (arg, os.environ.get("WALKTHROUGH_HF"), shutil.which("hf"), shutil.which("higgsfield")):
        if not c or not Path(c).is_file():
            continue
        p = Path(c)
        if p.suffix.lower() == ".exe":
            return str(p)
        vendor = p.parent / "node_modules" / "@higgsfield" / "cli" / "vendor" / "hf.exe"
        return str(vendor if vendor.is_file() else p)
    return None


def run(cmd, timeout, env=None):
    r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=timeout, env=env)
    if r.returncode:
        raise VoiceError(f"{Path(cmd[0]).stem} exited {r.returncode}: {(r.stderr or r.stdout).strip()[-200:]}")
    return r.stdout


def to_wav(ffmpeg, src, dest):
    run([ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-ar", "44100", "-ac", "1", str(dest)], 120)


class Fake:
    """Tests only: a quiet tone whose length is proportional to the text. Never calls out."""
    name, model, voice = "fake", "fake", "fake"

    def __init__(self, ffmpeg, **_):
        self.ffmpeg = ffmpeg

    def make(self, text, dest):
        secs = 0.3 + 0.12 * len(text)
        run([self.ffmpeg, "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={secs:.2f}",
             "-af", "volume=0.1", "-ar", "44100", "-ac", "1", str(dest)], 60)


class Higgsfield:
    name, model, voice = "hf", HF_MODEL, HF_VOICE

    def __init__(self, ffmpeg, hf=None, **_):
        self.ffmpeg, self.hf = ffmpeg, find_hf(hf)
        if not self.hf:
            raise VoiceError("Higgsfield CLI not found: put hf on PATH, set WALKTHROUGH_HF, or pass --hf")

    def make(self, text, dest):
        dialogue = json.dumps([{"text": text, "voice_id": HF_VOICE, "voice_type": "preset"}])
        out = run([self.hf, "generate", "create", HF_MODEL, "--dialogue", dialogue, "--wait", "--json"], 300)
        try:
            url = json.loads(out)[0]["result_url"]
        except (ValueError, LookupError, TypeError):
            raise VoiceError("Higgsfield gave no audio (not signed in, or no credits?)")
        mp3 = Path(dest).with_suffix(".mp3")
        try:
            with urllib.request.urlopen(url, timeout=120) as resp, open(mp3, "wb") as f:
                shutil.copyfileobj(resp, f)
            to_wav(self.ffmpeg, mp3, dest)
        except OSError as e:
            raise VoiceError(f"could not fetch the clip: {e}")
        finally:
            mp3.unlink(missing_ok=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # a redirect would re-send the key header to another host; it fails as an HTTP error instead


class ElevenLabs:
    """Direct ElevenLabs API. The key comes only from the environment (put there by `doppler run`); it is sent in
    one header and scrubbed from every error, so it never reaches a file, a log or report.json."""
    name = "elevenlabs"

    def __init__(self, ffmpeg, voice=None, model=None, **_):
        self.ffmpeg, self.voice, self.model = ffmpeg, voice or EL_VOICE, model or EL_MODEL
        self.key = os.environ.get(EL_KEY, "").strip()
        if not self.key:
            raise VoiceError(f"{EL_KEY} not set: export it in the environment (do not hardcode a secrets-manager project)")
        if not (self.key.isascii() and self.key.isprintable()) or " " in self.key:  # else http.client's error quotes it
            raise VoiceError(f"{EL_KEY} holds spaces or control characters: check the Doppler value")

    def make(self, text, dest):
        req = urllib.request.Request(
            f"{EL_URL}/v1/text-to-speech/{urllib.parse.quote(self.voice, safe='')}?output_format=mp3_44100_128",
            data=json.dumps({"text": text, "model_id": self.model}).encode(),
            headers={"xi-api-key": self.key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
        mp3 = Path(dest).with_suffix(".mp3")
        try:
            try:
                with urllib.request.build_opener(NoRedirect).open(req, timeout=120) as resp, open(mp3, "wb") as f:
                    shutil.copyfileobj(resp, f)
            except urllib.error.HTTPError as e:
                try:
                    body = e.read().decode(errors="replace").replace(self.key, "[key]")  # scrub before cutting
                except (OSError, http.client.HTTPException):
                    body = ""
                raise VoiceError(f"ElevenLabs HTTP {e.code} {body[:300]}")
            except (OSError, http.client.HTTPException) as e:  # a cut-off answer (IncompleteRead) is no OSError
                raise VoiceError(f"could not reach ElevenLabs: {e}".replace(self.key, "[key]"))
            to_wav(self.ffmpeg, mp3, dest)
        finally:
            mp3.unlink(missing_ok=True)


class Sapi:
    name, model, voice = "sapi", "sapi", "default"

    def __init__(self, ffmpeg, **_):
        self.ffmpeg = ffmpeg

    def make(self, text, dest):
        raw = Path(dest).with_suffix(".sapi.wav")
        ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "$s.SetOutputToWaveFile($env:WT_OUT); $s.Speak($env:WT_TEXT); $s.Dispose()")
        run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], 120,
            env={**os.environ, "WT_OUT": str(raw), "WT_TEXT": text})  # via env: no quoting of the text
        try:
            to_wav(self.ffmpeg, raw, dest)  # same 44.1 kHz mono as the other providers
        finally:
            raw.unlink(missing_ok=True)


PROVIDERS = {"hf": Higgsfield, "elevenlabs": ElevenLabs, "fake": Fake, "sapi": Sapi}


def clip_seconds(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


def clip_for(provider, text, cache):
    """Path of the cached clip for this line; voices it only when no clip with the same (text, voice, model) exists."""
    key = hashlib.sha256(json.dumps([text, provider.voice, provider.model]).encode()).hexdigest()[:20]
    wav = cache / f"{key}.wav"
    if not wav.is_file():
        cache.mkdir(parents=True, exist_ok=True)
        part = cache / f"{key}.part.wav"
        try:
            provider.make(text, part)
            clip_seconds(part)  # unreadable output counts as a failed call
            part.replace(wav)
        except (OSError, ValueError, EOFError, wave.Error, subprocess.SubprocessError) as e:
            raise VoiceError(f"{provider.name} call failed: {str(e).splitlines()[0] if str(e) else type(e).__name__}")
        finally:
            part.unlink(missing_ok=True)
        MADE.append(text)
    return wav


def prepare(steps, args, cache):
    """Voice every line. Sets step['_clip'] (path) and step['_clip_len'] (s). Returns the report's "voice" text.
    Any failure leaves no step voiced: captions-only, and the reason is said."""
    names = [args.voice_provider] + (["sapi"] if args.voice_fallback == "sapi" and args.voice_provider != "sapi" else [])
    why = ""
    for name in names:
        done, new = [], len(MADE)
        try:
            prov = PROVIDERS[name](args.ffmpeg_path, hf=args.hf, voice=args.eleven_voice, model=args.eleven_model)
            for s in steps:
                text = s.get("say") or s.get("caption") or ""
                if text.strip():
                    wav = clip_for(prov, text, cache)
                    done.append((s, wav, clip_seconds(wav)))  # a damaged cached clip lands in the fallback too
        except (VoiceError, OSError, ValueError, EOFError, wave.Error, subprocess.SubprocessError) as e:
            spent = len(MADE) - new
            why = why or str(e) + (f"; {spent} clip(s) already voiced, kept in the cache" if spent else "")
            continue
        for s, wav, secs in done:
            s["_clip"], s["_clip_len"] = str(wav), secs
        label = f"{prov.name} {prov.model}: {len(done)} clips, {len(MADE) - new} new"
        return label if not why else f"fallback: {name} ({why}); {label}"
    return f"fallback: captions only ({why})"
