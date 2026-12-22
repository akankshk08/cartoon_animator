"""Acting tests for the 2D films: the same people, words, camera and picture size, drawn by one version of the code.

    python scripts/acting2d.py sheet --out DIR [--code OLD_COPY]     turnarounds: front, three-quarter, profile, back
    python scripts/acting2d.py clips --out DIR [--code OLD_COPY]     fixed camera, plain background, no cuts or effects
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


def camera_for(bake, cast, who, aspect):
    """One still camera that holds everything the named characters do."""
    import numpy as np
    from animora.engines.camera import Camera
    from animora.engines.skeleton import J, Dims
    who = [c for c in who or bake.actors if c in bake.actors]
    x = np.concatenate([bake.actors[c].joints[:, :, 0].ravel() for c in who])
    top = max(float(bake.actors[c].joints[:, J["head"], 2].max()) + Dims(cast[c]).head * 1.6 for c in who)
    pad = max(Dims(cast[c]).space for c in who) + .25
    lo, hi = float(x.min()) - pad, float(x.max()) + pad
    tall = max(top + .3, (hi - lo) / aspect)
    dist = tall / 2 / math.tan(math.radians(17))
    c = [(lo + hi) / 2, 0.0, max(tall * .42, top * .5)]
    return Camera(np.tile([c[0], -dist, c[2] + dist * .10], (bake.n, 1)), np.tile(c, (bake.n, 1)), np.full(bake.n, 34.0), np.full(bake.n, dist), 0.0, aspect)


def about(args, extra: dict) -> dict:
    code = Path(args.code)
    files = sorted((code / "animora").rglob("*.py"))
    rev = subprocess.run(["git", "-C", str(code), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() if (code / ".git").exists() else ""
    return {"code": hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:16], "revision": rev, "fps": FPS, "size": SIZE, "seed": "from each character's id", **extra}


def turnaround(args) -> None:
    """Every character of the example films from four sides: standing, running and speaking."""
    import cv2
    import numpy as np
    from animora.engines import performance, render2d
    from animora.engines.camera import Camera
    from animora.engines.skeleton import J
    from animora.schemas import Beat, Scene
    plain(render2d)
    out = Path(args.out)
    W = 300
    for film in args.films.split(","):
        p, chars = load(film)
        for cid, ch in chars.items():
            if args.who and args.who not in cid:
                continue
            s = Scene(marks={cid: (0, 0)}, beats=[Beat(kind="pause", duration=1.0), Beat(id="talk", kind="line", character=cid, text="Hello there, my friend!", emotion="happy"), Beat(kind="action", character=cid, verb="run", target="6,0"), Beat(kind="action", character=cid, verb="cheer", emotion="excited")])
            cues = [(i * .16, i * .16 + .16, "BDCE"[i % 4]) for i in range(9)]
            bk = performance.bake(s, {cid: ch}, {"talk": {"dur": 1.4, "cues": cues, "env": [.7] * 140}}, FPS)
            t = {x.beat.verb or x.beat.kind: (x.t0, x.t1) for x in bk.timed}
            moments = [("stand", .6), ("talk", t["line"][0] + .75), ("run a", sum(t["run"]) / 2), ("run b", sum(t["run"]) / 2 + .17), ("cheer", t["cheer"][0] + .45)]
            rows = []
            for name, at in moments:
                i, row = int(at * FPS), []
                a = bk.actors[cid]
                H = ch.appearance.height
                mid = a.joints[i, [J["hips"], J["head"]]].mean(axis=0)
                wide = max(1.25 * H, float(np.ptp(a.joints[i, :, :2], axis=0).max()) + .9 * H)
                look = np.array([mid[0], mid[1], max(H * .5, mid[2] * .92)])
                for _, turn in TURNS:
                    y = float(a.yaw[i]) - math.radians(turn)
                    d = wide / 2 / math.tan(math.radians(14))
                    eye = look + np.array([math.cos(y) * d, math.sin(y) * d, d * .08])
                    cam = Camera(eye[None], look[None], np.array([28.0]), np.array([d]), 0.0, 1.0)
                    img = render2d.paint(s, {cid: ch}, bk, cam, i, 0, W, W, {}, p.output.look)
                    row.append(img)
                rows.append(np.hstack(row))
            f = out / f"sheet_{cid}.png"
            cv2.imwrite(str(f), np.vstack(rows)[:, :, ::-1])
            print(f)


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
        try:                                                       # stored films may hold one accident as two falls; the copy is corrected, the film is not
            from animora.story.accidents import merge
            merge(s, p.story)
        except ImportError:
            pass
        q = p.model_copy(update={"scenes": [s]})
        voices = Path(args.voices or out.parent / "voices") / film
        lines = production.record_lines(q, chars, voices, voices)
        t0 = time.time()
        bk = performance.bake(s, cast, lines, FPS, p.output.physics)
        kept = Path(args.camera or out) / f"{name}.camera.json"
        from animora.engines.camera import Camera
        import numpy as np
        if kept.exists():
            c = json.loads(kept.read_text())
            cam = Camera(np.tile(c["eye"], (bk.n, 1)), np.tile(c["look"], (bk.n, 1)), np.full(bk.n, c["fov"]), np.full(bk.n, 9.0), 0.0, SIZE[0] / SIZE[1])
        else:
            cam = camera_for(bk, cast, who, SIZE[0] / SIZE[1])
            kept.write_text(json.dumps({"eye": cam.eye[0].tolist(), "look": cam.look[0].tolist(), "fov": float(cam.fov[0])}))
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
        done[name] = {"film": film, "scene": s.id, "beats": [x.id for x in s.beats], "frames": bk.n, "seconds_to_draw": round(time.time() - t0, 1), "camera": json.loads(kept.read_text()), "voices": sorted(Path(v["wav"]).name for v in lines.values())}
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
        try:
            from animora.story.accidents import merge
            merge(s, p.story)
        except ImportError:
            pass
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
                  "haul": {q: getattr(x.haul, q) for q in ("t_grip", "t_move", "t_end")} if x.haul else None} for x in bk.timed if not getattr(x, "led", False)]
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
    ap.add_argument("what", choices=["sheet", "clips", "reel", "join", "measure", "dump"])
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
    if args.what in ("measure", "join"):
        return {"measure": measure, "join": join}[args.what](args)
    sys.path.insert(0, str(Path(args.code).resolve()))
    {"sheet": turnaround, "clips": clips, "dump": dump}[args.what](args)


def reel(args) -> None:
    """Draws every clip with both versions, then joins them: old on top, new below, the voices once."""
    out = Path(args.out)
    share = ["--voices", args.voices or str(out / "voices"), "--camera", str(out / "cameras"), *(["--only", args.only] if args.only else [])]
    (out / "cameras").mkdir(exist_ok=True)
    for label, code in (("before", args.old), ("after", args.code)):
        subprocess.run([sys.executable, __file__, "clips", "--out", str(out / label), "--code", code, *share], check=True)
    join(args)


if __name__ == "__main__":
    main()
