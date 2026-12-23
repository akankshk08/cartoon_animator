"""Changes the plan when a check fails: where people stand, how long an action takes, where an object lies, how a shot is framed.

Every candidate is animated and measured again, and only one that is measurably better is kept. The user's project is never
touched; changes live in the copy that is being produced and each one is written into the report.
"""
from __future__ import annotations
import math
from ..schemas import Beat, Scene
from . import camera, qa, staging
from .performance import bake as make_bake
from .skeleton import Dims
from .schedule import LED, TRAVEL, parse_xy

WEIGHT = {"error": 10.0, "warning": 1.0}


def cost(found: list[dict]) -> float:
    return sum(WEIGHT[f["level"]] * (1 + min(1, 3 * f.get("facts", {}).get("depth", 0)) + f.get("facts", {}).get("depth", 0)) for f in found)


def _beat(scene: Scene, bid: str) -> Beat | None:
    return next((b for b in scene.beats if b.id == bid.removesuffix(LED)), None)


def _mark(scene, bake, c, dx=0.0, dy=0.0) -> None:
    x, y = scene.marks.get(c) or tuple(float(v) for v in bake.actors[c].joints[0, 0, :2])
    scene.marks = {**scene.marks, c: (round(x + dx, 3), round(y + dy, 3))}


def _shift(b: Beat, bake, dx: float, dy: float) -> None:
    """Moves the end point of a walk or run. A target that is a person or an object becomes the place next to it."""
    x = next((q for q in bake.timed if q.beat.id == b.id), None)
    at = parse_xy(b.target)
    if at is None and x is not None:
        k = min(bake.n - 1, int(x.t1 * bake.fps))
        at = tuple(float(v) for v in bake.actors[b.character].joints[k, 0, :2])
    if at is not None:
        b.target = f"{at[0] + dx:.2f},{at[1] + dy:.2f}"


def _last_move(bake, who: str, t: float) -> str | None:
    hit = [x for x in bake.timed if x.beat.character == who and x.beat.verb in TRAVEL and not x.way and x.t0 <= t]
    return hit[-1].beat.id if hit else None


def candidates(scene: Scene, bake, f: dict) -> list[tuple[str, Scene]]:
    """Different ways to solve one finding, as (what was changed, changed copy)."""
    q, out = f.get("facts", {}), []

    def variant(text, change):
        s = scene.model_copy(deep=True)
        if change(s) is not False:
            out.append((text, s))
    who, other, t = q.get("who"), q.get("other"), q.get("t", 0)
    fix = f["fix"] if isinstance(f["fix"], str) else ""
    if fix == "apart" and who and other:
        gap = q.get("depth", .1) + .12
        k = min(bake.n - 1, int(t * bake.fps))
        pa, pb = bake.actors[who].joints[k, 0, :2], bake.actors[other].joints[k, 0, :2]
        sx, sy = (1 if pa[0] >= pb[0] else -1), (1 if pa[1] >= pb[1] else -1)
        for c, sign in ((who, 1), (other, -1)):
            move = _last_move(bake, c, t)
            if move:
                variant("stops earlier", lambda s, m=move, g=sign: _shift(_beat(s, m), bake, g * sx * gap, 0))
                variant("takes a path further back" if g_back(sign, sy) else "takes a path further forward", lambda s, m=move, g=sign: _shift(_beat(s, m), bake, 0, g * sy * (gap + .15)))
            else:
                variant("stands a little further away", lambda s, c=c, g=sign: _mark(s, bake, c, g * sx * gap, 0))
                variant("stands a little further back" if g_back(sign, sy) else "stands a little closer to the camera", lambda s, c=c, g=sign: _mark(s, bake, c, 0, g * sy * (gap + .15)))
    if fix == "slower" or f["code"] in ("foot_slide", "head_snap"):
        x = next((z for z in bake.timed if z.beat.id == q.get("beat")), None)
        if x is not None and x.beat.kind == "action":
            for g in (1.2, 1.45):
                variant(f"action slowed to {x.t1 - x.t0:.1f} x {g:g} seconds", lambda s, g=g: setattr(_beat(s, x.beat.id), "duration", round(min(30, (x.t1 - x.t0) * g), 2)))
    if fix == "closer":
        b = _beat(scene, q.get("beat", ""))
        p = next((z for z in scene.props if z.id == (q.get("prop") or (b.target if b else ""))), None)
        if p is not None and who in bake.actors:
            k = min(bake.n - 1, int(t * bake.fps))
            hx, hy = (float(v) for v in bake.actors[who].joints[k, 0, :2])
            px, py = p.at or (float(bake.props[p.id]["pos"][0][0]), float(bake.props[p.id]["pos"][0][1]))
            far = max(1e-6, math.hypot(hx - px, hy - py))
            for g in (.15, .3):
                variant("object placed within reach", lambda s, g=g: setattr(next(z for z in s.props if z.id == p.id), "at", (round(px + (hx - px) / far * g, 3), round(py + (hy - py) / far * g, 3))) if not p.held_by else False)
        if b is not None and b.kind == "action":
            variant("more time to reach", lambda s: setattr(_beat(s, b.id), "duration", round((b.duration or 1.0) * 1.35, 2)))
    if fix == "aside" and who:
        b = _beat(scene, q.get("beat", ""))
        move = _last_move(bake, who, t)
        for dy in (.45, -.45):
            if move:
                variant("path moved out of the way of the object", lambda s, dy=dy: _shift(_beat(s, move), bake, 0, dy))
            else:
                variant("moved out of the way of the object", lambda s, dy=dy: _mark(s, bake, who, 0, dy))
        if b is not None and parse_xy(b.to):
            x, y = parse_xy(b.to)
            variant("object aimed past the bystander", lambda s: setattr(_beat(s, b.id), "to", f"{x:.2f},{y - .5:.2f}"))
    return out


def g_back(sign: int, sy: int) -> bool:
    return sign * sy > 0


def settle(scene: Scene, chars, lines: dict, fps: float, physics: str = "cartoon", rounds: int = 3, budget: int = 14, stop=lambda: False):
    """Animate, measure, change, measure again. Returns (scene, bake, findings left, measurements, changes made)."""
    bk = make_bake(scene, chars, lines, fps, physics)
    found, m = qa.check_bake(scene, chars, bk)
    best, log, spent, given_up = cost(found), [], 0, set()
    for r in range(rounds):
        todo = sorted((f for f in found if (f["fix"] != "flag" or f["code"] in ("foot_slide", "head_snap")) and key(f) not in given_up), key=lambda f: -cost([f]))
        if not todo or spent >= budget or stop():
            break
        f, win = todo[0], None
        for text, s in candidates(scene, bk, f):
            if spent >= budget or stop():
                break
            spent += 1
            try:
                b2 = make_bake(s, chars, lines, fps, physics)
            except (ValueError, ZeroDivisionError, IndexError):
                continue                                       # a change that cannot be animated is no solution
            f2, m2 = qa.check_bake(s, chars, b2)
            if cost(f2) < best - .15 and (win is None or cost(f2) < win[0]):
                win = (cost(f2), text, s, b2, f2, m2)
                if not any(key(z) == key(f) for z in f2):
                    break                                      # solved, and nothing else became worse
        if win is None:
            given_up.add(key(f))
            log.append({"where": scene.id, "problem": f["detail"], "action": "no change helped, so it stays flagged", "attempt": r + 1, "solved": False})
            continue
        names = [chars[c].name for c in (f.get("facts", {}).get("who"),) if c in chars]
        log.append({"where": scene.id, "problem": f["detail"], "action": f"{names[0] + ': ' if names else ''}{win[1]}", "attempt": r + 1, "solved": not any(key(z) == key(f) for z in win[4]), "before": round(best, 2), "after": round(win[0], 2)})
        best, _, scene, bk, found, m = win
    return scene, bk, found, m, log


def key(f: dict) -> tuple:
    q = f.get("facts", {})
    return f["code"], q.get("who"), q.get("other"), q.get("prop"), q.get("beat")


def frame(shot, bake, chars, a: int, b: int, aspect: float, own: bool = False) -> tuple:
    """The camera for a shot, with other angles and wider framings tried when the first one hides or crops somebody.
    A shot the user made (own) is only measured: it stays as it is, and what is wrong with it is reported.
    Returns (shot, camera, findings left, change made or None)."""
    def attempt(sh, wide):
        cam = camera.plan(sh, bake, chars, a, b, aspect, wide)
        return cam, qa.check_camera(sh, cam, bake, a, b, chars) + staging.check_action(sh, cam, bake, a, b, dims, own)
    dims = {c: Dims(chars[c]) for c in bake.actors}
    cam, bad = attempt(shot, 1.0)
    if own:
        return shot, cam, bad, None
    cut = staging.headless(shot, cam, bake, a, b, dims)
    if not bad and not cut:
        return shot, cam, bad, None
    best, first = (cost(bad) + cut, shot, cam, bad, None), bad[0]["detail"] if bad else "Somebody's head is cut off by the edge of the picture"
    tries: list[tuple[str, dict, float]] = [(f"framed {w - 1:.0%} wider", {}, w) for w in (1.14, 1.3, 1.5)]
    if not bad:
        tries += [(f"camera moved round to {z:g} degrees", {"azimuth": z}, w) for z, w in ((shot.azimuth + 25, 1.0), (shot.azimuth - 25, 1.0), (shot.azimuth + 25, 1.25), (shot.azimuth - 25, 1.25))]
    if any(f["fix"] == "turn" for f in bad):
        s = 1 if shot.azimuth >= 0 else -1
        tries = [(f"camera moved round to {z:g} degrees", {"azimuth": z}, 1.0) for z in (-s * 15, s * 38, -s * 34)] + [("camera raised over the others", {"height": "high"}, 1.0), ("turned into a shot of both", {"type": "two_shot", "azimuth": 0}, 1.0)] + tries[1:2] \
            + [(f"camera moved round to {z:g} degrees" + (f" and {w - 1:.0%} wider" if w > 1 else ""), {"azimuth": z}, w) for z, w in ((s * 55, 1.0), (-s * 52, 1.0), (s * 30, 1.3), (-s * 30, 1.3))] \
            + [("camera raised and moved round", {"height": "high", "azimuth": s * 40}, 1.15), ("camera raised and moved round the other way", {"height": "high", "azimuth": -s * 40}, 1.15)] \
            + [(f"moved in close, between them, at {z:g} degrees", {"type": "medium", "azimuth": z}, 1.0) for z in (s * 12, -s * 30, s * 45, -s * 55)] + [("moved in to the face", {"type": "close_up", "azimuth": s * 12}, 1.0)] \
            + [(f"turned into a shot of both, seen from {z:g} degrees", {"type": "two_shot", "azimuth": z}, 1.0) for z in (-s * 30, s * 30)]
    for text, change, wide in tries:
        sh = shot.model_copy(update=change)
        cam, bad = attempt(sh, wide)
        if cost(bad) >= best[0]:
            continue
        cut = staging.headless(sh, cam, bake, a, b, dims)
        if cost(bad) + cut < best[0]:
            best = (cost(bad) + cut, sh, cam, bad, {"where": shot.id, "problem": first, "action": text, "attempt": 1, "solved": not bad and not cut})
        if not bad and not cut:
            break
    return best[1:]


def restage(scene: Scene, chars, lines: dict, bk, found, m, fps: float, aspect: float, physics: str, ranges, tries: int = 9, stop=lambda: False):
    """Moves a bystander who covers an action out of the way, before any camera is widened. Only people who take no part in the beat
    are moved, only by where they stand or end a walk, and only when more can be seen afterwards and no motion check gets worse."""
    dims, log, worst0, own = {c: Dims(chars[c]) for c in chars}, [], cost(found), scene._hand_framed

    def view(s, b):
        items = []
        for sh, i, j in ranges(s, b):
            sh2, cam, left, _ = frame(sh, b, chars, i, j, aspect, own)
            items.append({"shot": sh2, "cam": cam, "a": i, "b": j, "bad": left})
        bad = staging.in_the_way(b, items, dims, own)
        return bad, sum(1 + f["facts"]["depth"] for it in items for f in staging.check_action(it["shot"], it["cam"], b, it["a"], it["b"], dims, own)) + .5 * sum(cost(it["bad"]) for it in items) + sum(f["facts"]["depth"] + .15 for f in bad if f["code"] == "action_crowded")
    bad, now = view(scene, bk)
    done = set()
    while bad and tries > 0 and not stop():
        f = next((q for q in bad if (q["facts"]["beat"], q["facts"]["blocker"]) not in done), None)
        if f is None:
            break
        who, beat, win = f["facts"]["blocker"], f["facts"]["beat"], None
        done.add((beat, who))
        t = next(x.t0 for x in bk.timed if x.beat.id == beat)
        move, space = staging.last_place(bk, who, t), .8 + dims[who].space
        for text, dx, dy in (("stands further back", 0, space), ("steps aside", -space, .3), ("steps aside", space, .3)):
            if tries <= 0 or stop():
                break
            tries -= 1
            s = scene.model_copy(deep=True)
            _shift(_beat(s, move), bk, dx, dy) if move else _mark(s, bk, who, dx, dy)
            try:
                b2 = make_bake(s, chars, lines, fps, physics)
            except (ValueError, ZeroDivisionError, IndexError):
                continue
            f2, m2 = qa.check_bake(s, chars, b2)
            if cost(f2) > worst0 + .01:
                continue
            bad2, score = view(s, b2)
            if score < now - .1 and (win is None or score < win[0]):
                win = (score, text, s, b2, f2, m2, bad2)
        if win:
            now, text, scene, bk, found, m, bad = win
            log.append({"where": f["where"], "problem": f["detail"], "action": f"{chars[who].name} {text}, so that {chars[f['facts']['who']].name} can be seen", "attempt": 1, "solved": not any(q["facts"]["beat"] == beat for q in bad)})
    return scene, bk, found, m, log


def part_of(cam: camera.Camera, a: int, b: int) -> camera.Camera:
    return camera.Camera(cam.eye[a:b], cam.look[a:b], cam.fov[a:b], cam.focus[a:b], cam.dof, cam.aspect)


def cut_in(items: list[dict], bake, chars, aspect: float, fps: float, min_len: float = .85) -> tuple[list[dict], list[dict]]:
    """The third and last plan for an action that is still not seen, after the bystanders have moved and the camera has gone round: a short
    shot of the missing phase alone. It stays only if the phase is seen afterwards and nothing else is lost. Returns (items, changes)."""
    dims, log, need = {c: Dims(chars[c]) for c in bake.actors}, [], round(min_len * fps)
    lost = lambda rows: {(r["beat"], p["phase"]) for r in rows for p in r["phases"] if p["must"] and not p["shown"]}
    rows = staging.coverage(items, bake, dims, thin=True)
    for r in rows:
        for p in r["phases"]:
            before = lost(rows)
            if (r["beat"], p["phase"]) not in before:
                continue
            m = next(q for q in staging.moments(bake, dims) if q.beat == r["beat"])
            mid = (p["frames"][0] + p["frames"][1]) // 2
            i = next((k for k, it in enumerate(items) if it["a"] <= mid < it["b"]), None)
            if i is None:
                continue
            it = items[i]
            wide = max(need, p["frames"][1] - p["frames"][0] + 7)
            a = max(it["a"], min(p["frames"][0] - 3, it["b"] - need))
            b = min(it["b"], max(p["frames"][1] + 4, a + need))
            a, b = it["a"] if a - it["a"] < need else a, it["b"] if it["b"] - b < need else b
            if b - a > 2 * wide or (a, b) == (it["a"], it["b"]) and b - a < need:
                continue
            side = 1 if it["shot"].azimuth >= 0 else -1
            kinds = ([("insert", z) for z in (-14 * side, 14 * side, 34 * side, -34 * side)] if p["detail"] else []) + [("two_shot" if m.partner else "wide", z) for z in (0, 24 * side, -24 * side, 45 * side, -45 * side)]
            for kind, z in kinds:
                sh = it["shot"].model_copy(update={"id": f"{it['shot'].id}_d", "start_beat": r["beat"], "at": 0, "type": kind, "subject": m.who, "group": [c for c in (m.who, m.partner) if c], "azimuth": z, "move": "static", "height": "eye", "transition": it["shot"].transition if a == it["a"] else "cut", "note": f"So that the {p['phase']} is seen"})
                cam = camera.plan(sh, bake, chars, a, b, aspect)
                if any(f["level"] == "error" for f in qa.check_camera(sh, cam, bake, a, b, chars)):
                    continue
                new = [{"shot": sh, "a": a, "b": b, "cam": cam}]
                if a > it["a"]:
                    new.insert(0, {**it, "b": a, "cam": part_of(it["cam"], 0, a - it["a"])})
                if b < it["b"]:
                    new.append({**it, "shot": it["shot"].model_copy(update={"id": f"{it['shot'].id}_e", "transition": "cut"}), "a": b, "cam": part_of(it["cam"], b - it["a"], it["b"] - it["a"])})
                trial = [*items[:i], *new, *items[i + 1:]]
                rows2 = staging.coverage(trial, bake, dims, thin=True)
                if (r["beat"], p["phase"]) not in lost(rows2) and len(lost(rows2)) < len(before):
                    items, rows = trial, rows2
                    log.append({"where": it["shot"].id, "problem": f"The {r['action'].replace('_', ' ')} is hard to see: {staging.tell([p])}", "action": f"cut in a short {'detail' if kind == 'insert' else 'shot'} of the {p['phase']}", "attempt": 3, "solved": True})
                    break
    return items, log
