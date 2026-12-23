"""The camera must stay out of bodies, and heads must not swing round the front to look at something behind them."""
import math
import numpy as np
from animora.engines import masks, performance, qa
from animora.engines.camera import Camera
from animora.engines.locomotion import same_side
from animora.engines.skeleton import J, Dims
from animora.schemas import Beat, Scene, Shot
from animora.story.build import design


def two():
    a, b = design("Fox", 0, [], "fox").model_copy(update={"id": "a"}), design("Tiger", 1, [], "tiger").model_copy(update={"id": "b"})
    s = Scene(id="s", marks={"a": (0, 1.5), "b": (0, 0)}, beats=[Beat(id="p", kind="pause", duration=1.0)])
    return {"a": a, "b": b}, performance.bake(s, {"a": a, "b": b}, {}, 24)


def view(bk, eye, at):
    n = bk.n
    return Camera(np.tile(np.array(eye, float), (n, 1)), np.tile(np.array(at, float), (n, 1)), np.full(n, 40.0), np.full(n, 2.0), False, 16 / 9)


def test_a_camera_inside_a_neighbour_is_an_error():
    ch, bk = two()
    dims, head = {c: Dims(ch[c]) for c in ch}, bk.actors["a"].joints[0, J["head"]]
    body = bk.actors["b"].x_spine[0].mean(axis=0)
    shot = Shot(id="x", type="wide", subject="a", start_beat="p")
    codes = lambda cam: {f["code"] for f in qa.check_camera(shot, cam, bk, 0, bk.n, ch)}
    inside = view(bk, body, head)
    assert masks.distance(inside, 0, bk, dims, "b", 0) < 0 and "camera_in_body" in codes(inside)
    close = view(bk, body - [0, dims["b"].girth + .15, 0], head)
    assert "camera_in_body" in codes(close)
    free = view(bk, head + [0, 4, 0], head)
    assert masks.distance(free, 0, bk, dims, "b", 0) > 3 and not {"camera_in_body", "lens_blocked"} & codes(free)


def test_a_body_that_fills_the_picture_is_found_wherever_its_joints_are():
    ch, bk = two()
    dims, head = {c: Dims(ch[c]) for c in ch}, bk.actors["a"].joints[0, J["head"]]
    body = bk.actors["b"].x_spine[0].mean(axis=0)
    cam = view(bk, body - [0, dims["b"].girth + .45, 0], head)
    assert .42 < masks.in_the_way(cam, 0, bk, dims, "a", 0) < 1


def test_a_head_keeps_its_side_for_something_behind():
    now, seen = -1.0, []
    for deg in range(-150, -211, -5):                              # it passes right behind the back
        rel = (math.radians(deg) + math.pi) % (2 * math.pi) - math.pi
        now = same_side(rel, now)
        seen.append(now)
    assert max(seen) < 0 and same_side(.8, -1.0) == .8


def test_no_head_snaps_when_a_pushed_load_lies_behind():
    from animora.schemas import Prop
    for kind in ("tiger", "pig", "dinosaur", "elephant"):
        for x in (-2.2, 2.2):
            a = design("One", 0, [], kind).model_copy(update={"id": "a"})
            s = Scene(id="s", marks={"a": (x, -.4)}, props=[Prop(id="log", kind="log", size=.26, at=(0, 0))], beats=[Beat(id="p", kind="action", character="a", verb="push", target="log", direction="right" if x > 0 else "left")] if "direction" in Beat.model_fields else [Beat(id="p", kind="action", character="a", verb="push", target="log")])
            bk = performance.bake(s, {"a": a}, {}, 24)
            v = np.abs(np.diff(np.unwrap(bk.actors["a"].head[:, 0]))).max() * 24
            assert v < 22, (kind, x, v)
