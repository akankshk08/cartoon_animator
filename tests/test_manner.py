"""Bearing that belongs to one character, faces that read as the mood they are meant to be, honest mouths, and sounds tied to the same moments."""
import cv2
import numpy as np
import pytest
from animora.audio import lipsync, sfx
from animora.engines import render2d
from animora.engines.camera import Camera
from animora.engines.face import FACE_KEYS
from animora.engines.performance import bake
from animora.engines.rigs import manner
from animora.engines.skeleton import J
from animora.schemas import Beat, Prop, Scene
from animora.story.build import design

KEYS = ("carriage", "ears_late", "tail_curl", "cheeks")


def fox(cid, **motion):
    c = design("Fox", 1, [], "fox").model_copy(update={"id": cid}, deep=True)
    assert c.appearance.species == "fox"
    for k, v in motion.items():
        setattr(c.appearance if k == "cheeks" else c.motion, k, v)
    return c


def alone(c, beats, lines=None, props=()):
    s = Scene(marks={c.id: (0, 0)}, beats=beats, props=list(props))
    return s, bake(s, {c.id: c}, lines or {}, 24)


def test_two_animals_of_one_kind_carry_themselves_differently_and_always_the_same_way():
    a, b = manner(fox("one")), manner(fox("two"))
    assert set(KEYS) <= set(a) and a == manner(fox("one"))
    assert sum(abs(a[k] - b[k]) > .1 for k in KEYS) >= 2


def test_the_users_choice_wins_and_a_locked_character_stays_as_it_was():
    assert manner(fox("one", carriage=-.8, cheeks=.9))["carriage"] == -.8 and manner(fox("one", cheeks=.9))["cheeks"] == .9
    c = fox("one")
    c.locked = True
    assert not any(manner(c)[k] for k in KEYS)


def test_head_carriage_moves_the_head():
    head = [alone(fox("one", carriage=v), [Beat(kind="pause", duration=1.0)])[1].actors["one"].joints[12, J["head"], 2] for v in (-1.0, 1.0)]
    assert head[1] > head[0] + .02


def test_anime_lids_slope_to_the_nose_when_angry_and_away_from_it_when_sad():
    import skia
    from animora.engines.anime2d import eye
    from animora.engines.draw2d import Ink
    for inner in (-1, 1):
        for tilt in (-.8, .9):
            sf = skia.Surface(300, 300)
            sf.getCanvas().clear(skia.ColorRED)
            eye(sf.getCanvas(), Ink("#1A1026", "anime"), 150, 150, 70, 80, gaze=(0, 0), iris="#8A5A1C", lid=.8, tilt=tilt, smile=0, pupil=1, w=2, skin="#E3A84A", inner=inner, soft=True)
            img = sf.makeImageSnapshot().toarray()[:, :, :3].astype(int)
            top = lambda x: int(np.nonzero(np.abs(img[:, x] - img[5, 5]).max(axis=1) > 60)[0][0])
            nose, temple = top(150 + inner * 45), top(150 - inner * 45)
            assert (nose - temple) * tilt > 0, (inner, tilt, nose, temple)


def test_drawn_lids_of_an_animal_say_angry_or_sad():
    """Measured on the finished picture: how much lower the lid is at the nose than at the temple."""
    slope = {}
    for mood in ("sad", "angry"):
        c = design("Lion", 1, [], "lion")
        s, b = alone(c, [Beat(id="b", kind="line", character=c.id, text="Oh no, my friend.", emotion=mood)], {"b": {"dur": 2.0, "cues": [(0, 2.0, "X")], "env": [.1] * 200}})
        a = b.actors[c.id]
        f = 20 + int(np.argmax(a.face[20:40, FACE_KEYS.index("lid")]))
        h, y = a.joints[f, J["head"]], float(a.head[f, 0])
        cam = Camera((h + np.array([np.cos(y), np.sin(y), 0]) * 2.4)[None], h[None], np.array([14.0]), np.array([2.4]), 0.0, 1.0)
        img = render2d.paint(s, {c.id: c}, b, cam, f, 0, 600, 600, {}, "cartoon")
        white = cv2.morphologyEx((img.min(axis=2) > 238).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
        n, lab, st, mid = cv2.connectedComponentsWithStats(white)
        eyes = sorted((k for k in range(1, n) if 150 < mid[k][1] < 420 and st[k][4] > 60), key=lambda k: -st[k][4])[:2]
        assert len(eyes) == 2, "both eyes are visible"
        got = []
        for k in eyes:
            xs = np.nonzero((lab == k).any(axis=0))[0]
            tops = np.array([np.nonzero(lab[:, x] == k)[0][0] for x in xs])
            q = len(xs) // 4
            left, right = tops[q:2 * q].mean(), tops[-2 * q:-q].mean()
            got.append(right - left if mid[k][0] < 300 else left - right)
        slope[mood] = float(np.mean(got))
    assert slope["angry"] > slope["sad"] + 4, slope


def test_every_line_says_where_its_mouth_came_from():
    assert lipsync.trust("phoneme-timings", .1)[0] > lipsync.trust("rhubarb", .9)[0] > lipsync.trust("rhubarb-phonetic", .9)[0] > lipsync.trust("audio-analysis", 1.0)[0] > 0
    assert lipsync.trust("rhubarb", .1)[0] < lipsync.trust("rhubarb", .9)[0]
    assert lipsync.trust("none", 1.0)[0] == 0


def test_the_sounds_of_a_push_follow_the_push():
    c = design("Pig", 1, [], "pig")
    s, b = alone(c, [Beat(id="p", kind="action", character=c.id, verb="push", target="log", to="2.5,0")], props=[Prop(id="log", kind="log", size=.3, at=(1.2, 0))])
    x = next(t for t in b.timed if t.beat.id == "p")
    ev = {k: [e for e in b.events if e["kind"] == k] for k in ("strain", "release", "roll", "drag")}
    go = x.t0 + x.haul.t_move
    assert len(ev["strain"]) == x.haul.tries and all(x.t0 + x.haul.t_grip <= e["t"] < go for e in ev["strain"])
    assert len(ev["release"]) == 1 and abs(ev["release"][0]["t"] - go) < .06
    moving = (ev["roll"] + ev["drag"])[0]
    step = np.linalg.norm(np.diff(b.props["log"]["pos"][:, :2], axis=0), axis=1)
    k = int(round(moving["t"] * 24))
    assert step[:max(0, k - 2)].max(initial=0) < .002, "nothing is heard rolling before it moves"
    end = k + int(moving["dur"] * 24)
    assert step[end + 3:].max(initial=0) < .02
    assert max(moving["pace"]) == 1 and len(moving["pace"]) > 3


def test_a_rolling_sound_is_loud_when_the_object_is_fast():
    y = sfx.roll(np.random.default_rng(1), 2.0, [0.0, .1, 1.0, 1.0, .1, 0.0])
    q = len(y) // 6
    assert np.abs(y[2 * q:4 * q]).mean() > 3 * np.abs(y[:q]).mean()


def test_a_running_cat_gathers_its_back_when_its_feet_come_together():
    c = design("Tiger", 1, [], "tiger")
    s, b = alone(c, [Beat(id="r", kind="action", character=c.id, verb="run", target="7,0")])
    x, a = b.timed[0], b.actors[c.id]
    mid = slice(int((x.t0 + .3 * (x.t1 - x.t0)) * 24), int((x.t0 + .75 * (x.t1 - x.t0)) * 24))
    sp, legs = a.x_spine[mid], a.x_legs[mid]
    arch = sp[:, 3, 2] - (sp[:, 0, 2] + sp[:, -1, 2]) / 2
    reach = legs[:, 2:, 3, 0].mean(axis=1) - legs[:, :2, 3, 0].mean(axis=1)           # from the hind feet to the front feet
    assert np.corrcoef(arch, reach)[0, 1] < -.4 and np.ptp(arch) > .06 * c.appearance.height


def test_a_long_sound_that_runs_into_a_pause_shuts_the_mouth(tmp_path):
    import soundfile as sf
    from animora.audio import dsp
    t = np.arange(int(1.5 * dsp.SR)) / dsp.SR
    sf.write(tmp_path / "a.wav", np.sin(2 * np.pi * 180 * t) * .5 * ((t < .4) | (t > 1.0)), dsp.SR)
    c = lipsync.gate([(0.0, 1.0, "E"), (1.0, 1.05, "A"), (1.05, 1.5, "D")], tmp_path / "a.wav")
    assert [v for _, _, v in c] == ["E", "X", "A", "D"] and abs(c[0][1] - .4) < .05 and c[1][1] == 1.0
    assert all(abs(c[k][1] - c[k + 1][0]) < 1e-9 for k in range(3))
