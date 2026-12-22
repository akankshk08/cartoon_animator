"""Bringing your own character: a 3D model (GLB, FBX, BLEND) or layered artwork. Files are checked, measured and tried before a film uses them."""
from __future__ import annotations
import hashlib, json, re, shutil, subprocess, tempfile, threading
from pathlib import Path
from typing import Annotated, Literal
from fastapi import APIRouter, File, Response, UploadFile
from pydantic import Field
from .. import production, store
from ..config import ROOT, settings
from ..schemas import Art, Beat, Character, Model, Output, Project, Scene, Strict
from ..engines.puppet2d import PARTS, REQUIRED
from . import uploads
from .errors import Bad
from .routes_characters import Cid, folder

r = APIRouter(prefix="/api", tags=["own characters"])
Part = Literal["body", "head", "near_arm", "near_forearm", "far_arm", "far_forearm", "near_leg", "near_shin", "far_leg", "far_shin", "tail", "eyes_open", "eyes_closed", "mouth_closed", "mouth_small", "mouth_open", "mouth_round"]
JOINTS = ("hips", "chest", "neck", "head", "jaw", *(f"{s}_{q}" for s in "lr" for q in ("sho", "elb", "hand", "hip", "knee", "foot")))
MAGIC = {".glb": b"glTF", ".fbx": b"Kaydara FBX Binary", ".blend": (b"BLENDER", b"\x28\xb5\x2f\xfd", b"\x1f\x8b")}
LIMIT = 100_000_000
_one = threading.Lock()                                                  # Blender needs gigabytes: one inspection or test at a time


class Setup(Strict):
    bones: dict[str, str] = Field({}, max_length=20)
    turn: float = Field(0, ge=-360, le=360)
    scale: float = Field(1, ge=.1, le=10)
    licence: str = Field("", max_length=200)
    author: str = Field("", max_length=200)


class ArtSetup(Strict):
    faces: Literal["right", "left"] = "right"
    licence: str = Field("", max_length=200)
    author: str = Field("", max_length=200)


def editable(cid: str) -> Character:
    c = store.get_character(cid)
    if c.locked:
        raise store.Conflict(f"{c.name} is approved and locked. Unlock the character before changing it.")
    return c


def kind_of(head: bytes, name: str) -> str:
    ext = Path(name or "").suffix.lower()
    if ext not in MAGIC or not head.startswith(MAGIC[ext]):
        raise Bad("Use a GLB, a binary FBX or a BLEND file. Other 3D formats can be exported as GLB from any 3D program.")
    return ext


def self_contained(f: Path) -> None:
    """A GLB may name other files on the disk. Those are refused: only what is inside the file is read."""
    with f.open("rb") as h:
        head = h.read(20)
        n = int.from_bytes(head[12:16], "little")
        if head[16:20] != b"JSON" or n > 50_000_000:
            raise Bad("This GLB file is damaged.")
        try:
            j = json.loads(h.read(n))
        except ValueError as e:
            raise Bad("This GLB file is damaged.") from e
    if any(not str(q.get("uri", "data:")).startswith("data:") for k in ("buffers", "images") for q in j.get(k, [])):
        raise Bad("This GLB points to other files. Export it again with everything embedded.")


def no_network_paths(f: Path) -> None:
    """On Windows, opening a path such as \\\\server\\share sends the user's sign-in to that server. A character has no reason to name one."""
    start = rb"\\\\" if f.suffix == ".blend" else rb"(?:\\\\|//)"                    # in a BLEND file // means "next to this file"
    if re.search(start + rb"[A-Za-z0-9._-]+[\\/][^\x00\s]+\.(?:png|jpe?g|tga|tif|tiff|exr|hdr|bmp|psd|blend|fbx)", f.read_bytes().replace(b"http://", b"").replace(b"https://", b"")):
        raise Bad("This file points to a place on a network. Pack its pictures into the file and export it again.")


def inspect(f: Path) -> dict:
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "facts.json"
        try:
            p = subprocess.run([settings.python3d, "-m", "animora.engines.import3d", str(f), str(out)], cwd=ROOT, capture_output=True, timeout=180)
        except subprocess.TimeoutExpired as e:
            raise Bad("Reading this model took longer than three minutes. Reduce its size and try again.") from e
        if not out.exists():
            raise Bad("Blender could not read this model. Open it in a 3D program, export it as GLB and try again." if p.returncode else "This model is empty.")
        res = json.loads(out.read_text(encoding="utf-8"))
    if "error" in res:
        raise Bad(res["error"])
    return res


@r.post("/characters/{cid}/model")
def add_model(cid: Cid, file: Annotated[UploadFile, File()], rights: bool = False):
    c = editable(cid)
    if c.appearance.rig == "snake":
        raise Bad("Models for snakes are not supported: a snake bends along its whole body, and imported skeletons are matched to legs and arms.")
    ext = kind_of(file.file.read(32), file.filename or "")
    file.file.seek(0)
    folder(cid).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder(cid)) as d:
        tmp, h, size = Path(d) / f"in{ext}", hashlib.sha256(), 0
        with tmp.open("wb") as out:
            while b := file.file.read(1 << 20):
                size += len(b)
                if size > LIMIT:
                    raise Bad(f"The model is larger than {LIMIT // 1_000_000} MB.")
                h.update(b)
                out.write(b)
        if ext == ".glb":
            self_contained(tmp)
        no_network_paths(tmp)
        with _one:
            facts = inspect(tmp)
        name = f"model_{h.hexdigest()[:12]}{ext}"
        shutil.move(tmp, folder(cid) / name)
    old = c.model
    c.model = Model(file=name, bones=facts["bones"], facts={k: v for k, v in facts.items() if k != "bones"}, licence=old.licence if old else "", author=old.author if old else "")
    fit(c, facts)
    c.rights_confirmed = rights
    store.save_character(c)
    if old and old.file != name:
        (folder(cid) / Path(old.file).name).unlink(missing_ok=True)
    return c.model_dump()


def fit(c: Character, facts: dict) -> None:
    """The performance is computed for the model's own proportions, so feet and hands land where they should."""
    a = c.appearance
    if facts.get("rigged") and "legs" in facts:
        if a.rig == "toon":
            a.rig = "biped"
        a.legs, a.head = max(.05, facts["legs"]), facts["head"]
        a.limb = min(.10, max(.01, facts["ankle"] / 1.15))


@r.put("/characters/{cid}/model")
def set_model(cid: Cid, b: Setup):
    c = editable(cid)
    if not c.model:
        raise store.NotFound("This character has no 3D model.")
    known = set(c.model.facts.get("bone_names", []))
    if set(b.bones) - set(JOINTS) or set(b.bones.values()) - known:
        raise Bad("Choose bones from this model's own list.")
    c.model.bones, c.model.turn, c.model.scale, c.model.licence, c.model.author = b.bones, b.turn, b.scale, b.licence.strip(), b.author.strip()
    store.save_character(c)
    return c.model_dump()


@r.delete("/characters/{cid}/model")
def drop_model(cid: Cid):
    c = editable(cid)
    if c.model:
        f, c.model = folder(cid) / Path(c.model.file).name, None
        store.save_character(c)
        f.unlink(missing_ok=True)
    return c.model_dump()


@r.post("/characters/{cid}/layers/{part}")
def add_layer(cid: Cid, part: Part, file: Annotated[UploadFile, File()], rights: bool = False):
    c = editable(cid)
    if c.appearance.rig == "snake":
        raise Bad("Layered drawings of snakes are not supported: a snake bends along its whole body, and layers only turn at joints.")
    im = uploads.image(file.file.read(25_000_001))
    if im.getchannel("A").getextrema()[0] > 200:
        raise Bad("This picture has no transparent background. Each layer shows one body part and is transparent everywhere else.")
    d = folder(cid) / "layers"
    d.mkdir(parents=True, exist_ok=True)
    c.art = c.art or Art()
    from PIL import Image
    for q in c.art.parts:
        if q != part and (d / f"{q}.png").exists():
            with Image.open(d / f"{q}.png") as o:
                if o.size != im.size:
                    raise Bad(f"All layers need the same canvas size. The others are {o.width} x {o.height}, this one is {im.width} x {im.height} after loading.")
            break
    im.save(d / f"{part}.png")
    c.art.parts = [q for q in PARTS if q in c.art.parts or q == part]
    c.art.version = hashlib.sha256(b"".join((d / f"{q}.png").read_bytes() for q in c.art.parts)).hexdigest()[:12]
    c.rights_confirmed = rights
    store.save_character(c)
    return {"character": c.model_dump(), "missing": [q for q in REQUIRED if q not in c.art.parts]}


@r.put("/characters/{cid}/layers")
def set_layers(cid: Cid, b: ArtSetup):
    c = editable(cid)
    if not c.art:
        raise store.NotFound("This character has no layered artwork.")
    c.art.faces, c.art.licence, c.art.author = b.faces, b.licence.strip(), b.author.strip()
    store.save_character(c)
    return c.model_dump()


@r.delete("/characters/{cid}/layers")
def drop_layers(cid: Cid):
    c = editable(cid)
    c.art = None
    store.save_character(c)
    shutil.rmtree(folder(cid) / "layers", ignore_errors=True)
    return c.model_dump()


@r.post("/characters/{cid}/try/{mode}")
def attempt(cid: Cid, mode: Literal["2d", "3d"]):
    """One real frame from the film engine: the character walks and speaks. What you see is what a film will show."""
    c = store.get_character(cid)
    if mode == "3d" and not c.model or mode == "2d" and not c.art:
        raise Bad("Add your own model or artwork first.")
    if mode == "2d" and set(REQUIRED) - set(c.art.parts):
        raise Bad("The artwork needs at least a body layer and a head layer.")
    s = Scene(id="tryout", location="meadow", marks={cid: (-1.4, 0)}, beats=[Beat(id="t1", kind="action", character=cid, verb="walk", target="1.0,0"), Beat(id="t2", kind="line", character=cid, text="Hello, this is how I move and speak.", emotion="happy")])
    p = Project(id="tryout", title="Try-out", mode=mode, scenes=[s], characters=[cid], output=Output(quality="custom", height=360, samples=12))
    with _one:
        built, *_ = production.prepare(p.model_copy(deep=True), {cid: c}, folder(cid) / "tryout", production.Control(), [], [], {"motion": {}}, draft=True)
        p.scenes[0].shots = built[0]["scene"].shots
        f = production.still(p, {cid: c}, folder(cid) / "tryout", built[0]["items"][0]["shot"].id, production.Control())
    raw = f.read_bytes()
    f.unlink(missing_ok=True)
    return Response(raw, media_type="image/png")
