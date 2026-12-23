"""Motion and physics checks. Each finding names the frame, the people and the beat, so that repair.py can change the plan."""
from __future__ import annotations
import numpy as np
from ..schemas import Character, Scene
from .physics import mass
from .anatomy_head import basis
from .skeleton import J, Dims


def issue(code, level, where, detail, fix="flag", **facts) -> dict:
    return {"code": code, "level": level, "where": where, "detail": detail, "fix": fix, **({"facts": facts} if facts else {})}


def muzzle_points(a, d, i: int) -> tuple[np.ndarray, np.ndarray]:
    """Centres and radii of what sticks out of the face, in one frame."""
    at = a.joints[i, J["head"]] + np.array([p for p, _ in d.muzzle]) * d.head @ basis(*(float(v) for v in a.head[i])).T
    return at, np.array([r for _, r in d.muzzle]) * d.head


def body_points(a, d, snout: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Spheres that fill the body: (n, m, 3) and radii (m,). Enough to find bodies and objects that pass through each other."""
    P = a.joints
    if a.x_spine is not None and d.family == "snake":
        k = np.linspace(0, a.x_spine.shape[1] - 1, 10).astype(int)
        pts, r = [a.x_spine[:, k], P[:, [J["head"]]]], [np.full(10, d.girth * .85), [d.head * .85]]
    elif a.x_spine is not None:
        pts, r = [a.x_spine[:, ::2], P[:, [J["head"]]]], [np.full(4, d.girth * .9), [d.head * .85]]
    else:
        mid = (P[:, J["hips"]] + P[:, J["neck"]]) / 2
        pts, r = [P[:, [J["hips"]]], mid[:, None], P[:, [J["head"]]]], [[d.girth * .9], [d.girth * .9], [d.head * .85]]
    if snout and d.muzzle:                                                 # a trunk or a long snout reaches into others before the head does
        near = [muzzle_points(a, d, i) for i in range(len(P))]
        pts.append(np.stack([q for q, _ in near]))
        r.append(near[0][1])
    return np.concatenate(pts, axis=1), np.concatenate(r)


def all_feet(a, d) -> np.ndarray:
    if d.family == "quad":
        return a.x_legs[:, :, 3]
    return a.joints[:, [J["l_foot"], J["r_foot"]]]


def spans(mask: np.ndarray) -> list[tuple[int, int]]:
    e = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(e[::2], e[1::2]))


def beat_at(bake, k: int, who: str | None = None) -> str:
    t = k / bake.fps
    hit = [x for x in bake.timed if x.t0 <= t <= x.t1 and (who is None or x.beat.character == who)]
    return (hit[-1].beat.id if hit else "")


def check_bake(scene: Scene, chars: dict[str, Character], bake) -> tuple[list[dict], dict]:
    out, m = [], {}
    fps = bake.fps
    dims = {c: Dims(chars[c]) for c in bake.actors}
    for c, a in bake.actors.items():
        d, name, P = dims[c], chars[c].name, a.joints
        if not np.isfinite(P).all():
            out.append(issue("invalid_pose", "error", scene.id, f"{name} has an undefined pose", who=c))
            continue
        feet = all_feet(a, d)
        nf = feet.shape[1]
        pl = (a.planted[1:] & a.planted[:-1])[:, :nf]
        step = np.linalg.norm(np.diff(feet[:, :, :2], axis=0), axis=2)
        slide = float(step[pl].max()) if pl.any() else 0.0
        low = float(P[:, :, 2].min())
        allp = pl.all(axis=1)
        lift = float((feet[1:][:, :, 2].min(axis=1)[allp] - d.foot).max()) if allp.any() else 0.0
        speed = np.linalg.norm(np.diff(P[:, J["hips"]], axis=0), axis=1) * fps
        jerk = np.linalg.norm(np.diff(P[:, J["hips"]], n=2, axis=0), axis=1) * fps * fps if len(P) > 2 else np.zeros(1)
        reach = float(a.reach_error.max())
        turn = float(np.abs(np.diff(np.unwrap(a.head[:, 0]))).max() * fps)
        m[name] = {"rig": chars[c].appearance.rig, "max_foot_slide_mm": round(slide * 1000, 1), "max_speed_m_s": round(float(speed.max()), 2), "max_reach_error_mm": round(reach * 1000), "peak_acceleration_g": round(float(np.quantile(jerk, .99)) / 9.81, 2)}
        if d.hands == "hands":
            m[name]["max_arm_stretch"] = round(max(float(np.linalg.norm(P[:, J[s + "_hand"]] - P[:, J[s + "_sho"]], axis=1).max()) / d.arm for s in "lr"), 3)
        if d.family == "snake":                                  # nothing may slide: every point must follow the path of the one before it
            S = a.x_spine
            side = 0.0
            tr = np.linalg.norm(np.diff(S[:, 14:, :2], axis=0), axis=2) > .004
            if tr.any():
                tan = S[:-1, 13:-1, :2] - S[:-1, 14:, :2]
                tan /= np.maximum(1e-6, np.linalg.norm(tan, axis=2))[..., None]
                v = np.diff(S[:, 14:, :2], axis=0)
                side = float(np.quantile(np.abs(v[..., 0] * -tan[..., 1] + v[..., 1] * tan[..., 0])[tr], .98))
            m[name]["side_slip_mm"] = round(side * 1000, 1)
            if side > .03 * d.H:
                out.append(issue("side_slip", "warning", scene.id, f"{name}'s body slides sideways {side * 1000:.0f} mm in one frame", who=c))
        if slide > .02 * d.H:
            k = int(np.where(pl, step, 0).max(axis=1).argmax())
            out.append(issue("foot_slide", "warning", scene.id, f"{name}'s planted foot moves {slide * 1000:.0f} mm in one frame", who=c, beat=beat_at(bake, k, c), t=k / fps))
        if low < -.03:
            out.append(issue("ground_penetration", "error", scene.id, f"{name} sinks {-low * 100:.0f} cm into the ground", who=c))
        if lift > .06 * d.H and d.family != "snake":
            out.append(issue("floating", "warning", scene.id, f"{name} floats {lift * 100:.0f} cm above the ground while standing", who=c))
        if speed.max() > 11:
            k = int(speed.argmax())
            out.append(issue("teleport", "error", scene.id, f"{name} jumps position at {k / fps:.2f}s", "slower", who=c, beat=beat_at(bake, k, c), t=k / fps))
        if turn > 22:
            out.append(issue("head_snap", "warning", scene.id, f"{name}'s head turns faster than looks natural", who=c))
        if reach > .10 * d.H:
            k = int(a.reach_error.argmax())
            out.append(issue("hand_misses_prop", "warning", scene.id, f"{name} is {reach * 100:.0f} cm away from the object at {k / fps:.1f}s", "closer", who=c, beat=beat_at(bake, k, c), t=k / fps))
    bodies(scene, chars, bake, dims, out, m)
    objects(scene, chars, bake, dims, out, m)
    return out, m


def bodies(scene, chars, bake, dims, out, m) -> None:
    fps, ids = bake.fps, list(bake.actors)
    touching = {frozenset((x.beat.character, x.beat.target)) for x in bake.timed if x.beat.verb in ("hug", "high_five", "punch")}
    fill = {c: body_points(bake.actors[c], dims[c], True) for c in ids}
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            (pa, ra), (pb, rb) = fill[a], fill[b]
            gap = (np.linalg.norm(pa[:, :, None] - pb[:, None], axis=3) - ra[None, :, None] - rb[None, None, :]).min(axis=(1, 2))
            m.setdefault("pairs", {})[f"{chars[a].name} / {chars[b].name}"] = {"closest_gap_m": round(float(gap.min()), 2)}
            tight = -.10 * min(dims[a].H, dims[b].H) if frozenset((a, b)) in touching else -.05 * min(dims[a].H, dims[b].H)
            hit = gap < tight
            if hit.sum() > 2:
                k = int(np.argmin(gap))
                out.append(issue("bodies_overlap", "warning", scene.id, f"{chars[a].name} and {chars[b].name} pass {-gap[k] * 100:.0f} cm into each other around {k / fps:.1f}s", "apart", who=a, other=b, beat=beat_at(bake, k, a) or beat_at(bake, k, b), t=k / fps, depth=float(-gap[k])))
            for x, y in ((a, b), (b, a)):
                if dims[y].hands != "hands" or frozenset((a, b)) in touching:
                    continue
                into = min(float(np.linalg.norm(bake.actors[y].joints[:, J[h + "_hand"]] - bake.actors[x].joints[:, J["head"]], axis=1).min()) for h in "lr")
                if into < dims[x].head * .85:
                    out.append(issue("hand_in_face", "warning", scene.id, f"{chars[y].name}'s hand goes into {chars[x].name}'s head", "apart", who=y, other=x))


def objects(scene, chars, bake, dims, out, m) -> None:
    """An object may only start moving when something touches it, never sink, and never pass through a body."""
    fps = bake.fps
    for p in scene.props:
        tr = bake.props[p.id]
        q, held = tr["pos"], tr["held"]
        v = np.linalg.norm(np.diff(q, axis=0), axis=1) * fps
        if len(v) and v.max() > 14:
            k = int(v.argmax())
            out.append(issue("prop_teleport", "error", scene.id, f"The {p.kind} jumps position at {k / fps:.2f}s", "slower", prop=p.id, beat=beat_at(bake, k), t=k / fps))
        if (q[:, 2] < p.size * .6).any():
            out.append(issue("prop_penetration", "warning", scene.id, f"The {p.kind} sinks into the ground", prop=p.id))
        gap = np.full(len(q), 9.0)
        for c, a in bake.actors.items():
            d, P = dims[c], a.joints
            tips = [P[:, J["l_hand"]], P[:, J["r_hand"]]] if d.hands == "hands" else []
            aim = np.c_[np.cos(a.head[:, 0]) * np.cos(a.head[:, 1]), np.sin(a.head[:, 0]) * np.cos(a.head[:, 1]), -np.sin(a.head[:, 1])]
            tips += [P[:, J["head"]] + aim * d.mouth]
            if d.family == "quad":
                tips += [a.x_legs[:, 2, 3], a.x_legs[:, 3, 3]]
            for tip in tips:
                way = tip - q
                far = np.linalg.norm(way - np.clip(way, -p.size, p.size), axis=1) if p.kind in ("box", "chest") else np.linalg.norm(way, axis=1) - p.size      # up at the edge of a box is still at the box
                gap = np.minimum(gap, far - d.limb * 1.3)
            pts, rad = body_points(a, d)
            inside = (np.linalg.norm(pts - q[:, None], axis=2) - rad - p.size).min(axis=1)
            near = np.convolve(held == c, np.ones(int(.9 * fps) | 1), "same") > 0         # leaving or reaching the holder's own mouth or hands
            loose = (held == "") & (tr["gone"] < 1) & ~near
            deep = np.where(loose & np.r_[False, v > .15], inside, 0)
            if len(deep) and (deep < -.45 * min(p.size, dims[c].girth) - .02).sum() > 2:
                k = int(deep.argmin())
                out.append(issue("prop_through_body", "warning", scene.id, f"The {p.kind} passes through {chars[c].name} at {k / fps:.1f}s", "aside", who=c, prop=p.id, beat=beat_at(bake, k), t=k / fps))
        moving = np.r_[False, v > .06] & (held == "")
        worst = 0.0
        for s, e in spans(moving):
            near = float(gap[max(0, s - 2):s + 3].min())
            worst = max(worst, near)
            if near > .10 + .12 * p.size and s > 1:
                out.append(issue("moves_by_itself", "error", scene.id, f"The {p.kind} starts to move at {s / fps:.1f}s with nobody within {near * 100:.0f} cm", "closer", prop=p.id, beat=beat_at(bake, s), t=s / fps))
        for x in bake.timed:                                     # hands must stay on what they push
            if x.haul and x.prop == p.id:
                k0, k1 = int((x.t0 + x.haul.t_move) * fps) + 1, int((x.t0 + x.haul.t_end) * fps) - 1
                g = float(gap[k0:k1].max()) if k1 > k0 else 0
                m.setdefault("contacts", []).append({"object": p.kind, "by": chars[x.beat.character].name, "verb": x.beat.verb, "kilograms": round(mass(p), 1), "moved_m": round(float(np.linalg.norm(q[-1, :2] - x.haul.start)), 2) if x is bake.timed[-1] else round(float(np.linalg.norm(q[min(len(q) - 1, k1 + int(fps)), :2] - np.array(x.haul.start))), 2), "largest_gap_mm": round(max(0, g) * 1000)})
                if g > .06 * dims[x.beat.character].H + .03:
                    out.append(issue("push_without_contact", "warning", scene.id, f"{chars[x.beat.character].name} is {g * 100:.0f} cm away from the {p.kind} while it moves", "closer", who=x.beat.character, prop=p.id, beat=x.beat.id))
