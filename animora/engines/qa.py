"""Automatic inspection. Everything here is measured; nothing here judges artistic taste."""
from __future__ import annotations
import colorsys, math, re
import numpy as np
from ..schemas import Character, Scene
from . import edit
from .skeleton import J, Dims


def issue(code, level, where, detail, fix="flag"):
    """level: error blocks success, warning is reported. fix names the automatic correction, or 'flag' for a person."""
    return {"code": code, "level": level, "where": where, "detail": detail, "fix": fix}


def check_script(scene: Scene, lines: dict, lang: str) -> list[dict]:
    out = []
    for b in scene.beats:
        if b.kind != "line":
            continue
        text = b.translations.get(lang) or b.text
        L = lines.get(b.id)
        if not L or L["dur"] < .15:
            out.append(issue("dialogue_missing", "error", b.id, f"No audible voice for \"{b.text[:50]}\""))
            continue
        rate = len(text) / L["dur"]
        if rate > 26 or rate < 3.5:
            out.append(issue("dialogue_pace", "warning", b.id, f"{rate:.0f} characters per second: the voice may have skipped or stretched words"))
        if re.search(r"\d|[A-Z]{3,}|[&@#%/]", text):
            out.append(issue("pronunciation_risk", "warning", b.id, f"Digits, symbols or capitals may be read oddly in \"{text[:50]}\". Spell them out."))
        if L.get("lips", {}).get("engine") == "audio-analysis":
            out.append(issue("lipsync_approximate", "warning", b.id, "Mouth shapes follow loudness only, not speech sounds"))
        if L["dur"] > .4 and not any(v not in "AX" for _, _, v in L.get("cues", [])):
            out.append(issue("lipsync_missing", "error", b.id, "The mouth never opens during this line"))
    return out


def check_bake(scene: Scene, chars: dict[str, Character], bake) -> tuple[list[dict], dict]:
    out, m = [], {}
    fps = bake.fps
    for c, a in bake.actors.items():
        d, name = Dims(chars[c]), chars[c].name
        P = a.joints
        if not np.isfinite(P).all():
            out.append(issue("invalid_pose", "error", scene.id, f"{name} has an undefined pose"))
            continue
        feet = P[:, [J["l_foot"], J["r_foot"]]]
        pl = a.planted[1:] & a.planted[:-1]
        step = np.linalg.norm(np.diff(feet[:, :, :2], axis=0), axis=2)
        slide = float(step[pl].max()) if pl.any() else 0.0
        low = float(P[:, :, 2].min())
        both = pl.all(axis=1)
        lift = float((feet[1:][:, :, 2].min(axis=1)[both] - d.foot).max()) if both.any() else 0.0
        speed = np.linalg.norm(np.diff(P[:, J["hips"]], axis=0), axis=1) * fps
        reach = float(a.reach_error.max())
        arms = max(float(np.linalg.norm(P[:, J[s + "_hand"]] - P[:, J[s + "_sho"]], axis=1).max()) / d.arm for s in "lr")
        turn = float(np.abs(np.diff(np.unwrap(a.head[:, 0]))).max() * fps)
        m[name] = {"max_foot_slide_mm": round(slide * 1000, 1), "max_speed_m_s": round(float(speed.max()), 2), "max_reach_error_mm": round(reach * 1000), "max_arm_stretch": round(arms, 3)}
        if slide > .02 * d.H:
            out.append(issue("foot_slide", "warning", scene.id, f"{name}'s planted foot moves {slide * 1000:.0f} mm in one frame"))
        if low < -.03:
            out.append(issue("ground_penetration", "error", scene.id, f"{name} sinks {-low * 100:.0f} cm into the ground"))
        if lift > .06 * d.H:
            out.append(issue("floating", "warning", scene.id, f"{name} floats {lift * 100:.0f} cm above the ground while standing"))
        if speed.max() > 11:
            out.append(issue("teleport", "error", scene.id, f"{name} jumps position at {speed.argmax() / fps:.2f}s"))
        if turn > 22:
            out.append(issue("head_snap", "warning", scene.id, f"{name}'s head turns faster than looks natural"))
        if reach > .10 * d.H:
            out.append(issue("hand_misses_prop", "warning", scene.id, f"{name}'s hand is {reach * 100:.0f} cm away from the object it should hold"))
    ids = list(bake.actors)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            pa, pb = bake.actors[a].joints[:, J["hips"]], bake.actors[b].joints[:, J["hips"]]
            need = (Dims(chars[a]).girth + Dims(chars[b]).girth) * .55
            dist = np.linalg.norm(pa[:, :2] - pb[:, :2], axis=1)
            hit = dist < need
            m[f"{chars[a].name} / {chars[b].name}"] = {"closest_m": round(float(dist.min()), 2)}
            for x, y in ((a, b), (b, a)):
                hd, dd = bake.actors[x].joints[:, J["head"]], Dims(chars[x])
                into = min(float(np.linalg.norm(bake.actors[y].joints[:, J[h + "_hand"]] - hd, axis=1).min()) for h in "lr")
                if into < dd.head * .85:
                    out.append(issue("hand_in_face", "warning", scene.id, f"{chars[y].name}'s hand goes into {chars[x].name}'s head"))
            if hit.sum() > 2:
                out.append(issue("bodies_overlap", "warning", scene.id, f"{chars[a].name} and {chars[b].name} pass through each other around {hit.argmax() / fps:.1f}s"))
    for p in scene.props:
        q = bake.props[p.id]["pos"]
        v = np.linalg.norm(np.diff(q, axis=0), axis=1) * fps
        if len(v) and v.max() > 14:
            out.append(issue("prop_teleport", "error", scene.id, f"The {p.kind} jumps position at {v.argmax() / fps:.2f}s"))
        if (q[:, 2] < p.size * .6).any():
            out.append(issue("prop_penetration", "warning", scene.id, f"The {p.kind} sinks into the ground"))
    return out, m


def check_camera(shot, cam, bake, a: int, b: int, chars) -> list[dict]:
    from .camera import visible_fraction
    who = shot.subject if shot.subject in bake.actors else next(iter(bake.actors))
    d = Dims(chars[who])
    h = bake.actors[who].joints[a:b, J["head"]]
    pts = np.stack([h + [0, 0, d.head * .55], h - [0, 0, d.head * .55]], axis=1)
    vis = visible_fraction(cam, pts)
    out = []
    if vis < .93:
        out.append(issue("subject_out_of_frame", "error", shot.id, f"{chars[who].name}'s face is fully in frame only {vis * 100:.0f}% of the time", "widen"))
    return out


def hue_at(img: np.ndarray, x: float, y: float, r: int):
    H, W = img.shape[:2]
    x, y = int(x), int(y)
    if not (r <= x < W - r and r <= y < H - r):
        return None
    c = np.median(img[y - r:y + r + 1, x - r:x + r + 1].reshape(-1, 3), axis=0) / 255
    h, s, v = colorsys.rgb_to_hsv(*c)
    return (h, s, v)


def covers(cam, k: int, joints, head: float, xy, z: float) -> bool:
    """True when any part of this body lies between the camera and the point xy at depth z."""
    q, depth = cam.project(joints, k)
    up, _ = cam.project(joints + np.array([0, 0, .1]), k)
    reach = np.linalg.norm(up - q, axis=1) / .1 * head * 1.9          # picture size of a head with its ears
    return bool(((depth < z) & (depth > 0) & (np.linalg.norm(q - xy, axis=1) < reach)).any())


def check_frames(shot, path, cam, bake, a: int, b: int, chars, size, expect: int, still_ok=False) -> tuple[list[dict], dict]:
    """Decodes the finished shot and looks for technical faults and colour drift."""
    out = []
    try:
        F = edit.decode_small(path)
        info = edit.probe(path)
    except (edit.EditError, ValueError) as e:
        return [issue("unreadable", "error", shot.id, str(e), "rerender")], {}
    if len(F) != expect:
        out.append(issue("frame_count", "error", shot.id, f"{len(F)} frames instead of {expect}", "rerender"))
    if (info["width"], info["height"]) != tuple(size):
        out.append(issue("wrong_size", "error", shot.id, f"{info['width']}x{info['height']}", "rerender"))
    g = F.astype(np.float32).mean(axis=3)
    luma, spread = g.mean(axis=(1, 2)), g.std(axis=(1, 2))
    bad = np.where((spread < 4) | (luma < 5))[0]
    if len(bad):
        out.append(issue("blank_frames", "error", shot.id, f"Empty frames: {bad[:8].tolist()}", {"frames": bad.tolist()}))
    diff = np.abs(np.diff(g, axis=0)).mean(axis=(1, 2)) if len(g) > 1 else np.zeros(0)
    # compression leaves a faint shimmer on a frozen picture; even quiet breathing moves some pixels far more
    peak = np.array([np.quantile(np.abs(g[i + 1] - g[i]), .999) for i in range(len(g) - 1)])
    same = (diff < .04) & (peak < 2)
    run = best = at = 0
    for i, q in enumerate(same):
        run = run + 1 if q else 0
        if run > best:
            best, at = run, i
    if best / bake.fps > .45 and not still_ok:
        out.append(issue("frozen", "error", shot.id, f"The picture stands still for {best / bake.fps:.1f}s", "rerender"))
    # a single damaged frame differs strongly from both neighbours, while the neighbours agree with each other
    spikes = []
    for i in range(1, len(g) - 1):
        n = np.abs(g[i + 1] - g[i - 1]).mean()
        if min(diff[i - 1], diff[i]) > 6 + 3 * n:
            spikes.append(i)
    if spikes:
        out.append(issue("damaged_frames", "error", shot.id, f"Frames that do not match their neighbours: {spikes[:8]}", {"frames": spikes}))
    fl = np.abs(np.diff(luma, 2)) if len(luma) > 2 else np.zeros(1)
    flick = float(np.percentile(fl, 95)) if len(fl) else 0.0
    if flick > 3.0:
        out.append(issue("flicker", "warning", shot.id, f"Brightness flickers by {flick:.1f} levels", "more_samples"))
    # identity: the fur colour on the forehead must keep the approved hue
    H, W = F.shape[1:3]
    hues = {}
    for c, act in bake.actors.items():
        d, want = Dims(chars[c]), colorsys.rgb_to_hsv(*(int(chars[c].appearance.palette.fur[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        off = []
        for k in range(0, min(len(F), b - a), 6):
            hd = act.joints[a + k, J["head"]]
            y0 = act.head[a + k, 0]
            p = hd + np.array([math.cos(y0) * d.head * .72, math.sin(y0) * d.head * .72, d.head * .74])
            if (p - hd) @ (cam.eye[k] - hd) <= 0:
                continue
            xy, z = cam.project(p[None], k)
            if any(covers(cam, k, o.joints[a + k], Dims(chars[q]).head, xy[0], z[0]) for q, o in bake.actors.items() if q != c):
                continue                                       # somebody stands in front
            s = hue_at(F[k], xy[0, 0] * H + W / 2, xy[0, 1] * H + H / 2, 1)
            if s and s[1] > .15:
                off.append(abs((s[0] - want[0] + .5) % 1 - .5) * 360)
        if len(off) >= 3:
            hues[chars[c].name] = round(float(np.median(off)), 1)
            if np.median(off) > 42:
                out.append(issue("identity_colour", "warning", shot.id, f"{chars[c].name}'s colour is {np.median(off):.0f} degrees of hue away from the approved design"))
    return out, {"frames": len(F), "flicker_p95": round(flick, 2), "longest_still_s": round(best / bake.fps, 2), "hue_shift_deg": hues}


def check_mix(levels: dict, cues: list[dict], events: list[tuple[float, str]], fps: float) -> list[dict]:
    out = []
    if levels["peak_dbfs"] > -.9:
        out.append(issue("clipping", "error", "mix", f"Peak {levels['peak_dbfs']} dBFS", "quieter"))
    if not -19 <= levels["loudness_lufs"] <= -13:
        out.append(issue("loudness", "warning", "mix", f"{levels['loudness_lufs']} LUFS, target is -16"))
    if levels["voice_over_bed_db"] is not None and levels["voice_over_bed_db"] < 7:
        out.append(issue("dialogue_masked", "warning", "mix", f"Dialogue is only {levels['voice_over_bed_db']} dB above music and effects", "duck_more"))
    times = np.array([t for t, _ in events]) if events else np.zeros(0)
    for c in cues:
        if c["track"] in ("foley", "cartoon") and c["sound"] != "whoosh" and len(times):
            gap = float(np.abs(times - c["t"]).min())
            if gap > 1.01 / fps:
                out.append(issue("effect_out_of_sync", "error", c["sound"], f"{gap * 1000:.0f} ms away from its action"))
    return out


def check_film(path, expect_s: float, fps: float, size) -> list[dict]:
    out = []
    try:
        i = edit.probe(path)
        edit.decode_small(path, 64)
    except (edit.EditError, ValueError) as e:
        return [issue("film_unreadable", "error", "film", str(e))]
    if abs(i["duration"] - expect_s) > 3 / fps:
        out.append(issue("film_length", "error", "film", f"{i['duration']:.2f}s instead of {expect_s:.2f}s"))
    if abs(i["video_duration"] - i["audio_duration"]) > .08:
        out.append(issue("sound_drift", "error", "film", f"Picture {i['video_duration']:.2f}s, sound {i['audio_duration']:.2f}s"))
    if (i["width"], i["height"]) != tuple(size):
        out.append(issue("film_size", "error", "film", f"{i['width']}x{i['height']}"))
    return out
