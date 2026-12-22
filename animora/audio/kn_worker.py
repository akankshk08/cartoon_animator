"""Kannada speech in its own process: reads a JSON job on stdin, writes WAV files and the time of every sound.

Runs the three ONNX graphs of "Indic Tiny TTS: Kannada" by Sulabh Katiyar (CC BY 4.0): text to sound features and lengths,
features to a spectrogram, spectrogram to a waveform (Vocos, MIT). None of the model's own program code is used.
"""
from __future__ import annotations
import json, re, sys, unicodedata, zlib
from pathlib import Path
import numpy as np

# letter -> sound, in the symbols that lipsync.SHAPE knows
CONS = {**dict.fromkeys("ಕಖ", "k"), **dict.fromkeys("ಗಘ", "g"), "ಙ": "ŋ", **dict.fromkeys("ಚಛ", "ʧ"), **dict.fromkeys("ಜಝ", "ʤ"), "ಞ": "ɲ", **dict.fromkeys("ಟಠ", "ʈ"), **dict.fromkeys("ಡಢ", "ɖ"), "ಣ": "ɳ",
        **dict.fromkeys("ತಥ", "t"), **dict.fromkeys("ದಧ", "d"), "ನ": "n", **dict.fromkeys("ಪಫ", "p"), **dict.fromkeys("ಬಭ", "b"), "ಮ": "m", "ಯ": "j", "ರ": "ɾ", "ಱ": "ɾ", "ಲ": "l", "ಳ": "ɭ", "ೞ": "ɭ", "ವ": "ʋ", "ಶ": "ʃ", "ಷ": "ʂ", "ಸ": "s", "ಹ": "h"}
VOWEL = {**dict.fromkeys("ಅ", "a"), **dict.fromkeys("ಆಾ", "a"), **dict.fromkeys("ಇಿಈೀ", "i"), **dict.fromkeys("ಉುಊೂ", "u"), **dict.fromkeys("ಋೃ", "ɾ"), **dict.fromkeys("ಎೆಏೇ", "e"), **dict.fromkeys("ಐೈ", "I"), **dict.fromkeys("ಒೊಓೋ", "o"), **dict.fromkeys("ಔೌ", "W")}
SIGNS = set("ಾಿೀುೂೃೆೇೈೊೋೌ್")
VIRAMA, NASAL, NUKTA = "್", "ಂ", "಼"


def tidy(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    t = re.sub("[\u200b-\u200d\ufeff]", "", t).replace("…", ".").replace("—", "–").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", re.sub(r"([.,!?])(?:\s*[.,])+", r"\1", t)).strip()


def sounds(text: str, starts: np.ndarray, end: float) -> list[list]:
    """Turns the start time of every letter into the start and end of every sound."""
    out, edge = [], [*starts, end]
    for i, ch in enumerate(text):
        a, b, after = float(edge[i]), float(edge[i + 1]), text[i + 1] if i + 1 < len(text) else " "
        if ch in CONS:
            s = "f" if ch == "ಫ" and after == NUKTA else CONS[ch]
            if after in SIGNS or after == NUKTA:
                out.append([s, a, b])
            else:                                      # no sign: the letter carries its own "a"
                cut = a + (b - a) * .42
                out += [[s, a, cut], ["a", cut, b]]
        elif ch in VOWEL:
            out.append([VOWEL[ch], a, b])
        elif ch == NASAL:                              # closes the lips before p, b, m and at the end of a word
            out.append(["m" if after in "ಪಫಬಭಮ" or not after.isalpha() else "n", a, b])
        elif ch in (VIRAMA, NUKTA) and out:
            out[-1][2] = b
        elif ch == "ಃ":
            out.append(["h", a, b])
        else:
            out.append([ch, a, b])
    return [[s, round(a, 4), round(b, 4)] for s, a, b in out]


class Speaker:
    def __init__(self, folder: Path):
        import onnxruntime as ort
        self.cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        self.ids = {s[2:]: i for i, s in enumerate(self.cfg["vocab"]["symbols"]) if s.startswith("c:")}
        self.net = {n: ort.InferenceSession(str(folder / f"{n}.onnx"), providers=["CPUExecutionProvider"]) for n in ("text_encoder", "flow_decoder", "vocoder")}
        self.sr, self.hop, self.n_fft = self.cfg["sample_rate"], self.cfg["vocoder"]["head"]["hop_length"], self.cfg["vocoder"]["head"]["n_fft"]

    def wave(self, mel: np.ndarray) -> np.ndarray:
        """Overlap-add inverse of a centred short-time Fourier transform with a Hann window."""
        re_, im = self.net["vocoder"].run(None, {"mel": mel})
        win = .5 - .5 * np.cos(2 * np.pi * np.arange(self.n_fft) / self.n_fft)
        frames = np.fft.irfft(re_[0].astype(float) + 1j * im[0], n=self.n_fft, axis=0).T * win
        y, weight = np.zeros(self.n_fft + self.hop * (len(frames) - 1)), np.zeros(self.n_fft + self.hop * (len(frames) - 1))
        for k, f in enumerate(frames):
            y[k * self.hop:k * self.hop + self.n_fft] += f
            weight[k * self.hop:k * self.hop + self.n_fft] += win ** 2
        h = self.n_fft // 2
        return y[h:-h] / weight[h:-h]

    def sentence(self, text: str, voice: str, speed: float, rng) -> tuple[np.ndarray, list]:
        syn, who = self.cfg["synthesis"], self.cfg["voices"][voice]
        tokens = np.zeros(2 * len(text) + 1, np.int64)                 # a silent token around every letter
        tokens[1::2] = [self.ids[c] for c in text]
        one = lambda v: np.array([v], np.int64)
        mu, logw, cond = self.net["text_encoder"].run(None, {"tokens": tokens[None], "token_lengths": one(len(tokens)), "language": one(self.cfg["ids"]["language"]),
                                                             "speaker": one(self.cfg["ids"]["speakers"][who]), "style": one(self.cfg["ids"]["styles"][syn["style"]])})
        length = np.ceil(np.exp(logw[0, 0])) * syn["length_scale"][who] / speed
        ends = np.cumsum(length)
        n = max(2, int(ends[-1]))
        pad = n + n % 2
        at = np.minimum(np.searchsorted(ends, np.arange(pad), side="right"), len(ends) - 1)
        mask = (np.arange(pad) < n).astype(np.float32)[None, None]
        mu_y = mu[:, :, at].astype(np.float32) * mask
        x, steps = rng.standard_normal(mu_y.shape, np.float32) * np.float32(syn["temperature"]), syn["n_timesteps"]
        for k in range(steps):
            x = x + self.net["flow_decoder"].run(None, {"x": x, "mask": mask, "mu": mu_y, "t": np.array([k / steps], np.float32), "cond": cond})[0] / np.float32(steps)
        mean, std = self.cfg["mel_stats"]
        audio = self.wave((x[:, :, :n] * std + mean).astype(np.float32))
        sec = self.hop / self.sr
        return np.clip(audio, -1, 1), sounds(text, (ends - length)[1::2] * sec, float(ends[-1]) * sec)

    def say(self, text: str, voice: str, speed: float) -> tuple[np.ndarray, list]:
        text = tidy(text)
        odd = sorted({c for c in text if c not in self.ids})
        if odd:
            raise ValueError(f"The Kannada voice cannot read {' '.join(odd[:8])}. Write numbers and foreign words in Kannada letters.")
        rng, parts, timing, t = np.random.default_rng(zlib.crc32(text.encode())), [], [], 0.0
        for s in re.findall(r"[^.!?।]+[.!?।]*", text):
            s = s.strip()
            if not any(c.isalpha() for c in s):
                continue
            if parts:
                parts.append(np.zeros(int(self.cfg["synthesis"]["sentence_pause_s"] * self.sr)))
                t += len(parts[-1]) / self.sr
            audio, marks = self.sentence(s, voice, speed, rng)
            timing += [[p, a + t, b + t] for p, a, b in marks]
            parts.append(audio)
            t += len(audio) / self.sr
        if not parts:
            raise ValueError("The line has no Kannada words.")
        return np.concatenate(parts), timing


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    import soundfile as sf
    job = json.load(sys.stdin)
    k = Speaker(Path(job["model"]))
    for item in job["items"]:
        try:
            audio, marks = k.say(item["text"], item["voice"].removeprefix("kn_"), item["speed"])
            sf.write(item["out"], audio.astype("float32"), k.sr)
            print(json.dumps({"id": item["id"], "out": item["out"], "sr": k.sr, "phonemes": marks}, ensure_ascii=False), flush=True)
        except Exception as e:                       # report this line, keep going with the others
            print(json.dumps({"id": item["id"], "error": str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
