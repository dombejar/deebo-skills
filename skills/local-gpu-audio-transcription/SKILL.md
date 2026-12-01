---
name: Local GPU audio transcription
description: >-
  Use this when the user drops audio to transcribe, or wants local WhisperX
  transcription with speaker diarization.
---
# Steps

1. Treat this as a local GPU job. Do not upload audio to a cloud transcriber unless the user explicitly asks for the AssemblyAI fallback.
2. Copy the audio into the managed workspace `input` folder so it is logged. Leave that copy in place. Do not delete the user's original.
3. Default to meeting mode (WhisperX + speaker diarization). Use memo mode only when they clearly said it is a solo voice memo.
4. If a `.meta.json` sidecar exists next to the audio (title, attendees, vocabulary), pass it through. If not, still run.
5. Run the workspace runner via `$TRANSCRIBE_RUNNER` (for example a `run.ps1` on the user's machine) so it uses the local WhisperX CUDA venv. The runner should call `$TRANSCRIBE_PY` (the local transcribe script) with `--no-archive`. Do not hardcode a machine or repo path.
6. Confirm both `{date}-{slug}.json` and `{date}-{slug}.md` landed in the workspace `output` folder. Check `jobs/log.jsonl` if a run fails.
7. Tell the user the output paths. Never print HuggingFace or other tokens.

Supported types: m4a, mp3, wav, mp4, aac, flac, ogg, webm.
