"""Projects, story tools, dialogue recordings and the storyboard."""
from __future__ import annotations
from typing import Annotated, Literal
from fastapi import APIRouter, File, Path as P, Query, Response, UploadFile
from pydantic import Field
from .. import consistency, demo, store
from ..audio import voice
from ..schemas import ID, Lang, Mode, Project, Strict, new_id
from ..story import build, desk, importers, screenplay, series, suggest, textout, writer
from . import board, uploads
from .errors import Bad

r = APIRouter(prefix="/api/projects", tags=["projects"])
Pid = Annotated[str, P(pattern=ID)]


class NewProject(Strict):
    title: str = Field(min_length=1, max_length=120)
    mode: Mode = "2d"
    format: Literal["standalone", "short_film", "episode"] = "standalone"
    audience: Literal["preschool", "kids", "family", "teen"] = "family"
    story_mode: Literal["generated", "assisted", "manual"] = "assisted"
    language: Lang = "en"


class Save(Strict):
    revision: int = Field(ge=1)
    project: Project


class Text(Strict):
    revision: int = Field(ge=1)
    text: str = Field(min_length=1, max_length=importers.MAX_CHARS)


class Idea(Strict):
    idea: str = Field(min_length=3, max_length=4000)
    engine: Literal["outline", "ollama", "local", "claude"] = "outline"
    minutes: float = Field(1, ge=.3, le=12)


class Translate(Strict):
    lines: list[Annotated[str, Field(max_length=600)]] = Field(min_length=1, max_length=60)
    language: Lang
    engine: Literal["ollama", "local", "claude"] = "ollama"


class Answer(Strict):
    accept: bool
    revision: int = Field(ge=1)


def full(pid: str) -> dict:
    p, rev = store.get_project(pid)
    return {"project": p.model_dump(), "revision": rev, "characters": [c.model_dump() for c in store.cast(p).values()]}


@r.get("")
def index(limit: Annotated[int, Query(ge=1, le=60)] = 24, before: float | None = None):
    rows = store.list_projects(limit + 1, before)
    return {"projects": rows[:limit], "next": rows[limit - 1]["updated_at"] if len(rows) > limit else None}


@r.post("", status_code=201)
def create(b: NewProject):
    p = Project(title=b.title.strip() or "Untitled", mode=b.mode, format=b.format, audience=b.audience, story_mode=b.story_mode, dialogue_locked=b.story_mode == "manual")
    p.output.language, p.output.music = b.language, "auto"
    p.output.quality = "high"
    store.save_project(p)
    return full(p.id)


@r.post("/demo", status_code=201)
def make_demo(mode: Mode = "2d"):
    for c in (demo.ZUZU, demo.GRUMBO):
        try:
            store.get_character(c.id)
        except store.NotFound:
            store.save_character(c)
    p = demo.project(mode)
    p.id = new_id("proj")
    store.save_project(p)
    return full(p.id)


@r.get("/{pid}")
def read(pid: Pid):
    return full(pid)


@r.put("/{pid}")
def save(pid: Pid, b: Save):
    if b.project.id != pid:
        raise Bad("The project id does not match.")
    known = {c.id for c in store.list_characters()}
    gone = [c for c in b.project.characters if c not in known]
    if gone:
        raise Bad("A character in this project is no longer in the library. Remove it first.")
    speaking = {x.character for s in b.project.scenes for x in s.beats if x.character} - set(b.project.characters)
    if speaking:
        raise Bad("Somebody in the script is not in the cast. Add them to the cast first.")
    return {"revision": store.save_project(b.project, b.revision)}


@r.post("/{pid}/duplicate", status_code=201)
def duplicate(pid: Pid):
    import shutil
    p, _ = store.get_project(pid)
    src = store.folder(pid) / "recordings"
    p.id, p.title = new_id("proj"), f"{p.title[:112]} (copy)"
    store.save_project(p)
    if src.exists():
        shutil.copytree(src, store.folder(p.id) / "recordings", dirs_exist_ok=True)
    return full(p.id)


@r.delete("/{pid}", status_code=204)
def remove(pid: Pid):
    store.delete_project(pid)


# ---- story ----
def adopt(p: Project, rev: int, text: str) -> dict:
    """Builds scenes from text. The text itself is stored exactly as given."""
    d = screenplay.parse(text, [c.name for c in store.list_characters()])
    if not d.scenes or not d.scenes[0]["beats"]:
        raise Bad("No lines or actions were found. Write lines as  Name: words  and actions as  [Name runs to Name].")
    scenes, cast, fresh = build.build(d, store.list_characters())
    p.story, p.scenes, p.characters = text, scenes, [c.id for c in cast]
    if d.title and p.title in ("Untitled", ""):
        p.title = d.title
    p = Project.model_validate(p.model_dump())
    for c in fresh:
        store.save_character(c)
    store.save_project(p, rev)
    return {**full(p.id), "skipped": d.skipped, "notes": d.notes, "new_characters": [c.name for c in fresh]}


@r.post("/{pid}/story/parse")
def parse(pid: Pid, b: Text):
    p, _ = store.get_project(pid)
    return adopt(p, b.revision, b.text)


@r.post("/{pid}/story/import")
def import_story(pid: Pid, file: Annotated[UploadFile, File()]):
    store.get_project(pid)
    raw = file.file.read(20_000_001)
    if len(raw) > 20_000_000:
        raise Bad("The file is larger than 20 MB.")
    got = importers.load(file.filename or "", raw)
    if "text" in got:
        return {"text": got["text"]}
    p, rev = store.get_project(pid)
    q: Project = got["project"]
    for c in got["characters"]:
        try:
            store.save_character(c.model_copy(update={"references": []}))
        except store.Conflict:
            pass                                       # an approved character of the same id stays as it is
    q.id = pid
    known = {c.id for c in store.list_characters()}
    if set(q.characters) - known:
        raise Bad("The JSON uses characters that it does not include.")
    store.save_project(q, rev)
    return full(pid)


@r.post("/{pid}/story/generate", status_code=202)
def generate(pid: Pid, b: Idea):
    """Starts a draft. It is only text: scenes change when the user builds them from it."""
    p, _ = store.get_project(pid)
    cast = list(store.cast(p).values())
    names = [c.name for c in cast]
    people = {c.name: ". ".join(x for x in (c.description, c.personality, c.motivation and f"Wants: {c.motivation}", *(f"To {o.name}: {c.relationships[o.id]}" for o in cast if c.relationships.get(o.id))) if x) for c in cast}
    past = series.before(store.series_named(p.series)[0], p.season, p.episode, pid) if p.format == "episode" and p.series.strip() else ""
    return desk.start(pid, lambda tell: {"text": writer.write(b.idea, names, b.minutes, p.audience, b.engine, people, past, tell)})


@r.get("/{pid}/story/drafts/{did}")
def draft(pid: Pid, did: Annotated[str, P(pattern=ID)]):
    d = desk.look(pid, did)
    if not d:
        raise store.NotFound("That draft no longer exists.")
    return d


@r.delete("/{pid}/story/drafts/{did}", status_code=204)
def drop_draft(pid: Pid, did: Annotated[str, P(pattern=ID)]):
    desk.drop(pid, did)


@r.post("/{pid}/story/translate")
def translate(pid: Pid, b: Translate):
    store.get_project(pid)
    return {"lines": writer.translate(b.lines, b.language, b.engine)}


@r.post("/{pid}/suggestions")
def make_suggestions(pid: Pid):
    p, _ = store.get_project(pid)
    store.replace_suggestions(pid, suggest.suggest(p, store.cast(p)))
    return {"suggestions": store.open_suggestions(pid)}


@r.get("/{pid}/suggestions")
def list_suggestions(pid: Pid):
    return {"suggestions": store.open_suggestions(pid)}


@r.post("/{pid}/suggestions/{sid}")
def answer(pid: Pid, sid: Annotated[str, P(pattern=ID)], b: Answer):
    if b.accept:
        s = next((x for x in store.open_suggestions(pid) if x["id"] == sid), None)
        if not s:
            raise store.NotFound("That suggestion is no longer open.")
        p, _ = store.get_project(pid)
        try:
            p = suggest.apply(p, s)
        except ValueError as e:
            raise Bad(str(e)) from e
        store.save_project(p, b.revision)
    store.close_suggestion(pid, sid, "accepted" if b.accept else "rejected")
    return full(pid)


# ---- voices recorded by people ----
@r.post("/{pid}/recordings/{beat}")
def record(pid: Pid, beat: Annotated[str, P(pattern=ID)], file: Annotated[UploadFile, File()], consent: bool = False):
    if not consent:
        raise Bad("Confirm that the speaker agreed to the use of this voice.")
    p, rev = store.get_project(pid)
    b = next((x for s in p.scenes for x in s.beats if x.id == beat and x.kind == "line"), None)
    if not b:
        raise store.NotFound("We couldn't find that line.")
    b.recording = uploads.recording(file.file.read(25_000_001), store.folder(pid) / "recordings", beat)
    return {"revision": store.save_project(p, rev), "recording": b.recording}


@r.delete("/{pid}/recordings/{beat}")
def unrecord(pid: Pid, beat: Annotated[str, P(pattern=ID)]):
    p, rev = store.get_project(pid)
    for s in p.scenes:
        for b in s.beats:
            if b.id == beat:
                b.recording = None
    return {"revision": store.save_project(p, rev)}


@r.get("/{pid}/lines/{beat}.wav")
def line_audio(pid: Pid, beat: Annotated[str, P(pattern=ID)]):
    """The line exactly as it will sound in the film."""
    p, _ = store.get_project(pid)
    b = next((x for s in p.scenes for x in s.beats if x.id == beat and x.kind == "line"), None)
    if not b:
        raise store.NotFound("We couldn't find that line.")
    f = store.folder(pid)
    wav = voice.synthesise([b], store.cast(p), p.output.language, f / "voice", f)[beat]
    return Response(wav.read_bytes(), media_type="audio/wav")


# ---- storyboard ----
@r.get("/{pid}/storyboard")
def storyboard(pid: Pid):
    return board.summary(store.get_project(pid)[0])


@r.get("/{pid}/shots/{shot}/frame.jpg")
def frame(pid: Pid, shot: Annotated[str, P(pattern=ID)], at: Annotated[float, Query(ge=0, le=1)] = .5, width: Annotated[int, Query(ge=160, le=1280)] = 640):
    img = board.picture(store.get_project(pid)[0], shot, at, width)
    if img is None:
        raise store.NotFound("That shot no longer exists.")
    return Response(img, media_type="image/jpeg")


@r.get("/{pid}/stills/{key}.png")
def still(pid: Pid, key: Annotated[str, P(pattern=r"^[0-9a-f]{24}$")]):
    store.get_project(pid)
    f = store.folder(pid) / "stills" / f"{key}.png"
    if not f.exists():
        raise store.NotFound("That picture has not been rendered.")
    return Response(f.read_bytes(), media_type="image/png")


@r.get("/{pid}/consistency")
def consistent(pid: Pid):
    return {"findings": consistency.check(pid)}


@r.post("/{pid}/remember")
def remember(pid: Pid):
    """Keeps this episode in the memory of its series, so that later episodes can build on it."""
    p, _ = store.get_project(pid)
    m = store.remember_episode(p)
    if not m:
        raise Bad("Set the format to an episode and give the series a name first.")
    return m.model_dump()


@r.get("/{pid}/brief.md")
def brief(pid: Pid):
    """The story as plain Markdown, for use with a separate Lemo-Opuscar installation or any other tool."""
    p, _ = store.get_project(pid)
    who = store.cast(p)
    out = [f"# {p.title}", "", f"Format: {p.format}, audience: {p.audience}, {p.output.aspect}, {p.output.fps} fps", "", "## Characters"]
    out += [f"- **{c.name}**: {c.description or 'no description'} Personality: {c.personality or 'open'}. Colours: {', '.join(c.appearance.palette.model_dump().values())}" for c in who.values()]
    out += ["", "## Screenplay", "", *[f"{x}  " for x in textout.write(p, who).splitlines()]]
    return Response("\n".join(out), media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="brief.md"'})
