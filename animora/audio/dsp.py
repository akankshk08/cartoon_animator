"""Small audio helpers on numpy arrays (mono float, 48 kHz unless stated)."""
from __future__ import annotations
import numpy as np
from scipy import signal
from pathlib import Path

SR = 48000


def read(path: Path, sr: int = SR) -> np.ndarray:
    import soundfile as sf
    x, r = sf.read(str(path), dtype="float64", always_2d=True)
    x = x.mean(axis=1)
    return resample(x, r, sr) if r != sr else x


def write(path: Path, x: np.ndarray, sr: int = SR) -> None:
    import soundfile as sf
    sf.write(str(path), x.astype("float32"), sr, subtype="PCM_24")


def resample(x: np.ndarray, a: float, b: float) -> np.ndarray:
    from fractions import Fraction
    f = Fraction(b / a).limit_denominator(400)
    return signal.resample_poly(x, f.numerator, f.denominator)


def db(v: float) -> float:
    return 10 ** (v / 20)


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x * x))) if len(x) else 0.0


def filt(x, kind, freq, order=2, sr=SR):
    return signal.sosfilt(signal.butter(order, freq, kind, fs=sr, output="sos"), x, axis=0)


def envelope(x: np.ndarray, rate: int = 100, sr: int = SR) -> np.ndarray:
    hop = sr // rate
    n = int(np.ceil(len(x) / hop))
    p = np.pad(x, (0, n * hop - len(x))).reshape(n, hop)
    e = np.sqrt((p * p).mean(axis=1))
    e = np.convolve(e, np.ones(3) / 3, "same")
    top = np.percentile(e, 95) if len(e) else 0
    return np.clip(e / top, 0, 1.2) if top > 1e-6 else e * 0


def trim(x: np.ndarray, floor_db: float = -42, pad: float = .03, sr: int = SR) -> np.ndarray:
    return trim_at(x, floor_db, pad, sr)[0]


def trim_at(x: np.ndarray, floor_db: float = -42, pad: float = .03, sr: int = SR) -> tuple[np.ndarray, float]:
    """Remove silence at both ends; also returns how many seconds were cut from the front."""
    e = np.abs(signal.lfilter(np.ones(240) / 240, 1, np.abs(x)))
    idx = np.where(e > np.abs(x).max() * db(floor_db))[0] if len(x) else []
    if not len(idx):
        return x, 0.0
    p = int(pad * sr)
    y = x[max(0, idx[0] - p): idx[-1] + p].copy()
    f = min(len(y) // 2, int(.006 * sr))
    y[:f] *= np.linspace(0, 1, f)
    y[-f:] *= np.linspace(1, 0, f)
    return y, max(0, idx[0] - p) / sr


def limit(x: np.ndarray, ceiling: float = .89, sr: int = SR) -> np.ndarray:
    """Look-ahead peak limiter on (n,) or (n, 2)."""
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    peak = np.abs(x) if x.ndim == 1 else np.abs(x).max(axis=1)
    look = int(.004 * sr)
    need = maximum_filter1d(peak, look * 2 + 1)
    g = np.minimum(1, ceiling / np.maximum(need, 1e-9))
    g = uniform_filter1d(g, look)
    y = x * (g if x.ndim == 1 else g[:, None])
    return np.clip(y, -ceiling, ceiling)
