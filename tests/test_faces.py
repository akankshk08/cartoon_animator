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
    assert [qa.has_hue(c) for c in ("#9AA5B8", "#C9C2B8", "#23262E", "#2E3A52", "#F4F4F4")] == [False] * 5
    assert [qa.has_hue(c) for c in ("#E07A2F", "#D9A441", "#5FA35A", "#E79AAE")] == [True] * 4


def flicker(tmp_path, frames):
    import subprocess
    from animora.config import settings
    path = tmp_path / "clip.mp4"
    n, h, w, _ = frames.shape
    subprocess.run([settings.ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "24", "-i", "-", "-pix_fmt", "yuv420p", "-crf", "12", str(path)], input=frames.astype(np.uint8).tobytes(), check=True)
    ch = cast("Fox", "Pig")
    a, b = ch
    bk = performance.bake(scene({a: (-1, 0), b: (1, 0)}, dict(character=a, verb="nod")), ch, {}, 24)
    shot = Shot(id="x", start_beat="b0", type="wide", subject=a, group=[a, b])
    return [f["code"] for f in qa.check_frames(shot, path, correct.camera.plan(shot, bk, ch, 0, n, 16 / 9), bk, 0, n, ch, (w, h), n, still_ok=True)[0]]


def test_a_pulsing_picture_is_flicker_and_a_passing_body_is_not(tmp_path):
    base = np.linspace(60, 200, 320)[None, None, :, None] * np.ones((24, 180, 1, 3))
    pulse = base + np.where(np.arange(24) % 2, 9, -9)[:, None, None, None]
    assert "flicker" in flicker(tmp_path, pulse.clip(0, 255))
    passing = base.copy()
    for k in range(6, 12):                                       # something large and dark jumps through the left third of the picture
        passing[k, 20:170, (k - 6) * 20:(k - 6) * 20 + 90] = 20
    assert abs(np.diff(passing.mean(axis=(1, 2, 3)), 2)).max() > 6
    assert "flicker" not in flicker(tmp_path, passing)


def test_heavy_animals_take_longer_to_turn():
    ch = cast("Elephant", "Cat")
    a, b = ch
    bk = performance.bake(scene({a: (-3, 0), b: (3, 0)}, dict(character=a, verb="walk", target="-6,0"), dict(character=b, verb="walk", target="6,0")), ch, {}, 24)
    fastest = {c: np.abs(np.diff(np.unwrap(bk.actors[c].yaw))).max() * 24 for c in ch}
    assert 0 < fastest[a] < 4.5, "an elephant spun round like a toy"
