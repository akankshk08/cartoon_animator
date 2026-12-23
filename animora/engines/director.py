"""Automatic direction: first a plan for the scene, then shots that serve it. The user can edit every result."""
from __future__ import annotations
import math
from ..schemas import Beat, Character, Mode, Scene, ScenePlan, Shot
from .schedule import DUR, HANDOVER, TRAVEL, Marks, beat_duration, partner

BIG = {"run", "chase", "jump", "fall", "dance", "push", "pull", "climb", "throw", "toss_up", "cheer", "fly", "roar", "punch", "dodge", "stumble"}
HEAT = {"chase": .95, "run": .8, "fall": .85, "roar": .9, "punch": .9, "dodge": .85, "throw": .65, "toss_up": .55, "jump": .6, "fly": .65, "push": .6, "pull": .6, "climb": .55, "stumble": .6, "gasp": .6,
        "dance": .45, "cheer": .5, "laugh": .35, "hug": .2, "cry": .4, "sneak": .7, "grab": .4, "high_five": .35, "eat": .2, "sit": .1}
MOOD = {"neutral": .25, "happy": .3, "sad": .35, "angry": .75, "afraid": .8, "surprised": .65, "sarcastic": .25, "confused": .35, "excited": .55, "laughing": .35}
WHY = {"walk": "to get closer", "run": "there is no time to lose", "chase": "to catch up", "sneak": "to stay unnoticed", "grab": "to have it", "push": "it is in the way", "pull": "to bring it here", "throw": "to get it there", "toss_up": "to show off",
       "eat": "hunger wins", "roar": "to be taken seriously", "hug": "words are not enough", "cry": "it is too much", "gasp": "did not expect this", "laugh": "cannot hold it in", "look": "something caught the eye", "point": "to make the others see",
       "fall": "lost the balance", "climb": "to get higher", "jump": "to clear the way", "dance": "joy needs room", "dodge": "to stay in one piece", "punch": "enough is enough", "give": "it matters more to the other"}
KINDER = {"sad": "sad", "afraid": "tense", "angry": "tense", "excited": "triumph", "happy": "gentle", "laughing": "playful", "surprised": "wonder", "neutral": "playful", "sarcastic": "playful", "confused": "playful"}
LIGHT = {"tense": "low key, cool, hard edges", "sad": "soft and dim, cool fill", "triumph": "bright, warm rim light", "epic": "high contrast, strong sun", "wonder": "soft glow from behind", "gentle": "warm and even", "playful": "bright and even"}


def heat(b: Beat) -> float:
    base = HEAT.get(b.verb, .2) if b.kind == "action" else .1 if b.kind == "pause" else .2
    return round(max(base, MOOD[b.emotion] if b.kind != "pause" else 0), 2)


def plan_scene(scene: Scene, chars: dict[str, Character], last: bool = False) -> ScenePlan:
    """Reads purpose, wishes, mood and tension from what is written. Anything the user filled in stays."""
    q, name = scene.plan.model_copy(deep=True), {c: chars[c].name for c in chars}
    raw = [heat(b) for b in scene.beats]
    if len(q.tension) != len(raw):
        q.tension = [round(.5 * raw[i] + .3 * raw[max(0, i - 1)] + .2 * raw[min(len(raw) - 1, i + 1)], 2) for i in range(len(raw))]
    count: dict[str, float] = {}
    for b in scene.beats:
        if b.kind != "pause":
            count[b.emotion] = count.get(b.emotion, 0) + (1.0 if b.emotion != "neutral" else .35)
    if q.emotion == "neutral" and count:
        q.emotion = max(count, key=count.get)
    top = max(raw, default=0)
    if not q.music:
        mean = sum(raw) / max(1, len(raw))
        q.music = "tense" if mean > .55 else "epic" if top > .85 and mean > .45 else "triumph" if last and q.emotion in ("happy", "excited", "laughing") else KINDER[q.emotion]
    q.lighting = q.lighting or LIGHT[q.music]
    for c in name:
        if c not in q.objectives:
            wish = next((b for b in scene.beats if b.character == c and b.kind == "action" and b.verb in WHY), None)
            q.objectives[c] = (f"{wish.verb.replace('_', ' ')}: {wish.reason or WHY[wish.verb]}" if wish else chars[c].motivation[:120] or "listen, react and answer")
    if not q.purpose:
        lead = next((name[b.character] for b in scene.beats if b.character in name), "Everybody")
        peak = scene.beats[raw.index(top)] if raw else None
        q.purpose = f"{lead} opens the scene; it turns on " + (f"{name.get(peak.character, 'somebody')}'s {peak.verb.replace('_', ' ') if peak.kind == 'action' else 'line'}" if peak else "a quiet moment") + f" and leaves us {q.emotion}."
    q.transition = q.transition or ("cut on movement" if scene.beats and heat(scene.beats[-1]) > .6 else "dissolve")
    return q


def give_reasons(scene: Scene) -> None:
    for b in scene.beats:
        if b.kind == "action" and not b.reason:
            b.reason = WHY.get(b.verb, "")


class Board:
    """The shots so far, with what is needed to avoid repeating one."""

    def __init__(self, scene, chars, mode):
        self.scene, self.chars, self.mode, self.shots = scene, chars, mode, []
        self.marks = Marks(scene, chars)
        full = Marks(scene, chars)                              # played through once: a load may be shared by people who join it later in the list
        for b in scene.beats:
            if not b.character or b.character in chars:
                beat_duration(b, full, chars, {})
                if b.kind == "action":
                    full.handle(b)
        self.hauls, self.crews = full.hauls, {k: [q[2].id for q in v] for k, v in full.crews.items()}
        self.dof = {"2d": 0.0, "3d": .25, "cinematic": .75}[mode]
        self.run = 0                                            # shots in a row that show one person

    def side(self, c) -> int:
        """+1 when this character stands on the right of the others."""
        xs = [self.marks.pos[o][0] for o in self.chars]
        return 1 if self.marks.pos[c][0] > sum(xs) / len(xs) else -1

    def level(self, a, b) -> bool:
        """Heads at about the same height; otherwise the nearer body would fill the picture without a face."""
        x, y = (self.marks.dims[c].H for c in (a, b))
        return max(x, y) / min(x, y) < 1.35

    def near(self, *who, reach: float = 3.2) -> list[str]:
        """These people, and whoever stands close to them."""
        who = [w for w in dict.fromkeys(who) if w in self.chars]
        x = [self.marks.pos[w][0] for w in who] or [0]
        return who + [c for c in self.chars if c not in who and min(x) - reach * .5 < self.marks.pos[c][0] < max(x) + reach * .5]

    def add(self, b: Beat, kind: str, who: str | None, move="static", at=0.0, note="", group=(), azimuth=0.0, **kw):
        single = kind in ("close_up", "extreme_close_up", "medium", "over_shoulder", "reaction", "insert")
        last = self.shots[-1] if self.shots else None
        if last and single and last.type == kind and last.subject == who:       # the same picture twice in a row reads as a jump
            kind = {"close_up": "medium", "reaction": "medium", "medium": "close_up", "over_shoulder": "medium", "insert": "medium", "extreme_close_up": "medium"}[kind]
        if self.mode == "2d":
            azimuth = max(-34, min(34, azimuth))
        self.run = self.run + 1 if single else 0
        self.shots.append(Shot(id=f"{self.scene.id}_s{len(self.shots) + 1}", start_beat=b.id, at=round(at, 3), type=kind, subject=who, group=list(group)[:12], move=move, azimuth=round(azimuth, 1), note=note,
                               depth_of_field=kw.pop("dof", self.dof * (1 if single else .35)), **kw))


def heard_by(beats: list[Beat], i: int, talk: list[str], marks) -> str | None:
    """Who a line is meant for: the one just approached or touched, then the one who answers, then the one who spoke before."""
    b = beats[i]
    if b.target in marks.dims and b.target != b.character:
        return b.target
    for q in reversed(beats[max(0, i - 2):i]):
        if q.kind == "action" and q.character == b.character and q.target in marks.dims and q.target != b.character:
            return q.target
    nxt = beats[i + 1] if i + 1 < len(beats) else None
    if nxt is not None and nxt.kind == "line" and nxt.character != b.character:
        return nxt.character
    return next((t for t in talk if t != b.character), None) or next((x.character for x in beats[i + 1:] if x.kind == "line" and x.character != b.character), None)


def direct(scene: Scene, chars: dict[str, Character], mode: Mode) -> list[Shot]:
    """Camera choices follow what each moment is for: who acts, who is affected, and how tense it is.
    All cameras stay on the audience's side of the action, so screen direction never flips."""
    d, cine = Board(scene, chars, mode), mode == "cinematic"
    tension = plan_scene(scene, chars).tension
    beats = [b for b in scene.beats if not b.character or b.character in chars]
    ids = list(chars)
    talk: list[str] = []                                        # who spoke last, newest first
    lines = 0
    for i, b in enumerate(beats):
        me, before = b.character, dict(d.marks.pos)
        dur = beat_duration(b, d.marks, chars, {})
        if b.kind == "action":
            d.marks.handle(b)
        if b.id in d.hauls:
            dur = d.hauls[b.id].total
        hot = tension[scene.beats.index(b)] if tension else .3
        other = heard_by(beats, i, talk, d.marks) if b.kind == "line" else b.target if b.target in chars and b.target != me else next((t for t in talk if t != me), None) or next((x.character for x in beats[i + 1:] if x.kind == "line" and x.character != me), None)
        if i == 0:
            fast = b.verb in ("run", "chase", "fall", "fly")
            if b.kind == "action" and (near := closer(b, chars, dur)) is not None:        # the first thing that happens is between two people
                if near * dur >= .9:
                    d.add(b, "establishing", me, "push_in", note="Where we are and who is here", transition="dissolve")
                d.add(b, "two_shot", me, at=near if near * dur >= .9 else 0, group=[me, partner(b, chars)], note="Close enough to read hands and faces", transition="cut" if near * dur >= .9 else "dissolve")
                continue
            if fast:
                d.add(b, "wide", me, "track", note="Start in the middle of the action", transition="dissolve")
            else:
                d.add(b, "establishing", me, "crane_down" if cine and hot < .5 else "push_in" if hot < .5 else "pan", note="Where we are and who is here", transition="dissolve")
            if b.kind == "line":
                talk.insert(0, me)
                lines += 1
                if dur > 3:
                    d.add(b, "medium", me, at=.45, azimuth=-16 * d.side(me), note="Closer, once the place is clear")
            elif dur > 2.6 and me:                               # a long first action deserves more than the view from afar
                z, s = min(.4, 1.6 / dur), d.side(me)
                d.add(b, "wide", me, "track", at=z, height="low", group=[me], azimuth=8 * s, note="In with the one who acts")
                if b.verb in ("push", "pull") and dur > 4:
                    effort(d, b, me, s)
            continue
        if b.kind == "pause":
            if (b.duration or .6) >= .9 and talk:
                w = other or talk[0]
                d.add(b, "close_up", w, "push_in", note="Hold on the thought", azimuth=-14 * d.side(w))
            continue
        s = d.side(me)
        if b.kind == "line":
            lines += 1
            if not b.with_previous:
                line_shot(d, b, me, other, s, hot, dur, lines, len(ids), i == len(beats) - 1, cine)
            talk = [me] + [t for t in talk if t != me]
            continue
        if b.id in d.hauls and d.hauls[b.id].helps:              # part of one shared effort, which has its pictures already
            continue
        if b.with_previous and d.shots[-1].move == "track":
            d.shots[-1].group = list(dict.fromkeys(d.shots[-1].group + [me]))[:12]
            continue
        if not b.with_previous:
            action_shot(d, b, me, other, s, hot, dur, before, cine, i)
        elif b.verb == "gasp" and beats[i - 1].verb in ("fall", "toss_up", "roar", "throw"):
            d.add(b, "reaction", me, azimuth=-12 * s, note="Somebody sees it happen")
    if len(d.shots) > 2 and beats[-1].kind == "action" and beats[-1].verb in ("laugh", "dance", "cheer", "walk", "eat"):
        d.shots[-1] = d.shots[-1].model_copy(update={"type": "wide" if len(ids) > 2 else "two_shot", "move": "crane_up" if cine else "pull_out", "group": ids[:12], "azimuth": 0, "note": "Let go of the scene: everybody, and room around them"})
    return d.shots


def closer(b, chars, dur: float) -> float | None:
    """For a hug or a handover: how far into the beat the closer picture should begin, just before the arms open or the thing is held out."""
    if b.verb not in ("hug", "give") or not partner(b, chars):
        return None
    m = b.duration or DUR[b.verb]
    return min(.95, max(0.0, dur - m + (.18 if b.verb == "hug" else (HANDOVER[0] - .14) * m)) / dur)


def effort(d: "Board", b, me, s) -> None:
    """A push or pull is told in three pictures: the way there, the strain at the contact until the load gives, and where it goes."""
    h, crew = d.hauls.get(b.id), d.crews.get(b.id, [me])
    at, free = (max(0.0, h.t_grip - .12) / h.total, min(h.t_move + .55, h.t_end - .2) / h.total) if h else (.42, .66)
    if not h or h.t_move + .55 - h.t_grip >= .85:
        d.add(b, "insert" if len(crew) < 2 else "wide", me, at=min(.94, at), group=crew if len(crew) > 1 else [], azimuth=-14 * s, note="On the contact: this is what makes it move")
    d.add(b, "wide", me, "track", at=min(.95, free), group=crew, note="It gives way, with room where it is going")


def line_shot(d: Board, b, me, other, s, hot, dur, lines, crowd, final, cine) -> None:
    short, last = len(b.text) < 26, d.shots[-1] if d.shots else None
    if d.run >= 3 and hot < .75:
        pair = d.near(me, other) if other else d.near(me)
        d.add(b, "two_shot" if len(pair) < 4 else "wide", me, "dolly" if d.mode != "2d" else "static", group=pair, azimuth=7 * s, note="Remind us who stands where")
    elif b.emotion == "sad":
        d.add(b, "close_up", me, "push_in", azimuth=-20 * s, note="Stay with the feeling")
    elif hot >= .72 and short:
        d.add(b, "extreme_close_up" if d.mode != "3d" and b.emotion in ("angry", "afraid") else "close_up", me, "push_in", azimuth=-12 * s, height="high" if b.emotion == "afraid" else "low" if b.emotion == "angry" else "eye", note="A short, strong line: read the eyes")
    elif b.emotion == "angry":
        d.add(b, "medium", me, height="low", azimuth=-15 * s, move="push_in", note="From below, so the anger has weight")
    elif other and lines % 3 == 2 and last and last.type != "over_shoulder" and d.level(me, other):
        d.add(b, "over_shoulder", me, group=[me, other], azimuth=-28 * s, note="Past the listener's shoulder")
    else:
        d.add(b, "medium", me, "push_in" if b.emotion in ("sarcastic", "confused") else "dolly" if cine else "static", azimuth=(-18 if lines % 2 else -26) * s, note="On the speaker")
    if dur > 3.1 and other and not final:                          # a long line belongs partly to the person who hears it
        d.add(b, "reaction", other, at=min(.86, max(.60, 1 - 1.15 / dur)), azimuth=-14 * d.side(other), note="The meaning has landed; the listener takes it in")


def action_shot(d: Board, b, me, other, s, hot, dur, before, cine, i) -> None:
    v, target = b.verb, b.target
    prop = target if target in d.marks.props else d.marks.carried(me)
    last = d.shots[-1]
    if v in TRAVEL:
        far = abs(d.marks.pos[me][0] - before[me][0]) + abs(d.marks.pos[me][1] - before[me][1])
        if far < .5 or (last.move == "track" and v == "walk"):
            return
        if v == "walk" and dur < 1.6:
            d.add(b, "medium", me, "track", azimuth=-16 * s, note="Step in with the character")
        elif v == "walk":
            d.add(b, "wide", me, "track" if far > 2.2 else "static", group=d.near(me, target), azimuth=8 * s, note="Movement through the place")
        elif v == "sneak":
            d.add(b, "medium", me, "track", height="low", azimuth=-22 * s, note="Down with the one who hides")
        elif last.move == "track" and last.type == "wide":
            d.add(b, "medium", me, "track", azimuth=-24 * s, note="Closer to the runner: effort and speed")
        else:
            d.add(b, "wide", me, "track", height="low" if cine or hot > .8 else "eye", group=[me] + ([target] if v == "chase" and target in d.chars else []), note="Run along with them")
    elif v in ("push", "pull"):
        d.add(b, "wide", me, "track", height="low", group=[me], azimuth=8 * s, note="Whole body against the weight")
        if dur > 2.6 and prop:
            effort(d, b, me, s)
    elif v in ("fall", "stumble"):
        d.add(b, "wide", me, "track", group=[me], note="Room for the whole fall")
        if other and dur > 1.4:
            d.add(b, "reaction", other, at=.72, azimuth=-12 * d.side(other), note="Somebody sees it happen")
    elif v == "roar":
        d.add(b, "medium", me, "shake", height="low", azimuth=-20 * s, note="Below the jaws")
        if other:
            d.add(b, "reaction", other, at=.7, azimuth=-14 * d.side(other), height="high", note="What the roar does")
    elif v in ("jump", "fly", "climb"):
        d.add(b, "wide", me, "track", height="low" if v != "climb" else "eye", group=[me], note="From below, so it feels high")
    elif closer(b, d.chars, dur) is not None:                     # first the way there, then the moment itself, near
        at, pair = closer(b, d.chars, dur), [me, partner(b, d.chars)]
        if at * dur >= .9:
            d.add(b, "wide", me, "track", group=pair, note="They come together")
        d.add(b, "two_shot", me, at=at if at * dur >= .9 else 0, group=pair, move="orbit" if v == "hug" and d.mode != "2d" else "static", note="Close enough to read hands and faces")
    elif v in ("throw", "toss_up", "give"):
        d.add(b, "two_shot" if other else "wide", me, group=d.near(me, target), note="Thrower, path and target in one frame")
    elif v in ("punch", "dodge", "hug", "high_five"):
        d.add(b, "two_shot", me, "shake" if v == "punch" else "orbit" if v == "hug" and d.mode != "2d" else "static", group=[x for x in (me, other) if x], note="Both bodies, so the contact is clear")
    elif v == "dance":
        d.add(b, "wide", me, "orbit" if d.mode != "2d" else "pull_out", group=d.near(me), note="Full figure and room to move")
    elif v in ("grab", "eat", "sniff", "drop") and prop:
        d.add(b, "insert", me, azimuth=-12 * s, note="Show the thing and the touch")
    elif v in ("gasp", "facepalm", "shrug", "cry", "shake_head", "nod"):
        d.add(b, "close_up" if v != "shrug" else "medium", me, "push_in" if v == "cry" else "static", azimuth=-15 * s, note="Read the face")
    elif v in ("look", "point") and prop:
        d.add(b, "medium", me, azimuth=-18 * s, note="Somebody notices")
        d.add(b, "insert", me, at=.55, azimuth=0, note="What they see")
    elif v == "laugh":
        pair = d.near(me)
        d.add(b, "two_shot" if len(pair) > 1 else "close_up", me, group=pair, note="Laughing is shared")
    elif d.run >= 2 or v == "cheer":
        d.add(b, "wide", me, group=d.near(me), note="Whole bodies again")
    else:
        d.add(b, "medium", me, azimuth=-14 * s, note="Follow the action")


def shot_ranges(scene: Scene, bake_timed, total_frames: int, fps: float, min_len: float = .85) -> list[tuple[Shot, int, int]]:
    """Where each shot begins and ends on the scene timeline. Cuts land a few frames before the beat they are for."""
    time = {x.beat.id: x for x in bake_timed}
    items = sorted(((time[s.start_beat].t0 + s.at * (time[s.start_beat].t1 - time[s.start_beat].t0), s) for s in scene.shots if s.start_beat in time), key=lambda q: q[0])
    if not items:
        raise ValueError(f"Scene '{scene.title}' has no shots that point at one of its beats")
    kept, need = [], min_len * fps
    for t, s in items:
        f = 0 if not kept else max(0, int(round((t - (.10 if not s.at else 0)) * fps)))
        if kept and f - kept[-1][1] < need:
            if s.at:
                continue                              # a second look at the same beat has no time to be read: stay on the shot before
            if kept[-1][0].at and len(kept) > 1:
                kept.pop()                            # the next beat matters more than a last look at the one before
            if f - kept[-1][1] < need:
                f = int(math.ceil(kept[-1][1] + need))              # two short beats: the second one starts a moment later
                x = time[s.start_beat]
                if x.t1 * fps - f < need * .6:
                    continue
        kept.append((s, f))
    if len(kept) > 1 and total_frames - kept[-1][1] < need:
        kept.pop()
    return [(s, f, kept[i + 1][1] if i + 1 < len(kept) else total_frames) for i, (s, f) in enumerate(kept)]
