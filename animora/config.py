"""Paths and settings. Everything can be overridden from the environment or .env (see config/env.example)."""
from __future__ import annotations
import os, shutil, sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_env() -> None:
    f = ROOT / ".env"
    if not f.exists():
        return
    for raw in f.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))


_load_env()


def _p(name: str, default: Path) -> Path:
    return Path(os.environ.get(name) or default).expanduser().resolve()


def _num(name: str, default: float) -> float:
    raw = os.environ.get(name)
    try:
        return float(raw) if raw else default
    except ValueError:
        raise SystemExit(f"Setting {name} must be a number, got {raw!r}")


@dataclass
class Settings:
    data: Path = field(default_factory=lambda: _p("ANIMORA_DATA", ROOT / "data"))
    models: Path = field(default_factory=lambda: _p("ANIMORA_MODELS", ROOT / "models"))
    port: int = field(default_factory=lambda: int(_num("ANIMORA_PORT", 8420)))
    min_free_disk_gb: float = field(default_factory=lambda: _num("ANIMORA_MIN_FREE_DISK_GB", 5))
    min_free_mem_gb: float = field(default_factory=lambda: _num("ANIMORA_MIN_FREE_MEM_GB", 2))
    max_retries: int = field(default_factory=lambda: int(_num("ANIMORA_MAX_RETRIES", 2)))
    ollama_url: str = field(default_factory=lambda: os.environ.get("ANIMORA_OLLAMA_URL", "http://127.0.0.1:11434"))
    ollama_model: str = field(default_factory=lambda: os.environ.get("ANIMORA_OLLAMA_MODEL", "qwen3:4b"))
    llm_url: str = field(default_factory=lambda: os.environ.get("ANIMORA_LLM_URL", "http://127.0.0.1:1234").rstrip("/"))      # LM Studio's usual address
    llm_model: str = field(default_factory=lambda: os.environ.get("ANIMORA_LLM_MODEL", ""))
    speech_url: str = field(default_factory=lambda: os.environ.get("ANIMORA_SPEECH_URL", "http://127.0.0.1:8880").rstrip("/"))
    comfy_url: str = field(default_factory=lambda: os.environ.get("ANIMORA_COMFYUI_URL", "http://127.0.0.1:8188"))
    lemo_path: str = field(default_factory=lambda: os.environ.get("ANIMORA_LEMO_PATH", ""))
    blender_python: str = field(default_factory=lambda: os.environ.get("ANIMORA_BLENDER_PYTHON", ""))

    blender_device: str = field(default_factory=lambda: os.environ.get("ANIMORA_BLENDER_DEVICE", "auto").lower())   # auto or cpu

    def __post_init__(self) -> None:
        for d in (self.data, self.data / "projects", self.data / "characters", self.models):
            d.mkdir(parents=True, exist_ok=True)

    @property
    def ffmpeg(self) -> str:
        """The copy that the installer added, because it draws Hindi and Kannada subtitles correctly and is the same everywhere. ANIMORA_FFMPEG overrides it."""
        found = os.environ.get("ANIMORA_FFMPEG")
        if not found:
            try:
                import imageio_ffmpeg
                found = imageio_ffmpeg.get_ffmpeg_exe()
            except (ImportError, RuntimeError):
                found = shutil.which("ffmpeg") or "ffmpeg"
        return found

    @property
    def rhubarb(self) -> str | None:
        env = os.environ.get("ANIMORA_RHUBARB")
        if env and Path(env).exists():
            return env
        name = "rhubarb.exe" if os.name == "nt" else "rhubarb"
        for c in sorted(self.models.glob(f"rhubarb/**/{name}")):
            if c.is_file():
                return str(c)
        return shutil.which("rhubarb")

    @property
    def python3d(self) -> str:
        """Interpreter that can `import bpy`. Defaults to the app's own environment."""
        return self.blender_python or sys.executable


settings = Settings()
