"""Automatic direction: chooses shots for a scene from what happens in it. The user can edit every result."""
from __future__ import annotations
from ..schemas import Beat, Character, Mode, Scene, Shot
from .schedule import Marks, beat_duration

BIG = {"run", "jump", "fall", "dance", "push", "pull", "climb", "throw", "toss_up", "cheer"}
HOT = {"surprised", "afraid", "angry", "excited"}


def direct(scene: Scene, chars: dict[str, Character], mode: Mode) -> list[Shot]:
    """Rules, in order: open wide, cover dialogue with alternating singles, go wide for action, close on reactions.
    Cameras stay on one side of the action, so screen direction never flips."""
    shots: list[Shot] = []
    dof = {"2d": 0.0, "3d": .25, "cinematic": .75}[mode]
    ids = [c for c in chars]
    marks = Marks(scene, chars)

    def sides():                                          # who is on the right of the group at this moment
        mid = sum(marks.pos[o][0] for o in ids) / max(1, len(ids))
        return {c: (1 if marks.pos[c][0] > mid else -1) for c in ids}
    side = sides()
    last_kind, since_wide, lines = None, 0, 0
    moving: str | None = None

    def add(b: Beat, **kw):
        kw.setdefault("depth_of_field", dof * (1 if kw.get("type") in ("close_up", "extreme_close_up", "over_shoulder", "medium") else .35))
        shots.append(Shot(id=f"{scene.id}_s{len(shots) + 1}", start_beat=b.id, **kw))

    for i, b in enumerate(scene.beats):
        if b.character and b.character not in chars:
            continue
        beat_duration(b, marks, chars, {})                # advances the marks past this beat
        side = sides()
        if i == 0:
            big = b.verb in ("run", "fall")
            add(b, type="wide" if big else "establishing", subject=b.character, move="track" if big else "crane_up" if mode == "cinematic" else "push_in",
                transition="dissolve", note="Opening: where we are and who is here")
            last_kind, moving = "wide", b.character if b.verb in BIG else None
            continue
        if b.kind == "pause":
            continue
        overlapped = b.with_previous
        nxt = scene.beats[i + 1] if i + 1 < len(scene.beats) else None
        if b.kind == "line":
            lines += 1
            if overlapped:
                continue
            s = side.get(b.character, 1)
            if b.emotion in HOT and len(b.text) < 24:
                add(b, type="close_up", subject=b.character, azimuth=-14 * s, move="push_in", note="Short, strong line: read the face")
                last_kind = "single"
            elif since_wide >= 3:
                add(b, type="two_shot", subject=b.character, azimuth=6 * s, note="Re-establish who is standing where")
                last_kind, since_wide = "wide", -1
            elif lines % 4 == 3 and len(ids) > 1 and mode != "2d":
                add(b, type="over_shoulder", subject=b.character, note="Over the listener's shoulder")
                last_kind = "single"
            else:
                add(b, type="medium", subject=b.character, azimuth=-18 * s, move="push_in" if b.emotion in ("sarcastic", "sad") else "static", note="Single on the speaker")
                last_kind = "single"
            since_wide += 1
            moving = None
        elif b.verb in ("gasp", "laugh", "facepalm", "shrug") and not overlapped:
            s = side.get(b.character, 1)
            pair = b.verb == "laugh" and nxt is not None and nxt.with_previous
            add(b, type="two_shot" if pair or b.verb == "laugh" else "close_up", subject=b.character, azimuth=0 if pair else -16 * s,
                move="pull_out" if pair else "static", note="Reaction")
            last_kind, moving = "single", None
        elif b.verb in BIG:
            if overlapped and moving and last_kind == "track":
                continue
            if b.verb in ("run", "push", "pull"):
                if last_kind != "track":
                    add(b, type="wide", subject=b.character, move="track", height="low" if mode == "cinematic" else "eye", note="Follow the chase from the side")
                last_kind, moving = "track", b.character
            elif b.verb == "fall":
                add(b, type="wide", subject=b.character, move="track", note="Give the fall room, so the whole body reads")
                last_kind = "track"
            else:
                add(b, type="two_shot", subject=b.character, move="static", note="Full action in one clear frame")
                last_kind = "wide"
            since_wide = 0
        elif b.verb == "grab":
            add(b, type="medium", subject=b.character, note="Show the hands doing it", azimuth=-10 * side.get(b.character, 1))
            last_kind = "single"
        elif b.verb in ("walk",) and not overlapped:
            add(b, type="wide", subject=b.character, move="static", note="Movement across the frame")
            last_kind, since_wide = "wide", 0
    return shots


def shot_ranges(scene: Scene, bake_timed, total_frames: int, fps: float, min_len: float = .8) -> list[tuple[Shot, int, int]]:
    """Where each shot begins and ends on the scene timeline. Cuts land a few frames before the beat they are for."""
    start = {x.beat.id: x.t0 for x in bake_timed}
    items = sorted(((start[s.start_beat], s) for s in scene.shots if s.start_beat in start), key=lambda q: q[0])
    if not items:
        raise ValueError(f"Scene '{scene.title}' has no shots that point at one of its beats")
    kept = []
    for t, s in items:
        f = 0 if not kept else max(0, int(round((t - .10) * fps)))
        if kept and f - kept[-1][1] < min_len * fps:
            continue                                  # too short to read: stay on the previous shot
        kept.append((s, f))
    if len(kept) > 1 and total_frames - kept[-1][1] < min_len * fps:
        kept.pop()
    return [(s, f, kept[i + 1][1] if i + 1 < len(kept) else total_frames) for i, (s, f) in enumerate(kept)]
