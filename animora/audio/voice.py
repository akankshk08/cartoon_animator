"""Character voices. A provider reads the line plainly; acting.py then performs it for this character and mood. Results are cached by content."""
from __future__ import annotations
import hashlib, json, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from . import acting, dsp, speech_server
from ..config import settings
from ..schemas import Beat, Character, Lang

LANG_CODE = {"en": "en-us", "hi": "hi"}
ENGINE = {"en": "kokoro", "hi": "kokoro", "kn": "kannada"}
VERSION = 7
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


def act(raw: np.ndarray) -> np.ndarray:
    """Level and clarity for an uploaded recording. The performance itself is the speaker's and stays as it is."""
    x = dsp.filt(raw, "highpass", 70)
    x = x + .22 * dsp.filt(x, "bandpass", [2500, 6000])
    x = x / max(dsp.rms(x[np.abs(x) > .01 * np.abs(x).max()]), 1e-6) * .13
    return np.tanh(x * 1.1) / 1.1


def spoken(text: str, c: Character) -> str:
    """The words as the voice should read them. Subtitles and the script keep the user's spelling."""
    for word, how in c.pronounce.items():
        if word.strip():
            text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lambda m: how, text, flags=re.I)
    return text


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
                dsp.write(dst, act(dsp.trim(dsp.read(src))))
            result[b.id] = dst
            continue
        text = line_text(b, lang)
        if not text.strip():
            failed.append(f"{c.name}: \"{b.text[:40]}\" has no {lang} translation")
            continue
        server = c.voice.engine == "server"
        ok, why = speech_server.ready() if server else available(lang)
        if not ok:
            failed.append(f"{c.name}: {why}")
            continue
        voice = c.voice.server_voice if server else voice_for(c, lang)
        p = acting.performance(b.emotion, b.delivery, c.voice.expressiveness)
        speed, words = round(float(np.clip(c.voice.speed * p["pace"], .55, 1.8)), 3), spoken(text, c)
        size = c.voice.pitch * .8 if c.voice.formant is None else c.voice.formant
        dst = out / f"{b.id}_{_key(VERSION, words, voice, lang, server, speed, c.voice.pitch, size, c.voice.energy, c.voice.expressiveness, p)}.wav"
        result[b.id] = dst
        if not dst.exists():
            jobs.append((dst, dict(id=b.id, text=words, voice=voice, speed=speed, lang=LANG_CODE.get(lang, lang), out=str(dst.with_suffix(".raw.wav"))), p, size, c, b, server))
    if failed:
        raise VoiceError("; ".join(failed))
    if jobs:
        rows = run([j[1] for j in jobs if not j[6]], lang) if any(not j[6] for j in jobs) else {}

        def finish(job) -> None:
            dst, j, p, size, c, b, server = job
            r = speech_server.say(j) if server else rows.get(j["id"])
            if not r or "error" in r:
                raise VoiceError(f"Speech failed for {c.name}: {(r or {}).get('error') or rows.get('_log', 'no answer')}")
            raw = Path(j["out"])
            natural, cut = dsp.trim_at(dsp.read(raw))
            seed = acting.seed_of(b.id, j["text"])
            lead = acting.lead_in(b.emotion, b.delivery, c.voice.expressiveness, seed)
            shift = len(lead) / dsp.SR - cut - (0 if server else TIMING_LAG[ENGINE[lang]])
            if r.get("phonemes"):
                dst.with_suffix(".phonemes.json").write_text(json.dumps([[q, max(0, a + shift), max(0, z + shift)] for q, a, z in r["phonemes"]], ensure_ascii=False), encoding="utf-8")
            quiet = np.zeros(len(lead))
            dsp.write(natural_take(dst), np.r_[quiet, natural])     # lip sync listens to the voice before it became a cartoon
            dsp.write(dst, np.r_[lead, acting.perform(natural, c.voice.pitch, size, p, c.voice.energy, seed)])
            raw.unlink()
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(finish, jobs))
    return result


def run(items: list[dict], lang: str) -> dict:
    """The bundled models, in their own process."""
    engine, (m, v) = ENGINE[lang], model_files()
    script, model = ("tts_worker.py", m) if engine == "kokoro" else ("kn_worker.py", kannada())
    q = subprocess.run([sys.executable, str(Path(__file__).with_name(script))], input=json.dumps({"model": str(model), "voices": str(v), "items": items}), capture_output=True, text=True, timeout=1800, encoding="utf-8")
    rows = {r["id"]: r for ln in q.stdout.splitlines() if ln.startswith("{") for r in [json.loads(ln)]}
    return {**rows, "_log": q.stderr.strip()[-300:]}
