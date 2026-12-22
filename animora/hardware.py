"""Detects what this computer can do and reports honestly what each optional engine needs."""
from __future__ import annotations
import importlib.util, platform, shutil, subprocess, sys, urllib.request, json
from pathlib import Path
import psutil
from .config import settings

GB = 1024 ** 3


def _run(*cmd, timeout=20) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (p.stdout or p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def machine() -> dict:
    s, m = platform.system(), platform.machine().lower()
    chip = _run("sysctl", "-n", "machdep.cpu.brand_string") if s == "Darwin" else platform.processor() or m
    apple = s == "Darwin" and m == "arm64"
    nvidia = shutil.which("nvidia-smi") is not None and bool(_run("nvidia-smi", "-L"))
    vm, du = psutil.virtual_memory(), shutil.disk_usage(settings.data)
    return {"system": {"Darwin": "macOS"}.get(s, s), "version": platform.mac_ver()[0] or platform.release(), "chip": chip, "arch": m, "cores": psutil.cpu_count(),
            "memory_gb": round(vm.total / GB, 1), "memory_free_gb": round(vm.available / GB, 1), "disk_free_gb": round(du.free / GB, 1),
            "accelerator": "Metal" if apple else "CUDA" if nvidia else "none (processor only)", "apple_silicon": apple, "python": platform.python_version()}


def _http(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=1.5) as r:
            return json.loads(r.read(200_000))
    except Exception:
        return None


def lemo_path() -> Path | None:
    """Finds an existing Lemo-Opuscar installation. Only looks; never changes anything in it."""
    home = Path.home()
    c = [settings.lemo_path, home / "lemo-opuscar", home / "Lemo-Opuscar", home / "Documents/lemo-opuscar", home / "Projects/lemo-opuscar",
         home / ".claude/skills/lemo-opuscar", *home.glob(".claude/plugins/**/lemo-opuscar")]
    for p in c:
        if p and Path(p).is_dir() and ((Path(p) / "AGENTS.md").exists() or (Path(p) / "SKILL.md").exists()):
            return Path(p)
    return None


def capabilities() -> list[dict]:
    m = machine()
    out = []

    def add(key, name, status, detail, role):
        out.append({"key": key, "name": name, "status": status, "detail": detail, "role": role})
    ff = _run(settings.ffmpeg, "-hide_banner", "-filters")
    add("ffmpeg", "FFmpeg", "working" if "xfade" in ff else "unavailable", _run(settings.ffmpeg, "-version").split("\n")[0][:80] if ff else "Not found. Run the installer.", "Encoding, editing, grading")
    add("skia", "2D engine", "working" if importlib.util.find_spec("skia") else "unavailable", "Vector renderer for 2D Cartoon", "Mode 1")
    bpy = importlib.util.find_spec("bpy") is not None or bool(settings.blender_python)
    add("blender", "Blender", "working" if bpy else "unavailable", ("Renders on the processor, which is slow" if m["accelerator"].startswith("none") else f"Renders on the graphics chip ({m['accelerator']})") if bpy else "Not installed. Run the installer.", "Modes 2 and 3")
    from .audio.voice import available
    for lang, label in (("en", "English"), ("hi", "Hindi"), ("kn", "Kannada")):
        ok, why = available(lang)
        add(f"voice_{lang}", f"{label} voices", "working" if ok else "unavailable", ("Indic Tiny TTS, local" if lang == "kn" else "Kokoro 82M, local") if ok else why, "Dialogue")
    add("rhubarb", "Rhubarb Lip Sync", "working" if settings.rhubarb else "optional", settings.rhubarb or "Not installed. Recordings use built-in audio analysis instead.", "Lip sync for uploaded recordings")
    tags = _http(f"{settings.ollama_url}/api/tags")
    names = [t["name"] for t in (tags or {}).get("models", [])]
    add("ollama", "Local story model (Ollama)", "working" if any(n.startswith(settings.ollama_model.split(":")[0]) for n in names) else "optional",
        (f"Running with {', '.join(names[:3])}" if names else "Running, but no model is installed") if tags is not None else "Not running. The built-in outline writer is used instead.", "Story writing")
    from .story.models import MODELS
    ok, why = MODELS["local"].ready()
    add("llm", "Local story model (LM Studio, llama-server)", "working" if ok else "optional", why, "Story writing")
    from .audio import speech_server
    ok, why = speech_server.ready()
    add("speech", "Local speech server", "experimental" if ok else "optional", why, "Extra voices")
    comfy = _http(f"{settings.comfy_url}/system_stats")
    add("comfyui", "ComfyUI", "experimental" if comfy else "optional", "Connected" if comfy else "Not running. Only needed for optional generative shots.", "Optional generative shots")
    mem = m["memory_gb"]
    add("wan", "Wan 2.2", "experimental" if comfy and (m["accelerator"] == "CUDA" or mem >= 32) else "incompatible",
        "The 5B model needs a 10 GB file plus an 11 GB text encoder; the 14B models need 24 to 80 GB of video memory. " + ("Use a remote ComfyUI address." if mem < 32 else ""), "Optional generative shots")
    add("tooncrafter", "ToonCrafter", "incompatible" if m["accelerator"] != "CUDA" else "experimental", "CUDA only, 12 to 27 GB of video memory, 512x320 output", "Frame interpolation")
    add("animatediff", "AnimateDiff", "incompatible" if m["accelerator"] != "CUDA" else "experimental", "Research code from 2024, CUDA only", "Generative motion")
    ot = next((p for p in (shutil.which("OpenToonz"), "/Applications/OpenToonz.app") if p and Path(p).exists()), None)
    add("opentoonz", "OpenToonz", "optional" if ot else "unavailable", "Installed. Import the exported frame sequence for hand-drawn touch-up." if ot else "Not installed. Not required.", "Manual 2D touch-up")
    lp = lemo_path()
    add("lemo", "Lemo-Opuscar", "optional" if lp else "unavailable", f"Found at {lp}. Animora never copies or changes its files." if lp else "Not found on this computer. Set ANIMORA_LEMO_PATH if it is elsewhere.", "Separate code-drawn films")
    return out


def preflight(mode: str) -> list[str]:
    """Reasons why a render must not start right now."""
    m, bad = machine(), []
    if m["disk_free_gb"] < settings.min_free_disk_gb:
        bad.append(f"Only {m['disk_free_gb']} GB of disk space is free. {settings.min_free_disk_gb:g} GB is needed.")
    if m["memory_free_gb"] < settings.min_free_mem_gb:
        bad.append(f"Only {m['memory_free_gb']} GB of memory is free. Close some apps; {settings.min_free_mem_gb:g} GB is needed.")
    if not shutil.which(settings.ffmpeg) and not Path(settings.ffmpeg).exists():
        bad.append("FFmpeg is not installed. Run the installer.")
    if mode != "2d" and importlib.util.find_spec("bpy") is None and not settings.blender_python:
        bad.append("Blender is not installed, so 3D modes cannot render. Run the installer, or choose 2D Cartoon.")
    return bad
