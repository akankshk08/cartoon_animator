"""Your own 3D models and layered drawings: real files, inspected and rendered by the real engines."""
import io, subprocess, sys
from pathlib import Path
import numpy as np
import pytest
from animora import licences, store
from animora.config import ROOT, settings
from animora.engines import puppet2d
from animora.engines.import3d import guess
from animora.schemas import Project

sys.path.insert(0, str(Path(__file__).parent / "assets"))
import make_art                                                                        # noqa: E402


@pytest.fixture(scope="module")
def models(tmp_path_factory):
    d = tmp_path_factory.mktemp("models")
    out = [d / f"person.{e}" for e in ("glb", "fbx", "blend")]
    r = subprocess.run([settings.python3d, str(ROOT / "tests" / "assets" / "make_model.py"), *map(str, out)], capture_output=True, text=True, timeout=120)
    assert all(f.exists() for f in out), r.stderr
    return {f.suffix: f.read_bytes() for f in out}


def person(web, name):
    return web.post("/api/characters", json={"name": name, "description": "a man"}).json()["id"]


def send(web, cid, name, raw, rights=True):
    return web.post(f"/api/characters/{cid}/model?rights={str(rights).lower()}", files={"file": (name, raw)})


def pixels(raw):
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB")).astype(int)


@pytest.mark.parametrize("names", [
    ["mixamorig:Hips", "mixamorig:LeftUpLeg", "mixamorig:LeftLeg", "mixamorig:LeftFoot", "mixamorig:LeftToeBase", "mixamorig:Spine2", "mixamorig:LeftShoulder", "mixamorig:LeftArm", "mixamorig:LeftForeArm", "mixamorig:LeftHand", "mixamorig:Neck", "mixamorig:Head"],
    ["pelvis", "thigh_l", "thigh_twist_01_l", "calf_l", "foot_l", "ball_l", "spine_03", "clavicle_l", "upperarm_l", "upperarm_twist_01_l", "lowerarm_l", "hand_l", "neck_01", "head"],
    ["hips", "thigh.L", "shin.L", "foot.L", "toe.L", "chest", "shoulder.L", "upper_arm.L", "forearm.L", "hand.L", "neck", "head"],
    ["J_Bip_C_Hips", "J_Bip_L_UpperLeg", "J_Bip_L_LowerLeg", "J_Bip_L_Foot", "J_Bip_C_UpperChest", "J_Bip_L_Shoulder", "J_Bip_L_UpperArm", "J_Bip_L_LowerArm", "J_Bip_L_Hand", "J_Bip_C_Neck", "J_Bip_C_Head"]])
def test_bones_of_common_rigs_are_found(names):
    g = guess(names)
    assert {"hips", "chest", "neck", "head", "l_hip", "l_knee", "l_foot", "l_sho", "l_elb", "l_hand"} <= set(g), g
    assert not any(w in v.lower() for v in g.values() for w in ("twist", "toe", "clavicle", "ball")) and "l_sho" in g and "shoulder" not in g["l_sho"].lower()


@pytest.mark.parametrize("ext", [".glb", ".fbx", ".blend"])
def test_model_is_read_and_measured(web, models, ext):
    cid = person(web, f"Model{ext[1:]}")
    r = send(web, cid, "person" + ext, models[ext])
    assert r.status_code == 200, r.text
    m = r.json()["model"]
    assert m["facts"]["rigged"] and not m["facts"]["missing"] and m["facts"]["mouth"] == "shapes" and len(m["bones"]) == 16
    assert (settings.data / "characters" / cid / m["file"]).exists()


def test_model_acts_in_a_real_frame(web, models):
    cid = person(web, "Actor")
    before = web.post(f"/api/characters/{cid}/try/3d", json={})
    assert before.status_code == 400
    send(web, cid, "p.glb", models[".glb"])
    r = web.post(f"/api/characters/{cid}/try/3d", json={})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    im = pixels(r.content)
    red = (im[..., 0] > 130) & (im[..., 0] > im[..., 1] * 1.8) & (im[..., 0] > im[..., 2] * 1.8)       # the shirt exists only in the supplied model
    assert red.sum() > 400


def test_wrong_model_files_are_refused(web, models):
    cid = person(web, "Refuse")
    assert send(web, cid, "p.glb", b"not a model" * 10).status_code == 400
    assert send(web, cid, "p.fbx", models[".glb"]).status_code == 400
    assert send(web, cid, "p.obj", b"v 0 0 0").status_code == 400
    outside = b'{"asset":{"version":"2.0"},"buffers":[{"uri":"../../../etc/passwd","byteLength":4}]}'
    outside += b" " * (-len(outside) % 4)
    raw = b"glTF" + (2).to_bytes(4, "little") + (20 + len(outside)).to_bytes(4, "little") + len(outside).to_bytes(4, "little") + b"JSON" + outside
    r = send(web, cid, "p.glb", raw)
    assert r.status_code == 400 and "other files" in r.json()["error"]
    assert store.get_character(cid).model is None
    c = web.get(f"/api/characters/{cid}").json()
    c = c.get("character", c)
    c["model"] = {"file": "../../secret.glb"}
    assert web.put(f"/api/characters/{cid}", json=c).status_code in (400, 422)


def test_pictures_outside_the_file_are_never_opened(web, tmp_path):
    """A model that names a picture on the disk or on a network gets no access to it."""
    from PIL import Image
    secret, made = tmp_path / "secret.png", tmp_path / "leaky.blend"
    Image.new("RGB", (8, 8), (0, 255, 0)).save(secret)
    code = f"""import sys; sys.path.insert(0, {str(ROOT / 'tests' / 'assets')!r}); import bpy, make_model; make_model.build()
im = bpy.data.images.load({str(secret)!r}); m = bpy.data.materials["shirt"]; t = m.node_tree.nodes.new("ShaderNodeTexImage"); t.image = im
b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"); m.node_tree.links.new(t.outputs[0], b.inputs["Base Color"])
bpy.ops.wm.save_as_mainfile(filepath={str(made)!r}, compress=False)"""
    subprocess.run([settings.python3d, "-c", code], capture_output=True, timeout=60)
    cid = person(web, "Leaky")
    r = send(web, cid, "l.blend", made.read_bytes())
    assert r.status_code == 200, r.text
    assert r.json()["model"]["facts"]["lost_textures"] == 1
    im = pixels(web.post(f"/api/characters/{cid}/try/3d", json={}).content)
    assert ((im[..., 1] > 180) & (im[..., 0] < 60) & (im[..., 2] < 60)).sum() < 20, "the picture outside the file was shown"
    beside = made.read_bytes() + b"\x00//textures/skin.png\x00"
    assert send(web, cid, "b.blend", beside).status_code == 200, "a path beside the file is normal in Blender"
    net = made.read_bytes() + b"\x00\\\\evil.example\\share\\skin.png\x00"
    r = send(web, person(web, "Network"), "n.blend", net)
    assert r.status_code == 400 and "network" in r.json()["error"]


def test_locked_character_keeps_its_model(web, models):
    cid = person(web, "Locked")
    send(web, cid, "p.glb", models[".glb"])
    web.post(f"/api/characters/{cid}/lock", json={"locked": True})
    m = store.get_character(cid).model
    assert send(web, cid, "p.fbx", models[".fbx"]).status_code == 409
    assert web.delete(f"/api/characters/{cid}/model").status_code == 409
    assert web.put(f"/api/characters/{cid}/model", json={"bones": {}}).status_code == 409
    assert web.post(f"/api/characters/{cid}/layers/body", files={"file": ("b.png", make_art.layers()["body"])}).status_code == 409
    assert store.get_character(cid).model == m


def test_only_real_bones_can_be_chosen(web, models):
    cid = person(web, "Bones")
    send(web, cid, "p.glb", models[".glb"])
    assert web.put(f"/api/characters/{cid}/model", json={"bones": {"head": "no such bone"}}).status_code == 400
    assert web.put(f"/api/characters/{cid}/model", json={"bones": {"wing": "mixamorig:Head"}}).status_code == 400
    r = web.put(f"/api/characters/{cid}/model", json={"bones": {"hips": "mixamorig:Hips", "head": "mixamorig:Head"}, "turn": 90, "licence": "My own work", "author": "Me"})
    assert r.status_code == 200 and r.json()["model"]["turn"] == 90


def test_commercial_export_needs_author_and_licence_of_the_model(web, models):
    cid = person(web, "Credit")
    send(web, cid, "p.glb", models[".glb"])
    p = Project(id="credit", title="Credit", mode="3d", characters=[cid])
    c = store.get_character(cid)
    assert any("author and the licence" in b for b in licences.film_report(p, {cid: c})["blockers"])
    c.model.author, c.model.licence = "Asha", "CC BY 4.0"
    r = licences.film_report(p, {cid: c})
    assert not any("author and the licence" in b for b in r["blockers"]) and "Asha" in licences.attribution_text(r)


def test_layered_drawing_acts_in_a_film_frame(web):
    cid = person(web, "Paper")
    parts = make_art.layers()
    assert web.post(f"/api/characters/{cid}/layers/body?rights=true", files={"file": ("b.png", parts.pop("body"))}).json()["missing"] == ["head"]
    assert web.post(f"/api/characters/{cid}/try/2d", json={}).status_code == 400
    for k, b in parts.items():
        r = web.post(f"/api/characters/{cid}/layers/{k}?rights=true", files={"file": (k + ".png", b)})
        assert r.status_code == 200, r.text
    assert r.json()["missing"] == []
    raw = web.post(f"/api/characters/{cid}/try/2d", json={})
    coat = np.array([0x3E, 0x7C, 0xB1])                                                      # the drawn coat colour
    assert raw.status_code == 200 and (np.abs(pixels(raw.content) - coat).sum(axis=2) < 40).sum() > 300
    a = puppet2d.art(str(puppet2d.folder(cid)), "test")
    assert abs(a["pivot"]["near_arm"][1] - 450) < 30 and abs(a["pivot"]["near_forearm"][1] - 560) < 15           # shoulder and elbow are where they were drawn


def test_layers_must_be_transparent_and_equal_in_size(web):
    from PIL import Image
    cid = person(web, "Strict")

    def png(size, mode="RGBA", c=(255, 0, 0, 0)):
        b = io.BytesIO()
        Image.new(mode, size, c).save(b, "PNG")
        return b.getvalue()
    assert web.post(f"/api/characters/{cid}/layers/body", files={"file": ("a.png", png((50, 50), "RGB", (1, 2, 3)))}).status_code == 400
    assert web.post(f"/api/characters/{cid}/layers/body", files={"file": ("a.png", make_art.layers()["body"])}).status_code == 200
    assert web.post(f"/api/characters/{cid}/layers/head", files={"file": ("a.png", png((50, 50)))}).status_code == 400
    assert web.post(f"/api/characters/{cid}/layers/../../x", files={"file": ("a.png", png((50, 50)))}).status_code in (404, 405, 422)
