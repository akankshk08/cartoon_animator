"""Blender worker. Runs as its own process (`python -m animora.engines.worker3d job.json`), because Blender is GPL
software: the app only hands it a job file and collects PNG frames. Works with the bpy module or a Blender binary."""
from __future__ import annotations
import json, math, sys, time
from pathlib import Path
import numpy as np

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import bpy
from animora.engines.actor3d import Actor3D
from animora.engines.camera import Camera
from animora.engines.creature3d import Creature3D
from animora.engines.import3d import Imported3D
from animora.engines.performance import Bake
from animora.engines.prop3d import Prop3D
from animora.engines.set3d import build_set
from animora.schemas import Character, Scene


def choose_device(scene, wanted: str = "auto") -> str:
    """Metal on Apple Silicon, CUDA/OptiX/HIP elsewhere, otherwise the processor."""
    prefs = bpy.context.preferences.addons.get("cycles") if wanted != "cpu" else None
    if prefs:
        p = prefs.preferences
        for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
            try:
                p.compute_device_type = kind
                p.get_devices()
            except (TypeError, RuntimeError):
                continue
            gpus = [d for d in p.devices if d.type == kind and "paravirtual" not in d.name.lower()]      # a virtual Mac has no real one
            if gpus:
                for d in p.devices:
                    d.use = d in gpus
                scene.cycles.device = "GPU"
                return kind
    scene.cycles.device = "CPU"
    return "CPU"


def setup(job, scene):
    r = scene.render
    eevee = job.get("engine") == "eevee"
    r.engine = "BLENDER_EEVEE" if eevee else "CYCLES"
    r.resolution_x, r.resolution_y = job["size"]
    r.resolution_percentage = 100
    r.image_settings.file_format = "PNG"
    r.image_settings.compression = 15
    r.use_persistent_data = True
    c = scene.cycles
    c.samples = job["samples"]
    c.use_adaptive_sampling, c.adaptive_threshold = True, .04
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    c.denoising_prefilter = "FAST"
    scene.eevee.taa_render_samples = max(16, job["samples"])
    c.use_fast_gi, c.ao_bounces_render = True, 1          # soft ambient light at a fraction of the cost
    c.seed, c.use_animated_seed = 0, False                  # steady noise pattern: no boiling between frames
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces, c.volume_bounces = 3, 1, 2, 2, 0
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect = 4
    c.blur_glossy = 1
    c.volume_step_rate, c.volume_max_steps = 4, 32
    scene.view_settings.view_transform = "AgX" if job["mode"] == "cinematic" else "Standard"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast" if job["mode"] == "cinematic" else "None"
    except TypeError:
        pass
    scene.view_settings.exposure = job.get("exposure", 0.0)
    if job["mode"] == "cinematic":
        r.use_motion_blur = False                      # meshes are rebuilt per frame; filmlook.py adds the shutter blur
    return "EEVEE" if eevee else choose_device(scene, job.get("device", "auto"))


def camera_object(scene):
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.sensor_fit = "VERTICAL"
    cam.data.clip_end = 400
    return cam


def place_camera(obj, cam: Camera, i: int, dof: bool):
    from mathutils import Matrix, Vector
    r, u, f = cam.basis(i)
    m = Matrix((r, u, -f)).transposed().to_4x4()
    m.translation = Vector(cam.eye[i])
    obj.matrix_world = m
    obj.data.angle_y = math.radians(float(cam.fov[i]))
    if dof and cam.dof > 0:
        obj.data.dof.use_dof = True
        obj.data.dof.focus_distance = float(cam.focus[i])
        obj.data.dof.aperture_fstop = max(.9, 5.6 - 4.4 * cam.dof)


def main(path: str) -> None:
    job = json.loads(Path(path).read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    data = Scene.model_validate(job["scene"])
    chars = {c["id"]: Character.model_validate(c) for c in job["characters"]}
    bake = Bake.load(Path(job["bake"]))
    device = setup(job, scene)
    print(json.dumps({"device": device, "blender": bpy.app.version_string}), flush=True)
    own = job.get("models", {})
    actors = {c: Imported3D(chars[c], scene, own[c]) if c in own else (Actor3D if chars[c].appearance.rig == "toon" else Creature3D)(chars[c], scene) for c in bake.actors}
    props = {p.id: Prop3D(p, scene) for p in data.props}
    cam_obj = camera_object(scene)
    stage = build_set(scene, data, job["mode"])
    for sh in job["shots"]:
        z = np.load(sh["camera"])
        cam = Camera(z["eye"], z["look"], z["fov"], z["focus"], float(z["dof"]), float(z["aspect"]))
        for i in sh["frames"]:
            out = Path(sh["out"]) / f"{i:06d}.png"
            if out.exists():
                continue
            t0 = time.time()
            for c, a in actors.items():
                a.pose(bake.actors[c], i)
            for p, o in props.items():
                o.pose(bake.props[p], i)
            stage.animate(i / bake.fps, bake, i)
            place_camera(cam_obj, cam, i - sh["start"], True)
            tmp = out.with_suffix(".tmp.png")
            scene.render.filepath = str(tmp)
            bpy.ops.render.render(write_still=True)
            tmp.replace(out)
            print(json.dumps({"shot": sh["id"], "frame": i, "seconds": round(time.time() - t0, 2)}), flush=True)
    if job.get("save_blend"):
        bpy.ops.wm.save_as_mainfile(filepath=job["save_blend"])
        print(json.dumps({"blend": job["save_blend"]}), flush=True)


if __name__ == "__main__":
    main(sys.argv[-1])
