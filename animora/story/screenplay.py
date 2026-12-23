"""Turns written text into scenes, lines and actions. Dialogue is copied exactly; nothing is rewritten."""
from __future__ import annotations
import re, unicodedata
from dataclasses import dataclass, field
from .words import AGAIN, AND, DELIVERY, FALLING, FEELINGS, PLACES, STUMBLING, THINGS, TIMES, VERBS, WEATHERS, WITH, says

HEAD = re.compile(r"^\s*(?:#{1,3}\s+|(?:SCENE|दृश्य|ದೃಶ್ಯ)\b\s*\d*\s*[:.\-–—]?\s*|(?=(?:INT|EXT|INT/EXT|I/E)[. ]))(.*)$", re.I)
LINE = re.compile(r"^\s*\**([^\W\d_][^:()\[\]\n*]{0,38}?)\**\s*(?:\(([^)]{1,60})\))?\s*\**[:：]\**\s*(.+)$")
CUE = re.compile(r"^\s*([A-Z][A-Z0-9 .'\-]{1,30}?)\s*(?:\((?:V\.?O\.?|O\.?S\.?|CONT'?D|[^)]{1,40})\))?\s*$")
SKIP = re.compile(r"^\s*(?:FADE (?:IN|OUT)|CUT TO|DISSOLVE TO|THE END|END|SMASH CUT.*|TITLE.*|CONTINUED|\d+\.?)[:.]*\s*$", re.I)
PAUSE = re.compile(r"^[\[(]\s*(?:(a|short|long)\s+)?(?:pause|beat|silence|विराम|ವಿರಾಮ)\b[ ,:]*(\d+(?:\.\d+)?)?[^\])]{0,12}[\])]$", re.I)
META = re.compile(r"^\s*(?:title|शीर्षक|ಶೀರ್ಷಿಕೆ)\s*:\s*(.+)$", re.I)


@dataclass
class Draft:
    title: str = ""
    characters: list[str] = field(default_factory=list)
    scenes: list[dict] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)      # directions that no animation covers, shown to the user
    notes: list[str] = field(default_factory=list)
    text: str = ""                                        # as written; the character designer looks here for "Leo the lion"


def find(table: dict[str, str], text: str) -> str | None:
    best = None
    for k, rx in table.items():
        m = re.search(rf"(?<!\w)(?:{rx})(?!\w)", text, re.I)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), k)
    return best[1] if best else None


def emotion(text: str | None) -> str:
    return find(FEELINGS, text or "") or "neutral"


def tidy(name: str) -> str:
    n = re.sub(r"\s+", " ", name).strip(" .-*")
    return n.title() if n.isupper() else n


def heading(raw: str, n: int, draft: Draft) -> dict:
    raw = raw.strip()
    m = re.match(r"^(.+?)\s*\(([^)]*)\)$", raw)            # "The big race (street, night)"
    if m and find(PLACES, m[2]):
        return {**heading(m[2], n, draft), "title": m[1][:120]}
    place = find(PLACES, raw)
    if not place:
        draft.notes.append(f"Scene {n}: no built-in set matches \"{raw[:60] or 'this scene'}\", so it uses the meadow. You can change it in the scene editor.")
    return {"title": (raw or f"Scene {n}")[:120], "location": place or "meadow", "time": find(TIMES, raw) or "day", "weather": find(WEATHERS, raw) or "clear", "beats": [], "props": {}}


def clauses(text: str) -> list[str]:
    parts = [c.strip() for c in re.split(r"[.;!।]+\s*|,\s*(?:and\s+)?(?:then\s+)?|\s+and\s+then\s+|\s+then\s+|\s+and\s+(?=\w+(?:s|es)\b)|\s+while\s+|\s+as\s+(?=[A-Z])", text) if c and c.strip()]
    out = []
    for c in list(parts):                                    # "लड़खड़ाता है और गिर जाता है": the word for "and" parts two events only when one has been told already
        for m in reversed(list(re.finditer(rf"\s+(?:{AND})\s+", c))):
            if mishap(c[:m.start()]):
                k = parts.index(c)
                parts[k:k + 1] = [c[:m.start()], c[m.end():]]
                c = parts[k]
    for c in parts:                                          # "Asha trips and Bo falls": two people, two actions
        m = re.search(r"\s+and\s+(?=[A-Z]\w+\s+\w+(?:s|es)\b)", c)
        out += [c[:m.start()], c[m.end():]] if m and any(re.search(rf"\b(?:{r})\b", c[:m.start()], re.I) for _, r in VERBS) else [c]
    return out


MISHAPS = {"fall", "stumble"}


def mishap(c: str):
    """(verb, place) of a fall or stumble told in Hindi or Kannada; the other actions are read from English."""
    hits = [(v, m) for v, w in (("stumble", STUMBLING), ("fall", FALLING)) if (m := says(("(?!)", w[1]), c))]
    return min(hits, key=lambda q: q[1].start()) if hits else None


def same_accident(before: list[dict], doers: list[str], verb: str, words: str, word: str = "") -> bool:
    """"Trips and falls" is one accident told with two words. "Falls again" is a second one, and so is a fall after getting up, or the same word said twice."""
    told = [b["who"] for b in before]
    if any(word and word.lower() in b.get("word", ()) for b in before):
        return False
    return bool(told and verb in MISHAPS and all(b["verb"] in MISHAPS for b in before) and (doers == told or doers == told[:1]) and not says(AGAIN, words))


def actions(text: str, names: list[str], scene: dict, draft: Draft) -> None:
    """Finds who does what to whom in a stage direction."""
    rx = re.compile(r"(?<!\w)(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?!\w)", re.I) if names else None
    who, found, team, last = None, False, [], []
    for c in (c for sentence in re.split(r"[.;!?।]+\s*(?=\s|$)", text) for c in [None, *clauses(sentence)]):
        if c is None:                                        # a new sentence tells a new event
            last = []
            continue
        said = [next(n for n in names if n.lower() == m.lower()) for m in rx.findall(c)] if rx else []
        verb = next(((v, m) for v, r in VERBS if (m := re.search(rf"\b(?:{r})\b", c, re.I))), None) or mishap(c)
        if verb is None:
            who, last = said[0] if said else who, [] if said else last
            continue
        v, m = verb
        before = [n for n in said if c.lower().find(n.lower()) < m.start() and not re.search(rf"(?<!\w){re.escape(n)}\s+(?:{WITH})(?=\s)", c, re.I)]
        doers = before or ([who] if who else said[:1])
        lead = c[:m.start()]
        if re.search(r"\b(everyone|everybody|all|the (?:friends|group|team|others|animals))\b", lead, re.I):
            doers = ["*"]                                    # all who are in this scene; known once the scene has been read
        elif not before and re.search(r"\b(they|both|together)\b", lead, re.I):
            doers = team or ["*"]
        if len(said) > 1:
            team = said
        if not doers:
            continue
        if same_accident(last, doers, v, c, m[0]):
            for b in last:
                b["told"], b["word"] = [*b["told"], v], [*b["word"], m[0].lower()]
                b["verb"] = "fall" if v == "fall" else b["verb"]      # "stumbles and falls": the fall begins with the stumble
            continue
        who, rest = doers[0], c[m.start():]
        others = [n for n in said if n not in doers]
        thing = find(THINGS, rest)
        target, to = others[0] if others else None, None
        side = re.search(r"\b(left|right|away|off|out|leaves|exits?|flees?|enters?|in|into|comes|arriv\w*|back)\b", rest)
        way = {"left": "<", "right": ">", "away": "off", "off": "off", "out": "off", "leaves": "off", "exits": "off", "exit": "off", "flees": "off", "flee": "off"}.get(side[1].lower(), "in") if side else "on"
        if thing:
            scene["props"].setdefault(thing, None)
            if v in ("grab", "drop", "throw", "toss_up", "push", "pull", "run", "walk", "sneak", "eat", "sniff", "jump", "look", "point") or not target:
                target = "@" + thing
        if v in ("push", "pull", "throw"):
            to = others[0] if others and re.search(r"\b(to|toward|towards|at|near|onto|over to)\b", rest) else way if side and way in "<>" else None
        if v in ("walk", "run", "sneak", "chase", "fly", "dodge") and not target:
            target = way                                     # build.py turns this into a place, knowing who stands where
        if v in ("hug", "high_five", "punch", "chase") and not others and len(doers) == 1 and len(names) == 2:
            target = next(n for n in names if n != doers[0]) if doers[0] != "*" else None
        if v in ("throw", "drop", "toss_up", "give") and thing:
            scene["props"][thing] = scene["props"][thing] or who
        if v == "drop" and scene["beats"] and scene["beats"][-1].get("outcome") == "bonk":
            continue                                         # "tosses it up and drops it" is one action
        if v in ("throw", "give", "drop") and not thing:
            if not scene["props"]:
                continue
            thing = next(iter(scene["props"]))
        if v == "toss_up":
            target = None
        if v == "eat" and not thing:
            scene["props"].setdefault("apple", None)
            target = "@apple"
        if thing and (size := re.search(r"\b(huge|giant|enormous|massive|heavy|big|large|small|tiny|little)\b(?=[^,.]{0,20}$|[^,.]{0,24}" + THINGS[thing].join(("(?:", ")")) + ")", rest, re.I)):
            scene.setdefault("sizes", {})[thing] = {"huge": 1.6, "giant": 1.7, "enormous": 1.7, "massive": 1.6, "heavy": 1.2, "big": 1.3, "large": 1.3}.get(size[1].lower(), .7)
        for i, d in enumerate(doers):
            scene["beats"].append({"kind": "action", "who": d, "verb": v, "target": others[0] if v in ("throw", "give") and others else target, "to": to, "emotion": emotion(c), "with_previous": i > 0,
                                   "outcome": "bonk" if v == "toss_up" and re.search(r"\b(miss\w*|drops?|loses?|head|bonk\w*)\b", text, re.I) else "catch" if v in ("toss_up", "throw") else "", "told": [v], "word": [m[0].lower()]})
        found, last = True, scene["beats"][-len(doers):]
    tells = rx and all(re.match(rf"\s*(?:{rx.pattern})\s+(?:is|was)\s+(?:an?|the)\b", q, re.I) for q in re.split(r"(?<=[.!?])\s+", text.strip()) if q)
    if not found and text.strip() and not tells:             # "Hana is a girl." describes her for the designer; there is nothing to act
        draft.skipped.append(text.strip()[:200])


def cast(text: str, known: list[str]) -> list[str]:
    """Everybody who speaks, in order of appearance, plus library characters who are mentioned."""
    out: list[str] = []
    rows = text.splitlines()
    for i, row in enumerate(rows):
        if META.match(row) or HEAD.match(row) or row.strip().startswith("["):
            continue
        m = LINE.match(row)
        n = m and tidy(m[1])
        if not m and (c := CUE.match(row)) and not SKIP.match(row) and i + 1 < len(rows) and rows[i + 1].strip() and not CUE.match(rows[i + 1]):
            n = tidy(c[1])
        if n and len(n.split()) <= 4 and n.lower() not in {x.lower() for x in out} and n.lower() not in ("note", "narration", "action", "scene", "setting", "characters", "cast"):
            out.append(next((k for k in known if k.lower() == n.lower()), n))
    low = {x.lower() for x in out}
    return out + [k for k in known if k.lower() not in low and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", text, re.I)]


def parse(text: str, known: list[str] = ()) -> Draft:
    text = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    d = Draft()
    names = d.characters = cast(text, list(known))
    lower = {n.lower(): n for n in names}
    scene, rows, i = None, text.split("\n"), 0

    def here():
        nonlocal scene
        if scene is None:
            scene = heading(text[:400], 1, Draft())
            scene["title"] = "Scene 1"
            d.scenes.append(scene)
        return scene
    while i < len(rows):
        row = rows[i].strip()
        i += 1
        if m := META.match(row):
            d.title = m[1].strip()[:120]
            continue
        if not row or SKIP.match(row):
            continue
        if (m := HEAD.match(row)) and not (LINE.match(row) and tidy(LINE.match(row)[1]).lower() in lower):
            if row.startswith("# ") and not d.title and not d.scenes and not find(PLACES, m[1]):
                d.title = m[1].strip()[:120]                 # a Markdown title, not a scene
                continue
            scene = heading(m[1], len(d.scenes) + 1, d)
            d.scenes.append(scene)
            continue
        if m := PAUSE.match(row):
            seconds = float(m[2]) if m[2] else {"short": .5, "long": 2.0}.get((m[1] or "").lower(), 1.0)
            here()["beats"].append({"kind": "pause", "who": None, "duration": min(10, max(.1, seconds))})
            continue
        if re.match(r"^[\[(].*[\])]$", row):
            actions(row[1:-1], names, here(), d)
            continue
        m = LINE.match(row)
        if m and tidy(m[1]).lower() in lower:
            add_line(here(), lower[tidy(m[1]).lower()], m[3], m[2], names, d)
            continue
        c = CUE.match(row)
        if c and tidy(c[1]).lower() in lower:                # screenplay layout: name, (parenthetical), speech
            who, how, words = lower[tidy(c[1]).lower()], None, []
            while i < len(rows) and rows[i].strip():
                r = rows[i].strip()
                i += 1
                if re.match(r"^\(.*\)$", r):
                    how = r[1:-1]
                else:
                    words.append(r)
            if words:
                add_line(here(), who, " ".join(words), how, names, d)
            continue
        quotes = list(re.finditer(r"[\"“]([^\"”]+)[\"”]", row))
        if quotes:                                           # prose with quoted speech
            speaker = None
            for k, q in enumerate(quotes):
                after = row[q.end():quotes[k + 1].start() if k + 1 < len(quotes) else len(row)]
                before = row[quotes[k - 1].end() if k else 0:q.start()]
                for part in (re.split(r"[.!?]\s", after)[0], before, after):       # "...", said Ana / Ana said, "..."
                    speaker = next((n for n in names if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", part, re.I)), None)
                    if speaker:
                        add_line(here(), speaker, q[1], part, names, d)
                        break
                else:
                    d.skipped.append(f"Nobody is named as the speaker of \"{q[1][:80]}\"")
            rest = re.sub(r"[\"“][^\"”]+[\"”]", " ", row)
            if any(re.search(rf"\b(?:{r})\b", rest, re.I) for _, r in VERBS):
                actions(rest, names, here(), d)
            continue
        actions(row, names, here(), d)
    d.scenes = [s for s in d.scenes if s["beats"]] or d.scenes[:1]
    d.text = text
    for s in d.scenes:
        everyone(s, names)
    return d


def everyone(scene: dict, names: list[str]) -> None:
    """Turns "everyone" into one beat for each character who takes part in the scene."""
    here = [n for n in names if any(n in (b.get("who"), b.get("target")) for b in scene["beats"])] or names
    if len(here) < 2:
        here = names
    out = []
    for b in scene["beats"]:
        who = [n for n in here if n != b.get("target")] if b.get("who") == "*" else [b.get("who")]
        out += [{**b, "who": n, **({"with_previous": b["with_previous"] or i > 0} if b["kind"] == "action" else {})} for i, n in enumerate(who)]
    scene["beats"] = out


def add_line(scene: dict, who: str, words: str, how: str | None, names, d: Draft) -> None:
    """Long speeches are split at sentence ends into several beats; the words themselves stay as written."""
    inline = re.findall(r"\[([^\]]+)\]", words)
    words = re.sub(r"\s*\[[^\]]+\]\s*", " ", words).strip().strip("\"“”").strip()
    for a in inline:
        actions(a if any(n.lower() in a.lower() for n in names) else f"{who} {a}", names, scene, d)
    if not words:
        return
    parts, cur = [], ""
    for s in re.findall(r"[^.!?।…]+[.!?।…]*\s*", words) or [words]:
        if cur and len(cur) + len(s) > 180:
            parts.append(cur.strip())
            cur = ""
        cur += s
    parts.append(cur.strip())
    for p in parts:
        for k in range(0, len(p), 580):
            scene["beats"].append({"kind": "line", "who": who, "text": p[k:k + 580], "emotion": emotion(how), "delivery": find(DELIVERY, how or "") or ""})
