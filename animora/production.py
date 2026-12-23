"""Production controller: runs every stage of a film, inspects the result, repairs what it can and reports the rest."""
from __future__ import annotations
import json, threading, time
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import psutil
from . import hardware, licences, quality
from .audio import dsp, lipsync, mixer, voice
from .config import settings
from .engines import camera, correct, critic, director, edit, qa, shots as shotlib, staging
from .engines.shots import Cancelled
from .engines.skeleton import Dims
from .schemas import Beat, Character, Project

LAUGHS = {"en": "Ha ha ha ha! Hee hee!", "hi": "हा हा हा हा!", "kn": "ಹಾ ಹಾ ಹಾ ಹಾ!"}
GASPS = {"en": "Oh!", "hi": "ओह!", "kn": "ಅಯ್ಯೋ!"}


class ProductionError(RuntimeError):
    """A problem the user can act on; the message is shown as it is."""


class Control:
    """Progress, cancellation and logging for one job. The queue passes its own subclass."""
    def __init__(self):
        self.lines: list[str] = []

    def log(self, text: str) -> None:
        self.lines.append(text)

    def stage(self, name: str, fraction: float) -> None: ...

    def frames(self, item: dict, fraction: float) -> None: ...

    def cancelled(self) -> bool:
        return False


class Memory(threading.Thread):
    """Samples the memory of this process and every engine it started."""
    def __init__(self):
        super().__init__(daemon=True)
        self.peak, self.halt = 0, threading.Event()

    def run(self):
        me = psutil.Process()
        while not self.halt.wait(.5):
            total = 0
            for p in [me, *me.children(recursive=True)]:
                try:
                    total += p.memory_info().rss
                except psutil.Error:
                    pass
            self.peak = max(self.peak, total)


def guess_line(b: Beat) -> dict:
    """Stand-in timing for a line that has no voice yet. Used for the storyboard only, never for a film."""
    d = .35 + len(b.text) / 14
    n = max(1, int(d / .16))
    return {"dur": d, "wav": None, "env": [.6] * int(d * 100), "cues": [(i * .16, i * .16 + .16, "CBDX"[i % 4]) for i in range(n)], "lips": {"engine": "none", "score": 0, "closures": 0}, "text": b.text}


def draft_lines(p: Project, chars, folder: Path) -> dict[str, dict]:
    try:
        return record_lines(p, chars, folder / "voice", folder)
    except voice.VoiceError:
        return {b.id: guess_line(b) for s in p.scenes for b in s.beats if b.kind == "line"}


def record_lines(p: Project, chars, out: Path, project_dir: Path) -> dict[str, dict]:
    """Voices plus mouth shapes for every line in the film's language."""
    beats = [b for s in p.scenes for b in s.beats if b.kind == "line"]
    lang, lines = p.output.language, {}
    for bid, wav in voice.synthesise(beats, chars, lang, out, project_dir).items():
        b = next(x for x in beats if x.id == bid)
        x = dsp.read(wav)
        lips = lipsync.cues_for(wav, voice.line_text(b, lang) or b.text, lang)
        pause = chars[b.character].voice.pause
        lines[bid] = {"dur": len(x) / dsp.SR + pause * .5, "wav": wav, "env": dsp.envelope(x).tolist(), "cues": lips["cues"], "lips": {k: v for k, v in lips.items() if k != "cues"}, "text": voice.line_text(b, lang) or b.text}
    return lines


def record_reactions(p: Project, chars, out: Path, project_dir: Path) -> dict[str, Path]:
    """Laughs and gasps in each character's own voice."""
    lang = p.output.language
    if not voice.available(lang)[0]:
        return {}
    fake = [Beat(id=b.id, kind="line", character=b.character, text=t[lang], translations={lang: t[lang]}, emotion=e)
            for s in p.scenes for b in s.beats if b.kind == "action" and b.character in chars
            for v, t, e in (("laugh", LAUGHS, "laughing"), ("gasp", GASPS, "surprised")) if b.verb == v]
    return voice.synthesise(fake, chars, lang, out, project_dir) if fake else {}


def build_scene(scene, chars, lines, p: Project, last: bool = False, stop=lambda: False):
    """Animation and shots for one scene. Motion faults are corrected by changing the plan, before anything is rendered."""
    cast = {b.character for b in scene.beats if b.character} | set(scene.marks)
    sc = {c: chars[c] for c in chars if c in cast} or chars
    director.give_reasons(scene)
    scene.plan = director.plan_scene(scene, sc, last)
    scene, bk, found, m, log = correct.settle(scene, sc, lines, p.output.fps, p.output.physics, stop=stop)
    known = {b.id for b in scene.beats}
    scene.shots = [x for x in scene.shots if x.start_beat in known]
    if not scene.shots:
        scene.shots = director.direct(scene, sc, p.mode)
    else:
        order = [b.id for b in scene.beats]
        first = min(scene.shots, key=lambda x: (order.index(x.start_beat), x.at))
        first.start_beat, first.at = order[0], 0       # a beat was added or removed at the beginning: the user's first shot still opens the scene
        scene._hand_framed = True                      # from here on these shots are measured, never changed
    cut = lambda s, b: director.shot_ranges(s, b.timed, b.n, p.output.fps)
    scene, bk, found, m, moved = correct.restage(scene, sc, lines, bk, found, m, p.output.fps, p.output.size[0] / p.output.size[1], p.output.physics, cut, stop=stop)
    return scene, sc, bk, cut(scene, bk), found, m, log + moved


def mix_audio(p: Project, built: list[dict], total: float, reactions, stems: Path, corrections: list, ctl) -> tuple[np.ndarray, dict, list]:
    prof = mixer.PROFILES[p.mode]
    tr, events, action = mixer.Tracks(total), [], []
    for s in built:
        t0 = s["t0"]
        for x in s["bake"].timed:
            b = x.beat
            if b.kind == "line":
                tr.add("dialogue", dsp.read(s["lines"][b.id]["wav"]), t0 + x.t0, 1.0, 0, b.id)
            elif b.id in reactions:
                tr.add("vocal", dsp.read(reactions[b.id]), t0 + x.t0 + .06, .8, 0, b.verb)
        mixer.cue_events(tr, s["bake"], s["scene"], t0, prof, s["chars"], {})
        mixer.scene_ambience(tr, s["scene"], t0, s["bake"].n / s["bake"].fps, prof)
        events += [(t0 + e["t"], e["kind"]) for e in s["bake"].events]
        heat = dict(zip((b.id for b in s["scene"].beats), s["scene"].plan.tension))
        action.append({"t0": t0, "t1": t0 + s["bake"].n / s["bake"].fps, "music": s["scene"].plan.music, "tension": [(t0 + x.t0, t0 + x.t1 + .3, .30 + .70 * heat.get(x.beat.id, .3)) for x in s["bake"].timed]})
    mixer.score(tr, p.output.music, total, action, p.title)
    mixer.hush(tr, [(s["t0"] + x.t0, s["t0"] + x.t1) for s in built for x in s["bake"].timed if x.beat.kind == "line" and x.beat.emotion == "sad"])
    for k, g in p.output.mix.model_dump().items():
        tr.t[k] *= g
    depth, target = 11.0, -16.0
    for k in range(settings.max_retries + 1):
        y, levels = mixer.mixdown(tr, prof, depth, target)
        found = qa.check_mix(levels, tr.cues, events, p.output.fps)
        fixes = {i["fix"] for i in found} & {"quieter", "duck_more"}
        if not fixes or k == settings.max_retries:
            break
        if "duck_more" in fixes:
            depth += 5
        if "quieter" in fixes:
            target -= 1
        corrections.append({"where": "mix", "problem": ", ".join(i["code"] for i in found if i["fix"] in fixes), "action": f"ducking {depth:g} dB, target {target:g} LUFS", "attempt": k + 1})
        ctl.log("Rebalanced the sound mix")
    mixer.write_stems(tr, stems)
    (stems.parent / "timeline.json").write_text(json.dumps({"total": round(total, 3), "cues": tr.cues}, ensure_ascii=False), encoding="utf-8")
    levels["ducking_db"] = depth
    return y, levels, found


def plan_shots(scene, sc, bk, ranges, size, p: Project, cache: Path, corrections, problems) -> list[dict]:
    """Camera moves for each shot, checked before a single frame is rendered."""
    items, ov = [], edit.overlap_frames(p.output.fps)
    opts = {"look": p.output.look} if p.mode == "2d" else {"samples": p.output.samples, "renderer": p.output.renderer, **({"mood": scene.plan.emotion} if p.mode == "cinematic" else {})}
    for k, (sh, a, b) in enumerate(ranges):
        if k and sh.transition != "cut" and a - items[-1]["a"] > ov * 2:
            a -= ov                                   # starts early, so the two pictures can overlap
        sh, cam, bad, change = correct.frame(sh, bk, sc, a, b, size[0] / size[1], scene._hand_framed)
        if bad and not scene._hand_framed and items and sh.at and items[-1]["shot"].start_beat == sh.start_beat:      # no angle works: stay on the shot before instead of cutting here
            prev = items[-1]
            keep, cam2, bad2, _ = correct.frame(prev["shot"], bk, sc, prev["a"], b, size[0] / size[1])
            if correct.cost(bad2) < correct.cost(bad):             # the longer shot was checked for the same action, so nothing is lost silently
                corrections.append({"where": sh.id, "problem": bad[0]["detail"], "action": f"left shot {sh.id} out and held {prev['shot'].id} before it", "attempt": 1, "solved": not bad2, "dropped_shot": sh.id})
                items.pop()
                sh, a, cam, bad, change = keep, prev["a"], cam2, bad2, None
        if change:
            corrections.append(change)
        items.append({"shot": sh, "a": a, "b": b, "cam": cam, "bad": bad})
    if not scene._hand_framed:
        items, log = correct.cut_in(items, bk, sc, size[0] / size[1], p.output.fps)
        corrections += log
    for k, it in enumerate(items):
        problems += it.pop("bad", [])
        sh, key = it["shot"], shotlib.shot_key(scene, sc, bk, it["cam"], it["a"], it["b"], p.mode, size, opts)
        it.update(key=key, clip=cache / f"{key}.mp4", frames=cache / key, opts=dict(opts), cut=not k or sh.transition == "cut" or it["b"] - it["a"] <= ov)
    return items


def look_again(s, sc, bk, items, t0: float, p: Project, metrics, problems) -> None:
    """Asks of the finished cut whether every phase of every action is seen, and turns each one that is not into a note with a time, a shot and a reason."""
    fps, dims = p.output.fps, {c: Dims(sc[c]) for c in bk.actors}
    exact = {"scene": s, "chars": sc, "look_name": p.output.look} if p.mode == "2d" else {}      # Blender's bodies are not drawn by the 2D renderer: rough shapes there, and the report says so
    shown = staging.coverage(items, bk, dims, own=s._hand_framed, **exact)
    for x in shown:
        for ph in x["phases"]:
            ph["seconds"] = round(t0 + ph.get("worst", {}).get("frame", ph["frames"][0]) / fps, 2)
            ph["shot"] = ph.get("worst", {}).get("shot") or next(iter(ph["shots"]), None)
        x["name"] = sc[x["who"]].name
    metrics.setdefault("actions", {})[s.id] = shown
    metrics.setdefault("not_measured", []).extend({"scene": s.id, **q} for q in staging.unsupported(bk))
    told = {x["beat"] for x in shown}
    problems[:] = [q for q in problems if not (q["code"] == "action_hidden" and q.get("facts", {}).get("beat") in told)]      # the plan's rough guess gives way to the verdict on the finished cut
    for x in shown:
        for ph in x["phases"]:
            if ph["must"] and not ph["shown"]:
                problems.append(qa.issue("action_not_shown", "warning", ph["shot"] or s.id, f"{x['name']}'s {x['action'].replace('_', ' ')} is in the script but its {ph['phase']} cannot be seen: {staging.tell([ph])}", beat=x["beat"], phase=ph["phase"], t=ph["seconds"]))


def render_scene(s: dict, items, size, p: Project, work: Path, corrections, problems, metrics, ctl, engine_info) -> None:
    """Render, inspect, repair only what is damaged, inspect again."""
    todo = list(items)
    for att in range(settings.max_retries + 1):
        fresh = [i for i in todo if not i["clip"].exists()]
        if p.mode == "2d":
            shotlib.render_2d(fresh, s["scene"], s["chars"], s["bake"], size, work / s["scene"].id, ctl)
        elif fresh:
            opts = fresh[0]["opts"]
            info = shotlib.render_3d(fresh, s["scene"], s["chars"], s["bake"], size, p.mode, opts, work / s["scene"].id, ctl)
            engine_info.append(info)
            for it in fresh:
                shotlib.finish_3d(it, size, p.output.fps, p.mode)
        again = []
        for it in todo:
            ctl.frames(it, 1)
            found, m = qa.check_frames(it["shot"], it["clip"], it["cam"], s["bake"], it["a"], it["b"], s["chars"], size, it["b"] - it["a"], still_ok=False)
            before = metrics.get(it["shot"].id, {}).get("flicker_p95")
            metrics[it["shot"].id] = {**m, "attempts": att + 1}
            if att and before and m.get("flicker_p95", 0) > .9 * before:                # more light samples changed nothing, so it is no noise: do not try the same again
                found = [{**f, "fix": "flag"} if f["fix"] == "more_samples" else f for f in found]
            fixable = [f for f in found if f["fix"] != "flag"]
            if fixable and att < settings.max_retries:
                only = [k for f in fixable if isinstance(f["fix"], dict) for k in f["fix"]["frames"]]
                if any(f["fix"] == "more_samples" for f in fixable):
                    only = None
                    if p.mode != "2d":
                        it["opts"]["samples"] *= 2
                    elif it["opts"].get("look") == "anime":     # drawing the same thing again would flicker again
                        it["opts"]["look"] = "anime-soft"
                    else:
                        problems += [{**f, "fix": "flag"} for f in found]
                        continue
                shotlib.drop_frames(it, only if only and all(isinstance(f["fix"], dict) for f in fixable) else None)
                for f in fixable:
                    what = "re-rendered the damaged frames" if isinstance(f["fix"], dict) else "re-rendered the shot" if f["fix"] != "more_samples" else "doubled the light samples" if p.mode != "2d" else "drew calmer speed lines"
                    corrections.append({"where": it["shot"].id, "problem": f"{f['code']}: {f['detail']}", "action": what, "attempt": att + 1})
                again.append(it)
                ctl.log(f"Repairing {it['shot'].id}: {fixable[0]['detail']}")
            else:
                for f in found:
                    problems.append({**f, "fix": "flag"})
        todo = again
        if not todo:
            return


def assemble(built: list[dict], p: Project, work: Path) -> tuple[list[Path], list[str], list[float]]:
    """Straight cuts are joined without re-encoding; dissolves are left for the final pass."""
    fps, groups = p.output.fps, []
    for s in built:
        for k, it in enumerate(s["items"]):
            join = "cut" if (k == 0 and s is built[0]) else (s["join"] if k == 0 else "cut" if it["cut"] else it["shot"].transition)
            if join == "cut" and groups:
                groups[-1][1].append(it)
            else:
                groups.append((join, [it]))
    parts, joins, durs = [], [], []
    for n, (join, its) in enumerate(groups):
        out = work / f"part{n}.mp4"
        edit.concat([i["clip"] for i in its], out)
        parts.append(out)
        joins.append(join)
        durs.append(sum(i["b"] - i["a"] for i in its) / fps)
    return parts, joins, durs


def prepare(p: Project, chars, folder: Path, ctl, corrections, problems, metrics, draft: bool = False) -> tuple[list[dict], dict, float, list]:
    """Everything that happens before rendering: voices, lip sync, animation, cameras."""
    lang, fps = p.output.language, p.output.fps
    if not p.scenes or not any(s.beats for s in p.scenes):
        raise ProductionError("This film has no scenes yet. Add a story first.")
    missing = [c for c in p.characters if c not in chars]
    if missing:
        raise ProductionError(f"These characters no longer exist: {', '.join(missing)}")
    ctl.stage("Recording voices", 0)
    try:
        lines = draft_lines(p, chars, folder) if draft else record_lines(p, chars, folder / "voice", folder)
        reactions = {} if draft else record_reactions(p, chars, folder / "voice", folder)
    except voice.VoiceError as e:
        raise ProductionError(str(e)) from e
    if ctl.cancelled():
        raise Cancelled()
    ctl.stage("Animating the characters", 0)
    built, t0, ov = [], 0.0, edit.overlap_frames(fps) / fps
    cache = folder / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    todo = [x for x in p.scenes if x.beats]
    for i, s in enumerate(todo):
        s, sc, bk, ranges, found, m, log = build_scene(s, chars, lines, p, s is todo[-1], ctl.cancelled)
        if ctl.cancelled():
            raise Cancelled()
        corrections += log
        join = "cut" if not i else ranges[0][0].transition
        if join != "cut":
            t0 -= ov
        problems += qa.check_script(s, lines, lang)
        problems += found
        metrics["motion"][s.id] = m
        items = plan_shots(s, sc, bk, ranges, p.output.size, p, cache, corrections, problems)
        if not draft:
            look_again(s, sc, bk, items, t0, p, metrics, problems)
        built.append({"scene": s, "chars": sc, "bake": bk, "lines": lines, "t0": t0, "join": join, "items": items})
        t0 += bk.n / fps
        ctl.stage("Animating the characters", (i + 1) / len(p.scenes))
    return built, lines, t0, reactions


def produce(p: Project, chars: dict[str, Character], folder: Path, out: Path, ctl: Control | None = None, force: set[str] = frozenset()) -> dict:
    """Makes the film. Raises ProductionError, Cancelled or an engine error; everything finished so far stays cached."""
    ctl = ctl or Control()
    p = p.model_copy(deep=True)
    p.output = quality.apply(p.output, p.mode)
    rights = licences.film_report(p, chars)
    if p.output.commercial and rights["blockers"]:
        raise ProductionError("Commercial export is blocked. " + " ".join(f"{b}." for b in rights["blockers"]))
    bad = hardware.preflight(p.mode)
    if bad:
        raise ProductionError(" ".join(bad))
    mem = Memory()
    mem.start()
    times, clock = {}, time.time()
    corrections, problems, metrics, engine_info = [], [], {"motion": {}, "shots": {}}, []

    def lap(name):
        nonlocal clock
        times[name], clock = round(time.time() - clock, 1), time.time()
    try:
        built, lines, total, reactions = prepare(p, chars, folder, ctl, corrections, problems, metrics)
        lap("voice_and_animation_s")
        work = folder / "work"
        work.mkdir(exist_ok=True)
        size = p.output.size
        for s in built:
            for it in s["items"]:
                if it["shot"].id in force:
                    shotlib.drop_frames(it, None)
        n_all = sum(i["b"] - i["a"] for s in built for i in s["items"])
        ctl.total = n_all
        cached = sum(i["clip"].exists() for s in built for i in s["items"])
        ctl.stage("Rendering", 0)
        for s in built:
            render_scene(s, s["items"], size, p, work, corrections, problems, metrics["shots"], ctl, engine_info)
        lap("render_and_inspect_s")
        ctl.stage("Mixing sound", 0)
        out.mkdir(parents=True, exist_ok=True)
        y, levels, found = mix_audio(p, built, total, reactions, out / "stems", corrections, ctl)
        problems += found
        dsp.write(work / "mix.wav", y)
        lap("sound_s")
        ctl.stage("Editing", 0)
        srt = None
        if p.output.subtitles != "off":
            srt = out / "film.srt"
            subs = [(s["t0"] + x.t0, s["t0"] + x.t1, lines[x.beat.id]["text"]) for s in built for x in s["bake"].timed if x.beat.kind == "line"]
            edit.subtitles(subs, srt)
        parts, joins, durs = assemble(built, p, work)
        film = out / "film.mp4"
        edit.final(parts, joins, durs, work / "mix.wav", film, p.mode, p.output.fps, srt, p.output.subtitles == "burned", quality.crf(p.output))
        best = max((i for s in built for i in s["items"]), key=lambda i: (i["shot"].type in ("two_shot", "medium"), i["b"] - i["a"]))
        t_best = next(s["t0"] for s in built if best in s["items"]) + (best["a"] + best["b"]) / 2 / p.output.fps
        edit.thumbnail(film, t_best, out / "thumbnail.jpg")
        evidence(film, out, metrics)
        lap("edit_s")
        ctl.stage("Final inspection", 0)
        problems += qa.check_film(film, total, p.output.fps, size)
        lap("final_inspection_s")
    finally:
        mem.halt.set()
    report = summarise(p, built, problems, corrections, metrics, levels, lines, times, mem.peak, engine_info, cached, n_all, total, film, rights)
    (out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "credits.txt").write_text(licences.attribution_text(rights), encoding="utf-8")
    (out / "project.json").write_text(json.dumps({"project": p.model_dump(), "characters": [chars[c].model_dump() for c in p.characters]}, indent=1, ensure_ascii=False), encoding="utf-8")
    return report


def evidence(film: Path, out: Path, metrics, most: int = 24) -> None:
    """A picture from the finished film for every phase that cannot be seen, at its worst moment."""
    for f in out.glob("proof_*.jpg"):
        f.unlink()
    lost = [ph for rows in metrics.get("actions", {}).values() for x in rows for ph in x["phases"] if ph["must"] and not ph["shown"]]
    for n, ph in enumerate(lost[:most]):
        name = f"proof_{n + 1}.jpg"
        edit.thumbnail(film, ph["seconds"], out / name)
        if (out / name).is_file():
            ph["still"] = name


def summarise(p, built, problems, corrections, metrics, levels, lines, times, peak, engine_info, cached, frames, total, film, rights) -> dict:
    errors = [x for x in problems if x["level"] == "error"]
    rendered = sum(i.get("frames", 0) for i in engine_info)
    spf = [i["seconds_per_frame"] for i in engine_info if i.get("seconds_per_frame")]
    speech = {k: {"engine": v["lips"]["engine"], "energy_match": v["lips"]["score"], "mouth_closures": v["lips"]["closures"], "confidence": v["lips"].get("confidence", 0), "source": v["lips"].get("source", ""), "seconds": round(v["dur"], 2)} for k, v in lines.items()}
    warnings, craft = [x for x in problems if x["level"] != "error"], critic.review(built, p.output.fps)
    done = [c for c in corrections if c.get("solved", True)]
    every = [{"scene": k, **x} for k, v in metrics.get("actions", {}).items() for x in v]
    acted = {"decisive_moments": len(every), "shown": sum(x["shown"] for x in every), "not_shown": [x for x in every if not x["shown"]], "all": every, "not_measured": metrics.get("not_measured", [])}
    return {"film": p.title, "mode": p.mode, "made": datetime.now(timezone.utc).isoformat(timespec="seconds"), "status": "passed" if not errors else "needs_review",
            "duration_s": round(total, 2), "native_resolution": list(p.output.size), "upscaled": False, "fps": p.output.fps, "quality": p.output.quality, "language": p.output.language, "bytes": film.stat().st_size,
            "technical": {"errors": errors, "warnings": warnings, "audio": levels, "shots": metrics["shots"], "motion": metrics["motion"], "speech": speech},
            "actions": acted, "corrections": corrections, "correction_count": len(done),
            "timeline": [{"scene": s["scene"].id, "title": s["scene"].title, "start": round(s["t0"], 3), "shots": [{"id": i["shot"].id, "type": i["shot"].type, "move": i["shot"].move, "start": round(s["t0"] + i["a"] / p.output.fps, 3), "end": round(s["t0"] + i["b"] / p.output.fps, 3)} for i in s["items"]]} for s in built],
            "performance": {**times, "total_s": round(sum(times.values()), 1), "peak_memory_gb": round(peak / hardware.GB, 2), "frames": frames, "shots_from_cache": cached, "frames_rendered_3d": rendered or None,
                            "seconds_per_frame_3d": round(float(np.mean(spf)), 2) if spf else None, "device": engine_info[0]["device"] if engine_info else "processor (2D)" if p.mode == "2d" else "cache", "samples": p.output.samples if p.mode != "2d" else None, "machine": hardware.machine()},
            "licences": {"commercial_ready": rights["commercial_ready"], "blockers": rights["blockers"]},
            "craft": craft, "readiness": critic.readiness(errors, warnings, craft, rights, p.output, p.output.commercial, acted),
            "plans": {s["scene"].id: s["scene"].plan.model_dump() for s in built},
            "artistic": "The craft numbers are indicators, not taste. Acting, humour, beauty and story quality need a person to watch the film."}


def still(p: Project, chars: dict[str, Character], folder: Path, shot_id: str, ctl) -> Path:
    """One finished-quality frame from the middle of a shot, rendered by the film's real engine."""
    bad = hardware.preflight(p.mode)
    if bad:
        raise ProductionError(" ".join(bad))
    p = p.model_copy(deep=True)
    built, *_ = prepare(p, chars, folder, ctl, [], [], {"motion": {}}, draft=True)
    s, it = next(((s, i) for s in built for i in s["items"] if i["shot"].id == shot_id), (None, None))
    if it is None:
        raise ProductionError("That shot no longer exists. Refresh the storyboard.")
    k = (it["b"] - it["a"]) // 2
    c = it["cam"]
    one = camera.Camera(c.eye[k:k + 1], c.look[k:k + 1], c.fov[k:k + 1], c.focus[k:k + 1], c.dof, c.aspect)
    i, out = it["a"] + k, folder / "stills"
    out.mkdir(exist_ok=True)
    ctl.total = 1
    ctl.stage("Rendering", 0)
    path = out / f"{it['key']}.png"
    if p.mode == "2d":
        import cv2
        W, H = p.output.size
        cv2.imwrite(str(path), shotlib.render2d.paint(s["scene"], s["chars"], s["bake"], one, i, 0, W, H, {}, p.output.look)[:, :, ::-1])
        return path
    tmp = folder / "work" / f"still_{it['key']}"
    item = {**it, "a": i, "b": i + 1, "cam": one, "frames": tmp}
    shotlib.drop_frames({**item, "clip": tmp / "none"}, None)
    shotlib.render_3d([item], s["scene"], s["chars"], s["bake"], p.output.size, p.mode, it["opts"], folder / "work" / "still", ctl)
    (tmp / f"{i:06d}.png").replace(path)
    return path
