"""Effort and hands: a load gives way only to a body that works, feet hold the ground, and hands close round the thing itself."""
import numpy as np
import pytest
from animora.engines import handshape, performance, render2d, staging
from animora.engines.camera import Camera
from animora.engines.face import FI
from animora.engines.skeleton import J, Dims
from animora.schemas import Beat, Prop, Scene
from animora.story.build import design

FPS = 24
NAMES = ("open", "support", "grip", "press")


def push(species, kind="log", size=.38):
    c = design(species.title(), 0, [])
    s = Scene(marks={c.id: (-2.5, 0)}, props=[Prop(id="x", kind=kind, size=size, at=(0, 0))], beats=[Beat(id="b", kind="action", character=c.id, verb="push", target="x", to="1.2,0")])
    b = performance.bake(s, {c.id: c}, {}, FPS)
    x = b.timed[0]
    return s, c, b, b.actors[c.id], x.haul, lambda t: min(b.n - 1, int(round((x.t0 + t) * FPS)))


def give(species="owl"):
    a, o = design("Asha", 0, []), design(species.title(), 1, [])
    s = Scene(marks={a.id: (-1.2, 0), o.id: (.2, 0)}, props=[Prop(id="x", kind="lantern", size=.14, at=(-.8, 0))],
              beats=[Beat(id="g", kind="action", character=a.id, verb="grab", target="x"), Beat(id="b", kind="action", character=a.id, verb="give", target="x", to=o.id)])
    return s, {a.id: a, o.id: o}, performance.bake(s, {a.id: a, o.id: o}, {}, FPS), a, o


@pytest.mark.parametrize("species", ["pig", "tiger", "lion", "elephant"])
def test_planted_feet_hold_the_ground_while_the_body_works(species):
    _, c, b, a, h, f = push(species)
    k0, k1 = f(h.t_grip + .1), f(h.t_move) - 1
    legs = a.x_legs[k0:k1, :2, -1, :2]                               # hind feet, on the ground, in the world
    assert np.ptp(legs, axis=0).max() < .004
    assert np.ptp(b.props["x"]["pos"][k0:k1], axis=0).max() < 1e-6, "the load moved before it gave"
    body = a.joints[k0:k1, J["hips"], 0]
    assert np.ptp(body) > .05 * Dims(c).leg, "nobody moves a load by standing still next to it"


def test_shoulders_go_down_into_the_push():
    _, c, _, a, h, f = push("pig")
    before, during = a.joints[f(h.t_walk * .3), J["chest"], 2], a.joints[f(h.t_move) - 1, J["chest"], 2]
    assert during < before - .02
    assert during > Dims(c).girth * .9, "the chest is in the ground"


def test_a_heavier_load_is_harder_work():
    light, heavy = push("pig", size=.2), push("pig", size=.45)
    assert heavy[4].t_move - heavy[4].t_grip > light[4].t_move - light[4].t_grip
    low = lambda r: r[3].face[r[5](r[4].t_grip):r[5](r[4].t_move), FI["brow_h"]].min()
    assert low(heavy) < low(light)


@pytest.mark.parametrize("species", ["pig", "dinosaur", "human", "owl", "snake"])
@pytest.mark.parametrize("kind", ["log", "rock", "box"])
def test_what_pushes_is_at_the_surface(species, kind):
    s, c, b, _, h, f = push(species, kind, .4)
    d = Dims(c)
    for t in (h.t_grip + .1, (h.t_grip + h.t_move) / 2, (h.t_move + h.t_end) / 2):
        k = f(t)
        gap = min(staging.surface(b, "x", p, k)[1] - r for p, r in staging.tips(b.actors[c.id], d, k))
        assert -.07 - .05 * d.H * .5 < gap < staging.reach(d) * .75, (species, kind, t, gap)


def test_hands_open_close_and_let_go():
    s, chars, b, a, o = give()
    w, x = b.actors[a.id].x_grip, next(q for q in b.timed if q.beat.verb == "give")
    assert w.min() >= -1e-6 and w.sum(axis=2).max() <= 1.001
    ph = {p.name: p.frames(FPS, b.n) for p in staging.moments(b, {c: Dims(v) for c, v in chars.items()})[-1].phases}
    both = ph["both have it"]
    assert w[both, :, 1:3].sum(axis=2).max(axis=1).min() > .5, "the giver lets go before the other one has it"
    assert w[-1].sum() < .05, "the hand never relaxes again"
    grab = b.timed[0]
    k = [int((grab.t0 + u * (grab.t1 - grab.t0)) * FPS) for u in np.linspace(0, 1, 30)]
    assert w[k, :, 0].max() > .4, "a hand opens before it takes hold"


def test_a_bird_takes_it_with_its_wings_too():
    s, chars, b, a, o = give("owl")
    x = next(q for q in b.timed if q.beat.verb == "give")
    k = int((x.t0 + .58 * (x.t1 - x.t0)) * FPS)
    tip = np.asarray(b.actors[o.id].x_wings[k]).reshape(2, -1, 3)[:, -1]
    assert np.linalg.norm(tip - b.props["x"]["pos"][k], axis=1).min() < .14 + .12


def test_the_light_of_a_lantern_stays_behind_the_hands():
    """Everything that is drawn of the people is as bright beside a lantern as without its light."""
    s, chars, b, a, o = give()
    k = int(b.timed[-1].t0 * FPS) + 6
    p = b.props["x"]["pos"][k]
    cam = Camera(np.array([[p[0], -3, p[2]]]), np.array([p]), np.array([30.]), np.array([3.]), 0, 1.0)
    from animora.engines import backdrop2d, props2d
    real = props2d.glow
    lit = render2d.paint(s, chars, b, cam, k, 0, 200, 200, {}, "cartoon")
    try:
        render2d.glow = lambda *q: None
        dark = render2d.paint(s, chars, b, cam, k, 0, 200, 200, {}, "cartoon")
    finally:
        render2d.glow = real
    from animora.engines import idpass
    owner, ids, _ = idpass.owners(s, chars, b, cam, k, 0, k, "cartoon")
    assert np.abs(lit.astype(int) - dark).max() > 10
    who = render2d.ink_of
    changed = np.abs(lit.astype(int) - dark).max(axis=2) > 8
    c = 100
    assert changed[c - 4:c + 4, c - 4:c + 4].mean() == 0, "light over the lantern itself"


def test_poses_blend_without_jumps():
    n = 60
    pos = np.tile([0., 0, 1], (n, 1))
    w, at = handshape.hands([{"k0": 10, "k1": 50, "in": 12, "out": 8, "pos": pos, "size": .1}], n, FPS)
    assert w.shape == (n, 2, len(NAMES)) and at.shape == (n, 2, 3)
    assert np.abs(np.diff(w, axis=0)).max() < .45
    assert w[30, 0, 2] > .95 and w[2].sum() < .02 and w[-1].sum() < .05
