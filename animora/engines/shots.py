"""Renders individual shots with a content-addressed cache, so an unchanged shot is never rendered twice."""
from __future__ import annotations
import hashlib, json, multiprocessing, os, queue, shutil, subprocess, threading, time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import replace
from pathlib import Path
import numpy as np
import psutil
from ..config import ROOT, settings
from ..schemas import Character, Scene
from . import edit, render2d
from .camera import Camera

RENDER_VERSION = 13          # raise when a renderer's look changes, so old cached shots are not reused

EFFECT_S = 1.0                # dust, stars and lines of an event are gone after this long

# Seconds without a finished picture before the graphics chip is given up. The first one includes preparing the chip, once per computer.
GPU_FIRST, GPU_NEXT = 600, 240
_gpu_trouble: list[str] = []          # remembered for the rest of this film


class Cancelled(Exception):
    pass


class GpuTrouble(Exception):
    pass


def _put(h, name: str, v, places: int) -> None:
    """Adds one named table to a fingerprint, in a form that is the same on every computer: name, shape, then rounded numbers or whole words."""
    v = np.asarray(v)
    h.update(f"|{name}{list(v.shape)}:".encode())
    if v.dtype.kind in "OUS":                                     # who holds it: the words themselves, never where they lie in memory
        h.update(json.dumps(["" if q is None else str(q) for q in v.ravel().tolist()], ensure_ascii=False).encode())
    else:
        h.update((np.round(v.astype(float), places) + 0.0).astype("<f8").tobytes())


def shot_key(scene: Scene, chars: dict[str, Character], bake, cam: Camera, a: int, b: int, mode: str, size, opts: dict) -> str:
    """A fingerprint of everything that decides the picture of frames a..b, and of nothing else: what happens in other shots leaves it alone."""
    h, a0 = hashlib.sha256(), max(0, a - 2)                       # two frames before the cut: speed smears look back that far
    look = {"v": RENDER_VERSION, "mode": mode, "size": list(size), "fps": bake.fps, "opts": opts, "set": [scene.location, scene.time, scene.weather],
            "props": [p.model_dump() for p in scene.props], "chars": {c: [ch.appearance.model_dump(), ch.motion.model_dump(), *([ch.model.model_dump(exclude={"licence", "author", "facts"})] if ch.model and mode != "2d" else []), *([ch.art.model_dump(exclude={"licence", "author"})] if ch.art and mode == "2d" else [])] for c, ch in chars.items()}, "a": a, "n": b - a,
            "long": sorted(getattr(bake, "logs", ())), "sizes": {k: round(v, 4) for k, v in sorted(getattr(bake, "sizes", {}).items())},
            "events": [{k: e[k] for k in sorted(e)} for e in bake.events if a / bake.fps - EFFECT_S <= e["t"] <= b / bake.fps]}
    h.update(json.dumps(look, sort_keys=True, default=str).encode())
    for n in ("eye", "look", "fov", "focus"):
        _put(h, f"camera.{n}", getattr(cam, n), 5)
    h.update(f"{cam.dof:.4f}{cam.aspect:.4f}".encode())
    for c in sorted(bake.actors):
        for n, v in sorted(vars(bake.actors[c]).items()):
            if v is not None:
                _put(h, f"actor.{c}.{n}", v[a0:b], 4)
    if mode == "2d" and bake.actors:                              # which bushes stand in front of the people depends on the whole scene
        for n, row in zip(("front", "behind"), render2d.scenery(render2d.pieces(scene), bake, float(cam.eye[0][1]))):
            _put(h, n, [[q["x"], q["y"]] for q in row], 3)
    for e in look["events"]:                                      # dust stays where a foot landed, also when that was before the cut
        if e["t"] * bake.fps < a and e.get("who") in bake.actors:
            _put(h, "dust", bake.actors[e["who"]].joints[min(bake.n - 1, int(e["t"] * bake.fps)), 0], 3)
    for p in sorted(bake.props):
        for n, v in sorted(bake.props[p].items()):
            _put(h, f"prop.{p}.{n}", v[a0:b], 4)
    return h.hexdigest()[:24]


def _paint_job(scene, chars, bake, cam, a, b, size, clip, stop: str, look: str) -> None:
    render2d.render_shot(scene, chars, bake, cam, a, b, size, clip, cancelled=lambda: Path(stop).exists(), look=look)


def render_2d(items: list[dict], scene, chars, bake, size, work: Path, ctl) -> None:
    """Paints several shots at once, one process per shot, within the memory and cores that are free."""
    if not items:
        return
    work.mkdir(parents=True, exist_ok=True)
    stop = work / "stop"
    stop.unlink(missing_ok=True)
    lean = replace(bake, timed=[])
    spare = int(psutil.virtual_memory().available / 1024 ** 3 / .8)
    n = max(1, min(len(items), (os.cpu_count() or 2) - 1, 6, spare))
    pool = ProcessPoolExecutor(n, mp_context=multiprocessing.get_context("spawn"))
    try:
        todo = {pool.submit(_paint_job, scene, chars, lean, i["cam"], i["a"], i["b"], size, i["clip"], str(stop), i["opts"].get("look", "cartoon")): i for i in items}
        while todo:
            done, _ = wait(todo, timeout=.4, return_when=FIRST_COMPLETED)
            if ctl.cancelled():
                raise Cancelled()
            for f in done:
                f.result()
                ctl.frames(todo.pop(f), 1)
    except BaseException:
        stop.touch()
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
        stop.unlink(missing_ok=True)


def models(chars: dict[str, Character]) -> dict[str, str]:
    """Files of the characters that use the user's own 3D model."""
    out = {c.id: settings.data / "characters" / c.id / c.model.file for c in chars.values() if c.model}
    for cid, f in out.items():
        if not f.exists():
            raise RuntimeError(f"The 3D model of {chars[cid].name} is missing from the data folder. Add it again on the character's page, or remove it there to use the app's own design.")
    return {k: str(v) for k, v in out.items()}


def render_3d(items: list[dict], scene: Scene, chars, bake, size, mode: str, opts: dict, work: Path, ctl, save_blend: Path | None = None) -> dict:
    """One Blender process renders every missing frame of the given shots; finished frames survive a crash or a cancel."""
    work.mkdir(parents=True, exist_ok=True)
    bake.save(work / "bake.npz")
    shots = []
    for it in items:
        it["frames"].mkdir(parents=True, exist_ok=True)
        cp = work / f"{it['shot'].id}.camera.npz"
        np.savez(cp, **vars(it["cam"]))
        shots.append({"id": it["shot"].id, "start": it["a"], "camera": str(cp), "out": str(it["frames"]), "frames": list(range(it["a"], it["b"]))})
    job = {"mode": mode, "size": list(size), "samples": opts["samples"], "mood": opts.get("mood", "neutral"), "engine": opts["renderer"], "scene": scene.model_dump(), "characters": [c.model_dump() for c in chars.values()],
           "models": models(chars),
           "bake": str(work / "bake.npz"), "shots": shots, "save_blend": str(save_blend) if save_blend else None, "device": "cpu" if _gpu_trouble else settings.blender_device}
    try:
        info = _blender(job, items, work, ctl)
    except GpuTrouble as e:
        _gpu_trouble.append(str(e))
        ctl.log(f"The graphics chip {e}. Continuing on the processor.")
        info = _blender(job | {"device": "cpu"}, items, work, ctl)
    if _gpu_trouble and info["device"] == "CPU":
        info["device"] = f"CPU, because the graphics chip {_gpu_trouble[0]}"
    return info


def _lines(pipe, box: queue.Queue) -> None:
    for ln in pipe:
        box.put(ln)
    box.put(None)


def _blender(job: dict, items: list[dict], work: Path, ctl) -> dict:
    jp = work / "job.json"
    jp.write_text(json.dumps(job), encoding="utf-8")
    info, secs, by_id, gpu = {"device": "?"}, [], {it["shot"].id: it for it in items}, False
    done = {it["shot"].id: len(list(it["frames"].glob("[0-9]*.png"))) for it in items}
    box: queue.Queue = queue.Queue()
    with (work / "blender.log").open("w", encoding="utf-8") as log:
        proc = subprocess.Popen([settings.python3d, "-m", "animora.engines.worker3d", str(jp)], cwd=ROOT, stdout=subprocess.PIPE, stderr=log, text=True, encoding="utf-8", errors="replace")
        threading.Thread(target=_lines, args=(proc.stdout, box), daemon=True).start()
        heard = time.monotonic()
        try:
            while True:
                if ctl.cancelled():
                    raise Cancelled()
                try:
                    ln = box.get(timeout=.5)
                except queue.Empty:
                    if gpu and time.monotonic() - heard > (GPU_NEXT if secs else GPU_FIRST):
                        raise GpuTrouble("stopped answering")
                    continue
                if ln is None:
                    break
                if not ln.startswith("{"):
                    continue
                r, heard = json.loads(ln), time.monotonic()
                if "device" in r:
                    info.update(r)
                    gpu = r["device"] not in ("CPU", "EEVEE")
                    ctl.log(f"Blender {r.get('blender', '')} is rendering on {r['device']}")
                elif "frame" in r:
                    it = by_id[r["shot"]]
                    secs.append(r["seconds"])
                    done[r["shot"]] += 1
                    ctl.frames(it, done[r["shot"]] / (it["b"] - it["a"]))
            code = proc.wait()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    if code:
        if gpu:
            raise GpuTrouble("failed")
        tail = (work / "blender.log").read_text(encoding="utf-8", errors="replace").strip()[-500:]
        raise RuntimeError(f"Blender stopped unexpectedly: {tail or 'exit code ' + str(code)}")
    info["frames"], info["seconds_per_frame"] = len(secs), round(float(np.mean(secs)), 2) if secs else None
    return info


def finish_3d(item: dict, size, fps: float, mode: str) -> None:
    from . import filmlook
    fs = [item["frames"] / f"{i:06d}.png" for i in range(item["a"], item["b"])]
    edit.encode_frames(fs, item["clip"], size, fps, filmlook.finish(item["opts"].get("mood", "neutral")) if mode == "cinematic" else None)


def drop_frames(item: dict, frames: list[int] | None) -> None:
    """Forget a rendered shot, or only some of its frames, so that they are rendered again."""
    item["clip"].unlink(missing_ok=True)
    if item["frames"].exists():
        if frames is None:
            shutil.rmtree(item["frames"])
        else:
            for k in frames:
                (item["frames"] / f"{item['a'] + k:06d}.png").unlink(missing_ok=True)


def clean_cache(root: Path, keep: set[str], older_than_days: float = 0) -> int:
    """Deletes cached shots that no current film uses. Returns the bytes freed."""
    freed, limit = 0, time.time() - older_than_days * 86400
    for p in list(root.glob("*")):
        if p.name.split(".")[0] in keep or p.stat().st_mtime > limit:
            continue
        freed += sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.is_dir() else p.stat().st_size
        shutil.rmtree(p) if p.is_dir() else p.unlink()
    return freed
