"""Rebuilds scenes of the stored films and records what the picture shows of every action, so that two versions of the code can be compared.

    python scripts/regress2d.py --out DIR [--code OLD_COPY] [--scenes six:1,anime:1,anime:2] [--stills]

A scene uses the cast of its film and the length of every line from the stored subtitles; it needs no voices. The copy of the
scene has obvious double falls joined. The film files are only read. Timings may move between versions, so results are matched by
beat and phase, never by frame number. Every result names the code, scene, camera and picture size it was made with."""
from __future__ import annotations
import argparse, hashlib, json, os, platform, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FPS, SIZE = 24, (640, 360)


def seconds(t: str) -> float:
    h, m, s = t.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def subtitles(path: Path) -> list[tuple[str, float]]:
    out = []
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8").strip()):
        rows = block.splitlines()
        a, b = rows[1].split(" --> ")
        out.append((" ".join(rows[2:]), seconds(b) - seconds(a)))
    return out


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def code_of(folder: Path) -> dict:
    files = sorted((folder / "animora").rglob("*.py"))
    git = lambda *a: subprocess.run(["git", "-C", str(folder), *a], capture_output=True, text=True).stdout.strip() if (folder / ".git").exists() else ""
    return {"sha256": sha(b"".join(f.read_bytes() for f in files)), "commit": git("rev-parse", "HEAD") or (folder / "COMMIT").read_text().strip() if (folder / "COMMIT").exists() or (folder / ".git").exists() else "", "changed_files": len(git("status", "--short", "animora").splitlines())}


def film(name: str):
    from animora.schemas import Character, Project
    m = json.loads((ROOT / "demo" / name / "project.json").read_text(encoding="utf-8"))
    p, chars = Project.model_validate(m["project"]), {c["id"]: Character.model_validate(c) for c in m.get("cast") or m["characters"]}
    said = subtitles(ROOT / "demo" / name / "film.srt")
    beats = [b for s in p.scenes for b in s.beats if b.kind == "line"]
    if [b.text for b in beats] != [t for t, _ in said]:
        raise SystemExit(f"{name}: the subtitles do not belong to this project")
    lines = {b.id: {"dur": d, "env": [], "cues": []} for b, (_, d) in zip(beats, said)}
    return p, chars, lines


def plan(name: str, k: int, out: Path):
    """(project, scene, cast, bake, shots with cameras, lines, problems, corrections) as a film would get them."""
    from animora import production
    p, chars, lines = film(name)
    s = p.scenes[k].model_copy(deep=True)
    try:
        from animora.story.accidents import merge
        try:
            merge(s, p.story, {i: c.name for i, c in chars.items()}, p.scenes)
        except TypeError:                                     # an older copy of the code
            merge(s, p.story)
    except ImportError:
        pass
    p.output.height = SIZE[1]
    last = k == len(p.scenes) - 1
    s, sc, bk, ranges, found, _, log = production.build_scene(s, chars, lines, p, last)
    problems = list(found)
    items = production.plan_shots(s, sc, bk, ranges, SIZE, p, out, log, problems)
    return p, s, sc, bk, items, lines, problems, log


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--code", default=str(ROOT))
    ap.add_argument("--scenes", default="six:1,anime:1,anime:2")
    ap.add_argument("--stills", action="store_true", help="draw the decisive frames as pictures")
    a = ap.parse_args()
    out, code = Path(a.out).resolve(), Path(a.code).resolve()
    out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("ANIMORA_DATA", str(out / "data"))
    os.environ.setdefault("ANIMORA_MODELS", str(ROOT / "models"))
    sys.path.insert(0, str(code))
    import resource                                                # not on Windows: this is a tool for developers
    import cv2
    import numpy as np
    from animora.engines import render2d, staging
    from animora.engines.skeleton import Dims
    for which in a.scenes.split(","):
        name, k = which.split(":")
        t0 = time.time()
        p, s, sc, bk, items, lines, problems, log = plan(name, int(k), out)
        dims = {c: Dims(sc[c]) for c in bk.actors}
        shown = staging.coverage(items, bk, dims, scene=s, chars=sc, look_name=p.output.look) if "chars" in staging.coverage.__code__.co_varnames else staging.coverage(items, bk, dims)
        planned = time.time() - t0
        rows = [{"shot": i["shot"].id.split("_")[-1], "type": i["shot"].type, "beat": i["shot"].start_beat, "from": i["a"], "to": i["b"], "azimuth": i["shot"].azimuth, "note": i["shot"].note,
                 "camera": sha(np.round(np.c_[i["cam"].eye, i["cam"].look, i["cam"].fov], 5).tobytes())} for i in items]
        facts = {"code": code_of(code), "film": name, "scene": s.id, "scene_number": int(k), "fps": FPS, "size": SIZE, "seed": "from each character's id", "frames": bk.n,
                 "project_sha256": sha((ROOT / "demo" / name / "project.json").read_bytes()), "subtitles_sha256": sha((ROOT / "demo" / name / "film.srt").read_bytes()), "audio": "line lengths from the stored subtitles; no recorded mouth cues",
                 "backend": "Skia, processor", "look": p.output.look, "drawing": {sc[c].name: render2d.hand_of(sc[c].appearance).__name__ if hasattr(render2d, "hand_of") else "draw_character" for c in sc},
                 "machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} cores, Python {platform.python_version()}", "seconds_to_plan": round(planned, 1)}
        t1 = time.time()
        if a.stills:
            want = [(m, f) for m in staging.moments(bk, dims) for f in m.frames if m.what in ("push", "pull", "hug", "give", "chase", "fall", "toss_up")]
            for m, f in want:
                it = next((i for i in items if i["a"] <= f < i["b"]), None)
                if it:
                    img = render2d.paint(s, sc, bk, it["cam"], f, f - it["a"], *SIZE, {}, p.output.look)
                    cv2.imwrite(str(out / f"{name}{k}_{m.what}_{sc[m.who].name}_{f}.png"), img[:, :, ::-1])
            facts["seconds_per_picture"] = round((time.time() - t1) / max(1, len(want)), 3)
        facts["peak_memory_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 if sys.platform != "darwin" else 1024 ** 2))
        (out / f"{name}{k}.json").write_text(json.dumps({**facts, "shots": rows, "actions": shown, "problems_are": "guesses of the plan; actions holds the verdict on the finished cut", "problems": problems, "corrections": log}, indent=1, default=str, ensure_ascii=False), encoding="utf-8")
        print(name, k, f"{bk.n} frames, planned in {planned:.0f} s")
        for x in shown:
            print("  ", x["action"], sc[x["who"]].name, "shown" if x["shown"] else "NOT SHOWN", x.get("seen", ""), x["shots"])
        for q in problems:
            if q["code"] == "action_hidden" and any(x["beat"] == q.get("facts", {}).get("beat") for x in shown):
                continue                                             # one shot's rough guess; the finished cut was measured above
            print("   open:", q["detail"])


if __name__ == "__main__":
    main()
