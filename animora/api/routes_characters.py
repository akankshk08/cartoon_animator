"""Character library: designs, approval, reference pictures and voice tests."""
from __future__ import annotations
from typing import Annotated, Literal
from fastapi import APIRouter, File, Path as P, Response, UploadFile
from pydantic import Field
from .. import store
from ..audio import voice
from ..config import settings
from ..schemas import ID, Beat, Character, Emotion, Lang, Strict
from ..story.build import design
from . import board, uploads
from .errors import Bad

r = APIRouter(prefix="/api", tags=["characters"])
Cid = Annotated[str, P(pattern=ID)]
Slot = Literal["front", "side", "back"]


class Name(Strict):
    name: str = Field(min_length=1, max_length=40)
    description: str = Field("", max_length=400)


class Lock(Strict):
    locked: bool


class Test(Strict):
    character: Character
    text: str = Field(min_length=1, max_length=300)
    emotion: Emotion = "neutral"
    delivery: Literal["", "whisper", "shout", "cry", "laugh", "breathless", "growl"] = ""
    language: Lang = "en"


class Draw(Strict):
    character: Character
    expression: Emotion = "happy"
    view: Literal["front", "side", "back", "three"] = "three"
    look: Literal["cartoon", "anime"] = "cartoon"


def folder(cid: str):
    return settings.data / "characters" / cid


@r.get("/characters")
def index():
    return {"characters": [c.model_dump() for c in store.list_characters()]}


@r.post("/characters", status_code=201)
def create(b: Name):
    have = store.list_characters()
    if any(c.name.lower() == b.name.strip().lower() for c in have):
        raise Bad(f"There is already a character called {b.name.strip()}.")
    c = design(b.name.strip(), len(have), have[-6:], f"{b.name.strip()} is {b.description}" if b.description else "")
    c.description = b.description.strip() or c.description
    c = Character.model_validate(c.model_dump())
    store.save_character(c)
    return c.model_dump()


@r.put("/characters/{cid}")
def save(cid: Cid, c: Character):
    if c.id != cid:
        raise Bad("The character id does not match.")
    old = store.get_character(cid)
    c.references, c.locked = old.references, old.locked            # changed only by their own actions
    c.model, c.art = old.model, old.art
    store.save_character(c)
    return c.model_dump()


@r.post("/characters/{cid}/lock")
def lock(cid: Cid, b: Lock):
    c = store.get_character(cid)
    c.locked = b.locked
    store.save_character(c, unlock=True)
    return c.model_dump()


@r.delete("/characters/{cid}", status_code=204)
def remove(cid: Cid):
    store.delete_character(cid)


@r.post("/characters/draw")
def draw(b: Draw):
    """Draws a design that may not be saved yet, so sliders show their effect at once."""
    return Response(board.portrait(b.character, b.expression, b.view, b.look), media_type="image/jpeg")


@r.post("/characters/{cid}/references/{slot}")
def add_reference(cid: Cid, slot: Slot, file: Annotated[UploadFile, File()], rights: bool = False):
    c = store.get_character(cid)
    if c.locked:
        raise store.Conflict(f"{c.name} is approved and locked. Unlock the character before changing it.")
    im = uploads.image(file.file.read(25_000_001))
    folder(cid).mkdir(parents=True, exist_ok=True)
    im.save(folder(cid) / f"{slot}.png")
    c.references = sorted(set(c.references) | {f"{slot}.png"})
    c.rights_confirmed = rights
    c.source = "Based on reference pictures uploaded by the user"
    store.save_character(c)
    return {"character": c.model_dump(), "palette": uploads.palette(im)}


@r.get("/characters/{cid}/references/{slot}.png")
def get_reference(cid: Cid, slot: Slot):
    f = folder(cid) / f"{slot}.png"
    if not f.exists():
        raise store.NotFound("There is no picture for this view.")
    return Response(f.read_bytes(), media_type="image/png")


@r.delete("/characters/{cid}/references/{slot}")
def drop_reference(cid: Cid, slot: Slot):
    c = store.get_character(cid)
    c.references = [x for x in c.references if x != f"{slot}.png"]
    store.save_character(c)
    (folder(cid) / f"{slot}.png").unlink(missing_ok=True)
    return c.model_dump()


@r.get("/voices")
def voices():
    return {"languages": {k: dict(zip(("ready", "note"), voice.available(k))) for k in ("en", "hi", "kn")}, "voices": voice.VOICES}


@r.post("/voice/preview")
def preview(b: Test):
    d = settings.data / "previews"
    old = sorted(d.glob("*.wav"), key=lambda f: f.stat().st_mtime)[:-60] if d.exists() else []
    for f in old:
        for g in d.glob(f.name.split(".")[0] + "*"):
            g.unlink(missing_ok=True)
    beat = Beat(id="preview", kind="line", character=b.character.id, text=b.text, emotion=b.emotion, delivery=b.delivery, translations={b.language: b.text})
    wav = voice.synthesise([beat], {b.character.id: b.character}, b.language, d, d)["preview"]
    return Response(wav.read_bytes(), media_type="audio/wav")
