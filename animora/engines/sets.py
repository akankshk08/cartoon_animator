"""Set dressing shared by the 2D and 3D renderers: every location is a list of pieces with world positions."""
from __future__ import annotations
import numpy as np
from ..schemas import Scene

# sky top, sky bottom, ground near, ground far, sun colour, shade tint, light strength
TIMES = {
    "morning": ("#7CC6EE", "#FDEBC8", "#8CCB5E", "#B9DF8A", "#FFE9B8", "#5A6FA8", 1.0),
    "day": ("#4FA9E8", "#CDEBFA", "#7CC052", "#A9D97C", "#FFF6DC", "#4C68A4", 1.0),
    "sunset": ("#5C4B94", "#FFB07A", "#7D9A4A", "#C9A45C", "#FFC27A", "#5B3F7E", .95),
    "night": ("#0E1838", "#39508A", "#2E5548", "#3F6C66", "#AFC4FF", "#141B40", .55)}
GROUND = {"meadow": None, "pond": None, "forest": ("#5E8F46", "#7FA95C"), "street": ("#8D93A3", "#A9AEBC"), "room": ("#B98352", "#C99565"), "beach": ("#EBD19A", "#F3E0B5"),
          "cave": ("#5B566E", "#77708C"), "ruins": ("#8FA05E", "#C2BE8C"), "snowfield": ("#E6EFF8", "#F6FAFF"), "school": ("#D9B98A", "#E6CFA6")}
SURFACE = {"meadow": "grass", "pond": "grass", "forest": "leaves", "street": "stone", "room": "wood", "beach": "sand", "cave": "stone", "ruins": "stone", "snowfield": "snow", "school": "sand"}
AMBIENCE = {"meadow": ["birds", "breeze"], "pond": ["water", "breeze", "frogs"], "forest": ["birds", "leaves"], "street": ["city"], "room": ["room"], "beach": ["waves", "breeze"], "cave": ["cave"], "ruins": ["breeze", "birds"], "snowfield": ["wind"], "school": ["birds", "breeze"]}
INDOORS = ("room", "cave")


def pieces(scene: Scene) -> list[dict]:
    """Back-to-front list of {kind, x, y, s (size, metres), seed}. y > 0 is behind the actors."""
    rng = np.random.default_rng(sum(map(ord, scene.id + scene.location)))
    out: list[dict] = []

    def put(kind, x, y, s, **kw):
        out.append({"kind": kind, "x": float(x), "y": float(y), "s": float(s), "seed": int(rng.integers(1 << 30)), **kw})

    loc = scene.location
    if loc in ("meadow", "pond", "forest"):
        for y, h, n in ((60, 11, 5), (38, 7, 5), (24, 3.8, 5)):
            for i in range(n):
                put("hill", (i - (n - 1) / 2) * y * .62 + rng.uniform(-3, 3), y, h * rng.uniform(.75, 1.15))
    if loc == "meadow":
        put("tree", 4.9, 4.6, 4.6)
        for x, y, s in ((-7.5, 9, 4.2), (-11, 13, 5), (9.5, 12, 5), (1.0, 17, 4.6), (-3.2, 20, 5)):
            put("tree", x, y, s)
        put("fence", -4.4, 5.6, 1.0, n=7)
        for _ in range(9):
            put("bush", rng.uniform(-9, 9), rng.uniform(5.5, 11), rng.uniform(.5, .95))
        put("rock", -2.5, 2.3, .34)
        put("rock", 6.6, 2.6, .5)
    elif loc == "pond":
        put("water", 3.6, 6.4, 4.6)
        put("tree", -5.2, 4.4, 4.8)
        for x, y, s in ((-9, 11, 5), (9.5, 12.5, 5), (12, 9, 4.2)):
            put("tree", x, y, s)
        for x in np.linspace(-1.4, 7.6, 11):
            put("reed", x + rng.uniform(-.2, .2), rng.uniform(3.4, 3.9), rng.uniform(.6, 1.05))
        for _ in range(6):
            put("bush", rng.uniform(-10, -2), rng.uniform(5, 9), rng.uniform(.5, .9))
        put("rock", 2.6, 2.7, .42)
        put("rock", -2.9, 2.9, .30)
    elif loc == "forest":
        for i in range(16):
            put("tree", -13 + i * 1.75 + rng.uniform(-.5, .5), rng.uniform(4.2, 14), rng.uniform(4.2, 6.4))
        for _ in range(12):
            put("bush", rng.uniform(-9, 9), rng.uniform(3, 8), rng.uniform(.4, .9))
        for _ in range(6):
            put("mushroom", rng.uniform(-5, 5), rng.uniform(1.6, 3), rng.uniform(.14, .26))
    elif loc == "street":
        for i in range(8):
            put("house", -14 + i * 4.0, 7.5 + (i % 2) * .4, rng.uniform(4.2, 6.2))
        for x in (-7, 0.5, 8):
            put("lamp", x, 3.4, 3.1)
        put("pavement", 0, 3.0, 1.0)
    elif loc == "room":
        put("wall", 0, 4.2, 3.6)
        put("window", -1.9, 4.15, 1.3)
        put("shelf", 2.4, 4.0, 1.7)
        put("sofa", -.2, 3.2, 1.0)
        put("lampstand", 4.0, 3.2, 1.7)
        put("rug", 0, .6, 2.6)
    elif loc == "beach":
        put("sea", 0, 14, 40)
        for x, y, s in ((-5.4, 4.4, 4.2), (6.6, 5.4, 4.8)):
            put("palm", x, y, s)
        for _ in range(5):
            put("rock", rng.uniform(-7, 7), rng.uniform(3, 6), rng.uniform(.2, .5))
    elif loc == "cave":
        put("cavewall", 0, 11.0, 7.5)
        for x, y, h in ((-6.6, 6.2, 3.4), (-4.6, 8.0, 2.4), (5.4, 6.6, 3.2), (7.4, 4.8, 3.9), (2.6, 9.0, 1.9)):
            put("stalagmite", x, y, h)
        for x, y, h in ((-5.4, 7.0, 2.2), (-2.6, 9.0, 1.7), (.8, 8.4, 2.5), (3.8, 7.4, 1.8), (6.4, 6.2, 2.7)):
            put("stalactite", x, y, h, z=5.6)
        for x, y, h in ((-3.4, 5.2, .70), (-7.6, 4.6, .95), (3.9, 5.0, .85), (6.0, 3.6, .60)):
            put("crystal", x, y, h)
        for _ in range(7):
            put("rock", rng.uniform(-8, 8), rng.uniform(2.6, 7), rng.uniform(.18, .55))
    elif loc == "ruins":
        for y, h, n in ((60, 12, 5), (36, 6, 5)):
            for i in range(n):
                put("hill", (i - (n - 1) / 2) * y * .62 + rng.uniform(-3, 3), y, h * rng.uniform(.75, 1.15))
        put("arch", 1.2, 8.6, 5.2)
        for x, y, h in ((-6.2, 5.2, 3.6), (-3.7, 6.2, 1.7), (5.4, 5.6, 3.9), (8.2, 7.4, 2.4), (-9.4, 8.6, 4.2)):
            put("column", x, y, h)
        put("brokenwall", -5.0, 9.8, 2.2, n=5)
        put("brokenwall", 6.8, 10.4, 2.6, n=5)
        for _ in range(7):
            put("block", rng.uniform(-8, 8), rng.uniform(3.0, 7), rng.uniform(.22, .48))
        for x, y, s in ((-12, 14, 5.4), (11.5, 14, 5.8)):
            put("tree", x, y, s)
        for _ in range(8):
            put("bush", rng.uniform(-10, 10), rng.uniform(6, 11), rng.uniform(.4, .8))
    elif loc == "snowfield":
        for y, h, n in ((62, 17, 5), (40, 8, 5), (24, 3.4, 5)):
            for i in range(n):
                put("peak" if y > 50 else "hill", (i - (n - 1) / 2) * y * .62 + rng.uniform(-3, 3), y, h * rng.uniform(.75, 1.2))
        for x, y, s in ((-6.0, 5.2, 4.4), (-8.6, 8.6, 5.2), (-3.6, 11.5, 4.6), (5.6, 5.0, 4.8), (8.8, 8.2, 5.4), (3.0, 13, 5.0), (12, 11, 5.4)):
            put("pine", x, y, s)
        for _ in range(8):
            put("drift", rng.uniform(-8, 8), rng.uniform(2.4, 8), rng.uniform(.5, 1.2))
        put("rock", 3.2, 3.2, .42)
    elif loc == "school":
        put("schoolhouse", 0, 10.5, 4.4)
        for x, y, s in ((-8.6, 7.6, 4.8), (8.8, 7.8, 5.0), (12.5, 11, 5.4), (-12.5, 11, 5.4)):
            put("tree", x, y, s)
        put("fence", -8.6, 5.4, 1.0, n=5)
        put("fence", 5.4, 5.4, 1.0, n=5)
        put("flagpole", 4.3, 7.4, 4.6)
        put("bench", -3.4, 4.2, 1.0)
        for _ in range(6):
            put("bush", rng.choice((-1, 1)) * rng.uniform(4.4, 9), rng.uniform(8.2, 9.4), rng.uniform(.5, .8))
    if loc == "ruins":
        for _ in range(60):
            put("tuft", rng.uniform(-9, 9), rng.uniform(.9, 9), rng.uniform(.10, .20))
    if loc in ("meadow", "pond", "forest"):
        for _ in range(110):
            y = rng.uniform(-1.6, 9)
            if loc == "pond" and y > 3.2 and out:
                y = rng.uniform(-1.6, 3.1)
            put("flower" if rng.random() < .22 else "tuft", rng.uniform(-9, 9), y if abs(y) > .55 else .9 + abs(y), rng.uniform(.10, .22))
    if loc not in INDOORS:
        for i in range(6):
            put("cloud", -26 + i * 10 + rng.uniform(-3, 3), 70, rng.uniform(4, 7), z=float(rng.uniform(15, 27)))
    return sorted(out, key=lambda q: -q["y"])
