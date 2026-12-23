"""Lip-sync test on finished files: short lines are voiced, animated, encoded, decoded again, and the drawn mouth is compared with the sound.

    python scripts/lips.py --out DIR [--langs en,hi,kn]

Each language is tested twice: with the speech sounds of the voice model, and with the same audio treated like a recording that somebody uploaded
(no speech sounds known). "Loud and open" counts frames where the dark of the mouth is seen; "ee", "s" and "f" show teeth and rightly do not count. A real person's recording is not part of this test and the report says so. Needs the voices.
"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from acting2d import plain  # noqa: E402  (a bare studio floor: only the faces matter here)

os.environ.setdefault("ANIMORA_MODELS", str(ROOT / "models"))
FPS, N = 24, 320
SAID = {"en": {"closed lips": "Mama, bring my big map.", "fast vowels": "I owe you a yo-yo, Aya.", "pause": "Wait... now go."},
        "hi": {"closed lips": "मम्मी, मेरा बड़ा पपीता।", "fast vowels": "आओ, आइए, ये आई।", "pause": "रुको... अब जाओ।"},
        "kn": {"closed lips": "ಅಮ್ಮ, ಬೆಲ್ಲ ಮತ್ತು ಮಾವು ಬೇಕು.", "fast vowels": "ಆಯಿತು, ಓಯ್, ಆ ಆಯಿ.", "pause": "ನಿಲ್ಲು... ಈಗ ಹೋಗು."}}


def one(lang: str, how: str, out: Path) -> dict:
    import cv2
    import numpy as np
    from animora import config, production
    from animora.audio import dsp, lipsync, voice
    from animora.engines import performance, render2d
    from animora.engines.backdrop2d import Page
    from animora.engines.camera import Camera
    from animora.engines.skeleton import J, Dims
    from animora.schemas import Beat, Output, Project, Scene
    from animora.story.build import design
    plain(render2d)
    lion, cat = design("Lion", 0, [], "lion"), design("Cat", 1, [], "cat")
    chars = {c.id: c for c in (lion, cat)}
    lion.voice.pause = 0
    beats = [Beat(kind="pause", duration=.4)]
    for q, (kind, text) in enumerate(SAID[lang].items()):
        beats += [Beat(id=f"{lang}{q}", kind="line", character=lion.id, text=text, translations={lang: text}), Beat(kind="pause", duration=.35)]
    s = Scene(marks={lion.id: (-.6, 0), cat.id: (.7, 0)}, beats=beats)
    p = Project(title="Lips", scenes=[s], characters=list(chars), output=Output(language=lang))
    folder = out / f"{lang}_{how}"
    folder.mkdir(parents=True, exist_ok=True)
    if how == "voice":
        lines = production.record_lines(p, chars, folder, folder)
    else:                                                          # the same sound, but nothing is known about it
        lines = {}
        for bid, wav in voice.synthesise([b for b in beats if b.kind == "line"], chars, lang, folder / "made", folder).items():
            shutil.copy(wav, folder / f"{bid}.wav")
            x, c = dsp.read(folder / f"{bid}.wav"), lipsync.cues_for(folder / f"{bid}.wav", next(b.text for b in beats if b.id == bid), lang)
            lines[bid] = {"dur": len(x) / dsp.SR, "wav": folder / f"{bid}.wav", "env": dsp.envelope(x).tolist(), "cues": c["cues"], "lips": {k: v for k, v in c.items() if k != "cues"}, "text": ""}
    bk = performance.bake(s, chars, lines, FPS)
    # two close-ups side by side: the speaker on the left, the listener on the right, each seen a little from the side
    views = {}
    for c, ch in chars.items():
        a, r = bk.actors[c], Dims(ch).head
        head, turn = a.joints[:, J["head"]].mean(axis=0) - [0, 0, .25 * r], float(np.median(a.head[:, 0])) + .45
        d = 2.2 * r / np.tan(np.radians(12))
        views[c] = Camera(np.tile(head + d * np.array([np.cos(turn), np.sin(turn), 0]), (bk.n, 1)), np.tile(head, (bk.n, 1)), np.full(bk.n, 24.0), np.full(bk.n, d), 0.0, 1.0)
    alone = {c: replace(bk, actors={c: bk.actors[c]}) for c in chars}
    silent = folder / "silent.mp4"
    enc, static = render2d.encoder(silent, 2 * N, N, FPS), {c: {} for c in chars}
    show = lambda c, i: render2d.paint(s, {c: chars[c]}, alone[c], views[c], i, i, N, N, static[c], "cartoon")[:, :, :3]
    for i in range(bk.n):
        listener = show(cat.id, i) if i % 3 == 0 else listener         # the silent face is drawn on threes, the speaking one on every frame
        enc.stdin.write(np.hstack([show(lion.id, i), listener]).tobytes())
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("the picture could not be encoded")
    y = np.zeros((int(bk.n / FPS * dsp.SR) + 1, 2), np.float32)
    timed = [t for t in bk.timed if t.beat.kind == "line"]
    for t in timed:
        v, i0 = np.asarray(dsp.read(lines[t.beat.id]["wav"]), np.float32), int(t.t0 * dsp.SR)
        y[i0:i0 + len(v)] += v[: len(y) - i0, None]
    dsp.write(folder / "mix.wav", y)
    film = folder / "film.mp4"
    subprocess.run([config.settings.ffmpeg, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(folder / "mix.wav"), "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(film)], check=True)
    # from here on only the finished file is looked at
    subprocess.run([config.settings.ffmpeg, "-y", "-loglevel", "error", "-i", str(film), "-ac", "1", "-ar", str(dsp.SR), str(folder / "heard.wav")], check=True)
    heard = dsp.read(folder / "heard.wav")
    a, b = dsp.envelope(heard), dsp.envelope(y.mean(axis=1))
    n = min(len(a), len(b))
    lag = max(range(-20, 21), key=lambda k: float(np.dot(np.roll(a[:n], -k), b[:n])))
    v, seen = cv2.VideoCapture(str(film)), {c: [] for c in chars}
    f = 0
    while True:
        ok, img = v.read()
        if not ok:
            break
        img = img[:, :, ::-1].astype(int)
        i = min(f, bk.n - 1)
        for side, c in enumerate(chars):
            q, r = Page(views[c], i, N, N).at(*bk.actors[c].joints[i, J["head"]]), N / 4.4
            x0, y0 = int(q[0]), int(q[1])
            half = img[:, side * N:(side + 1) * N]
            box = half[max(0, y0 - int(.2 * r)):y0 + int(1.6 * r), max(0, int(x0 - 1.7 * r)):int(x0 + 1.7 * r)]
            near = [np.abs(box - np.array(k)).max(axis=2) < 40 for k in ((90, 22, 38), (232, 99, 111))]            # inside of the mouth, tongue
            seen[c].append(float(((near[0] | near[1]) & (box[:, :, 2] > box[:, :, 1] + 5)).sum()) / r ** 2)      # noses and manes are brown: less blue than green
        f += 1
    seen = {c: np.array(m) for c, m in seen.items()}
    top = np.percentile(seen[lion.id], 97)
    result = {"language": lang, "cues": "speech sounds of the voice" if how == "voice" else "as an uploaded recording", "sound_starts_late_by_ms": lag * 10, "loudness_and_mouth_agree": agree(seen[lion.id], b), "frames": f, "frames_expected": bk.n, "lines": {}}
    for t, kind in zip(timed, SAID[lang]):
        L, m = lines[t.beat.id], seen[lion.id] / max(top, 1e-6)
        k0, k1 = int(t.t0 * FPS), int((t.t0 + L["dur"]) * FPS)
        truth = L["cues"] if how == "voice" else lipsync.cues_for(next(iter((folder.parent / f"{lang}_voice").glob(f"{t.beat.id}*.phonemes.json"))).with_suffix("").with_suffix(".wav"), "", lang)["cues"]
        shut = [(x, z) for x, z, w in truth if w == "A"]
        hit = sum(bool(m[max(0, int((t.t0 + x) * FPS) - 2):int((t.t0 + z) * FPS) + 2].min() < .12) for x, z in shut)
        loud = np.array([L["env"][min(len(L["env"]) - 1, int((k / FPS - t.t0) * 100))] if k / FPS >= t.t0 else 0 for k in range(k0, k1)])
        soft = np.array([max([0, *L["env"][max(0, int((k / FPS - t.t0) * 100) - 12):int((k / FPS - t.t0) * 100) + 12]]) for k in range(k0, k1)])
        quiet = soft < .05
        result["lines"][kind] = {"text": SAID[lang][kind], "seconds": round(L["dur"], 2), "source": L["lips"]["source"], "confidence": L["lips"]["confidence"], "m_b_p_closed": f"{hit} of {len(shut)}",
                                 "opens_and_closes": int(np.sum(np.abs(np.diff((m[k0:k1] > .25).astype(int)))) // 2), "mouth_shut_in_silence": f"{int((m[k0:k1][quiet] < .12).sum())} of {int(quiet.sum())} frames",
                                 "listener_mouth_moves": bool(np.ptp(seen[cat.id][k0:k1]) > .05), "loud_frames": int((loud > .3).sum()), "loud_with_dark_of_mouth_seen": int(((m[k0:k1] > .1) & (loud > .3)).sum())}
    for x in ("silent.mp4", "heard.wav", "mix.wav"):
        (folder / x).unlink()
    return result


def agree(mouth, loud) -> dict:
    """Best match between how open the drawn mouth is and how loud the finished sound is, and at which shift. The mouth should lead by a frame or so, never lag."""
    import numpy as np
    k = np.minimum(len(loud) - 1, (np.arange(len(mouth)) / FPS * 100).astype(int))
    e = np.convolve(loud, np.ones(5) / 5, "same")[k]
    c = {q: float(np.corrcoef(mouth[6:-6], np.roll(e, q)[6:-6])[0, 1]) for q in range(-5, 6)}
    best = max(c, key=c.get)
    return {"correlation": round(c[best], 2), "mouth_leads_by_frames": -best}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--langs", default="en,hi,kn")
    args = ap.parse_args()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {"not_tested": ["a real person's recording: none is available with permission"], "results": []}
    from animora.audio import voice
    ready = []
    for lang in args.langs.split(","):
        ok, why = voice.available(lang)
        if not ok:
            report["not_tested"].append(f"{lang}: {why}")
            continue
        ready.append(lang)
    with ProcessPoolExecutor(min(4, os.cpu_count() or 2)) as pool:                           # voices first: the second test uses the sounds of the first as its truth
        for how in ("voice", "recording"):
            report["results"] += pool.map(one, ready, [how] * len(ready), [out] * len(ready))
    (out / "lips.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in report["results"]:
        print(r["language"], r["cues"], "| sound offset", r["sound_starts_late_by_ms"], "ms |", r["loudness_and_mouth_agree"], "| frames", r["frames"], "/", r["frames_expected"])
        for k, v in r["lines"].items():
            print(f"   {k:12} {v['source'][:42]:42} sure {v['confidence']:.2f} | closed {v['m_b_p_closed']:8} | silence {v['mouth_shut_in_silence']:16} | loud and open {v['loud_with_dark_of_mouth_seen']}/{v['loud_frames']} | listener moves: {v['listener_mouth_moves']}")
    print("Not tested:", "; ".join(report["not_tested"]))


if __name__ == "__main__":
    main()
