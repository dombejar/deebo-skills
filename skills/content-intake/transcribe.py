"""Transcribe one audio file with faster-whisper. fetch.py runs this with the transcriber's own Python:

    <python with faster-whisper> -I transcribe.py <audio> <transcript.txt> [model]

Writes one "[m:ss] text" line per spoken segment (an empty file when no speech is found) and prints the
detected language. Tries the GPU first, then the CPU.
"""
import sys

from faster_whisper import WhisperModel


def main(audio, out, model="small"):
    err = None
    for device, compute in (("cuda", "float16"), ("cpu", "int8")):
        try:
            segs, info = WhisperModel(model, device=device, compute_type=compute).transcribe(audio, vad_filter=True)
            # segs is lazy: a missing CUDA library only fails here, so the list stays inside the try
            lines = [f"[{int(s.start // 60)}:{int(s.start % 60):02d}] {s.text.strip()}" for s in segs if s.text.strip()]
            break
        except Exception as e:  # no GPU, or its libraries missing: fall back to the CPU
            err = e
    else:
        sys.exit(f"transcription failed: {err}")
    with open(out, "w", encoding="utf-8") as f:
        f.write("".join(line + "\n" for line in lines))
    print(info.language)


if __name__ == "__main__":
    main(*sys.argv[1:4])


