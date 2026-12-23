"""Skeleton families and species. A rig decides anatomy, posture, gait and how a character holds things.

Families that stand on two legs share the biped solver with their own posture; four-legged animals and snakes have
solvers of their own (quadruped.py, serpent.py)."""
from __future__ import annotations
import re, zlib
from dataclasses import dataclass


@dataclass(frozen=True)
class RigSpec:
    family: str                     # biped | quad | snake
    lean: float = 0.0               # resting angle of the spine, forward from vertical
    neck: float = 0.0               # neck length / height
    neck_fwd: float = 0.0           # how far the neck reaches forward, 0 = straight up
    arm: float = 0.0                # arm length / height; 0 = derived from the torso
    hock: bool = False              # walks on its toes: the ankle is a raised joint that bends backwards
    length: float = 0.0             # body length / height
    hands: str = "hands"            # hands | mouth: what it holds things with
    wings: bool = False
    stride: float = 1.0
    shoulder: float = .80           # shoulder half width / girth
    skull: tuple = (1.0, 1.0, 1.0)  # forward, side, up


RIGS = {
    "toon": RigSpec("biped"),
    "human": RigSpec("biped", neck=.035, arm=.40, shoulder=1.12, skull=(1.0, .94, 1.12)),
    "biped": RigSpec("biped", neck=.012, arm=.36, shoulder=.95),
    "dinosaur": RigSpec("biped", lean=.92, neck=.14, neck_fwd=.55, arm=.15, hock=True, hands="mouth", stride=1.05, shoulder=.62, skull=(1.05, .84, .82)),
    "bird": RigSpec("biped", lean=.55, neck=.05, neck_fwd=.15, arm=.46, hock=True, hands="mouth", wings=True, stride=.8, shoulder=.78),
    "quadruped": RigSpec("quad", neck=.13, neck_fwd=.62, hock=True, length=.70, hands="mouth"),
    "dragon": RigSpec("quad", neck=.24, neck_fwd=.45, hock=True, length=.85, hands="mouth", wings=True, skull=(1.05, .90, .88)),
    "snake": RigSpec("snake", length=3.0, hands="mouth", skull=(1.20, 1.10, .74)),
}


def spec(ch) -> RigSpec:
    return RIGS[ch.appearance.rig]


def manner(ch) -> dict[str, float]:
    """How this one carries itself, so that two of the same species are not twins: what the user set, else a small difference that always
    comes out the same for the same character. An approved design is left exactly as it was approved."""
    out = {}
    for i, (name, own) in enumerate((("carriage", ch.motion.carriage), ("ears_late", ch.motion.ears_late), ("tail_curl", ch.motion.tail_curl), ("cheeks", ch.appearance.cheeks))):
        q = (zlib.crc32(f"{name}:{ch.id}".encode()) % 1000) / 999 * 2 - 1
        out[name] = own if own is not None else 0.0 if ch.locked else .55 * (1 if q > 0 else -1) * (.45 + .55 * abs(q))
    return out


# Look, movement and voice tone for species people often write about. Every number is a starting point for the designer.
# colours: main, light, accent, nose, eyes, pattern
Q, B = "quadruped", "biped"
SPECIES: dict[str, dict] = {
    "lion": dict(rig=Q, build="athletic", snout="short", hair="mane", ears="round", tail="tuft", height=1.25, head=.175, girth=.150, legs=.36, limb=.052, colours=("#E3A84A", "#FBE7BE", "#B8472F", "#4A2A22", "#8A5A1C", "#9A4B1E"), weight=1.25, bounce=.8, pitch=-3.0, male=True),
    "tiger": dict(rig=Q, build="athletic", snout="short", pattern="stripes", ears="round", tail="long", height=1.15, head=.175, girth=.142, legs=.36, limb=.050, colours=("#F08A2C", "#FFF3DC", "#2F6F8F", "#7A3A34", "#3C8A4E", "#2B1C18"), weight=1.1, bounce=.95, pitch=-1.6, male=False),
    "leopard": dict(rig=Q, build="slim", snout="short", pattern="spots", ears="round", tail="long", height=1.0, head=.17, girth=.125, legs=.38, limb=.044, colours=("#EDBB57", "#FFF4DA", "#7A4FA0", "#5A3630", "#4E8C46", "#4A3018"), weight=.9, bounce=1.1, pitch=-.5, male=False),
    "fox": dict(rig=Q, build="slim", snout="long", ears="pointed", tail="brush", height=.80, head=.205, girth=.118, legs=.38, limb=.034, colours=("#E8632A", "#FFF6E8", "#2E8C7E", "#2A1A1C", "#B07A1E", "#3A2420"), weight=.65, bounce=1.35, pitch=2.0, male=False),
    "wolf": dict(rig=Q, build="athletic", snout="long", ears="pointed", tail="brush", height=1.0, head=.18, girth=.128, legs=.40, limb=.040, colours=("#7C8796", "#E9EEF4", "#A8463E", "#23232B", "#D6A52A", "#4B5361"), weight=.95, bounce=.95, pitch=-2.0, male=True),
    "dog": dict(rig=Q, build="athletic", snout="long", ears="flop", tail="long", height=.78, head=.215, girth=.130, legs=.36, limb=.042, colours=("#C98A4B", "#FCEBD0", "#3C74C4", "#2B1D1A", "#6A4420", "#7A4B26"), weight=.8, bounce=1.35, pitch=.8, male=True),
    "cat": dict(rig=Q, build="slim", snout="short", ears="pointed", tail="long", height=.62, head=.24, girth=.125, legs=.36, limb=.036, colours=("#8E93A8", "#F2F1F6", "#D65C7A", "#C77A80", "#6FB04A", "#5A5F74"), weight=.6, bounce=1.2, pitch=3.0, male=False),
    "pig": dict(rig=Q, build="barrel", snout="pig", ears="flop", tail="curl", height=.80, head=.225, girth=.195, legs=.24, limb=.050, colours=("#F3A0A6", "#FBC9C8", "#5B8E3E", "#D9707C", "#4A6FA0", "#B9626E"), weight=1.2, bounce=1.1, pitch=1.0, male=True),
    "horse": dict(rig=Q, build="athletic", snout="long", hair="crest", ears="pointed", tail="brush", height=1.9, head=.125, girth=.115, legs=.46, limb=.034, colours=("#9A623C", "#E8CDAA", "#3F6FA8", "#3A2622", "#5A3A20", "#3A241C"), weight=1.3, bounce=1.0, pitch=-1.5, male=True),
    "deer": dict(rig=Q, build="slim", snout="long", pattern="spots", ears="pointed", tail="puff", height=1.35, head=.145, girth=.095, legs=.48, limb=.026, colours=("#C78A52", "#FBEAD2", "#6A9A52", "#3A2622", "#5A3A20", "#FBEAD2"), weight=.8, bounce=1.2, pitch=1.6, male=False),
    "cow": dict(rig=Q, build="barrel", snout="pig", pattern="spots", ears="flop", tail="tuft", height=1.45, head=.155, girth=.160, legs=.34, limb=.044, colours=("#F4EFE8", "#FBE2D6", "#C84F3F", "#E3A0A0", "#4A3626", "#3B2E2C"), weight=1.5, bounce=.75, pitch=-1.2, male=False),
    "elephant": dict(rig=Q, build="barrel", snout="long", ears="flop", tail="tuft", height=2.1, head=.160, girth=.215, legs=.36, limb=.078, length=.56, colours=("#9AA5B8", "#C9D0DC", "#D88A3A", "#6B7488", "#5A4632", "#7A8498"), weight=1.8, bounce=.6, pitch=-4.0, male=True),
    "bear": dict(rig=B, build="barrel", snout="short", ears="round", tail="puff", height=1.7, head=.145, girth=.185, legs=.26, limb=.060, colours=("#8A5A3A", "#D9B48A", "#C9552F", "#2F1F1C", "#4A2E1A", "#5A3824"), weight=1.6, bounce=.7, pitch=-4.0, male=True),
    "rabbit": dict(rig=B, build="pear", snout="button", ears="long", tail="puff", height=.85, head=.20, girth=.145, legs=.28, limb=.040, colours=("#C9B8A8", "#FFF8EE", "#5C86C8", "#C77A80", "#7A4A30", "#9A8676"), weight=.6, bounce=1.5, pitch=3.2, male=False),
    "mouse": dict(rig=B, build="pear", snout="long", ears="round", tail="long", height=.60, head=.235, girth=.150, legs=.22, limb=.034, colours=("#A9A4B4", "#F1E6E4", "#D65C4A", "#E08A94", "#3A3040", "#7E7890"), weight=.5, bounce=1.4, pitch=4.2, male=True),
    "monkey": dict(rig=B, build="slim", snout="short", ears="round", tail="long", height=1.05, head=.175, girth=.115, legs=.33, limb=.036, colours=("#8A5A34", "#F1CDA2", "#3FA06A", "#4A2A22", "#5A3A20", "#5E3A20"), weight=.75, bounce=1.4, pitch=1.6, male=True),
    "frog": dict(rig=B, build="round", snout="button", ears="none", tail="none", height=.62, head=.24, girth=.190, legs=.26, limb=.040, colours=("#6DB84A", "#EAF3B8", "#D86A3A", "#3E7A2C", "#C98A1E", "#3E7A2C"), weight=.7, bounce=1.5, pitch=.5, male=True),
    "robot": dict(rig=B, build="barrel", snout="button", ears="none", tail="none", height=1.3, head=.165, girth=.150, legs=.30, limb=.045, colours=("#9FB4C8", "#E6EEF4", "#E8A33A", "#3A4656", "#2FA8D8", "#5A6E84"), weight=1.3, bounce=.4, pitch=-1.0, male=True),
    "snake": dict(rig="snake", build="slim", snout="serpent", pattern="bands", ears="none", tail="none", height=.86, head=.150, girth=.078, legs=0, limb=.03, colours=("#5FAE5A", "#F2EDB0", "#C94F7C", "#2E5A34", "#D8A21E", "#2F6E46"), weight=.7, bounce=.9, pitch=.6, male=False),
    "dinosaur": dict(rig="dinosaur", build="athletic", snout="jaw", pattern="bands", ears="none", tail="heavy", height=1.75, head=.150, girth=.140, legs=.42, limb=.050, colours=("#4FA59A", "#E9F0C2", "#D8703A", "#24514E", "#E0A92E", "#2C6E74"), weight=1.6, bounce=.75, pitch=-3.6, male=True),
    "crocodile": dict(rig=Q, build="barrel", snout="jaw", pattern="scales", ears="none", tail="heavy", height=.62, head=.235, girth=.190, legs=.24, limb=.055, length=1.7, colours=("#5E8A48", "#E6E2B0", "#C8553A", "#33502C", "#D8B02E", "#3E6234"), weight=1.4, bounce=.6, pitch=-3.0, male=True),
    "bird": dict(rig="bird", build="round", snout="beak", ears="none", tail="brush", height=.62, head=.215, girth=.170, legs=.20, limb=.020, colours=("#3E8FD0", "#FFF3D6", "#F2B632", "#F2A02E", "#4A2E1A", "#235C96"), weight=.45, bounce=1.4, pitch=3.8, male=False),
    "owl": dict(rig="bird", build="round", snout="beak", ears="pointed", tail="brush", height=.75, head=.235, girth=.185, legs=.13, limb=.024, colours=("#A87B52", "#F4E3C4", "#6A4FA0", "#D89A2E", "#E8A020", "#6E4A30"), weight=.7, bounce=.8, pitch=-1.0, male=True),
    "penguin": dict(rig="bird", build="round", snout="beak", ears="none", tail="puff", height=.85, head=.18, girth=.185, legs=.10, limb=.026, colours=("#2E3A52", "#FFFFFF", "#F2A02E", "#F2A02E", "#4A2E1A", "#1E2638"), weight=.9, bounce=1.1, pitch=1.2, male=True),
    "dragon": dict(rig="dragon", build="athletic", snout="jaw", pattern="scales", hair="crest", ears="horns", tail="heavy", height=1.9, head=.125, girth=.115, legs=.34, limb=.044, colours=("#8E4FB8", "#F4D9A0", "#E0672E", "#4A2464", "#F0B429", "#5E2F86"), weight=1.5, bounce=.8, pitch=-3.4, male=True),
    "human": dict(rig="human", build="slim", snout="human", hair="short", ears="human", tail="none", clothing="shirt", height=1.65, head=.092, girth=.088, legs=.46, limb=.026, colours=("#D9A077", "#E8B791", "#3C7FB8", "#B9785A", "#4A3020", "#2E1D18"), weight=1.0, bounce=.9, pitch=0, male=True),
}
SPECIES["child"] = {**SPECIES["human"], "height": 1.15, "head": .130, "girth": .105, "legs": .38, "limb": .030, "pitch": 2.6, "weight": .7, "bounce": 1.25}
ALIASES = {"leopard": "leopard|cheetah|jaguar|panther", "lion": "lion|lioness|singh|शेर|सिंह|ಸಿಂಹ", "tiger": "tiger|tigress|बाघ|ಹುಲಿ", "fox": "fox|vixen|लोमड़ी|ನರಿ", "wolf": "wolf|jackal|coyote|भेड़िया|ತೋಳ",
           "dog": "dog|puppy|hound|कुत्ता|ನಾಯಿ", "cat": "cat|kitten|बिल्ली|ಬೆಕ್ಕು", "pig": "pig|piglet|hog|boar|सूअर|ಹಂದಿ", "horse": "horse|pony|unicorn|donkey|zebra|घोड़ा|ಕುದುರೆ", "deer": "deer|fawn|antelope|gazelle|हिरण|ಜಿಂಕೆ",
           "cow": "cow|bull|buffalo|ox|calf|goat|sheep|गाय|ಹಸು", "elephant": "elephant|rhino|hippo|हाथी|ಆನೆ", "bear": "bear|panda|भालू|ಕರಡಿ", "rabbit": "rabbit|bunny|hare|खरगोश|ಮೊಲ", "mouse": "mouse|rat|squirrel|hamster|चूहा|ಇಲಿ",
           "monkey": "monkey|ape|gorilla|chimp|बंदर|ಕೋತಿ", "frog": "frog|toad|turtle|tortoise|मेंढक|ಕಪ್ಪೆ", "robot": "robot|android|रोबोट|ರೋಬೋಟ್", "snake": "snake|serpent|cobra|python|viper|साँप|सांप|ಹಾವು",
           "dinosaur": "dinosaur|dino|t-?rex|raptor|डायनासोर|ಡೈನೋಸಾರ್", "crocodile": "crocodile|alligator|lizard|मगरमच्छ|ಮೊಸಳೆ", "owl": "owl|उल्लू|ಗೂಬೆ", "penguin": "penguin|duck|goose|पेंगुइन|ಬಾತುಕೋಳಿ",
           "bird": "bird|parrot|sparrow|crow|eagle|hen|chicken|rooster|pigeon|चिड़िया|तोता|ಹಕ್ಕಿ|ಗಿಳಿ", "dragon": "dragon|ड्रैगन|ಡ್ರ್ಯಾಗನ್", "child": "boy|girl|child|kid|schoolboy|schoolgirl|लड़का|लड़की|बच्चा|ಹುಡುಗ|ಹುಡುಗಿ|ಮಗು",
           "human": "man|woman|human|person|farmer|teacher|king|queen|wizard|knight|doctor|grandmother|grandfather|mother|father|आदमी|औरत|ಮನುಷ್ಯ|ಹೆಂಗಸು"}


def species_of(name: str, text: str = "") -> str:
    """The animal a name or description points at: "Leo the lion", "Raja, a tiger", or a character simply called Fox."""
    def first(s):
        hits = [(m.start(), k) for k, rx in ALIASES.items() if (m := re.search(rf"(?<!\w)(?:{rx})(?!\w)", s, re.I))]
        return min(hits)[1] if hits else ""
    if got := first(name):
        return got
    n = re.escape(name)
    kinds = "|".join(ALIASES.values())
    for rx in (rf"(?<!\w){n}\s*(?:,|is|was|\(|-|—)?\s*(?:the|a|an)\s+(?:[\w'-]+\s+){{0,3}}?({kinds})(?!\w)", rf"(?<!\w)({kinds})\s*,?\s*(?:named|called)?\s*,?\s+{n}(?!\w)", rf"(?<!\w){n}\s*\(\s*(?:the|a|an)?\s*(?:[\w'-]+\s+){{0,3}}?({kinds})(?!\w)"):
        if m := re.search(rx, text, re.I):
            return first(m[1])
    return ""
