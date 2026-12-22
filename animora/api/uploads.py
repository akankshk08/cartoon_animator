"""Checks uploaded pictures and recordings by decoding them, then stores a clean copy without the original's metadata."""
from __future__ import annotations
import colorsys, hashlib, io, subprocess, tempfile
from pathlib import Path
import numpy as np
from ..config import settings

IMAGE = {b"\x89PNG": "PNG", b"\xff\xd8\xff": "JPEG", b"RIFF": "WEBP"}


class BadUpload(ValueError):
    """Shown to the user as it is."""


def image(raw: bytes):
    from PIL import Image
    if not any(raw.startswith(m) for m in IMAGE):
        raise BadUpload("Use a PNG, JPEG or WebP picture.")
    try:
        im = Image.open(io.BytesIO(raw), formats=("PNG", "JPEG", "WEBP"))
        if im.width * im.height > 50_000_000:
            raise BadUpload("The picture is larger than 50 megapixels.")
        im = im.convert("RGBA")
    except BadUpload:
        raise
    except Exception as e:
        raise BadUpload("This picture is damaged and cannot be read.") from e
    im.thumbnail((1600, 1600))
    return im


def palette(im) -> dict[str, str]:
    """Main colours of a reference drawing: body, light area, accent."""
    from PIL import Image
    small = im.copy()
    small.thumbnail((160, 160))
    a = np.asarray(small).reshape(-1, 4)
    corners = np.asarray(small)[[0, 0, -1, -1], [0, -1, 0, -1]].astype(int)
    solid = a[:, 3] > 128
    if solid.mean() > .97:                                       # no transparency: drop the background colour
        bg = np.median(corners[:, :3], axis=0)
        solid &= np.abs(a[:, :3].astype(int) - bg).sum(axis=1) > 60
    px = a[solid][:, :3]
    if len(px) < 50:
        raise BadUpload("No character is visible against the background.")
    q = Image.fromarray(px.reshape(1, -1, 3)).quantize(8, method=Image.Quantize.MEDIANCUT)
    pal, counts = np.array(q.getpalette()[:24]).reshape(-1, 3), np.bincount(np.asarray(q).ravel(), minlength=8)
    cols = [(int(n), tuple(int(v) for v in c), colorsys.rgb_to_hsv(*(c / 255))) for n, c in zip(counts, pal) if n]
    lively = sorted((c for c in cols if c[2][1] > .22 and c[2][2] > .2), key=lambda c: -c[0]) or sorted(cols, key=lambda c: -c[0])
    fur = lively[0]
    light = max(cols, key=lambda c: c[2][2] - c[2][1] * .6 + c[0] / len(px) * .3)
    other = max(lively, key=lambda c: abs((c[2][0] - fur[2][0] + .5) % 1 - .5) + c[0] / len(px) * .2)
    h = lambda c: "#%02X%02X%02X" % c[1]
    return {"fur": h(fur), "belly": h(light), "accent": h(other)}


def recording(raw: bytes, folder: Path, beat: str) -> str:
    """Any common audio file -> clean mono WAV. Returns the stored file name."""
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{beat}_{hashlib.sha256(raw).hexdigest()[:10]}.wav"
    with tempfile.TemporaryDirectory() as d:
        src, dst = Path(d) / "in", Path(d) / "out.wav"
        src.write_bytes(raw)
        p = subprocess.run([settings.ffmpeg, "-nostdin", "-y", "-loglevel", "error", "-protocol_whitelist", "file", "-format_whitelist", "wav,mp3,mov,ogg,flac,aac,matroska,aiff,w64", "-i", str(src), "-map", "0:a:0", "-t", "121", "-ac", "1", "-ar", "48000", str(dst)], capture_output=True, timeout=60)
        if p.returncode or not dst.exists():
            raise BadUpload("This is not an audio file the app can read. Use WAV, MP3, M4A, OGG or FLAC.")
        from ..audio import dsp
        x = dsp.read(dst)
        if len(x) > 120 * dsp.SR:
            raise BadUpload("A single line can be two minutes long at most.")
        if len(x) < .15 * dsp.SR or np.abs(x).max() < .01:
            raise BadUpload("The recording is silent or too short.")
        (folder / name).write_bytes(dst.read_bytes())
    return name
