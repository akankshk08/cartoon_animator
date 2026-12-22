"""Automatic inspection. Everything here is measured; nothing here judges artistic taste."""
from __future__ import annotations
import colorsys, math, re
import numpy as np
from ..schemas import Character, Scene
from . import edit
from .camera import whole
from .qa_motion import check_bake, issue, muzzle_points                                # noqa: F401  (part of this module's interface)
from .skeleton import J, Dims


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


def check_camera(shot, cam, bake, a: int, b: int, chars) -> list[dict]:
    """Composition that can be measured before rendering: faces in frame, nobody in the way, no backs of heads in a single."""
    from .camera import insert_target, visible_fraction
    who = shot.subject if shot.subject in bake.actors else next(iter(bake.actors))
    d, out = Dims(chars[who]), []
    if shot.type == "insert":
        c, _ = insert_target(shot, bake, who, d, a, b, len(cam.eye))
        vis = visible_fraction(cam, c[:, None])
        return [] if vis > .9 else [issue("insert_misses", "warning", shot.id, f"The object is in frame only {vis * 100:.0f}% of the time", "widen")]

    def seen(c):
        r, h = Dims(chars[c]).head * .55, bake.actors[c].joints[a:b, J["head"]]
        return visible_fraction(cam, np.stack([h + [0, 0, r], h - [0, 0, r]], axis=1))
    vis = seen(who)
    if vis < .93:
        out.append(issue("subject_out_of_frame", "error", shot.id, f"{chars[who].name}'s face is fully in frame only {vis * 100:.0f}% of the time", "widen", depth=1 - vis))
    if shot.type in ("establishing", "wide", "two_shot"):
        lost = [c for c in shot.group if c in bake.actors and c != who and seen(c) < .7]
        if lost:
            out.append(issue("group_cropped", "warning", shot.id, f"{', '.join(chars[c].name for c in lost)} should be in this shot and is not", "widen"))
    ks = range(0, len(cam.eye), 5)
    hid = back = lens = block = 0
    dims = {c: Dims(chars[c]) for c in bake.actors}
    least = .15 if shot.type in ("close_up", "medium", "reaction") else -.22          # near shots need more than a bare profile
    for k in ks:
        hd = bake.actors[who].joints[a + k, J["head"]]
        xy, z = cam.project(hd[None], k)
        hid += any(covers(cam, k, whole(o, a + k), dims[q].head * .8, xy[0], z[0] - .2) or trunk_covers(cam, k, o, a + k, dims[q], xy[0], z[0], d.head) for q, o in bake.actors.items() if q != who)
        for q, o in bake.actors.items():                         # somebody right in front of the lens fills the picture
            if q != who:
                pt, near = cam.project(whole(o, a + k), k)
                r = Dims(chars[q]).girth / np.maximum(near, .05) * .5 / math.tan(math.radians(cam.fov[k]) / 2)
                if ((near > 0) & (r > .42) & (np.abs(pt[:, 0]) - r < .3 * cam.aspect) & (np.abs(pt[:, 1]) - r < .3)).any():
                    lens += 1
                    break
        for pid, q in bake.props.items():                        # a big object can hide a face as well as a neighbour can
            if q["held"][a + k] or q["gone"][a + k] >= 1:
                continue
            pt, near = cam.project(bake.body_of(pid, a + k), k)
            r = max(.06, float(q["pos"][a + k][2])) / np.maximum(near, .05) * .5 / math.tan(math.radians(cam.fov[k]) / 2)
            chin = xy[0] + [0, d.head * .5 * .5 / math.tan(math.radians(cam.fov[k]) / 2) / z[0]]          # half a face behind an object cannot speak either
            if ((near > .05) & (near < z[0]) & (np.minimum(np.linalg.norm(pt - xy[0], axis=1), np.linalg.norm(pt - chin, axis=1)) < r + d.head * .15 / z[0])).any():
                block += 1
                break
        y0 = bake.actors[who].head[a + k, 0]
        away = cam.eye[k, :2] - hd[:2]
        back += (np.cos(y0) * away[0] + np.sin(y0) * away[1]) / max(1e-6, np.linalg.norm(away)) < least
    if hid / len(ks) > .35:
        out.append(issue("face_hidden", "warning", shot.id, f"Somebody stands in front of {chars[who].name} for {hid / len(ks):.0%} of the shot", "turn", depth=hid / len(ks)))
    if block / len(ks) > .35:
        out.append(issue("face_hidden", "warning", shot.id, f"An object stands in front of {chars[who].name} for {block / len(ks):.0%} of the shot", "turn", depth=block / len(ks)))
    if lens / len(ks) > .12:
        out.append(issue("lens_blocked", "warning", shot.id, f"Somebody passes right in front of the camera for {lens / len(ks):.0%} of the shot", "turn", depth=lens / len(ks)))
    if back / len(ks) > .6 and shot.type not in ("establishing", "wide", "two_shot"):
        out.append(issue("back_of_head", "warning", shot.id, f"{chars[who].name} turns away from the camera for {back / len(ks):.0%} of the shot", "turn", depth=back / len(ks)))
    return out


def has_hue(colour: str) -> bool:
    """Grey, white and very dark colours have no hue of their own: they take the colour of the light, so a drift cannot be measured."""
    _, s, v = colorsys.rgb_to_hsv(*(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    return s >= .22 and v >= .35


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


def trunk_covers(cam, k: int, act, i: int, d, xy, z: float, face: float) -> bool:
    """True when a trunk or a long snout hangs in front of the face at xy."""
    if not d.muzzle:
        return False
    at, r = muzzle_points(act, d, i)
    q, depth = cam.project(at, k)
    scale = .5 / math.tan(math.radians(cam.fov[k]) / 2)
    return bool(((depth > 0) & (depth < z) & (np.linalg.norm(q - xy, axis=1) < (r + face * .5) / np.maximum(depth, .05) * scale)).any())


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
    # flicker is the whole picture pulsing. A big body that swings past changes the average too, but only where it is,
    # so the picture is measured in 8 x 8 fields and at least half of them must pulse
    h8, w8 = (g.shape[1] // 8) * 8, (g.shape[2] // 8) * 8
    fields = g[:, :h8, :w8].reshape(len(g), 8, h8 // 8, 8, w8 // 8).mean(axis=(2, 4)).reshape(len(g), 64)
    fl = np.minimum(np.abs(np.diff(luma, 2)), np.median(np.abs(np.diff(fields, 2, axis=0)), axis=1)) if len(luma) > 2 else np.zeros(1)
    flick = float(np.percentile(fl, 95)) if len(fl) else 0.0
    if flick > 3.0:
        out.append(issue("flicker", "warning", shot.id, f"Brightness flickers by {flick:.1f} levels", "more_samples"))
    # identity: the fur colour on the forehead must keep the approved hue
    H, W = F.shape[1:3]
    hues = {}
    for c, act in bake.actors.items():
        d, want = Dims(chars[c]), colorsys.rgb_to_hsv(*(int(chars[c].appearance.palette.fur[i:i + 2], 16) / 255 for i in (1, 3, 5)))
        if not has_hue(chars[c].appearance.palette.fur):
            continue
        off = []
        for k in range(0, min(len(F), b - a), 6):
            hd = act.joints[a + k, J["head"]]
            y0 = act.head[a + k, 0]
            p = hd + np.array([math.cos(y0) * d.head * .72, math.sin(y0) * d.head * .72, d.head * .74])
            if (p - hd) @ (cam.eye[k] - hd) <= 0:
                continue
            # horns, hair, markings and light spots also live on a head: a drift is when no point near the forehead has the right colour
            side = np.array([-math.sin(y0), math.cos(y0), 0]) * d.head * .4
            got = []
            for q0 in (p, p + side, p - side, p - [0, 0, d.head * .3], hd + [0, 0, d.head * .3]):
                xy, z = cam.project(q0[None], k)
                if any(covers(cam, k, whole(o, a + k), Dims(chars[q]).head, xy[0], z[0]) for q, o in bake.actors.items() if q != c):
                    continue                                   # somebody stands in front
                s = hue_at(F[k], xy[0, 0] * H + W / 2, xy[0, 1] * H + H / 2, 1)
                if s and s[1] > .15:
                    got.append(abs((s[0] - want[0] + .5) % 1 - .5) * 360)
            if len(got) >= 2:
                off.append(min(got))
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
