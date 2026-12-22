"""Turns written text into scenes, lines and actions. Dialogue is copied exactly; nothing is rewritten."""
from __future__ import annotations
import re, unicodedata
from dataclasses import dataclass, field

PLACES = {
    "pond": r"pond|lake|river|stream|creek|kere|तालाब|झील|नदी|ಕೆರೆ|ನದಿ", "forest": r"forest|woods?|jungle|जंगल|वन|ಕಾಡು|ಅರಣ್ಯ",
    "street": r"street|road|city|town|village|market|alley|shop|सड़क|गली|बाज़ार|गाँव|ಬೀದಿ|ರಸ್ತೆ|ಮಾರುಕಟ್ಟೆ|ಹಳ್ಳಿ",
    "room": r"room|house|home|kitchen|bedroom|office|school|class(?:room)?|indoors?|hall|घर|कमरा|रसोई|स्कूल|ಮನೆ|ಕೋಣೆ|ಅಡುಗೆಮನೆ|ಶಾಲೆ",
    "beach": r"beach|sea|ocean|shore|समुद्र|ಸಮುದ್ರ|ಕಡಲ", "meadow": r"meadow|field|hill|garden|park|farm|grass|lawn|मैदान|बगीचा|पहाड़ी|ತೋಟ|ಬೆಟ್ಟ|ಹೊಲ|ಮೈದಾನ"}
TIMES = {"morning": r"morning|dawn|sunrise|सुबह|ಬೆಳಿಗ್ಗೆ|ಮುಂಜಾನೆ", "sunset": r"sunset|evening|dusk|शाम|ಸಂಜೆ", "night": r"night|midnight|रात|ರಾತ್ರಿ", "day": r"day|noon|afternoon|दिन|दोपहर|ಹಗಲು|ಮಧ್ಯಾಹ್ನ"}
WEATHERS = {"rain": r"rain\w*|storm\w*|बारिश|ಮಳೆ", "snow": r"snow\w*|बर्फ|ಹಿಮ", "windy": r"wind\w*|breez\w*|हवा|ಗಾಳಿ"}
FEELINGS = {"laughing": r"laugh\w*|giggl\w*|chuckl\w*|हंस\w*|ನಗು\w*", "sarcastic": r"sarcas\w*|dry\w*|deadpan|ironic\w*|smirk\w*", "excited": r"excite\w*|thrill\w*|shout\w*|cheer\w*|उत्साह\w*|ಉತ್ಸಾಹ\w*",
            "happy": r"happ\w*|glad\w*|smil\w*|joy\w*|warm\w*|proud\w*|खुश\w*|ಸಂತೋಷ\w*|ಖುಷಿ\w*", "sad": r"sad\w*|cry\w*|tear\w*|disappoint\w*|quiet\w*|उदास|दुखी|ದುಃಖ\w*|ಬೇಸರ\w*",
            "angry": r"ang(?:ry|er|rily)|furious\w*|annoy\w*|yell\w*|grump\w*|irritat\w*|गुस्स\w*|ಕೋಪ\w*", "afraid": r"afraid|scare\w*|fear\w*|nervous\w*|terrif\w*|whisper\w*|डर\w*|ಭಯ\w*|ಹೆದರ\w*",
            "surprised": r"surpris\w*|shock\w*|amaz\w*|gasp\w*|astonish\w*|हैरान|ಆಶ್ಚರ್ಯ\w*", "confused": r"confus\w*|puzzl\w*|unsure|uncertain\w*|ಗೊಂದಲ\w*"}
# order matters: the first match in a clause wins
VERBS = [("toss_up", r"toss\w* .*\bup\b|juggl\w*|toss\w* .*\bair\b"), ("throw", r"throw\w*|toss\w*|hurl\w*|flings?"), ("shake_head", r"shak\w* (?:\w+ )?head"), ("facepalm", r"facepalm\w*|covers? (?:\w+ )?face|slaps? (?:\w+ )?forehead"),
         ("run", r"runs?|running|races?|dash\w*|sprint\w*|chas\w*|hurr\w*|rush\w*|flees?"), ("jump", r"jump\w*|hops?|leaps?|bounc\w*"), ("fall", r"falls?|trips?|tumbl\w*|slips?|collaps\w*"),
         ("climb", r"climb\w*"), ("push", r"push\w*|shov\w*"), ("pull", r"pull\w*|drag\w*|tugs?"), ("grab", r"grab\w*|picks? (?:\w+ )*up|picks|catch\w*|takes?|snatch\w*|lifts?"),
         ("give", r"gives?|hands? (?=\w+ )|offers?"), ("drop", r"drops?"), ("dance", r"danc\w*"), ("sit", r"sits?|sitting"), ("stand", r"stands?(?: up)?|gets? up"), ("wave", r"waves?|waving"),
         ("point", r"points?|pointing"), ("shrug", r"shrug\w*"), ("laugh", r"laugh\w*|giggl\w*|chuckl\w*"), ("gasp", r"gasp\w*|startl\w*"), ("cheer", r"cheer\w*|celebrat\w*"), ("nod", r"nods?|nodding|smiles?"),
         ("walk", r"walk\w*|strolls?|steps?|goes|comes|approach\w*|enters?|arriv\w*|wander\w*|tiptoe\w*|leaves|exits?"), ("turn", r"turns?"), ("look", r"looks?|stares?|glances?|watch\w*|sees|notices?")]
THINGS = {"mango": r"mango\w*|fruit|apple|orange", "ball": r"ball", "box": r"box|crate|parcel|gift|chest", "book": r"book|diary|map", "lantern": r"lantern|lamp|torch"}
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
    return [c.strip() for c in re.split(r"[.;!]+\s*|,\s*(?:and\s+)?(?:then\s+)?|\s+and\s+then\s+|\s+then\s+|\s+and\s+(?=\w+(?:s|es)\b)|\s+while\s+|\s+as\s+(?=[A-Z])", text) if c and c.strip()]


def actions(text: str, names: list[str], scene: dict, draft: Draft) -> None:
    """Finds who does what to whom in a stage direction."""
    rx = re.compile(r"(?<!\w)(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?!\w)", re.I) if names else None
    who, found = None, False
    parts = clauses(text)
    for c in parts:
        said = [next(n for n in names if n.lower() == m.lower()) for m in rx.findall(c)] if rx else []
        verb = next(((v, m) for v, r in VERBS if (m := re.search(rf"\b(?:{r})\b", c, re.I))), None)
        if verb is None:
            who = said[0] if said else who
            continue
        v, m = verb
        before = [n for n in said if c.lower().find(n.lower()) < m.start()]
        doers = before or ([who] if who else said[:1])
        if not doers and re.search(r"\b(they|both|everyone|all)\b", c, re.I):
            doers = names[:2]
        if re.search(r"\b(both|they|everyone)\b", c, re.I) and len(names) > 1:
            doers = names[:2]
        if not doers:
            continue
        who, rest = doers[0], c[m.start():]
        others = [n for n in said if n not in doers]
        thing = find(THINGS, rest)
        target = others[0] if others else None
        if thing:
            scene["props"].setdefault(thing, None)
            if v in ("grab", "drop", "throw", "toss_up", "push", "pull", "run", "walk", "look", "point") or not target:
                target = "@" + thing
        if v in ("walk", "run") and not target:
            target = "-3.4,0" if re.search(r"\bleft\b", rest) else "3.4,0" if re.search(r"\b(right|away|off|leaves|exits?|flees?)\b", rest) else "0,0" if re.search(r"\b(enters?|in|comes|arriv\w*)\b", rest) else "1.8,0"
        if v in ("throw", "drop", "toss_up", "give") and thing:
            scene["props"][thing] = scene["props"][thing] or who
        if v == "drop" and scene["beats"] and scene["beats"][-1].get("outcome") == "bonk":
            continue                                         # "tosses it up and drops it" is one action
        if v in ("throw", "give", "drop") and not thing:
            if not scene["props"]:
                continue
            thing = next(iter(scene["props"]))
        if v == "toss_up":
            target = "2.8,0"
        for i, d in enumerate(doers):
            scene["beats"].append({"kind": "action", "who": d, "verb": v, "target": others[0] if v in ("throw", "give") and others else target, "emotion": emotion(c), "with_previous": i > 0,
                                   "outcome": "bonk" if v == "toss_up" and re.search(r"\b(miss\w*|drops?|loses?|head|bonk\w*)\b", text, re.I) else "catch" if v in ("toss_up", "throw") else ""})
        found = True
    if not found and text.strip():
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
        if n and len(n.split()) <= 4 and n.lower() not in {x.lower() for x in out} and n.lower() not in ("note", "narration", "action", "scene", "setting"):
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
    return d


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
            scene["beats"].append({"kind": "line", "who": who, "text": p[k:k + 580], "emotion": emotion(how)})
