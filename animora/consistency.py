"""Compares each character with the design that the last finished film used, and with the rest of the cast."""
from __future__ import annotations
import colorsys, json
from . import jobs, store
from .schemas import Character

WATCH = {"appearance": "look", "voice": "voice", "motion": "way of moving"}


def _hue(c: Character) -> float:
    h = c.appearance.palette.fur
    return colorsys.rgb_to_hsv(*(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)))[0]


def differences(now: dict, then: dict, path="") -> list[str]:
    out = []
    for k in now:
        a, b = now[k], then.get(k)
        if isinstance(a, dict) and isinstance(b, dict):
            out += differences(a, b, f"{path}{k} ")
        elif a != b:
            out.append(f"{path}{k}: {b} -> {a}".replace("_", " "))
    return out


def check(pid: str) -> list[dict]:
    p, _ = store.get_project(pid)
    cast, out = store.cast(p), []
    for cid in p.characters:
        if cid not in cast:
            out.append({"level": "error", "text": "A character in this project was deleted from the library."})
    film = next((r for r in jobs.renders(pid) if r["kind"] == "film"), None)
    f = jobs.render_folder(film["id"]) / "project.json" if film else None
    if f and f.exists():
        old = {c["id"]: c for c in json.loads(f.read_text(encoding="utf-8"))["characters"]}
        for c in cast.values():
            now = c.model_dump()
            for part, label in WATCH.items():
                d = differences(now[part], old[c.id][part]) if c.id in old else []
                if d:
                    out.append({"level": "warning", "text": f"{c.name}'s {label} changed since the last film ({'; '.join(d[:3])})."})
    people = list(cast.values())
    for i, a in enumerate(people):
        if not a.locked:
            out.append({"level": "info", "text": f"{a.name} is not approved yet. Approve the design to lock it for every episode."})
        for b in people[i + 1:]:
            if abs((_hue(a) - _hue(b) + .5) % 1 - .5) < .05 and abs(a.appearance.height - b.appearance.height) < .2 and a.appearance.ears == b.appearance.ears:
                out.append({"level": "warning", "text": f"{a.name} and {b.name} look alike: same ears, similar colour and height. Viewers may mix them up."})
    return out
