"""One scene of an example film as a finished short film with sound, made by one version of the code, so that two versions can be compared.

    python scripts/short.py six:1 --out DIR [--code OLD_COPY] [--height 720]

The scene, cast and words are those of the stored film (demo/NAME/project.json, only read). Scenes count from 0. Needs the voices.
Beside the film: its report, the sound in four separate stems, subtitles, and conditions.json with what it was made from."""
from __future__ import annotations
import argparse, hashlib, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scene")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--code", type=Path, default=ROOT)
    ap.add_argument("--height", type=int, default=720)
    a = ap.parse_args()
    out = a.out.resolve()
    os.environ.setdefault("ANIMORA_MODELS", str(ROOT / "models"))
    os.environ.setdefault("ANIMORA_DATA", str(out / "data"))
    sys.path.insert(0, str(a.code.resolve()))
    from animora import production
    from animora.engines.shots import RENDER_VERSION
    from animora.schemas import Character, Project
    try:
        from animora.story.accidents import merge
    except ImportError:                                            # a version from before that
        merge = None
    name, k = a.scene.split(":")
    raw = (ROOT / "demo" / name / "project.json").read_bytes()
    m = json.loads(raw)
    p, cast = Project.model_validate(m["project"]), {c["id"]: Character.model_validate(c) for c in m.get("cast") or m["characters"]}
    s = p.scenes[int(k)].model_copy(deep=True)
    if merge:
        merge(s, p.story, {i: c.name for i, c in cast.items()}, p.scenes) if "names" in merge.__code__.co_varnames else merge(s, p.story)
    p = p.model_copy(update={"id": f"short_{name}_{k}", "scenes": [s]})
    if hasattr(p.output, "quality"):
        p.output.quality = "custom"
    p.output.height = a.height

    class Tell(production.Control):
        def log(self, text):
            print(f"  {text}", flush=True)
    t = time.time()
    rep = production.produce(p, cast, out, out / "film", Tell())
    code = hashlib.sha256(b"".join(f.read_bytes() for f in sorted((a.code / "animora").rglob("*.py")))).hexdigest()[:16]
    (out / "film" / "conditions.json").write_text(json.dumps({"scene": a.scene, "project_sha256": hashlib.sha256(raw).hexdigest()[:16], "code_sha256": code, "render_version": RENDER_VERSION, "height": a.height,
                                                               "seconds_to_make": round(time.time() - t, 1), "words": [b.text for b in s.beats if b.kind == "line"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(rep["status"], f"{rep['duration_s']:.1f} s of film in {time.time() - t:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
