"""Optional bridge to a ComfyUI server the user runs (this computer or another one). Never required, never started by the app.
Produces an alternate, generated take of one shot with Wan 2.2 5B from the shot's own rendered frame."""
from __future__ import annotations
import json, time, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path
from ..config import settings
from . import edit

MODELS = {"unet_name": "wan2.2_ti2v_5B_fp16.safetensors", "clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "vae_name": "wan2.2_vae.safetensors"}
AVOID = "text, subtitles, watermark, blurry, distorted face, extra limbs, extra fingers, morphing, frozen picture, low quality"


class ComfyError(RuntimeError):
    """Shown to the user as it is."""


def call(path: str, data: bytes | None = None, ctype: str = "application/json", timeout: float = 20) -> bytes:
    try:
        with urllib.request.urlopen(urllib.request.Request(settings.comfy_url.rstrip("/") + path, data, {"Content-Type": ctype} if data else {}), timeout=timeout) as r:
            return r.read(500_000_000)
    except urllib.error.HTTPError as e:
        raise ComfyError(f"ComfyUI refused the request ({e.code}): {e.read(400).decode(errors='replace')}") from e
    except OSError as e:
        raise ComfyError(f"ComfyUI is not reachable at {settings.comfy_url}. Start it and try again.") from e


def missing_models() -> list[str]:
    """Model files the workflow needs that this ComfyUI does not have."""
    out = []
    for node, key in (("UNETLoader", "unet_name"), ("CLIPLoader", "clip_name"), ("VAELoader", "vae_name")):
        info = json.loads(call(f"/object_info/{node}")).get(node, {})
        have = info.get("input", {}).get("required", {}).get(key, [[]])[0]
        if MODELS[key] not in have:
            out.append(MODELS[key])
    if "Wan22ImageToVideoLatent" not in json.loads(call("/object_info/Wan22ImageToVideoLatent")):
        out.append("a newer ComfyUI with Wan 2.2 support")
    return out


def graph(image: str, prompt: str, width: int, height: int, frames: int, seed: int) -> dict:
    n = lambda cls, **kw: {"class_type": cls, "inputs": kw}
    return {"unet": n("UNETLoader", unet_name=MODELS["unet_name"], weight_dtype="default"), "clip": n("CLIPLoader", clip_name=MODELS["clip_name"], type="wan", device="default"),
            "vae": n("VAELoader", vae_name=MODELS["vae_name"]), "model": n("ModelSamplingSD3", shift=8, model=["unet", 0]), "image": n("LoadImage", image=image),
            "yes": n("CLIPTextEncode", text=prompt, clip=["clip", 0]), "no": n("CLIPTextEncode", text=AVOID, clip=["clip", 0]),
            "latent": n("Wan22ImageToVideoLatent", width=width, height=height, length=frames, batch_size=1, vae=["vae", 0], start_image=["image", 0]),
            "sample": n("KSampler", seed=seed, steps=20, cfg=5, sampler_name="uni_pc", scheduler="simple", denoise=1, model=["model", 0], positive=["yes", 0], negative=["no", 0], latent_image=["latent", 0]),
            "decode": n("VAEDecode", samples=["sample", 0], vae=["vae", 0]), "video": n("CreateVideo", images=["decode", 0], fps=24), "save": n("SaveVideo", video=["video", 0], filename_prefix="animora/take", format="auto", codec="auto")}


def take(first: Path, prompt: str, seconds: float, out: Path, ctl) -> Path:
    gone = missing_models()
    if gone:
        raise ComfyError("ComfyUI needs these before it can generate: " + ", ".join(gone))
    b = uuid.uuid4().hex
    body = (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{first.name}"\r\nContent-Type: image/png\r\n\r\n').encode() + first.read_bytes() + f"\r\n--{b}--\r\n".encode()
    name = json.loads(call("/upload/image", body, f"multipart/form-data; boundary={b}"))["name"]
    frames = int(round(max(1, min(5, seconds)) * 24 / 4)) * 4 + 1                  # the model needs 4n+1 frames
    pid = json.loads(call("/prompt", json.dumps({"prompt": graph(name, prompt, 1280, 704, frames, 7), "client_id": b}).encode()))["prompt_id"]
    ctl.log(f"ComfyUI accepted the take ({frames} frames)")
    t0 = time.time()
    while True:
        if ctl.cancelled():
            call("/interrupt", b"{}")
            raise InterruptedError("cancelled")
        if time.time() - t0 > 4 * 3600:
            raise ComfyError("ComfyUI did not finish within four hours.")
        h = json.loads(call(f"/history/{pid}")).get(pid)
        if h:
            if h.get("status", {}).get("status_str") == "error":
                raise ComfyError("ComfyUI stopped with an error, usually because the graphics card ran out of memory.")
            files = [f for o in h.get("outputs", {}).values() for k in ("images", "videos", "gifs") for f in o.get(k, []) if str(f.get("filename", "")).endswith(".mp4")]
            if files:
                break
        time.sleep(2)
    f = files[0]
    data = call("/view?" + urllib.parse.urlencode({k: f.get(k, "") for k in ("filename", "subfolder", "type")}), timeout=300)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    if not edit.probe(out)["frames"]:
        out.unlink()
        raise ComfyError("ComfyUI returned a file that is not a playable video.")
    return out
