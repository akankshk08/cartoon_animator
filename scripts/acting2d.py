"""Acting tests for the 2D films: the same people, words, camera and picture size, drawn by one version of the code.

    python scripts/acting2d.py sheet --out DIR [--old OLD_COPY]      poses and moods from four sides; with --old, both versions at one scale
    python scripts/acting2d.py clips --out DIR [--code OLD_COPY]     one still camera that holds tails, ears and wings, plain background, no cuts or effects; says where a body is cut off
    python scripts/acting2d.py reel    --out DIR --old OLD_COPY      both versions of every clip, one above the other
    python scripts/acting2d.py measure --out DIR --old OLD_COPY      the same clips in numbers (run reel first: it keeps the cameras)

A clip is a run of beats from an example film. The lists below name characters and beats, because these are test
fixtures; nothing in the app itself knows them. --code points at another copy of the code (`git archive COMMIT`), so the
version before a change can be drawn under the same conditions. Every run writes conditions.json next to its pictures.
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FPS, SIZE = 24, (960, 540)
# name: (film, scene number, first beat, last beat, who the camera holds). Beats count from 0.
CLIPS = {
    "mango_toss": ("2d", 0, 5, 10, None), "mango_dive": ("2d", 1, 0, 5, None),
    "chase": ("anime", 0, 5, 7, ["demo_hana", "demo_kiro"]), "hug": ("anime", 1, 11, 13, ["demo_hana", "demo_mister_hoot"]),
    "handoff": ("anime", 2, 0, 1, ["demo_hana", "demo_mister_hoot"]), "trip_fox": ("anime", 2, 2, 5, ["demo_kiro", "demo_mister_hoot"]),
    "push_trip_pig": ("six", 1, 4, 7, ["demo_popo"]), "push_dinosaur": ("six", 1, 10, 11, ["demo_dodo"]), "push_tiger": ("six", 1, 0, 1, ["demo_tikka"]),
    "run_tiger": ("six", 0, 6, 7, ["demo_tikka"]), "slither": ("six", 0, 10, 11, ["demo_sesha"]),
}
TURNS = (("front", 0), ("three-quarter", 42), ("profile", 88), ("three-quarter back", 140))


def load(film: str):
    from animora.schemas import Character, Project
    m = json.loads((ROOT / "demo" / film / "project.json").read_text(encoding="utf-8"))
    return Project.model_validate(m["project"]), {c["id"]: Character.model_validate(c) for c in m.get("cast") or m["characters"]}


def excerpt(p, chars, scene_no: int, a: int, b: int):
    """The scene as it stands when beat a starts, with only the beats a..b."""
    from animora.engines.schedule import Marks, beat_duration
    s = p.scenes[scene_no].model_copy(deep=True)
    cast = {c: chars[c] for c in chars if c in {x.character for x in s.beats} | set(s.marks)}
    track = Marks(s, cast, p.output.physics)
    for x in s.beats[:a]:
        beat_duration(x, track, cast, {})
        if x.kind == "action":
            track.handle(x)
    s.marks = {c: (round(float(track.pos[c][0]), 3), round(float(track.pos[c][1]), 3)) for c in cast}
    for q in s.props:
        q.held_by = track.holder[q.id]
        q.at = None if q.held_by else (round(float(track.pos[q.id][0]), 3), round(float(track.pos[q.id][1]), 3))
    s.beats, s.shots = s.beats[a:b + 1], []
    s.beats[0].with_previous = False
    return s, cast


def plain(render2d) -> None:
    """A studio floor in place of the set: no scenery, weather, cuts, effects or shake."""
    import skia
    B, an = render2d.B, render2d.anime2d
    none = lambda *a, **k: None
    B.sky = lambda cv, pg, *a, **k: cv.clear(skia.Color(236, 238, 243))

    def ground(cv, pg, *a, **k):
        y = pg.at(0, 6, 0)[1]
        cv.drawRect(skia.Rect.MakeLTRB(0, y, 9999, 9999), skia.Paint(Color=skia.Color(214, 219, 228)))
        for x in range(-12, 13):                                   # one line per metre shows real travel
            p, q = pg.at(x, 1.2, 0), pg.at(x, -1.6, 0)
            cv.drawLine(p[0], p[1], q[0], q[1], skia.Paint(Color=skia.Color(190, 197, 210), StrokeWidth=1.5, AntiAlias=True))
    B.ground, B.piece, B.weather = ground, none, none
    render2d.pieces = lambda scene: []
    render2d.effects = none
    for f in ("streaks", "focus", "smear", "light"):
        setattr(an, f, none)


def drawn(render2d, s, cast, bk, frames, who, cam_at, W: int, H: int, look: str) -> list:
    """What is really painted of these characters (tails, ears, wings and skirts too): one mask per frame, against the same empty floor."""
    import numpy as np
    from dataclasses import replace
    seen, bare, s = [], replace(bk, actors={}, props={}, events=[]), s.model_copy(update={"props": []})
    for i in frames:
        cam = cam_at(i)
        k = i if len(cam.fov) > 1 else 0
        only = replace(bk, actors={c: a for c, a in bk.actors.items() if c in who}, props={}, events=[])
        a, b = (np.asarray(render2d.paint(s, {c: cast[c] for c in q.actors}, q, cam, int(i), int(k), W, H, {}, look)).astype(int) for q in (only, bare))
        lower = np.abs(a - b).max(axis=2) > 60                      # the shadow on the floor is not the character
        seen.append(lower)
    return seen


def extent(render2d, s, cast, bk, who, look: str) -> dict:
    """Metres to the left, right, top and bottom of everything the named characters are drawn with during the clip."""
    import numpy as np
    from animora.engines.camera import Camera
    from animora.engines.skeleton import J, Dims
    who = [c for c in who or bk.actors if c in bk.actors]
    lo, hi, top, low = 1e9, -1e9, 0.0, 0.0
    W, H = 320, 320
    for i in range(0, bk.n, max(1, bk.n // 72)):
        x = np.concatenate([bk.actors[c].joints[i, :, 0] for c in who])
        tall = max(float(bk.actors[c].joints[i, J["head"], 2]) + 2.2 * Dims(cast[c]).H for c in who)
        wide = max(tall, float(np.ptp(x)) + 4 * max(Dims(cast[c]).H for c in who))
        at, d = np.array([[float(x.mean()), 0.0, wide * .3]]), wide / 2 / math.tan(math.radians(10))
        cam = Camera(at + [[0, -d, 0]], at, np.array([20.0]), np.array([d]), 0.0, 1.0)
        m = drawn(render2d, s, cast, bk, [i], who, lambda _: cam, W, H, look)[0]
        ys, xs = np.nonzero(m)
        if len(xs):
            f = wide / W
            lo, hi = min(lo, at[0, 0] + (xs.min() - W / 2) * f), max(hi, at[0, 0] + (xs.max() - W / 2) * f)
            top, low = max(top, at[0, 2] - (ys.min() - H / 2) * f), min(low, at[0, 2] - (ys.max() - H / 2) * f)
    near = min(float(bk.actors[c].joints[:, :, 1].min()) for c in who)
    return {"lo": lo, "hi": hi, "top": top, "low": low, "near": near}


def camera_of(e: dict, aspect: float) -> dict:
    """One still camera round an extent."""
    lo, hi, top, low = e["lo"] - .25, e["hi"] + .25, e["top"] + .2, min(-.15, e["low"] - .1)
    tall = max(top - low, (hi - lo) / aspect) * 1.04
    dist, c = tall / 2 / math.tan(math.radians(17)) + max(0.0, -e.get("near", 0.0)), [          # whoever comes closer looks bigger
        (lo + hi) / 2, 0.0, (top + low) / 2]
    return {"eye": [c[0], -dist, c[2] + dist * .06], "look": c, "fov": 34.0}


def cut_off(mask) -> list[str]:
    """The sides of a picture that a drawn body touches."""
    return [n for n, v in (("left", mask[:, :2]), ("right", mask[:, -2:]), ("top", mask[:2]), ("bottom", mask[-2:])) if v.any()]


def about(args, extra: dict) -> dict:
    code = Path(args.code)
    files = sorted((code / "animora").rglob("*.py"))
    rev = subprocess.run(["git", "-C", str(code), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() if (code / ".git").exists() else ""
    return {"code": hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:16], "revision": rev, "fps": FPS, "size": SIZE, "seed": "from each character's id", **extra}


def moments_of(cid: str, ch):
    """A small play for one character, and the seconds worth looking at."""
    from animora.engines.skeleton import Dims
    from animora.schemas import Beat, Prop, Scene
    hands, H = Dims(ch).hands == "hands", ch.appearance.height
    say = lambda i, mood: Beat(id=i, kind="line", character=cid, text="Hello there, my friend!", emotion=mood)
    do = lambda i, verb, **k: Beat(id=i, kind="action", character=cid, verb=verb, **k)
    beats = [Beat(id="still", kind="pause", duration=1.0), say("talk", "happy"), say("fear", "afraid"), say("sad", "sad"), do("gasp", "gasp", emotion="surprised"), Beat(id="hear", kind="line", character="friend", text="Listen to me.", emotion="neutral"),
             do("push", "push", target="load", to=f"{2.4 * H:.2f},0"), do("run", "run", target=f"{7 * H:.2f},0"), do("cheer", "cheer", emotion="excited")]
    props = [Prop(id="load", kind="log", size=round(.24 * H, 3), at=(round(1.4 * H, 2), 0))]
    if hands:
        beats += [do("take", "grab", target="lamp"), do("drop", "drop", target="lamp")]
        props.append(Prop(id="lamp", kind="lantern", size=.13, at=(round(7.6 * H, 2), 0)))
    return Scene(marks={cid: (0, 0), "friend": (2.6 * H, 1.5)}, props=props, beats=beats)


def turnaround(args) -> None:
    """Every character of the example films from four sides: at rest, speaking, afraid, sad, surprised, listening, at work, running, cheering,
    and for those with hands, taking hold and letting go. One scale for the whole sheet, and the same one for every version."""
    import cv2
    import numpy as np
    from animora.engines import performance, render2d
    from animora.engines.camera import Camera
    from animora.engines.skeleton import J
    from animora.story.build import design
    plain(render2d)
    out = Path(args.out)
    W = 260
    for film in args.films.split(","):
        p, chars = load(film)
        for cid, ch in chars.items():
            if args.who and not any(w in cid for w in args.who.split(",")):
                continue
            s, friend = moments_of(cid, ch), design("Friend", 1, []).model_copy(update={"id": "friend"})
            cast = {cid: ch, "friend": friend}
            talk = {"dur": 1.4, "cues": [(i * .16, i * .16 + .16, "BDCE"[i % 4]) for i in range(9)], "env": [.7] * 140}
            bk = performance.bake(s, cast, {b.id: talk for b in s.beats if b.kind == "line"}, FPS)
            t = {x.beat.id: x for x in bk.timed}
            mid = lambda q, u=.5: t[q].t0 + u * (t[q].t1 - t[q].t0)
            h = t["push"].haul
            when = [("stand", .6), ("talk", t["talk"].t0 + .75), ("afraid", mid("fear", .6)), ("sad", mid("sad", .6)), ("surprised", mid("gasp", .55)), ("listening", mid("hear", .7)), ("effort", t["push"].t0 + h.t_move - .04), ("run a", mid("run")), ("run b", mid("run") + .17), ("cheer", t["cheer"].t0 + .45)]
            if "take" in t:
                when += [("grip", t["take"].t1 - .02), ("release", mid("drop", .45))]
            a, H, look_ = bk.actors[cid], ch.appearance.height, p.output.look
            kept = Path(args.camera or out) / f"sheet_{cid}.frame.json"
            def view(i, turn, wide, across=0.0, up=0.0):
                look = a.joints[i, [J["hips"], J["head"]]].mean(axis=0)
                y = float(a.yaw[i]) - math.radians(turn)
                look = look + np.array([-math.sin(y) * across, math.cos(y) * across, up])
                d = wide / 2 / math.tan(math.radians(14))
                return Camera((look + np.array([math.cos(y) * d, math.sin(y) * d, d * .05]))[None], look[None], np.array([28.0]), np.array([d]), 0.0, 1.0)

            far, spot, need = 6 * H + 4 * float(np.ptp(a.joints[0, :, :2], axis=0).max()), {}, 0.0      # first a look from far away: where is the drawn shape, how large?
            for name, at in when:
                for side, turn in TURNS:
                    m = drawn(render2d, s, cast, bk, [int(at * FPS)], [cid], lambda _: view(int(at * FPS), turn, far), 200, 200, look_)[0]
                    ys, xs = np.nonzero(m)
                    spot[name, side] = ((xs.min() + xs.max()) / 2 - 100) * far / 200, (100 - (ys.min() + ys.max()) / 2) * far / 200
                    need = max(need, (np.ptp(xs) + 3) * far / 200, (np.ptp(ys) + 3) * far / 200)
            size = json.loads(kept.read_text())["metres"] if kept.exists() else 1.16 * need
            kept.write_text(json.dumps({"metres": size}))
            if args.what == "frame":
                continue
            rows, cut = [], []
            only = performance.Bake(**{**vars(bk), "actors": {cid: a}})
            bodies = performance.Bake(**{**vars(only), "props": {}})
            for name, at in when:
                i, row = int(at * FPS), []
                for side, turn in TURNS:
                    cam = view(i, turn, size, *spot[name, side])
                    shown = s if name in ("effort", "grip", "release") else s.model_copy(update={"props": []})      # objects only where they matter
                    img = np.ascontiguousarray(render2d.paint(shown, {cid: ch}, only if shown.props else bodies, cam, i, 0, W, W, {}, look_))
                    gone = cut_off(drawn(render2d, s, cast, bk, [i], [cid], lambda _: cam, W, W, look_)[0])
                    if gone:
                        cut.append({"pose": name, "view": side, "at": gone})
                    if not row:
                        cv2.putText(img, name, (6, 16), cv2.FONT_HERSHEY_SIMPLEX, .45, (90, 90, 90), 1, cv2.LINE_AA)
                    row.append(img)
                rows.append(np.hstack(row))
            half = -(-len(rows) // 2)                               # two columns of poses
            rows += [np.full_like(rows[0], 255)] * (2 * half - len(rows))
            f = out / f"sheet_{cid}.png"
            cv2.imwrite(str(f), np.hstack([np.vstack(rows[:half]), np.vstack(rows[half:])])[:, :, ::-1])
            (out / f"sheet_{cid}.json").write_text(json.dumps(about(args, {"metres_across": round(size, 3), "poses": [n for n, _ in when], "cut_off": cut}), indent=1))
            print(f, "cut off: " + str(cut) if cut else "")


def one_accident(s, p, chars) -> None:
    """Stored films may hold one accident as two falls; the copy is corrected, the film is not. Each version does it with its own code."""
    try:
        from animora.story.accidents import merge
    except ImportError:
        return
    try:
        merge(s, p.story, {i: c.name for i, c in chars.items()}, p.scenes)
    except TypeError:                                              # an older version
        merge(s, p.story)


def clips(args) -> None:
    from animora.audio import dsp
    from animora.engines import performance, render2d
    from animora import production
    if not args.set:
        plain(render2d)
    out, done = Path(args.out), {}
    names = args.only.split(",") if args.only else list(CLIPS)
    for name in names:
        film, k, a, b, who = CLIPS[name]
        p, chars = load(film)
        s, cast = excerpt(p, chars, k, a, b)
        one_accident(s, p, chars)
        q = p.model_copy(update={"scenes": [s]})
        voices = Path(args.voices or out.parent / "voices") / film
        lines = production.record_lines(q, chars, voices, voices)
        t0 = time.time()
        bk = performance.bake(s, cast, lines, FPS, p.output.physics)
        kept = Path(args.camera or out) / f"{name}.camera.json"
        from animora.engines.camera import Camera
        import numpy as np
        if args.what == "extent":
            (out / f"{name}.extent.json").write_text(json.dumps(extent(render2d, s, cast, bk, who, p.output.look)))
            continue
        if kept.exists():
            c = json.loads(kept.read_text())
            cam = Camera(np.tile(c["eye"], (bk.n, 1)), np.tile(c["look"], (bk.n, 1)), np.full(bk.n, c["fov"]), np.full(bk.n, 9.0), 0.0, SIZE[0] / SIZE[1])
        else:
            c = camera_of(extent(render2d, s, cast, bk, who, p.output.look), SIZE[0] / SIZE[1])
            kept.write_text(json.dumps(c))
            cam = Camera(np.tile(c["eye"], (bk.n, 1)), np.tile(c["look"], (bk.n, 1)), np.full(bk.n, c["fov"]), np.full(bk.n, 9.0), 0.0, SIZE[0] / SIZE[1])
        if args.poses:                                             # a quick look: a row of small frames instead of a clip
            import cv2
            W, H = 480, 270
            row = [render2d.paint(s, cast, bk, cam, int(i), int(i), W, H, {}, p.output.look) for i in np.linspace(int(args.start * FPS), min(bk.n, int(args.end * FPS)) - 1, args.poses)]
            row += [np.zeros_like(row[0])] * (-len(row) % 4)
            cv2.imwrite(str(out / f"{name}.poses.png"), np.vstack([np.hstack(row[q:q + 4]) for q in range(0, len(row), 4)])[:, :, ::-1])
            continue
        silent = render2d.render_shot(s, cast, bk, cam, 0, bk.n, SIZE, out / f"{name}.silent.mp4", look=p.output.look)
        y = np.zeros((int(bk.n / FPS * dsp.SR) + 1, 2), np.float32)
        for x in bk.timed:
            if x.beat.kind == "line":
                v = np.asarray(dsp.read(lines[x.beat.id]["wav"]), np.float32)
                i0 = int(x.t0 * dsp.SR)
                y[i0:i0 + len(v)] += v.reshape(len(v), -1)[: len(y) - i0]
        dsp.write(out / f"{name}.wav", y)
        held = [c for c in who or bk.actors if c in bk.actors]
        cut = [{"second": round(i / FPS, 2), "at": e} for i in range(0, bk.n, 12) if (e := cut_off(drawn(render2d, s, cast, bk, [i], held, lambda _: cam, 320, 180, p.output.look)[0]))]
        if cut:
            print(name, "is cut off:", cut)
        done[name] = {"cut_off": cut, "film": film, "scene": s.id, "beats": [x.id for x in s.beats], "frames": bk.n, "seconds_to_draw": round(time.time() - t0, 1), "camera": json.loads(kept.read_text()), "voices": sorted(Path(v["wav"]).name for v in lines.values())}
        from animora.config import settings
        subprocess.run([settings.ffmpeg, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(out / f"{name}.wav"), "-c:v", "copy", "-c:a", "aac", "-shortest", str(out / f"{name}.mp4")], check=True)
        silent.unlink()
        (out / f"{name}.wav").unlink()
        print(name, bk.n, "frames")
    for name, facts in done.items():                               # one file per clip, so that several can be drawn at once
        (out / f"{name}.conditions.json").write_text(json.dumps(about(args, facts), indent=1))


def dump(args) -> None:
    """The bare movement of every clip, written by one version of the code, so that both can be measured with the same ruler."""
    import numpy as np
    from animora import production
    from animora.engines import anatomy, performance
    from animora.engines.skeleton import Dims
    out = Path(args.out)
    for name in args.only.split(",") if args.only else list(CLIPS):
        film, k, a, b, who = CLIPS[name]
        p, chars = load(film)
        s, cast = excerpt(p, chars, k, a, b)
        one_accident(s, p, chars)
        voices = Path(args.voices or out.parent / "voices") / film
        lines = production.record_lines(p.model_copy(update={"scenes": [s]}), chars, voices, voices)
        bk = performance.bake(s, cast, lines, FPS, p.output.physics)
        bk.save(out / f"{name}.npz")
        hems = {}
        for c, act in bk.actors.items():
            if cast[c].appearance.clothing != "dress":
                continue
            rings = []
            for i in range(bk.n):
                sk = next(q for q in anatomy.body_parts(cast[c], act, i) if q.name == "skirt")
                rings.append(np.asarray(sk.pts[-1], float) if hasattr(sk, "pts") else np.array([sk.path[-1] + [sk.r[-1].max() * math.cos(v), sk.r[-1].min() * math.sin(v), 0] for v in np.linspace(0, 2 * math.pi, 17)]))
            rings = np.array(rings)
            rel = rings - rings.mean(axis=1, keepdims=True)
            hems[c] = np.linalg.norm(rel, axis=2).max(axis=1).tolist()
        timed = [{"beat": x.beat.id, "verb": x.beat.verb, "kind": x.beat.kind, "who": x.beat.character, "target": x.beat.target, "t0": x.t0, "t1": x.t1, "prop": x.prop,
                  "haul": {q: getattr(x.haul, q) for q in ("t_grip", "t_move", "t_end", "total") if hasattr(x.haul, q)} if x.haul else None} for x in bk.timed if not getattr(x, "led", False)]
        shut = {q: sum(1 for c in v["cues"] if c[2] == "A") for q, v in lines.items()}
        starts = {q: [round(c[0], 3) for c in v["cues"] if c[2] == "A"] for q, v in lines.items()}
        (out / f"{name}.json").write_text(json.dumps({"n": bk.n, "timed": timed, "hems": hems, "closures": shut, "closure_times": starts, "sizes": {q.id: q.size for q in s.props}, "height": {c: Dims(cast[c]).H for c in cast}}))


def ruler(folder: Path, name: str, cam: dict | None) -> dict:
    """Measures one clip of one version."""
    import numpy as np
    from animora.engines import staging
    from animora.engines.camera import Camera
    from animora.engines.face import FACE_KEYS
    from animora.engines.performance import Actor, Bake
    from animora.engines.qa_motion import all_feet
    from animora.engines.schedule import Timed
    from animora.engines.skeleton import J, Dims
    from animora.schemas import Beat
    from types import SimpleNamespace
    m = json.loads((folder / f"{name}.json").read_text())
    film, k, a, b, who = CLIPS[name]
    p, chars = load(film)
    actors, props = {}, {}
    with np.load(folder / f"{name}.npz") as z:
        for key in z.files:
            if key[:2] in ("a|", "p|"):
                kind, c, f = key.split("|")
                (actors if kind == "a" else props).setdefault(c, {})[f] = z[key]
    timed = [Timed(Beat(id=t["beat"], kind=t["kind"], character=t["who"], verb=t["verb"], target=t["target"], text="x" if t["kind"] == "line" else ""), t["t0"], t["t1"], SimpleNamespace(**t["haul"]) if t["haul"] else None, t["prop"]) for t in m["timed"]]
    known = set(Actor.__dataclass_fields__)
    bk = Bake(FPS, m["n"], {c: Actor(**{q: v for q, v in d.items() if q in known}) for c, d in actors.items()}, props, [], timed, m["sizes"])
    dims = {c: Dims(chars[c]) for c in actors}
    out: dict = {"seconds": round(bk.n / FPS, 2)}
    for x in timed:
        if x.beat.verb == "chase":
            i, j = int(x.t0 * FPS), int(x.t1 * FPS)
            out["chase_travel_m"] = {chars[c].name: round(float(np.linalg.norm(np.diff(bk.actors[c].joints[i:j, 0, :2], axis=0), axis=1).sum()), 2) for c in (x.beat.character, x.beat.target)}
    drift = 0.0
    for c, act in bk.actors.items():
        if dims[c].family == "snake":
            continue
        feet = all_feet(act, dims[c])
        pl = (act.planted[1:] & act.planted[:-1])[:, :feet.shape[1]]
        step = np.linalg.norm(np.diff(feet[:, :, :2], axis=0), axis=2)
        drift = max(drift, float(step[pl].max()) if pl.any() else 0)
    out["planted_foot_drift_mm_per_frame"] = round(drift * 1000, 1)
    for c, h in m["hems"].items():
        h = np.array(h)
        out["hem_radius_m"] = [round(float(h.min()), 3), round(float(h.max()), 3)]
        out["hem_change_mm_per_frame"] = round(float(np.abs(np.diff(h)).max()) * 1000, 1)
    out["falls"] = sum(t.beat.verb in ("fall", "stumble") for t in timed)
    looks = {who_: act.face for who_, act in bk.actors.items()}
    late = []
    for x in timed:
        if x.beat.kind == "line" and x.beat.id in m["closure_times"]:
            jaw = looks[x.beat.character][:, FACE_KEYS.index("m_open")]
            for t in m["closure_times"][x.beat.id]:
                i = int(round((x.t0 + t) * FPS))
                near = jaw[max(0, i - 1):i + 4]
                late.append(len(near) and float(near.min()) < .12)
    if late:
        out["closed_sounds_with_shut_mouth"] = f"{sum(map(bool, late))} of {len(late)}"
    if cam:
        c = Camera(np.tile(cam["eye"], (bk.n, 1)), np.tile(cam["look"], (bk.n, 1)), np.full(bk.n, cam["fov"]), np.full(bk.n, 9.0), 0.0, SIZE[0] / SIZE[1])
        for q in staging.moments(bk, dims):
            v = q.what
            if v in ("push", "hug", "give"):
                x = next(z for z in timed if z.beat.id == q.beat)
                i, j = (int((x.t0 + x.haul.t_move) * FPS) + 1, int((x.t0 + x.haul.t_end) * FPS) - 1) if x.haul else (max(0, int((x.t1 - 1.5) * FPS)), int((x.t1 - .6) * FPS))
                q.frames = list(range(i, max(i + 1, min(j, bk.n))))
                gaps, hidden = [], 0
                for f in q.frames:
                    at = staging.touch_point(bk, dims, q.who, q.prop, f) if q.prop else staging.between(bk.actors[q.who].joints[f, J["chest"]], bk.actors[q.partner].joints[f, J["chest"]])
                    q.points[f] = at
                    gaps.append(touch_gap(bk, dims, q, f))
                seen = staging.look(q, c, 0, bk.n, bk, dims)
                hidden = sum(s.get("contact", 1) < staging.LEAST["contact"] for s in seen)
                out.setdefault("contacts", []).append({"action": v, "by": chars[q.who].name, "largest_gap_cm": round(100 * float(max(gaps)), 1), "frames": len(q.frames), "frames_with_hidden_contact": hidden})
    return out


def touch_gap(bk, dims, q, f: int) -> float:
    """Metres of air between the nearest hand, paw or face of the actor and what it should touch."""
    import numpy as np
    from animora.engines.qa_motion import body_points, muzzle_points
    from animora.engines.skeleton import J
    tips = []
    for who in (q.who, *((q.partner,) if q.what == "give" else ())):          # an object that changes hands is held by one of the two, or both
        a, d = bk.actors[who], dims[who]
        tips += [(a.joints[f, J[s + "_hand"]], d.limb * 1.2) for s in "lr"] if d.hands == "hands" else []
        y, x = a.head[f, 0], a.head[f, 1]
        nose = a.joints[f, J["head"]] + np.array([math.cos(y) * math.cos(x), math.sin(y) * math.cos(x), -math.sin(x)]) * d.mouth
        tips += [(nose, d.limb), (a.joints[f, J["head"]], d.head)] + (list(zip(*muzzle_points(a, d, f))) if d.muzzle else [])
    if q.prop:
        return max(0.0, min(float(np.linalg.norm(p - bk.props[q.prop]["pos"][f])) - r - bk.sizes[q.prop] for p, r in tips))
    pts, r = body_points(bk.actors[q.partner], dims[q.partner])
    return max(0.0, min(float((np.linalg.norm(pts[f] - p, axis=1) - r).min()) - e for p, e in tips))


def measure(args) -> None:
    """Both versions, all clips, one table. Needs --old. Takes about a minute."""
    out, runs = Path(args.out), []
    names = args.only.split(",") if args.only else list(CLIPS)
    for label, code in (("before", args.old), ("after", args.code)):
        (out / "numbers" / label).mkdir(parents=True, exist_ok=True)
        for g in range(2):
            part = ",".join(names[g::2])
            if part:
                runs.append(subprocess.Popen([sys.executable, __file__, "dump", "--out", str(out / "numbers" / label), "--code", code, "--only", part, "--voices", args.voices or str(out / "voices")]))
    if any([r.wait() for r in runs]):
        raise SystemExit("one version could not be animated")
    sys.path.insert(0, str(ROOT))
    table = {}
    for n in names:
        cam = out / "cameras" / f"{n}.camera.json"
        table[n] = {label: ruler(out / "numbers" / label, n, json.loads(cam.read_text()) if cam.exists() else None) for label in ("before", "after")}
    (out / "measurements.json").write_text(json.dumps(table, indent=1))
    for n, v in table.items():
        print(n)
        for key in dict.fromkeys([*v["before"], *v["after"]]):
            print(f"   {key:34} {str(v['before'].get(key, '-')):60} -> {v['after'].get(key, '-')}")


def join(args) -> None:
    """The film for the eye: every clip with the old drawing above the new one, the voices of the new one."""
    out = Path(args.out)
    sys.path.insert(0, str(ROOT))
    from animora.config import settings
    ff, parts = settings.ffmpeg, []
    for n in args.only.split(",") if args.only else list(CLIPS):
        a, b, c = out / "before" / f"{n}.mp4", out / "after" / f"{n}.mp4", out / f"{n}.pair.mp4"
        if a.exists() and b.exists():
            subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(a), "-i", str(b), "-filter_complex",
                            "[0:v]tpad=stop_mode=clone:stop_duration=60,pad=960:548:0:0:white[u];[1:v]tpad=stop_mode=clone:stop_duration=60[v];[u][v]vstack,format=yuv420p[p]",
                            "-map", "[p]", "-map", "1:a", "-t", str(max(seconds(a), seconds(b))), "-af", "apad", "-r", str(FPS), "-c:v", "libx264", "-crf", "20", "-c:a", "aac", "-ar", "48000", str(c)], check=True)
            parts.append(c)
    (out / "list.txt").write_text("".join(f"file '{c.name}'\n" for c in parts))
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(out / "list.txt"), "-c", "copy", str(out / "comparison.mp4")], check=True)
    for c in parts:
        c.unlink()
    (out / "list.txt").unlink()
    print(out / "comparison.mp4")


def seconds(clip: Path) -> float:
    import cv2
    v = cv2.VideoCapture(str(clip))
    return v.get(cv2.CAP_PROP_FRAME_COUNT) / FPS


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["sheet", "clips", "reel", "join", "measure", "dump", "extent", "frame"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--code", default=str(ROOT))
    ap.add_argument("--old")
    ap.add_argument("--films", default="six,anime")
    ap.add_argument("--who", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--voices", default="")
    ap.add_argument("--camera", default="", help="folder with the cameras of an earlier run, so that both versions are seen from one place")
    ap.add_argument("--poses", type=int, default=0, help="only draw this many frames, side by side")
    ap.add_argument("--start", type=float, default=0)
    ap.add_argument("--end", type=float, default=999)
    ap.add_argument("--set", action="store_true", help="keep the scenery and effects")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    args.out = str(out)
    os.environ.setdefault("ANIMORA_MODELS", str(ROOT / "models"))
    os.environ.setdefault("ANIMORA_DATA", str(out / "data"))
    if args.what == "reel":
        return reel(args)
    if args.what == "sheet" and args.old:
        return sheets(args)
    if args.what in ("measure", "join"):
        return {"measure": measure, "join": join}[args.what](args)
    sys.path.insert(0, str(Path(args.code).resolve()))
    {"sheet": turnaround, "frame": turnaround, "clips": clips, "extent": clips, "dump": dump}[args.what](args)


def at_once(jobs) -> None:
    runs = [subprocess.Popen([sys.executable, __file__, *j]) for j in jobs]
    if any([r.wait() for r in runs]):
        raise SystemExit("one version could not be drawn")


def sheets(args) -> None:
    """The sheets of both versions, drawn at one scale: the wider of what the two need."""
    out = Path(args.out)
    (out / "frames").mkdir(exist_ok=True)
    both, same = (("before", args.old), ("after", args.code)), ["--films", args.films, *(["--who", args.who] if args.who else [])]
    at_once([["frame", "--out", str(out / label), "--code", code, *same] for label, code in both])
    for f in (out / "after").glob("sheet_*.frame.json"):
        (out / "frames" / f.name).write_text(json.dumps({"metres": max(json.loads((out / label / f.name).read_text())["metres"] for label, _ in both)}))
    at_once([["sheet", "--out", str(out / label), "--code", code, "--camera", str(out / "frames"), *same] for label, code in both])


def reel(args) -> None:
    """Draws every clip with both versions, then joins them: old on top, new below, the voices once."""
    out = Path(args.out)
    share = ["--voices", args.voices or str(out / "voices"), "--camera", str(out / "cameras"), *(["--only", args.only] if args.only else [])]
    (out / "cameras").mkdir(exist_ok=True)
    names = args.only.split(",") if args.only else list(CLIPS)
    both = (("before", args.old), ("after", args.code))
    at_once([["extent", "--out", str(out / "extents" / label), "--code", code, *share] for label, code in both])
    for n in names:                                                # one camera that holds what either version draws
        if not (out / "cameras" / f"{n}.camera.json").exists():
            a, b = (json.loads((out / "extents" / label / f"{n}.extent.json").read_text()) for label, _ in both)
            (out / "cameras" / f"{n}.camera.json").write_text(json.dumps(camera_of({"lo": min(a["lo"], b["lo"]), "hi": max(a["hi"], b["hi"]), "top": max(a["top"], b["top"]), "low": min(a["low"], b["low"]), "near": min(a["near"], b["near"])}, SIZE[0] / SIZE[1])))
    at_once([["clips", "--out", str(out / label), "--code", code, *share] for label, code in both])
    join(args)


if __name__ == "__main__":
    main()
