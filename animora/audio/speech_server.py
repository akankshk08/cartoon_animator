"""Optional voice provider: any speech server on this computer that answers /v1/audio/speech (for example mlx-audio, Kokoro-FastAPI or a Chatterbox server).

EXPERIMENTAL. The licence of the voices is the user's to check, so a film that uses it cannot pass the commercial gate by itself.
"""
from __future__ import annotations
import json, urllib.error, urllib.request
from pathlib import Path
from ..config import settings


def ready() -> tuple[bool, str]:
    from ..story.models import local
    if not local(settings.speech_url):
        return False, "ANIMORA_SPEECH_URL must point to this computer (127.0.0.1)."
    try:
        with urllib.request.urlopen(f"{settings.speech_url}/v1/models", timeout=1.5):
            return True, "ready"
    except urllib.error.HTTPError:
        return True, "ready"                             # it answers, but has no list of models
    except OSError:
        return False, "The speech server is not running. Start it, or choose one of the built-in voices."


def say(job: dict) -> dict:
    from ..story.models import local
    if not local(settings.speech_url):
        return {"error": "ANIMORA_SPEECH_URL must point to this computer (127.0.0.1)"}
    body = json.dumps({"model": "tts-1", "input": job["text"], "voice": job["voice"] or "default", "speed": job["speed"], "response_format": "wav"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{settings.speech_url}/v1/audio/speech", body, {"Content-Type": "application/json"}), timeout=300) as r:
            wav = r.read(60_000_000)
    except OSError as e:
        return {"error": f"the speech server refused the line ({getattr(e, 'code', 'no answer')})"}
    if wav[:4] not in (b"RIFF", b"fLaC", b"OggS"):
        return {"error": "the speech server did not return a WAV file"}
    Path(job["out"]).write_bytes(wav)
    return {"id": job["id"], "out": job["out"], "phonemes": []}
