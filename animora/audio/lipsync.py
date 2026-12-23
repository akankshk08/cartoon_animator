"""Mouth cues from the actual recording. Rhubarb first; a built-in audio analyser as fallback and cross-check."""
from __future__ import annotations
import json, subprocess, tempfile
from pathlib import Path
import numpy as np
from . import dsp
from ..config import settings
from ..engines.face import VISEMES


def rhubarb(wav: Path, text: str, lang: str) -> list[tuple[float, float, str]] | None:
    exe = settings.rhubarb
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as td:
        w = Path(td) / "line.wav"
        import soundfile as sf
        sf.write(str(w), dsp.read(wav), dsp.SR, subtype="PCM_16")
        cmd = [exe, "-f", "json", "--machineReadable", "-r", "pocketSphinx" if lang == "en" else "phonetic", "--extendedShapes", "GHX", str(w)]
        if lang == "en":
            d = Path(td) / "d.txt"
            d.write_text(text, encoding="utf-8")
            cmd[1:1] = ["-d", str(d)]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if p.returncode:
                return None
            return [(c["start"], c["end"], c["value"]) for c in json.loads(p.stdout)["mouthCues"]]
        except (OSError, subprocess.TimeoutExpired, ValueError, KeyError):
            return None


def from_audio(wav: Path) -> list[tuple[float, float, str]]:
    """Language-independent: loudness opens the jaw, spectral balance chooses round, wide or teeth shapes."""
    x = dsp.read(wav, 16000)
    hop, win = 400, 800                                    # 25 ms steps
    n = max(1, (len(x) - win) // hop + 1)
    loud = np.array([dsp.rms(x[i * hop:i * hop + win]) for i in range(n)])
    top = np.percentile(loud, 95) + 1e-9
    shapes = []
    for i in range(n):
        e = loud[i] / top
        spec = np.abs(np.fft.rfft(x[i * hop:i * hop + win] * np.hanning(min(win, len(x[i * hop:i * hop + win])))))
        f = np.fft.rfftfreq(len(x[i * hop:i * hop + win]), 1 / 16000)
        c = (spec * f).sum() / (spec.sum() + 1e-9)
        shapes.append("X" if e < .05 else "A" if e < .14 else "B" if c > 2600 else ("F" if e < .5 else "E") if c < 700 else "C" if e < .65 else "D")
    cues, a = [], 0
    for i in range(1, n + 1):
        if i == n or shapes[i] != shapes[a]:
            cues.append((a * .025, i * .025, shapes[a]))
            a = i
    return [c for c in cues if c[1] - c[0] >= .025]


def score(cues, wav: Path) -> float:
    """0..1: how well mouth opening follows the loudness of the voice (best correlation within two frames)."""
    e = dsp.envelope(dsp.read(wav))
    t = np.arange(len(e)) / 100
    m = np.zeros(len(e))
    for a, b, v in cues:
        m[(t >= a) & (t < b)] = VISEMES[v][0]
    k = np.ones(7) / 7
    m, e = np.convolve(m, k, "same"), np.convolve(e, k, "same")
    if m.std() < 1e-6 or e.std() < 1e-6:
        return 0.0
    return float(max(0, max(np.corrcoef(np.roll(m, s), e)[0, 1] for s in range(-8, 9))))


def closures(cues) -> int:
    """How many separate times the lips meet."""
    return sum(1 for i, c in enumerate(cues) if c[2] == "A" and (i == 0 or cues[i - 1][2] != "A"))


def gate(cues, wav: Path, still: float = .13):
    """Keep the phoneme shapes, but shut the mouth wherever the recording is silent: a whole shape that nobody hears,
    or the silent stretch inside a long one, such as the pause that a voice adds to the vowel before it."""
    e = dsp.envelope(dsp.read(wav))
    out = []
    for a, b, v in cues:
        i, j = int(a * 100), max(int(a * 100) + 1, int(b * 100))
        part = e[i:j]
        if v in "AX" or not part.size:
            out.append((a, b, v))
            continue
        if part.max() < .06:
            out.append((a, b, "X"))
            continue
        edge = np.flatnonzero(np.diff(np.r_[0, (part < .05).astype(int), 0]))
        at = a
        for q, r in zip(edge[::2], edge[1::2]):
            if (r - q) * .01 >= still:
                t0, t1 = max(at, a + q * .01), min(b, a + r * .01)
                t0, t1 = at if t0 - at < .04 else t0, b if b - t1 < .04 else t1       # no flash of an open mouth at either end
                if t0 > at:
                    out.append((at, t0, v))
                out.append((t0, t1, "X"))
                at = t1
        if b > at:
            out.append((at, b, v))
    return out


# IPA symbol -> mouth shape. Covers the symbols the voice model uses for English and Hindi.
SHAPE = {**dict.fromkeys("mbpɱ", "A"), **dict.fromkeys("szʃʒtdnkɡgŋjʈɖɳçʂcɟɲxɣhɦʔiɪʧʤɾɽ", "B"), **dict.fromkeys("eɛəɜɚɐʌæᵊ", "C"),
         **dict.fromkeys("aɑ", "D"), **dict.fromkeys("oɔɒɹrɝO", "E"), **dict.fromkeys("uʊw", "F"), **dict.fromkeys("fvʋ", "G"), **dict.fromkeys("lɫɭθð", "H"),
         "A": "C", "I": "D", "W": "D", "Y": "E"}
VOWELS = set("iɪeɛəɜɚɐʌæaɑoɔɒuʊOAIWY")
STRESS = {"ˈ", "ˌ"}


def from_phonemes(ph: list) -> list[tuple[float, float, str]]:
    """Exact timings from the voice model. Stress marks lengthen what follows; spaces keep the previous shape briefly."""
    cues: list[list] = []
    carry = None
    for sym, a, b in ph:
        if sym in STRESS:
            carry = a
            continue
        a, carry = (carry if carry is not None else a), None
        if sym in "ː" and cues:
            cues[-1][1] = b
            continue
        v = SHAPE.get(sym)
        if v is None:                                      # space or punctuation
            if b - a > .09:
                cues.append([a, b, "X"])
            elif cues:
                cues[-1][1] = b
            continue
        if cues and cues[-1][2] == v and v != "A":
            cues[-1][1] = b
        else:
            cues.append([a, b, v])
    return [(max(0, a), b, v) for a, b, v in cues if b > max(0, a)]


def agreement(cues, truth, tol: float = .06) -> dict:
    """Compares any engine with the true phoneme timings: openness match over time, and lip closures found."""
    end = max(b for _, b, _ in truth)
    t = np.arange(0, end, .01)

    def track(cs):
        m = np.zeros(len(t))
        for a, b, v in cs:
            m[(t >= a) & (t < b)] = VISEMES[v][0]
        return np.convolve(m, np.ones(5) / 5, "same")
    x, y = track(cues), track(truth)
    want = [(a, b) for a, b, v in truth if v == "A"]
    hit = sum(any(v in "AX" and ca < b + tol and cb > a - tol for ca, cb, v in cues) for a, b in want)
    corr = float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else 0.0
    return {"openness_correlation": round(corr, 3), "closures_expected": len(want), "closures_found": hit}


OPEN, SHUT = set("aɑeiouɔəʌɛɪæʊOAIWY"), set("pbtdkgɡʈɖʃszh,.?!")


def timing_offset(wavs: list[Path]) -> float:
    """Seconds between the phoneme timings and the sound itself, measured without trusting either:
    vowels are loud and stops are quiet in every language, so the shift with the greatest contrast is the true one."""
    lags, total = np.arange(-.14, .15, .01), 0
    for wav in wavs:
        loud = np.log(dsp.envelope(dsp.read(wav)) + .01)
        ph = json.loads(wav.with_suffix(".phonemes.json").read_text(encoding="utf-8"))

        def mean(kind, lag):
            v = [loud[max(0, int((a + lag) * 100)):max(1, int((a + lag) * 100) + 1, int((b + lag) * 100))] for s, a, b in ph if s in kind and b + lag > 0]
            v = [x.mean() for x in v if len(x)]
            return np.mean(v) if v else 0.0
        total = total + np.array([mean(OPEN, g) - mean(SHUT, g) for g in lags])
    k = np.convolve(total, np.ones(5) / 5, "same")[2:-2]
    return float(lags[2:-2][int(k.argmax())])


RULES = 2                    # raise it when cues are made differently: stored ones are then made again
HOW = {"phoneme-timings": (.95, "speech sounds and times of the voice itself"), "rhubarb": (.80, "Rhubarb, with the written words"), "rhubarb-phonetic": (.65, "Rhubarb, by ear"), "audio-analysis": (.35, "loudness and tone only")}


def trust(engine: str, match: float) -> tuple[float, str]:
    """How far the mouth of a line can be believed, 0..1, and why. It depends first on where the shapes come from; how well they follow the
    loudness only takes away, because loud sounds can have a small mouth."""
    base, why = HOW.get(engine, (0.0, "no mouth shapes"))
    if engine.startswith("rhubarb") and match < .45:
        base -= .15
    return round(max(0.0, base), 2), why


def cues_for(wav: Path, text: str, lang: str) -> dict:
    """Generated voices use the model's own phoneme timings; recordings use Rhubarb, then audio analysis."""
    cache = wav.with_suffix(".lips.json")
    kept = json.loads(cache.read_text()) if cache.exists() else {}
    if kept.get("rules") == RULES:
        kept["confidence"], kept["source"] = trust(kept["engine"], kept["score"])
        return kept
    ph = wav.with_suffix(".phonemes.json")
    phonemes = json.loads(ph.read_text(encoding="utf-8")) if ph.exists() else []
    if phonemes:
        c, engine = gate(from_phonemes(phonemes), wav), "phoneme-timings"
    else:
        c, engine = rhubarb(wav, text, lang), "rhubarb" + ("" if lang == "en" else "-phonetic")
        if c:
            c = gate(c, wav)
        if not c or score(c, wav) < .30:                   # too weak to trust: use the loudness-driven shapes
            c, engine = from_audio(wav), "audio-analysis"
    best = {"engine": engine, "score": round(score(c, wav), 3), "closures": closures(c), "cues": c}
    best["confidence"], best["source"] = trust(engine, best["score"])
    best["rules"] = RULES
    cache.write_text(json.dumps(best))
    return best
