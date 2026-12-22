"""Version 2 motion: every body type, contact, and objects that only move when somebody moves them."""
import numpy as np
import pytest
from animora.engines import performance, qa_motion
from animora.engines.rigs import RIGS, SPECIES
from animora.schemas import Beat, Prop, Scene
from animora.story.build import build, design
from animora.story.screenplay import parse

FPS = 24


def act(i, who, verb, **k):
    return Beat(id=f"b{i}", kind="action", character=who, verb=verb, **k)


def errors(found):
    return [f"{f['code']}: {f['detail']}" for f in found if f["level"] == "error"]


@pytest.mark.parametrize("species", sorted(SPECIES))
def test_every_species_moves_without_sliding_and_really_pushes(species):
    c = design(species.title(), 0, [])
    s = Scene(marks={c.id: (-2.5, 0)}, props=[Prop(id="box", kind="box", size=.25, at=(0, 0)), Prop(id="apple", kind="apple", size=.08, at=(2.6, .2))],
              beats=[act(0, c.id, "push", target="box", to="1.2,0"), act(1, c.id, "run", target="apple"), act(2, c.id, "grab", target="apple"), act(3, c.id, "walk", target="-1,0"), act(4, c.id, "roar"), act(5, c.id, "eat", target="apple")])
    b = performance.bake(s, {c.id: c}, {}, FPS)
    found, m = qa_motion.check_bake(s, {c.id: c}, b)
    assert not found, found
    push, box = b.timed[0], b.props["box"]["pos"]
    before = int((push.t0 + push.haul.t_move) * FPS) - 1
    assert np.allclose(box[:before], box[0], atol=1e-3), "the box moved before anybody could push it"
    assert abs(box[-1, 0] - 1.2) < .05
    assert m["contacts"][0]["largest_gap_mm"] < 60


def test_skeletons_differ():
    """Distinct anatomy, not one body in different colours."""
    assert len({SPECIES[s]["rig"] for s in SPECIES}) == len(RIGS) - 1           # toon belongs to invented characters
    shapes = {(q["rig"], q["snout"], q.get("hair"), q["tail"], q["build"], q["ears"]) for q in (SPECIES[s] for s in ("lion", "snake", "fox", "tiger", "pig", "dinosaur"))}
    assert len(shapes) == 6


def test_a_check_notices_an_object_that_moves_by_itself():
    c = design("Bo", 0, [])
    s = Scene(marks={c.id: (-2, 0)}, props=[Prop(id="ball", kind="ball", at=(2, 0))], beats=[act(0, c.id, "wave"), act(1, c.id, "nod")])
    b = performance.bake(s, {c.id: c}, {}, FPS)
    assert not errors(qa_motion.check_bake(s, {c.id: c}, b)[0])
    b.props["ball"]["pos"][30:, 0] += np.linspace(0, 1, len(b.props["ball"]["pos"]) - 30)
    assert "moves_by_itself" in [f["code"] for f in qa_motion.check_bake(s, {c.id: c}, b)[0]]


STORY = """Title: The Stone Door

SCENE 1: At the old gate (ruins, morning)
Leo (happy): Good morning.
Sam (happy): Good morning, Leo.
Mia (excited): Look, a boulder.
Ravi (afraid): It is huge.
Tara (happy): We can move it.
[Leo the lion pushes the huge boulder]
[Sam the snake pulls the box to Mia]
[Everyone cheers]
[Leo gives the apple to Tara]
"""


def test_five_people_everyone_and_directions():
    scenes, cast, fresh = build(parse(STORY), [])
    s = scenes[0]
    ids = {c.name: c.id for c in cast}
    assert len(cast) == 5 and s.location == "ruins"
    assert {c.name: c.appearance.rig for c in cast}["Sam"] == "snake"
    assert {b.character for b in s.beats if b.verb == "cheer"} == set(ids.values())
    push, pull = (next(b for b in s.beats if b.verb == v) for v in ("push", "pull"))
    rock = next(p for p in s.props if p.kind == "rock")
    assert push.target == rock.id and rock.size > .6
    assert pull.to == ids["Mia"]
    b = performance.bake(s, {c.id: c for c in cast}, {x.id: {"dur": 1.2, "cues": [], "env": []} for x in s.beats if x.kind == "line"}, FPS)
    assert np.linalg.norm(b.props[rock.id]["pos"][-1, :2] - b.props[rock.id]["pos"][0, :2]) > .5
    assert not errors(qa_motion.check_bake(s, {c.id: c for c in cast}, b)[0])


def test_version_1_push_still_works():
    c = design("Old", 0, [])
    s = Scene(marks={c.id: (-1, 0)}, props=[Prop(id="box", kind="box", size=.28, at=(.5, 0))], beats=[act(0, c.id, "push", target="2.6,0")])
    b = performance.bake(s, {c.id: c}, {}, FPS)
    assert abs(b.props["box"]["pos"][-1, 0] - 2.6) < .1
