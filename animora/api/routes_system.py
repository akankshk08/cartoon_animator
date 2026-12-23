"""Jobs, finished films, licences and the state of this computer."""
from __future__ import annotations
import json, os, re, shutil, subprocess, sys
from typing import Annotated, Literal, get_args
from fastapi import APIRouter, Path as P, Query, Request
from fastapi.responses import FileResponse
from pydantic import Field
from .. import __version__, hardware, jobs, licences, quality, schemas, store
from ..config import settings
from ..engines import comfy, edit, shots
from ..engines.rigs import SPECIES
from ..schemas import ID, Strict
from ..story import writer
from .errors import Bad

r = APIRouter(prefix="/api", tags=["system"])
Pid = Annotated[str, P(pattern=ID)]
FILES = {"film.mp4": "video/mp4", "film.srt": "application/x-subrip", "thumbnail.jpg": "image/jpeg", "report.json": "application/json", "credits.txt": "text/plain; charset=utf-8", "project.json": "application/json", "timeline.json": "application/json"}
STEMS = ("dialogue", "vocal", "foley", "cartoon", "ambience", "music")


class NewJob(Strict):
    kind: Literal["film", "preview", "still", "take"] = "film"
    shot: str | None = Field(None, pattern=ID)
    scene: str | None = Field(None, pattern=ID)
    force: list[Annotated[str, Field(pattern=ID)]] = Field([], max_length=200)
    prompt: str = Field("", max_length=600)
    seconds: float = Field(3, ge=1, le=5)


@r.get("/health")
def health():
    with store.db() as c:
        c.execute("SELECT 1")
    return {"ok": True, "version": __version__}


@r.get("/system")
def system():
    return {"machine": hardware.machine(), "limits": {"disk_gb": settings.min_free_disk_gb, "memory_gb": settings.min_free_mem_gb, "retries": settings.max_retries}, "data_folder": str(settings.data)}


@r.get("/capabilities")
def capabilities():
    return {"capabilities": hardware.capabilities(), "writers": writer.engines()}


@r.get("/options")
def options():
    """Every choice the screens offer, straight from the data model, so that the two can never differ."""
    look = schemas.Appearance.model_fields
    pick = lambda f: list(get_args(f.annotation))
    return {**{k: list(get_args(getattr(schemas, t))) for k, t in (("emotions", "Emotion"), ("verbs", "Verb"), ("shots", "ShotType"), ("moves", "Move"), ("locations", "Location"), ("times", "TimeOfDay"), ("weathers", "Weather"), ("props", "PropKind"), ("rigs", "Rig"))},
            "deliveries": pick(schemas.Beat.model_fields["delivery"]), "music": pick(schemas.Output.model_fields["music"]), "appearance": {k: pick(look[k]) for k in ("build", "snout", "pattern", "hair", "ears", "topper", "clothing", "tail")},
            "species": sorted(SPECIES), "presets": quality.public()}


@r.get("/licences")
def licence_list():
    return licences.manifest()


@r.get("/projects/{pid}/licences")
def project_licences(pid: Pid):
    p, _ = store.get_project(pid)
    return licences.film_report(p, store.cast(p))


@r.post("/projects/{pid}/jobs", status_code=202)
def start(pid: Pid, b: NewJob):
    p, _ = store.get_project(pid)
    if b.kind in ("still", "take") and not b.shot:
        raise Bad("Choose a shot first.")
    if b.kind == "take":
        if len(b.prompt.strip()) < 5:
            raise Bad("Describe the movement you want.")
        gone = comfy.missing_models()
        if gone:
            raise Bad("ComfyUI needs these before it can generate: " + ", ".join(gone))
    if b.kind == "film" and p.output.commercial:
        block = licences.film_report(p, store.cast(p))["blockers"]
        if block:
            raise Bad("Commercial export is blocked. " + " ".join(f"{x}." for x in block))
    bad = hardware.preflight(p.mode)
    if bad:
        raise Bad(" ".join(bad))
    return jobs.add(p, b.kind, b.model_dump(exclude={"kind"}, exclude_none=True))


@r.get("/jobs")
def job_list(project: Annotated[str | None, Query(pattern=ID)] = None, limit: Annotated[int, Query(ge=1, le=60)] = 30):
    return {"jobs": jobs.recent(limit, project)}


@r.get("/jobs/{jid}")
def job(jid: Pid):
    return jobs.get(jid)


@r.post("/jobs/{jid}/cancel")
def cancel(jid: Pid):
    return jobs.cancel(jid)


@r.post("/jobs/{jid}/pause")
def pause(jid: Pid):
    return jobs.pause(jid)


@r.post("/jobs/{jid}/resume")
def resume(jid: Pid):
    return jobs.resume(jid)


@r.get("/projects/{pid}/renders")
def render_list(pid: Pid):
    store.get_project(pid)
    return {"renders": jobs.renders(pid)}


@r.get("/projects/{pid}/takes/{jid}.mp4")
def take(pid: Pid, jid: Pid):
    store.get_project(pid)
    return send(store.folder(pid) / "takes" / f"{jid}.mp4", "video/mp4")


def send(f, media, name: str | None = None):
    if not f.is_file():
        raise store.NotFound("That file does not exist.")
    return FileResponse(f, media_type=media, filename=name, content_disposition_type="attachment" if name else "inline")


@r.get("/renders/{rid}/files/{name}")
def file(rid: Pid, name: str, download: bool = False):
    if re.fullmatch(r"proof_\d{1,2}\.jpg", name):                # pictures of what cannot be seen
        return send(jobs.render_folder(rid) / name, "image/jpeg")
    if name not in FILES:
        raise store.NotFound("That file does not exist.")
    d = jobs.render_folder(rid)
    label = None
    if download:
        title = json.loads((d / "report.json").read_text(encoding="utf-8"))["film"]
        label = (re.sub(r"[^\w .()-]+", "", title).strip() or "film") + ("" if name.startswith("film") else " " + name.split(".")[0]) + "." + name.split(".")[-1]
    return send(d / name, FILES[name], label)


@r.get("/renders/{rid}/stems/{name}.wav")
def stem(rid: Pid, name: Literal["stem_dialogue", "stem_sfx", "stem_ambience", "stem_music", "dialogue", "vocal", "foley", "cartoon", "ambience", "music"]):
    return send(jobs.render_folder(rid) / "stems" / f"{name}.wav", "audio/wav", f"{name}.wav")


@r.post("/renders/{rid}/frames")
def frames(rid: Pid):
    """Numbered PNG frames for hand touch-up in OpenToonz or any image editor."""
    d = jobs.render_folder(rid)
    info = edit.probe(d / "film.mp4")
    need = info["frames"] * info["width"] * info["height"] * 1.6 / hardware.GB
    if need + settings.min_free_disk_gb > shutil.disk_usage(d).free / hardware.GB:
        raise Bad(f"The frames need about {need:.1f} GB of disk space. Free some space first.")
    (d / "frames").mkdir(exist_ok=True)
    edit.run(settings.ffmpeg, "-y", "-loglevel", "error", "-i", d / "film.mp4", d / "frames" / "frame.%05d.png")
    return {"count": info["frames"], "folder": str(d / "frames")}


@r.post("/renders/{rid}/reveal")
def reveal(rid: Pid):
    """Opens the film's folder in Finder or Explorer. The path comes from the database, never from the request."""
    d = jobs.render_folder(rid)
    if sys.platform == "darwin":
        subprocess.Popen(["open", str(d)])
    elif os.name == "nt":
        os.startfile(str(d))                                   # type: ignore[attr-defined]
    else:
        raise Bad(f"Open this folder yourself: {d}")
    return {"folder": str(d)}


@r.post("/projects/{pid}/clean")
def clean(pid: Pid):
    """Deletes cached shots. Finished films are never touched; the next render starts from zero."""
    store.get_project(pid)
    if any(j["status"] in ("queued", "running") for j in jobs.recent(20, pid)):
        raise store.Conflict("This project is rendering. Wait or cancel the job first.")
    f = store.folder(pid)
    freed = sum(shots.clean_cache(f / k, set()) for k in ("cache", "work") if (f / k).exists())
    return {"freed_mb": round(freed / 1e6, 1)}


@r.api_route("/{rest:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
def missing(rest: str, request: Request):
    raise store.NotFound("That address does not exist.")
