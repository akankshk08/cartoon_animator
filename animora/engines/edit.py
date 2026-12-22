"""FFmpeg editing: shot encoding, scene assembly, dissolves, grading, subtitles and the final export."""
from __future__ import annotations
import math, re, subprocess
from pathlib import Path
import numpy as np
from ..config import settings
from .render2d import encoder



def overlap_frames(fps: float) -> int:
    """Frames shared by two pictures joined with a dissolve or fade (half a second)."""
    return int(round(fps * .5))

GRADES = {
    "2d": "eq=saturation=1.05",
    "3d": "eq=contrast=1.05:saturation=1.10",
    "cinematic": "curves=master='0/0 0.22/0.17 0.75/0.80 1/1':blue='0/0.025 0.5/0.49 1/0.96':red='0/0 0.5/0.515 1/1',eq=saturation=1.12,vignette=angle=PI/5.2,noise=alls=3:allf=t"}


class EditError(RuntimeError):
    pass


def run(*args) -> str:
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise EditError(p.stderr.strip()[-600:] or "FFmpeg failed")
    return p.stdout


def probe(path: Path) -> dict:
    """Reads the facts about a film by running it through FFmpeg, so no separate ffprobe is needed."""
    def scan(*args):
        p = subprocess.run([settings.ffmpeg, "-nostdin", "-hide_banner", "-i", str(path), *args, "-"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        t = re.findall(r"time=(\d+):(\d+):([\d.]+)", p.stderr)
        return p, sum(float(x) * k for x, k in zip(t[-1], (3600, 60, 1))) if t else 0.0
    p, _ = scan("-map", "0:v:0", "-c", "copy", "-f", "framecrc")
    v = re.search(r"Stream #\S+.*?: Video: (\w+).*?, (\d{2,5})x(\d{2,5}).*?, ([\d.]+) fps", p.stderr)
    a = re.search(r"Stream #\S+.*?: Audio: (\w+)", p.stderr)
    total = re.search(r"Duration: (\d+):(\d+):([\d.]+)", p.stderr)
    if not v and not a:
        raise EditError(p.stderr.strip()[-300:] or "This file is not a video or a sound")
    fps, frames = float(v[4]) if v else 0, sum(1 for x in p.stdout.splitlines() if x and x[0] != "#") if v and not p.returncode else 0
    return {"width": v and int(v[2]), "height": v and int(v[3]), "fps": fps, "frames": frames, "codec": v and v[1], "duration": sum(float(x) * k for x, k in zip(total.groups(), (3600, 60, 1))) if total else 0.0,
            "video_duration": frames / fps if fps else 0, "audio_duration": scan("-map", "0:a:0", "-f", "null")[1] if a else 0, "audio": a and a[1], "size": path.stat().st_size}


def encode_frames(frames: list[Path], out: Path, size, fps, overlay=None) -> None:
    """PNG frames -> one intermediate shot. overlay(rgb, k) may draw effects on frame k."""
    import cv2
    W, H = size
    tmp = out.with_suffix(".part.mp4")
    enc = encoder(tmp, W, H, fps)
    try:
        for k, f in enumerate(frames):
            im = cv2.imread(str(f), cv2.IMREAD_COLOR)
            if im is None or im.shape[:2] != (H, W):
                raise EditError(f"Frame {f.name} is missing or damaged")
            im = im[:, :, ::-1]
            enc.stdin.write(np.ascontiguousarray(overlay(im, k) if overlay else im).tobytes())
        enc.stdin.close()
        if enc.wait():
            raise EditError("FFmpeg could not encode the shot")
    except BaseException:
        enc.kill()
        enc.wait()
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(out)


def concat(files: list[Path], out: Path) -> None:
    lst = out.with_suffix(".txt")
    lst.write_text("".join("file '%s'\n" % str(f.resolve()).replace("\\", "/").replace("'", "'\\''") for f in files), encoding="utf-8")
    run(settings.ffmpeg, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out)
    lst.unlink()


def srt_time(t: float) -> str:
    ms = int(round(max(0, t) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def subtitles(lines: list[tuple[float, float, str]], out: Path) -> None:
    lines = sorted(lines)
    rows = []
    for i, (a, b, text) in enumerate(lines):
        nxt = lines[i + 1][0] if i + 1 < len(lines) else 1e9
        rows.append(f"{i + 1}\n{srt_time(a)} --> {srt_time(max(a + .3, min(max(b, a + 1.0), nxt - .02)))}\n{text}\n")
    out.write_text("\n".join(rows), encoding="utf-8")


def has_filter(name: str) -> bool:
    return f" {name} " in subprocess.run([settings.ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True).stdout


def final(parts: list[Path], joins: list[str], durations: list[float], audio: Path, out: Path, mode: str, fps: float, srt: Path | None, burn: bool) -> None:
    """Joins the parts (cut, dissolve or fade), grades, adds sound and subtitles, and encodes once at high quality."""
    cmd = [settings.ffmpeg, "-y", "-loglevel", "error"]
    for s in parts:
        cmd += ["-i", s]
    cmd += ["-i", audio]
    soft = srt is not None and not burn
    if soft:
        cmd += ["-i", srt]
    g, last, t, ov = [], "[v0]", durations[0], overlap_frames(fps) / fps
    for i in range(len(parts)):
        g.append(f"[{i}:v]settb=AVTB,fps={fps},format=yuv420p,setpts=PTS-STARTPTS[v{i}]")
    for i in range(1, len(parts)):
        if joins[i] == "cut":
            g.append(f"{last}[v{i}]concat=n=2:v=1:a=0,settb=AVTB[x{i}]")
            t += durations[i]
        else:
            g.append(f"{last}[v{i}]xfade=transition={'fade' if joins[i] == 'dissolve' else 'fadeblack'}:duration={ov:.5f}:offset={t - ov:.5f}[x{i}]")
            t += durations[i] - ov
        last = f"[x{i}]"
    tail = f"{GRADES[mode]},fade=t=in:st=0:d=0.35,fade=t=out:st={max(0, t - .55):.3f}:d=0.55"
    if burn and srt is not None:
        if not has_filter("subtitles"):
            raise EditError("This FFmpeg cannot burn subtitles (it was built without libass). Choose soft subtitles instead.")
        said = srt.read_text(encoding="utf-8")
        font = "Noto Sans Kannada" if re.search("[\u0c80-\u0cff]", said) else "Noto Sans Devanagari" if re.search("[\u0900-\u097f]", said) else "Noto Sans"
        q, d = (str(x.resolve()).replace("\\", "/").replace(":", "\\:").replace("'", "\\'") for x in (srt, Path(__file__).parent / "fonts"))
        tail += f",subtitles='{q}':fontsdir='{d}':force_style='FontName={font},Bold=1,FontSize=20,Outline=1.6,Shadow=0,MarginV=26'"
    g.append(f"{last}{tail},format=yuv420p[v]")
    n = len(parts)
    cmd += ["-filter_complex", ";".join(g), "-map", "[v]", "-map", f"{n}:a"]
    if soft:
        cmd += ["-map", f"{n + 1}:s", "-c:s", "mov_text"]
    tmp = out.with_suffix(".part.mp4")
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "17", "-profile:v", "high", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "-t", f"{t:.4f}", tmp]
    run(*cmd)
    tmp.replace(out)


def thumbnail(video: Path, t: float, out: Path) -> None:
    run(settings.ffmpeg, "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1", "-q:v", "2", out)


def decode_small(path: Path, w: int = 160) -> np.ndarray:
    """All frames as small RGB arrays, for inspection."""
    info = probe(path)
    h = max(2, int(round(w * info["height"] / info["width"] / 2)) * 2)
    p = subprocess.run([settings.ffmpeg, "-loglevel", "error", "-i", str(path), "-vf", f"scale={w}:{h}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if p.returncode or p.stderr:
        raise EditError("The video has decoding errors: " + p.stderr.decode(errors="replace")[-200:])
    return np.frombuffer(p.stdout, np.uint8).reshape(-1, h, w, 3)
