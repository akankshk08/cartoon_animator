"""Faces must stay visible, whatever sticks out of somebody else's face, and short bodies must stay on the ground."""
import numpy as np
from animora.engines import correct, performance, qa
from animora.engines.qa_motion import muzzle_points
from animora.engines.skeleton import Dims
from animora.schemas import Beat, Scene, Shot
from animora.story.build import design


def cast(*names):
    out = {}
    for i, n in enumerate(names):
        c = design(n, i, list(out.values()))
        out[c.id] = c
    return out


def scene(marks, *beats):
    return Scene(id="s1", location="meadow", marks=marks, beats=[Beat(id=f"b{i}", kind="action", **b) for i, b in enumerate(beats)])


def test_a_trunk_in_front_of_a_face_is_found_and_framed_differently():
    ch = cast("Elephant", "Penguin")
    big, small = ch
    bk = performance.bake(scene({small: (-1.59, 0.0), big: (0.0, .12)}, dict(character=big, verb="cry"), dict(character=small, verb="nod")), ch, {}, 24)
    at, r = muzzle_points(bk.actors[big], Dims(ch[big]), 40)
    head = bk.actors[big].joints[40, 3]
    assert len(at) == len(r) and at[-1, 2] < head[2] - 1.5 * Dims(ch[big]).head, "the trunk hangs down from the face"
    shot = Shot(id="x", start_beat="b0", type="wide", subject=small, group=[small, big])
    found = qa.check_camera(shot, correct.camera.plan(shot, bk, ch, 0, 48, 16 / 9, 1.0), bk, 0, 48, ch)
    assert any(f["code"] == "face_hidden" for f in found)
    _, _, left, change = correct.frame(shot, bk, ch, 0, 48, 16 / 9)
    assert change and correct.cost(left) < correct.cost(found)


def test_a_trunk_that_goes_through_somebody_is_found():
    ch = cast("Elephant", "Rabbit")
    big, small = ch
    sc = scene({big: (0.0, 0.0), small: (-3.0, 0.0)}, dict(character=big, verb="look", target=small), dict(character=small, verb="nod"))
    bk = performance.bake(sc, ch, {}, 24)
    codes = lambda: [f["code"] for f in qa.check_bake(sc, ch, bk)[0]]
    assert "bodies_overlap" not in codes()
    tip = muzzle_points(bk.actors[big], Dims(ch[big]), 30)[0][-1]
    a = bk.actors[small]
    a.joints[:, :, :2] += (tip - a.joints[30, 3])[:2]            # the rabbit's head is put exactly where the trunk ends
    a.joints[:, :, 2] += tip[2] - a.joints[30, 3, 2]
    assert "bodies_overlap" in codes()


def test_very_short_legs_never_push_the_hips_into_the_ground():
    ch = cast("Penguin", "Duck", "Frog")
    ids = list(ch)
    bk = performance.bake(scene({c: (i * 1.6, 0.0) for i, c in enumerate(ids)}, *[dict(character=c, verb=v) for c in ids for v in ("dance", "laugh", "sneak")]), ch, {}, 24)
    for c in ids:
        assert bk.actors[c].joints[:, 0, 2].min() > Dims(ch[c]).foot, ch[c].name


def test_a_near_shot_of_a_turned_back_is_refused():
    ch = cast("Fox", "Pig")
    a, b = ch
    bk = performance.bake(scene({a: (-1, 0), b: (1, 0)}, dict(character=a, verb="look", target=b)), ch, {}, 24)
    shot = Shot(id="x", start_beat="b0", type="medium", subject=a, group=[a])
    behind = correct.camera.plan(shot, bk, ch, 0, 24, 16 / 9, 1.0)
    head = bk.actors[a].joints[:24, 3]
    yaw = bk.actors[a].head[:24, 0]
    behind.eye[:] = head - np.c_[np.cos(yaw), np.sin(yaw), np.zeros(24)] * 3
    behind.look[:] = head
    assert any(f["code"] == "back_of_head" for f in qa.check_camera(shot, behind, bk, 0, 24, ch))


def test_grey_characters_have_no_hue_to_lose():
    assert [qa.has_hue(c) for c in ("#9AA5B8", "#C9C2B8", "#23262E", "#F4F4F4")] == [False] * 4
    assert [qa.has_hue(c) for c in ("#E07A2F", "#D9A441", "#5FA35A", "#E79AAE")] == [True] * 4
