"""Makes the example films from plain screenplays, through the same path as any user's story: read, design, voice, direct, animate, render, inspect.
Nothing here places a camera or a character by hand.
python scripts/demos.py [anime cartoon3d cinematic six] [--plan] [--height 540] [--samples 8] [--out folder]"""
from __future__ import annotations
import argparse, json, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from animora import production                                                        # noqa: E402
from animora.schemas import Project                                                   # noqa: E402
from animora.story import build, screenplay                                           # noqa: E402

FILMS = {"anime": ("2d", "anime"), "cartoon3d": ("3d", "cartoon"), "cinematic": ("cinematic", "cartoon"), "six": ("2d", "cartoon")}
KEEP = ("film.mp4", "film.srt", "report.json", "timeline.json", "credits.txt", "thumbnail.jpg")


class Tell(production.Control):
    t = 0.0

    def log(self, text):
        print(f"  {text}", flush=True)


def make(name: str) -> tuple[Project, dict]:
    mode, look = FILMS[name]
    d = screenplay.parse((ROOT / "demo" / "stories" / f"{name}.txt").read_text(encoding="utf-8"), [])
    if d.skipped:
        raise SystemExit(f"{name}: not understood: {d.skipped}")
    scenes, cast, _ = build.build(d, [])
    for c in cast:                                                # steady names, so that finished shots are found again after a restart
        old, c.id = c.id, f"demo_{c.name.lower().replace(' ', '_')}"
        text = json.dumps([s.model_dump() for s in scenes]).replace(old, c.id)
        scenes = [type(scenes[0]).model_validate(s) for s in json.loads(text)]
    p = Project(id=f"film_{name}", title=d.title, mode=mode, story=d.text, scenes=scenes, characters=[c.id for c in cast])
    p.output.look = look
    return p, {c.id: c for c in cast}


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("films", nargs="*", default=list(FILMS))
    a.add_argument("--plan", action="store_true", help="only animate and check, without pictures")
    a.add_argument("--height", type=int)
    a.add_argument("--samples", type=int)
    a.add_argument("--out", type=Path, default=ROOT / "work" / "demos")
    o, bad = a.parse_args(), 0
    for name in o.films:
        saved = o.out / name / "made.json"
        if saved.exists():
            m = json.loads(saved.read_text(encoding="utf-8"))
            from animora.schemas import Character
            p, cast = Project.model_validate(m["project"]), {c["id"]: Character.model_validate(c) for c in m["cast"]}
        else:
            p, cast = make(name)
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_text(json.dumps({"project": p.model_dump(), "cast": [c.model_dump() for c in cast.values()]}, ensure_ascii=False), encoding="utf-8")
        p.output.quality = "custom" if o.height or o.samples else "high"
        p.output.height, p.output.samples = o.height or 1080, o.samples or 16
        t, fixes, problems, mx = time.time(), [], [], {"motion": {}}
        print(name, flush=True)
        if o.plan:
            built, _, total, _ = production.prepare(p.model_copy(deep=True), cast, o.out / name, Tell(), fixes, problems, mx, draft=True)
            print(f"  {total:.1f} s, {sum(len(s['items']) for s in built)} shots, planned in {time.time() - t:.0f} s")
            for f in fixes:
                print("  change:", f["problem"], "->", f["action"], "" if f.get("solved", True) else "(NOT SOLVED)")
            for q in problems:
                print("  open:", q["level"], q["detail"])
            continue
        rep = production.produce(p, cast, o.out / name, o.out / name / "film", Tell())
        print(f"  {rep['status']}, {rep['duration_s']:.1f} s of film in {time.time() - t:.0f} s", flush=True)
        bad += rep["status"] != "passed"
        shutil.copy(saved, o.out / name / "film" / "project.json")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
