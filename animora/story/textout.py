"""Writes a project back as readable screenplay text that the parser understands."""
from __future__ import annotations
from ..schemas import Character, Project

SAY = {"toss_up": "tosses {t} up", "shake_head": "shakes head", "facepalm": "facepalms", "grab": "grabs {t}", "hold": "looks", "fall": "falls", "sit": "sits", "stand": "stands", "push": "pushes {t}", "pull": "pulls {t}",
       "throw": "throws it to {t}", "give": "gives it to {t}", "drop": "drops it", "climb": "climbs {t}", "turn": "turns to {t}", "look": "looks at {t}", "point": "points at {t}", "walk": "walks to {t}", "run": "runs to {t}", "jump": "jumps",
       "dance": "dances", "wave": "waves", "shrug": "shrugs", "laugh": "laughs", "gasp": "gasps", "nod": "nods", "cheer": "cheers"}


def write(p: Project, chars: dict[str, Character]) -> str:
    out = [f"Title: {p.title}"]
    for i, s in enumerate(p.scenes, 1):
        out += ["", f"SCENE {i}: {s.title} ({s.location}, {s.time}, {s.weather})"]
        for b in s.beats:
            if b.kind == "pause":
                out.append(f"(pause {b.duration or 1:g})")
                continue
            if b.character not in chars:
                continue
            who = chars[b.character].name
            if b.kind == "line":
                out.append(f"{who}{'' if b.emotion == 'neutral' else f' ({b.emotion})'}: {b.text}")
                continue
            thing = next((o.kind for o in s.props if o.id == b.target), None)
            aim = chars[b.target].name if b.target in chars else f"the {thing}" if thing else ""
            if b.verb in ("run", "walk") and not aim:
                x = float((b.target or "1,0").split(",")[0])
                text = f"{SAY[b.verb].removesuffix(' to {t}')} to the {'left' if x < 0 else 'right'}"
            elif b.verb == "toss_up":
                text = f"tosses the {s.props[0].kind if s.props else 'ball'} up{'; it lands on the head' if b.outcome == 'bonk' else ''}"
            else:
                text = SAY[b.verb].format(t=aim) if aim or "{t}" not in SAY[b.verb] else SAY[b.verb].split(" {t}")[0].removesuffix(" at").removesuffix(" to").removesuffix(" it")
            out.append(f"[{who} {text}]")
    return "\n".join(out) + "\n"
