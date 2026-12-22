"""Makes a real five-second film in each style and inspects it. This is how a computer earns the word 'working'.
python scripts/selftest.py [2d 3d cinematic] [--keep folder]"""
from __future__ import annotations
import argparse, json, shutil, sys, tempfile, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from animora import demo, hardware, production                                   # noqa: E402


class Quiet(production.Control):
    def log(self, text):
        print(f"                {text}", flush=True)


def small(mode: str):
    p = demo.project(mode)
    p.id, p.scenes = f"selftest_{mode}", p.scenes[:1]
    p.scenes[0].beats = p.scenes[0].beats[:2] if mode == "2d" else p.scenes[0].beats[1:2]
    p.output.height, p.output.samples = 360, 4
    p.output.fps = 24
    return p


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("modes", nargs="*", default=["2d", "3d", "cinematic"])
    a.add_argument("--keep")
    arg = a.parse_args()
    m = hardware.machine()
    print(f"{m['system']} {m['version']}, {m['chip']}, {m['memory_gb']} GB memory, graphics: {m['accelerator']}", flush=True)
    rows, bad = [], 0
    for mode in arg.modes:
        root = Path(tempfile.mkdtemp(prefix="animora_"))
        t = time.time()
        try:
            rep = production.produce(small(mode), {c.id: c for c in (demo.ZUZU, demo.GRUMBO)}, root / "p", root / "out", Quiet())
            f = rep["performance"]
            per = f" ({f['seconds_per_frame_3d']} s per frame)" if f.get("seconds_per_frame_3d") else ""
            print(f"     {mode:>9}: {rep['status']}, {rep['duration_s']:.1f} s of film in {time.time() - t:.0f} s{per}, {f['peak_memory_gb']} GB memory, on {f['device']}", flush=True)
            bad += rep["status"] != "passed"
            for e in rep["technical"]["errors"]:
                print("               ", e["where"], e["detail"])
            rows.append({"mode": mode, "status": rep["status"], "performance": f, "bytes": rep["bytes"]})
            if arg.keep:
                Path(arg.keep).mkdir(parents=True, exist_ok=True)
                shutil.copy(root / "out" / "film.mp4", Path(arg.keep) / f"selftest_{mode}.mp4")
        except Exception as e:
            bad += 1
            rows.append({"mode": mode, "status": "failed", "error": str(e)[:600]})
            print(f"     {mode:>9}: failed. {type(e).__name__}: {e}", flush=True)
        finally:
            shutil.rmtree(root, ignore_errors=True)
    if arg.keep:
        (Path(arg.keep) / "selftest.json").write_text(json.dumps({"machine": m, "capabilities": hardware.capabilities(), "results": rows}, indent=1), encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
