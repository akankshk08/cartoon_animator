"""Pictures and sounds: every species, thing and place is really drawn, styles differ, and voices, music and stems behave."""
import typing
import cv2
import numpy as np
import pytest
from animora.api import board
from animora.audio import acting, dsp, mixer, music, sfx
from animora.engines import camera, filmlook, performance, render2d
from animora.engines.rigs import SPECIES
from animora.schemas import Beat, Location, Prop, Scene, Shot
from animora.story.build import design

SR = mixer.SR


def picture(raw):
    return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR).astype(int)


def draw(sc, ch, look="cartoon", i=4, type="wide"):
    bk = performance.bake(sc, ch, {}, 24)
    a = next(iter(ch))
    cam = camera.plan(Shot(id="s", start_beat=sc.beats[0].id, type=type, subject=a, group=[a]), bk, ch, 0, bk.n, 16 / 9)
    return np.array(render2d.paint(sc, ch, bk, cam, i, i, 480, 270, {}, look))[..., :3].astype(int)


@pytest.fixture(scope="module")
def fox():
    c = design("Fox", 0, [])
    return {c.id: c}


def scene(ch, **k):
    a = next(iter(ch))
    return Scene(id="q", marks={a: (0, 0)}, beats=[Beat(id="x", kind="pause", character=a, duration=1)], **k)


def test_every_species_has_its_own_outline():
    seen = {}
    for s in sorted(SPECIES):
        im = picture(board.portrait(design(s.title(), 0, []), "happy", "side"))
        g = cv2.resize(im.astype(np.uint8), (48, 60)).astype(int)
        for other, q in seen.items():
            assert np.abs(q - g).mean() > 1.5, f"{s} and {other} are drawn alike"
        seen[s] = g


def test_drawing_styles_are_different_drawings(fox):
    a, b = (draw(scene(fox), fox, look, type="medium") for look in ("cartoon", "anime"))
    assert np.abs(a - b).mean() > 3


def test_every_place_and_time_is_different(fox):
    got = {p: draw(scene(fox, location=p), fox) for p in typing.get_args(Location)}
    names = list(got)
    assert all(np.abs(got[a] - got[b]).mean() > 6 for i, a in enumerate(names) for b in names[:i])
    day, night = (draw(scene(fox, time=t), fox) for t in ("day", "night"))
    assert day.mean() > night.mean() + 25


@pytest.mark.parametrize("kind", typing.get_args(Prop.model_fields["kind"].annotation))
def test_every_thing_is_drawn(fox, kind):
    empty, full = draw(scene(fox), fox), draw(scene(fox, props=[Prop(id="thing", kind=kind, size=.3, at=(1.2, -.3))]), fox)
    assert (np.abs(empty - full).sum(axis=2) > 40).sum() > 60


def test_expressions_change_the_face():
    c = design("Girl", 0, [])
    f = {m: picture(board.portrait(c, m, "front"))[:240] for m in ("neutral", "happy", "sad", "angry", "afraid", "surprised")}
    ks = list(f)
    assert all((np.abs(f[a] - f[b]).sum(axis=2) > 60).sum() > 80 for i, a in enumerate(ks) for b in ks[:i])


def test_film_look_blurs_only_what_moves():
    def at(x):
        im = np.full((180, 320, 3), 90, np.uint8)
        im[::12, :, :], im[:, ::16, :] = 130, 60
        cv2.circle(im, (x, 90), 22, (250, 200, 40), -1)
        return im
    now = at(150)
    moving, still = filmlook.shutter(at(132), now, at(168)), filmlook.shutter(now, now, now)
    assert np.array_equal(still, now)
    d = np.abs(moving.astype(int) - now).sum(axis=2)
    assert d[60:120, 110:190].mean() > 5 * max(.1, d[:, :60].mean())
    assert np.abs(filmlook.grade(now, "sad").astype(int) - filmlook.grade(now, "happy")).mean() > 2


def tone(d=1.6):
    """Something voice-like: a buzzing 140 Hz source with two resonances and a little melody."""
    t = np.arange(int(d * SR)) / SR
    f = 140 * (1 + .08 * np.sin(2 * np.pi * 1.3 * t))
    x = sum(np.sin(k * 2 * np.pi * np.cumsum(f) / SR) * (np.exp(-((k * 140 - 600) / 300) ** 2) + .5 * np.exp(-((k * 140 - 1500) / 400) ** 2)) for k in range(1, 25))
    return (x / np.abs(x).max() * .4).astype(np.float32)


def test_feelings_are_more_than_pitch_and_volume():
    raw = tone()
    say = lambda mood, how="": acting.perform(raw, 0, 0, acting.performance(mood, how, 1.0), 1.0, seed=3)

    def buzz(x):                                                     # how strongly the vocal cords repeat: near 1 when voiced, near 0 for breath
        got = []
        for k in range(9600, len(x) - 9600, 4800):
            w = x[k:k + 2400] - x[k:k + 2400].mean()
            got.append(max(np.corrcoef(w[:1800], w[lag:lag + 1800])[0, 1] for lag in range(200, 600, 2)))
        return float(np.median(got))
    calm, whisper, cry = say("neutral"), say("neutral", "whisper"), say("sad", "cry")
    assert buzz(whisper) < buzz(calm) - .3, "a whisper is breath, not a quiet voice"
    def depth(x):                                                    # how much the loudness goes up and down
        e = np.array([dsp.rms(x[k:k + 960]) for k in range(4800, len(x) - 4800, 960)])
        return e.std() / e.mean()
    assert depth(cry) > 2 * depth(calm), "sobbing breaks the voice up"
    assert acting.performance("angry", "", 0.0) == acting.performance("neutral", "", 0.0)


def test_music_follows_the_story():
    x = music.film_score([(0, 16, "tense")], 16, 5, [(0, 8, .1), (8, 16, .95)])
    assert x.shape == (16 * SR, 2) and np.isfinite(x).all()
    assert dsp.rms(x[9 * SR:15 * SR].ravel()) > dsp.rms(x[SR:7 * SR].ravel())
    assert np.array_equal(x, music.film_score([(0, 16, "tense")], 16, 5, [(0, 8, .1), (8, 16, .95)])), "the same film must get the same music"
    other = music.film_score([(0, 16, "gentle")], 16, 5, [(0, 8, .1), (8, 16, .95)])
    assert abs(np.corrcoef(x[:, 0], other[:, 0])[0, 1]) < .5


def test_effects_are_real_sounds():
    r = lambda: np.random.default_rng(2)
    for f in (sfx.footstep, sfx.whoosh, sfx.boing, sfx.bonk, sfx.thud, sfx.catch, sfx.pop, sfx.roll, sfx.drag, sfx.rustle, sfx.door, sfx.shatter, sfx.roar, sfx.flap, sfx.slither, sfx.punch, sfx.clap, sfx.crunch, sfx.effort, sfx.splash, sfx.riser, sfx.boom):
        x = f(r())
        assert np.isfinite(x).all() and dsp.rms(x) > .002 and np.abs(x).max() <= 1.6, f.__name__
    low, high = (np.abs(np.fft.rfft(sfx.footstep(r(), heavy=h), 48000)) for h in (2.0, .5))
    assert low[:200].sum() / low.sum() > high[:200].sum() / high.sum(), "a heavy animal steps deeper"


def test_stems_add_up_to_the_film_and_music_makes_room(tmp_path):
    import soundfile
    tr, d = mixer.Tracks(6), 6
    t = np.arange(d * SR) / SR
    tr.add("dialogue", np.sin(2 * np.pi * 220 * t[:2 * SR]) * .3, 2)
    tr.add("music", np.sin(2 * np.pi * 330 * t) * .2, 0)
    tr.add("cartoon", np.sin(2 * np.pi * 500 * t[:SR // 2]) * .3, 5, pan=-.8)
    tr.add("ambience", np.random.default_rng(1).normal(0, .01, len(t)), 0)
    y, levels = mixer.mixdown(tr, {"music": 1.0, "reverb": .2, "ambience": 1.0})
    mixer.write_stems(tr, tmp_path)
    s = {k: soundfile.read(tmp_path / f"stem_{k}.wav")[0] for k in mixer.STEMS}
    total = sum(s.values())
    assert np.corrcoef(total[:, 0], y[:, 0])[0, 1] > .97
    m = s["music"]
    assert dsp.rms(m[int(2.7 * SR):int(3.7 * SR)].ravel()) < .5 * dsp.rms(m[int(.3 * SR):int(1.3 * SR)].ravel())
    fx = s["sfx"][int(5.05 * SR):int(5.4 * SR)]
    assert dsp.rms(fx[:, 0]) > dsp.rms(fx[:, 1])
    assert abs(levels["loudness_lufs"] + 16) < 1.5
