"""Writes docs/BENCHMARKS.md from the reports of the example films in demo/. Run it after rendering them again."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = {"2d": "2D Cartoon", "3d": "3D Cartoon", "cinematic": "Cinematic"}
FILMS = {"six": "Six animals, 2D Cartoon", "anime": "Anime", "cartoon3d": "3D Cartoon", "cinematic_film": "Cinematic"}


def load(names):
    return {m: json.loads((ROOT / "demo" / m / "report.json").read_text(encoding="utf-8")) for m in names if (ROOT / "demo" / m / "report.json").exists()}


reps, films = load(NAMES), load(FILMS)
for m, r in [*reps.items(), *films.items()]:        # a film put together again from finished pictures keeps the cost of making those pictures
    first = ROOT / "demo" / m / "first_render.json"
    if first.exists():
        r["performance"] = json.loads(first.read_text(encoding="utf-8"))


def motion(r, key, best=max):
    return best(v[key] for s in r["technical"]["motion"].values() for v in s.values() if key in v)


def shots(r, key):
    return [s[key] for s in r["technical"]["shots"].values() if key in s]


ROWS = [
    ("Result of all checks", lambda r: r["status"]),
    ("Length", lambda r: f"{r['duration_s']:.1f} s"),
    ("Native picture size", lambda r: "{} x {}, {} fps".format(*r["native_resolution"], r["fps"])),
    ("Shots", lambda r: len(r["technical"]["shots"])),
    ("**Visual**: errors / warnings", lambda r: f"{len(r['technical']['errors'])} / {len(r['technical']['warnings'])}"),
    ("Flicker, highest shot (0 = none)", lambda r: max(shots(r, "flicker_p95"))),
    ("Longest frozen picture", lambda r: f"{max(shots(r, 'longest_still_s')):.1f} s"),
    ("**Consistency**: largest colour drift of a character", lambda r: f"{max(v):.0f} degrees (scene light included)" if (v := [x for d in shots(r, 'hue_shift_deg') for x in d.values()]) else "not measurable: grey, black or white fur has no hue"),
    ("**Movement**: largest foot slide", lambda r: f"{motion(r, 'max_foot_slide_mm'):.0f} mm"),
    ("**Interaction**: hand to object, largest gap", lambda r: f"{motion(r, 'max_reach_error_mm'):.0f} mm"),
    ("**Lip sync**: lines timed from speech sounds", lambda r: "{} of {}".format(sum(v["engine"] == "phoneme-timings" for v in r["technical"]["speech"].values()), len(r["technical"]["speech"]))),
    ("**Sound**: loudness, peak", lambda r: f"{r['technical']['audio']['loudness_lufs']:.1f} LUFS, {r['technical']['audio']['peak_dbfs']:.1f} dBFS"),
    ("Voice above music and effects", lambda r: f"{r['technical']['audio']['voice_over_bed_db']:.0f} dB"),
    ("Automatic corrections", lambda r: r["correction_count"]),
    ("**Render time**, whole film", lambda r: f"{r['performance']['total_s'] / 60:.1f} min" + (f" (last run only: {n} shots were drawn before)" if (n := r["performance"].get("shots_from_cache", 0)) else "")),
    ("Per 3D frame", lambda r: f"{r['performance']['seconds_per_frame_3d']} s" if r["performance"].get("seconds_per_frame_3d") else "-"),
    ("**Peak memory**", lambda r: f"{r['performance']['peak_memory_gb']} GB"),
    ("Rendered on", lambda r: r["performance"]["device"]),
    ("**Licences**: commercial use", lambda r: "nothing blocks it" if r["licences"]["commercial_ready"] else "blocked"),
]
MORE = [("Film", lambda r: r["film"]), *ROWS[:-1], ("Craft score (indicators, not taste)", lambda r: r["readiness"]["craft_score"]), ("Weak points it found itself", lambda r: ", ".join(r["readiness"]["weak_points"]) or "-"), ROWS[-1]]


def table(names, found, rows):
    return ["| | " + " | ".join(names[m] for m in found) + " |", "|---" * (len(found) + 1) + "|"] + [f"| {n} | " + " | ".join(str(f(r)) for r in found.values()) + " |" for n, f in rows]


TAIL = (ROOT / "docs" / "benchmarks_notes.txt").read_text(encoding="utf-8")
text = ["# Benchmarks", "", "Every number was measured by the studio itself, while it made these films. The films are in `demo/`.", "",
        "## New stories, about one minute each", "", *table(FILMS, films, MORE), "", "## *The Last Mango* in each style", "", *table(NAMES, reps, ROWS), "", TAIL]
(ROOT / "docs" / "BENCHMARKS.md").write_text("\n".join(text), encoding="utf-8")
print("\n".join(text[:-1]))
