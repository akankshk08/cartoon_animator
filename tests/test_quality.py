"""Breaks finished work on purpose: every fault must be found, and healthy work must pass."""
import copy
import numpy as np
import pytest
from animora import demo, production
from animora.engines import edit, qa, shots
from animora.engines.skeleton import J
from animora.engines.locomotion import *                                          # noqa: F401,F403 (import check)

FPS = 24


def codes(found):
    return {x["code"] for x in found}


def test_the_demo_performance_is_clean(baked):
    built, problems, metrics = baked
    assert not problems, problems
    for m in metrics["motion"].values():
        for v in m.values():
            assert v.get("max_foot_slide_mm", 0) < 32 and v.get("max_speed_m_s", 0) < 8


@pytest.fixture
def scene(baked):
    s = baked[0][0]
    return s["scene"], s["chars"], copy.deepcopy(s["bake"])


def test_motion_faults_are_found(scene):
    sc, ch, bake = scene
    a = bake.actors["zuzu"]
    clean = copy.deepcopy(bake)
    a.joints[40:, :, 0] += 1.5
    assert "teleport" in codes(qa.check_bake(sc, ch, bake)[0])
    bake.actors["zuzu"] = copy.deepcopy(clean.actors["zuzu"])
    bake.actors["zuzu"].joints[:, :, 2] -= .2
    assert "ground_penetration" in codes(qa.check_bake(sc, ch, bake)[0])
    bake.actors["zuzu"] = copy.deepcopy(clean.actors["zuzu"])
    bake.actors["zuzu"].joints[:, :, 2] += .4
    assert "floating" in codes(qa.check_bake(sc, ch, bake)[0])
    bake.actors["zuzu"] = copy.deepcopy(clean.actors["zuzu"])
    pl = bake.actors["zuzu"].planted
    k = int(np.where(pl[1:, 0] & pl[:-1, 0])[0][3])
    bake.actors["zuzu"].joints[k + 1:, J["l_foot"], 0] += .06
    assert "foot_slide" in codes(qa.check_bake(sc, ch, bake)[0])
    bake.actors["zuzu"] = copy.deepcopy(clean.actors["zuzu"])
    bake.actors["zuzu"].joints = bake.actors["grumbo"].joints + .02
    assert "bodies_overlap" in codes(qa.check_bake(sc, ch, bake)[0])
    bake.actors["zuzu"].joints[5] = np.nan
    assert "invalid_pose" in codes(qa.check_bake(sc, ch, bake)[0])
    assert not qa.check_bake(sc, ch, clean)[0]


def test_camera_that_loses_the_subject_is_found(scene, baked):
    it = baked[0][0]["items"][1]
    cam = copy.deepcopy(it["cam"])
    assert not qa.check_camera(it["shot"], cam, scene[2], it["a"], it["b"], scene[1])
    cam.look[:] += [4, 0, 0]
    assert codes(qa.check_camera(it["shot"], cam, scene[2], it["a"], it["b"], scene[1])) == {"subject_out_of_frame"}


def test_the_camera_never_crosses_the_line(baked):
    """All cameras of a scene stay on the audience side, so nobody swaps sides between shots."""
    for s in baked[0]:
        for it in s["items"]:
            assert (it["cam"].eye[:, 1] < s["bake"].actors[it["shot"].subject].joints[it["a"]:it["b"], J["hips"], 1]).all()


@pytest.fixture(scope="module")
def clip(baked, tmp_path_factory):
    """One real shot, rendered small, and its frames."""
    s, d = baked[0][0], tmp_path_factory.mktemp("clip")
    it = {**s["items"][1], "clip": d / "shot.mp4"}
    size = (640, 360)
    shots.render_2d([it], s["scene"], s["chars"], s["bake"], size, d / "w", production.Control())
    import cv2
    v, F = cv2.VideoCapture(str(it["clip"])), []
    while (r := v.read())[0]:
        F.append(r[1])
    return s, it, size, F


def spoil(clip, tmp_path, change):
    import cv2
    s, it, size, F = clip
    F, files = change([f.copy() for f in F]), []
    for i, f in enumerate(F):
        files.append(tmp_path / f"{i:05d}.png")
        cv2.imwrite(str(files[-1]), f)
    out = tmp_path / "bad.mp4"
    edit.encode_frames(files, out, size, FPS)
    return codes(qa.check_frames(it["shot"], out, it["cam"], s["bake"], it["a"], it["b"], s["chars"], size, it["b"] - it["a"])[0])


def test_picture_faults_are_found(clip, tmp_path):
    s, it, size, F = clip
    assert not qa.check_frames(it["shot"], it["clip"], it["cam"], s["bake"], it["a"], it["b"], s["chars"], size, it["b"] - it["a"])[0]

    def black(F):
        F[10][:] = 0
        return F

    def noise(F):
        F[12] = np.random.default_rng(1).integers(0, 255, F[12].shape, np.uint8)
        return F

    def freeze(F):
        return F[:8] + [F[8]] * (len(F) - 8)

    def recolour(F):
        return [f[:, :, ::-1] for f in F]
    for name, change, want in (("black", black, "blank_frames"), ("noise", noise, "damaged_frames"), ("freeze", freeze, "frozen"), ("short", lambda F: F[:-5], "frame_count"), ("recolour", recolour, "identity_colour")):
        d = tmp_path / name
        d.mkdir()
        assert want in spoil(clip, d, change), name
    (tmp_path / "junk.mp4").write_bytes(b"not a film")
    assert codes(qa.check_frames(it["shot"], tmp_path / "junk.mp4", it["cam"], s["bake"], it["a"], it["b"], s["chars"], size, 10)[0]) == {"unreadable"}


def test_a_damaged_shot_is_repaired_by_itself(baked, people, tmp_path, monkeypatch):
    """The first render of one shot is spoiled; the production loop must notice and make only that shot again."""
    s = {**baked[0][0]}
    s["items"] = [{**i, "clip": tmp_path / f"{i['key']}.mp4"} for i in s["items"][1:3]]
    real, calls = shots.render_2d, []

    def sloppy(items, *a):
        real(items, *a)
        calls.append([i["shot"].id for i in items])
        if len(calls) == 1:
            items[0]["clip"].write_bytes(items[0]["clip"].read_bytes()[:900])
    monkeypatch.setattr(production.shotlib, "render_2d", sloppy)
    p = demo.project("2d")
    p.output.height = 360
    fixes, problems = [], []
    production.render_scene(s, s["items"], (640, 360), p, tmp_path / "w", fixes, problems, {}, production.Control(), [])
    assert calls[1:] == [[s["items"][0]["shot"].id]] and len(fixes) == 1 and not problems


def test_unrepairable_shots_are_flagged_not_hidden(baked, tmp_path, monkeypatch):
    s = {**baked[0][0]}
    s["items"] = [{**s["items"][1], "clip": tmp_path / "x.mp4"}]
    monkeypatch.setattr(production.shotlib, "render_2d", lambda items, *a: items[0]["clip"].write_bytes(b"junk"))
    p, problems = demo.project("2d"), []
    p.output.height = 360
    production.render_scene(s, s["items"], (640, 360), p, tmp_path / "w", [], problems, {}, production.Control(), [])
    assert codes(problems) == {"unreadable"} and problems[0]["level"] == "error"


def test_sound_faults_are_found():
    good = {"peak_dbfs": -1.5, "loudness_lufs": -16, "voice_over_bed_db": 14}
    step = {"track": "foley", "t": 1.0, "sound": "step"}
    assert not qa.check_mix(good, [step], [(1.0, "step")], FPS)
    assert codes(qa.check_mix({"peak_dbfs": 0, "loudness_lufs": -8, "voice_over_bed_db": 2}, [{**step, "t": 1.2}], [(1.0, "step")], FPS)) == {"clipping", "loudness", "dialogue_masked", "effect_out_of_sync"}


def test_missing_voices_are_found():
    sc = demo.project("2d").scenes[0]
    assert codes(qa.check_script(sc, {}, "en")) == {"dialogue_missing"}


@pytest.mark.parametrize("name,text", [("Noto Sans", "Is that the last mango?"), ("Noto Sans Devanagari", "क्या यह आखिरी आम है?"), ("Noto Sans Kannada", "ಇದು ಕೊನೆಯ ಮಾವು!")])
def test_burned_subtitles_have_their_letters(tmp_path, name, text):
    """The bundled fonts hold every letter of the three languages, so no box characters appear."""
    from PIL import ImageFont
    from pathlib import Path
    f = Path(edit.__file__).parent / "fonts" / (name.replace(" ", "") + "-Bold.ttf")
    font, missing = ImageFont.truetype(str(f), 40), ImageFont.truetype(str(f), 40).getmask("\uffff").getbbox()
    for ch in set(text) - set(" ?!"):
        assert bytes(font.getmask(ch)) != bytes(font.getmask("\uffff")), ch
