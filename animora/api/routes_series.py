"""Series: the world, the season plan and what happened in finished episodes."""
from __future__ import annotations
from typing import Annotated, Literal
from fastapi import APIRouter, Path as P
from pydantic import Field
from .. import store
from ..schemas import ID, Series, Strict
from ..story import desk, series as mem
from .errors import Bad

r = APIRouter(prefix="/api/series", tags=["series"])
Sid = Annotated[str, P(pattern=ID)]


class Name(Strict):
    name: str = Field(min_length=1, max_length=120)


class Save(Strict):
    revision: int = Field(ge=1)
    series: Series


class Season(Strict):
    season: int = Field(1, ge=1, le=99)
    episodes: int = Field(6, ge=2, le=24)
    engine: Literal["ollama", "local", "claude"]


def full(sid: str) -> dict:
    s, rev = store.get_series(sid)
    return {"series": s.model_dump(), "revision": rev}


@r.get("")
def index():
    return {"series": store.list_series()}


@r.post("", status_code=201)
def create(b: Name):
    if any(x["name"].lower() == b.name.strip().lower() for x in store.list_series()):
        raise store.Conflict("There is already a series with this name.")
    s, _ = store.series_named(b.name.strip())
    return full(s.id)


@r.get("/{sid}")
def read(sid: Sid):
    return full(sid)


@r.put("/{sid}")
def save(sid: Sid, b: Save):
    if b.series.id != sid:
        raise Bad("The series id does not match.")
    store.save_series(b.series, b.revision)
    return full(sid)


@r.post("/{sid}/plan", status_code=202)
def plan(sid: Sid, b: Season):
    """The plan is a proposal: it is stored only when the user saves the series."""
    s, _ = store.get_series(sid)
    cast = {c.name: c.personality or c.description for c in store.list_characters()[:12]}
    return desk.start(sid, lambda tell: (tell("Planning the season", .1), mem.plan_season(s, b.season, b.episodes, cast, b.engine).model_dump())[1])


@r.get("/{sid}/drafts/{did}")
def draft(sid: Sid, did: Sid):
    d = desk.look(sid, did)
    if not d:
        raise store.NotFound("That draft no longer exists.")
    return d
