"""Character voices: local speech model + per-character pitch, pace and energy. Results are cached by content."""
from __future__ import annotations
import hashlib, json, subprocess, sys
from pathlib import Path
import numpy as np
from . import dsp
from ..config import settings
from ..schemas import Beat, Character, Lang

LANG_CODE = {"en": "en-us", "hi": "hi"}
ENGINE = {"en": "kokoro", "hi": "kokoro", "kn": "kannada"}
# pace, pitch offset (semitones), loudness, applied on top of the character's own settings
ACTING = {"neutral": (1, 0, 1), "happy": (1.04, .6, 1.05), "sad": (.86, -.8, .8), "angry": (1.08, .4, 1.25), "afraid": (1.12, 1.0, .9),
          "surprised": (1.06, 1.4, 1.15), "sarcastic": (.92, -.5, .92), "confused": (.94, .4, .95), "excited": (1.10, 1.2, 1.18), "laughing": (1.05, .9, 1.1)}
VERSION = 6
# The model reports phonemes about 75 ms after they are heard. Measured two independent ways (loudness and Rhubarb);
# see docs/LIPSYNC.md. Without this correction every mouth would be visibly late.
TIMING_LAG = {"kokoro": .075, "kannada": .053}


VOICES = {"en": ["af_bella", "af_heart", "af_nova", "af_sarah", "af_sky", "af_nicole", "af_river", "am_fenrir", "am_puck", "am_michael", "am_onyx", "am_echo", "am_santa", "bf_emma", "bf_isabella", "bf_alice", "bm_george", "bm_fable", "bm_lewis", "bm_daniel"],
          "hi": ["hf_alpha", "hf_beta", "hm_omega", "hm_psi"], "kn": ["kn_female", "kn_male"]}


class VoiceError(RuntimeError):
    pass


def model_files() -> tuple[Path, Path]:
    d = settings.models / "kokoro"
    return d / "kokoro-v1.0.onnx", d / "voices-v1.0.bin"


def kannada() -> Path:
    return settings.models / "kannada"


def voice_for(c: Character, lang: str) -> str:
    """The chosen voice, or for a character made before this language had voices, one that fits the English choice."""
    chosen = c.voice.voices.get(lang)
    if chosen in VOICES[lang]:
        return chosen
    male = (c.voice.voices.get("en") or "af")[1:2] == "m"
    return next((v for v in VOICES[lang] if (v[1:2] == "m" if lang != "kn" else v == "kn_male") == male), VOICES[lang][0])


def available(lang: str) -> tuple[bool, str]:
    need = model_files() if ENGINE[lang] == "kokoro" else [kannada() / f for f in ("config.json", "text_encoder.onnx", "flow_decoder.onnx", "vocoder.onnx")]
    if not all(f.exists() for f in need):
        return False, "The voice model is not installed. Run the installer, or upload recordings."
    return True, "ready"


def line_text(b: Beat, lang: Lang) -> str:
    if lang == "en":
        return b.translations.get("en", b.text)
    return b.translations.get(lang, "")


def _key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def natural_take(wav: Path) -> Path:
    return wav.with_suffix(".natural.wav")


def act(raw: np.ndarray, pitch: float, loud: float, energy: float) -> np.ndarray:
    """Resampling moves pitch and formants together: small creatures sound small, big ones sound big."""
    x = dsp.resample(raw, 2 ** (pitch / 12), 1.0)
    x = dsp.filt(x, "highpass", 70)
    x = x + .22 * dsp.filt(x, "bandpass", [2500, 6000])       # presence
    x = x / max(dsp.rms(x[np.abs(x) > .01 * np.abs(x).max()]), 1e-6) * .13
    x = np.tanh(x * (1.1 + .5 * max(0, energy * loud - 1))) / 1.1
    return x * loud * (.7 + .3 * energy)


def synthesise(beats: list[Beat], chars: dict[str, Character], lang: Lang, out: Path, project_dir: Path) -> dict[str, Path]:
    """Returns beat id -> processed WAV. Raises VoiceError naming every line that could not be voiced."""
    out.mkdir(parents=True, exist_ok=True)
    result, jobs, failed = {}, [], []
    for b in beats:
        c = chars[b.character]
        if b.recording and (lang == "en" or not b.translations.get(lang)):
            src = project_dir / "recordings" / Path(b.recording).name
            if not src.exists():
                failed.append(f"{c.name}: the uploaded recording is missing")
                continue
            dst = out / f"{b.id}_{_key('rec', src.stat().st_size, src.stat().st_mtime_ns)}.wav"
            if not dst.exists():
                dsp.write(dst, act(dsp.trim(dsp.read(src)), 0, 1, 1))
            result[b.id] = dst
            continue
        text = line_text(b, lang)
        if not text.strip():
            failed.append(f"{c.name}: \"{b.text[:40]}\" has no {lang} translation")
            continue
        ok, why = available(lang)
        if not ok:
            failed.append(f"{c.name}: {why}")
            continue
        voice = voice_for(c, lang)
        pace, dp, loud = ACTING[b.emotion]
        x = c.voice.expressiveness
        pitch = c.voice.pitch + dp * x
        # speaking rate the model must produce so that after the pitch change the pace is what was asked for
        speed = float(np.clip(c.voice.speed * (1 + (pace - 1) * x) / 2 ** (pitch / 12), .5, 2.0))
        dst = out / f"{b.id}_{_key(VERSION, text, voice, lang, pitch, speed, loud, c.voice.energy)}.wav"
        result[b.id] = dst
        if not dst.exists():
            jobs.append((dst, dict(id=b.id, text=text, voice=voice, speed=speed, lang=LANG_CODE.get(lang, lang), out=str(dst.with_suffix(".raw.wav"))), pitch, loud, c))
    if failed:
        raise VoiceError("; ".join(failed))
    if jobs:
        engine, (m, v) = ENGINE[lang], model_files()
        script, model = ("tts_worker.py", m) if engine == "kokoro" else ("kn_worker.py", kannada())
        p = subprocess.run([sys.executable, str(Path(__file__).with_name(script))], input=json.dumps({"model": str(model), "voices": str(v), "items": [j[1] for j in jobs]}),
                           capture_output=True, text=True, timeout=1800, encoding="utf-8")
        rows = {}
        for ln in p.stdout.splitlines():
            if ln.startswith("{"):
                r = json.loads(ln)
                rows[r["id"]] = r
        for dst, j, pitch, loud, c in jobs:
            r = rows.get(j["id"])
            if not r or "error" in r:
                raise VoiceError(f"Speech failed for {c.name}: {(r or {}).get('error') or p.stderr.strip()[-300:]}")
            raw = Path(j["out"])
            natural, cut = dsp.trim_at(dsp.read(raw))
            k, lag = 2 ** (pitch / 12), TIMING_LAG[engine]                     # raising the pitch by k also shortens the line by k
            dst.with_suffix(".phonemes.json").write_text(json.dumps([[p_, (a - cut - lag) / k, (z - cut - lag) / k] for p_, a, z in r.get("phonemes", [])], ensure_ascii=False), encoding="utf-8")
            dsp.write(natural_take(dst), natural)     # lip sync listens to the voice before it became a cartoon
            dsp.write(dst, act(natural, pitch, loud, c.voice.energy))
            raw.unlink()
    return result
