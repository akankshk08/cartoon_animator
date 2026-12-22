"""Runs in its own process: reads a JSON job on stdin, writes WAV files.

Kept separate because the phonemizer behind Kokoro uses espeak-ng (GPL-3.0). The app only exchanges files with it,
and the model is unloaded from memory as soon as the process ends.
"""
import json, sys
from pathlib import Path


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    job = json.load(sys.stdin)
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(job["model"], job["voices"])
    names = set(k.get_voices())
    for item in job["items"]:
        voice = item["voice"]
        if voice not in names:
            print(json.dumps({"id": item["id"], "error": f"voice '{voice}' is not in this model"}), flush=True)
            continue
        try:
            audio, sr, spoken = k.create_timed(item["text"], voice=voice, speed=item["speed"], lang=item["lang"])
            sf.write(item["out"], np.asarray(audio, dtype="float32"), sr)
            print(json.dumps({"id": item["id"], "out": str(Path(item["out"])), "sr": sr,
                              "phonemes": [[t.phoneme, round(float(t.start), 4), round(float(t.end), 4)] for t in spoken]}, ensure_ascii=False), flush=True)
        except Exception as e:                       # report this line, keep going with the others
            print(json.dumps({"id": item["id"], "error": f"{type(e).__name__}: {e}"}), flush=True)


if __name__ == "__main__":
    main()
