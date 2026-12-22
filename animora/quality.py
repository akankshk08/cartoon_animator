"""Three quality presets. All of them run on this computer; none of them ever contacts or picks a paid service."""
from __future__ import annotations
from .schemas import Mode, Output

# height, 3D light samples per mode
PRESETS: dict[str, dict] = {
    "preview": {"name": "Preview", "height": 360, "samples": {"3d": 4, "cinematic": 6}, "crf": 20, "note": "Small and quick, to check story, acting and timing."},
    "high": {"name": "High Quality Local", "height": 1080, "samples": {"3d": 16, "cinematic": 24}, "crf": 17, "note": "Full HD on this computer. 2D takes minutes; 3D takes hours for a minute of film, so leave it running."},
    "pro": {"name": "Professional GPU", "height": 2160, "samples": {"3d": 64, "cinematic": 96}, "crf": 14, "note": "4K with many light samples. Meant for a computer of your own with a strong graphics card. On a laptop it can take days, and nothing is ever sent to a rented computer."},
}


def apply(o: Output, mode: Mode) -> Output:
    """The settings a preset stands for. "custom" keeps what the user set by hand."""
    q = PRESETS.get(o.quality)
    if not q:
        return o
    return o.model_copy(update={"height": q["height"], "samples": q["samples"].get(mode, o.samples), "renderer": "cycles"})


def for_still(o: Output, mode: Mode) -> Output:
    """A single finished frame looks like the film, and is never rougher than 16 samples."""
    q = apply(o, mode)
    return q.model_copy(update={"quality": "custom", "samples": max(16, q.samples)})


def crf(o: Output) -> int:
    return PRESETS.get(o.quality, PRESETS["high"])["crf"]


def seconds_per_frame(o: Output, mode: Mode, gpu: bool) -> float:
    """Rough guide for the Render page, scaled from measurements in docs/BENCHMARKS.md. The real time appears once frames are finished."""
    p = o.height ** 2 * 16 / 9 / (640 * 360)
    return .035 * p if mode == "2d" else (.6 + (.16 if mode == "3d" else .26) * o.samples * p) * (.3 if gpu else 1)


def public() -> list[dict]:
    return [{"id": k, "name": v["name"], "note": v["note"], "height": v["height"], "samples": v["samples"]} for k, v in PRESETS.items()]
