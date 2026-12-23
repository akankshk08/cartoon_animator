"""What counts as seen. Every case here is one in which a film once looked finished although the audience could not follow it."""
from types import SimpleNamespace
import numpy as np
import pytest
from animora import production
from animora.engines import correct, critic, director, idpass, phases, shots, staging
from animora.engines.camera import Camera
from animora.engines.performance import Bake, bake
from animora.engines.skeleton import Dims
from animora.schemas import Appearance, Beat, Character, Output, Prop, Scene, Shot


def who(name, rig="human", **k):
    return Character(id=name.lower(), name=name, appearance=Appearance(rig=rig, **k))


CAST = {"ravi": who("Ravi"), "mina": who("Mina")}
DIMS = {c: Dims(v) for c, v in CAST.items()}
act = lambda c, verb, target=None, **k: Beat(kind="action", character=c, verb=verb, target=target, **k)
LONE = SimpleNamespace(fps=24, n=48, actors={}, props={}, timed=[])


def filmed(n, x=0.0, z=.8, d=6.0, az=0.0, fov=36.0):
    look = np.tile([x, 0, z], (n, 1)).astype(float)
    return Camera(look + [d * np.sin(np.radians(az)), -d * np.cos(np.radians(az)), .3], look, np.full(n, fov), np.full(n, d), 0, 16 / 9)


def item(kind, a, b, cam=None, sid="s1", beat="b1", subject=None):
    return {"shot": Shot(id=sid, start_beat=beat, type=kind, subject=subject), "cam": cam, "a": a, "b": b}


def told(monkeypatch, what, seen, items, partner=None, prop=None, ph=(), frames=(1, 2)):
    """coverage with invented measurements, so that only the rule is tested."""
    monkeypatch.setattr(staging, "moments", lambda *a: [staging.Moment("b1", what, "a", list(frames), partner, prop, phases=list(ph))])
    monkeypatch.setattr(staging, "look", lambda m, cam, a, b, *r: [{"frame": k, "covered_by": [], **seen(k)} for k in m.frames if a <= k < b])
    return staging.coverage(items, LONE, {})[0]


FULL = {"actor": 1.0, "partner": 1.0, "prop": 1.0, "contact": 1.0, "face": 1.0, "partner_face": 1.0, "body": .8, "pair": .6, "face_size": .2, "partner_face_size": .2}


# ---------- nothing is approved because nobody looked ----------
@pytest.mark.parametrize("kind", ["insert", "extreme_close_up", "wide"])
def test_a_chase_that_nobody_sees_is_not_shown(monkeypatch, kind):
    r = told(monkeypatch, "chase", lambda k: {"actor": 0.0, "partner": 0.0}, [item(kind, 0, 4)], "b")
    assert r["shown"] is False
    assert told(monkeypatch, "chase", lambda k: {"actor": .9, "partner": .8}, [item(kind, 0, 4)], "b")["shown"]      # a chase needs no object


def test_a_missing_measurement_is_unknown_and_unknown_never_passes(monkeypatch):
    r = told(monkeypatch, "push", lambda k: {"actor": .9, "prop": .9}, [item("wide", 0, 4)], prop="log")
    assert not r["shown"] and "not measured" in r["why"]
    assert not told(monkeypatch, "push", lambda k: {}, [item("insert", 0, 4)], prop="log")["shown"]


def test_a_real_chase_behind_the_camera_is_not_shown():
    s = Scene(title="t", beats=[act("ravi", "chase", "mina")], marks={"ravi": (-1.6, 0), "mina": (.4, 0)})
    bk = bake(s, CAST, {}, 24)
    b = s.beats[0].id
    for x, good in ((60.0, False), (0.0, True)):
        r = next(r for r in staging.coverage([item("wide", 0, bk.n, filmed(bk.n, x, d=14), beat=b)], bk, DIMS) if r["action"] == "chase")
        assert r["shown"] is good, r


# ---------- phases, in a row, across cuts ----------
PH = [phases.Phase("first", 0, .4, ("actor",)), phases.Phase("last", 1.0, 1.4, ("actor",))]


@pytest.mark.parametrize("bad,name", [(range(0, 10), "first"), (range(24, 36), "last")])
def test_one_good_phase_does_not_stand_in_for_another(monkeypatch, bad, name):
    r = told(monkeypatch, "fall", lambda k: {"actor": 0.0 if k in bad else 1.0, "body": .8}, [item("wide", 0, 48)], ph=PH)
    assert not r["shown"] and [p["phase"] for p in r["phases"] if not p["shown"]] == [name]


def test_flicker_is_not_a_hold_and_a_cut_starts_the_count_again(monkeypatch):
    one = [phases.Phase("hold", 0, .5, ("actor",))]
    assert not told(monkeypatch, "fall", lambda k: {"actor": float(k % 3 > 0), "body": .8}, [item("wide", 0, 48)], ph=one)["shown"]
    split = [item("wide", 0, 6), item("medium", 6, 48, sid="s2")]
    three = lambda lo, hi: (lambda k: {"actor": float(lo <= k < hi), "body": .8})
    assert not told(monkeypatch, "fall", three(3, 9), split, ph=one)["shown"]        # three frames before the cut and three after it
    r = told(monkeypatch, "fall", three(3, 11), split, ph=one)
    assert r["shown"] and r["phases"][0]["shots"] == ["s1", "s2"]


@pytest.mark.parametrize("fps,frames", [(24, 4), (25, 4), (30, 5), (12, 2)])
def test_the_length_of_a_look_follows_the_frame_rate(fps, frames):
    assert phases.Phase("x", 0, 2, ("actor",)).need(fps, 999) == frames
    assert phases.Phase("x", 0, 2, ("actor",), hold=.5).need(fps, 999) == round(.5 * fps)      # a hold that is meant is longer
    hit = phases.Phase("x", 1, 1, ("actor",), impact=True)
    assert len(hit.frames(fps, 999)) >= 3 and hit.need(fps, 999) == 2                 # an impact lives from the pictures on either side


def test_a_cutaway_that_hides_a_phase_is_found(monkeypatch):
    away = [item("wide", 0, 20), item("reaction", 20, 48, sid="s2")]
    r = told(monkeypatch, "fall", lambda k: {"actor": float(k < 20), "body": .8}, away, ph=PH)
    assert not r["shown"] and r["phases"][1]["shots"] == ["s2"]


def test_a_shot_that_watches_somebody_else_is_not_blamed():
    s = Scene(title="t", beats=[act("ravi", "fall")], marks={"ravi": (0, 0), "mina": (1.5, 0)})
    bk = bake(s, CAST, {}, 24)
    assert staging.check_action(Shot(start_beat=s.beats[0].id, type="reaction", subject="mina"), filmed(bk.n, 9), bk, 0, bk.n, DIMS) == []


# ---------- size, cover and touch are three things ----------
def test_tiny_is_not_hidden_and_a_detail_is_no_group_picture(monkeypatch):
    hold = [phases.Phase("hold", 0, .5, ("actor", "partner", "face", "partner_face", "contact"), pair=.3, face=.04)]
    seen = lambda **k: (lambda f: {**FULL, **k})
    r = told(monkeypatch, "hug", seen(pair=.08, face_size=.01), [item("wide", 0, 48)], "b", ph=hold)
    assert not r["shown"] and {q["why"] for q in r["phases"][0]["missing"]} == {"too small"}
    assert told(monkeypatch, "hug", seen(), [item("wide", 0, 48)], "b", ph=hold)["shown"]
    assert not told(monkeypatch, "hug", seen(partner_face=0.0), [item("wide", 0, 48)], "b", ph=hold)["shown"]      # both faces, not one shape
    r = told(monkeypatch, "hug", seen(contact=0.0, gap=.4), [item("wide", 0, 48)], "b", ph=hold)
    assert r["phases"][0]["missing"][0]["why"] == "apart"
    assert not told(monkeypatch, "hug", seen(actor=0.0), [item("insert", 0, 48)], "b", ph=hold)["shown"]


def test_a_close_shot_proves_the_touch_only(monkeypatch):
    two = [phases.Phase("both have it", 0, .4, ("prop", "contact"), True), phases.Phase("receiver has it", 1, 1.4, ("partner", "prop"), gives_to="b")]
    hands = lambda k: {"prop": .3, "prop_clear": .95, "contact": .9, "actor": .05, "partner": .05, "holder": "b"}
    r = told(monkeypatch, "give", hands, [item("insert", 0, 48)], "b", "lamp", ph=two)
    assert [p["shown"] for p in r["phases"]] == [True, False]
    r = told(monkeypatch, "give", lambda k: {**FULL, "holder": "a"}, [item("wide", 0, 48)], "b", "lamp", ph=two)
    assert not r["shown"] and "changed hands" in r["why"]


def pushed():
    s = Scene(title="t", beats=[act("ravi", "push", "box")], marks={"ravi": (-1.6, 0)}, props=[Prop(id="box", kind="box", size=.3, at=(0, 0))])
    cast = {"ravi": CAST["ravi"]}
    return s, cast, bake(s, cast, {}, 24)


def test_a_push_has_effort_movement_and_result_from_its_own_timeline():
    s, cast, bk = pushed()
    rows = lambda items: staging.coverage(items, bk, DIMS)[0]
    x = bk.timed[0]
    r = rows([item("wide", 0, bk.n, filmed(bk.n, .3), beat=s.beats[0].id)])
    assert r["shown"] and [p["phase"] for p in r["phases"]] == ["effort", "first movement", "result"]
    assert abs(r["phases"][0]["to"] - (x.t0 + x.haul.t_move)) < .08
    k = int((x.t0 + x.haul.t_move) * 24) - 2
    off = [item("wide", 0, k, filmed(k, 40), beat=s.beats[0].id), item("wide", k, bk.n, filmed(bk.n - k, .3), "s2", s.beats[0].id)]
    r = rows(off)
    assert not r["shown"] and not r["phases"][0]["shown"] and r["phases"][2]["shown"]
    r = rows([item("wide", 0, bk.n, filmed(bk.n, .3, d=60), beat=s.beats[0].id)])                                                                                    # an extreme wide
    assert not r["shown"] and any(q["why"] == "too small" for p in r["phases"] for q in p["missing"])
    assert staging.coverage([item("wide", 0, bk.n, filmed(bk.n, .3, d=24), beat=s.beats[0].id)], bk, DIMS, own=True)[0]["phases"][2]["missing"] == []      # the user may want it that small


def test_every_action_is_measured_or_named():
    verbs = ["push", "fall", "stumble", "jump", "roar", "wave", "dance", "climb"]
    s = Scene(title="t", beats=[act("ravi", v, "box" if v == "push" else None) for v in verbs], marks={"ravi": (-1.6, 0)}, props=[Prop(id="box", kind="box", size=.3, at=(0, 0))])
    bk = bake(s, {"ravi": CAST["ravi"]}, {}, 24)
    known, open_ = {m.what for m in staging.moments(bk, DIMS)}, {q["action"] for q in staging.unsupported(bk)}
    assert known | open_ == set(verbs) and not known & open_ and "wave" in open_


def test_toss_up_is_release_and_flight():
    s = Scene(title="t", beats=[act("ravi", "toss_up", "ball")], marks={"ravi": (0, 0)}, props=[Prop(id="ball", kind="ball", size=.12, held_by="ravi")])
    bk = bake(s, {"ravi": CAST["ravi"]}, {}, 24)
    m = staging.moments(bk, DIMS)[0]
    assert [p.name for p in m.phases][:2] == ["release", "flight"]
    z = bk.props["ball"]["pos"][:, 2]
    fl = m.phases[1].frames(24, bk.n)
    assert z[fl[len(fl) // 2]] > z[m.phases[0].frames(24, bk.n)[0]] + .2


# ---------- the drawn shapes ----------
def test_drawn_shapes_agree_with_the_finished_picture_and_ignore_a_glow():
    from animora.engines import render2d
    s = Scene(title="t", beats=[Beat(kind="pause", duration=1)], marks={"ravi": (-.4, 0), "mina": (.4, 0)}, props=[Prop(id="lamp", kind="lantern", size=.14, held_by="ravi")])
    bk = bake(s, CAST, {}, 24)
    cam = filmed(bk.n, d=5)
    owner, ids, full = idpass.owners(s, CAST, bk, cam, 5, 5, 0, "cartoon")
    assert set(ids) == {"ravi", "mina", "lamp"}
    r = idpass.SHEET
    from animora.engines.masks import frame_of
    t, b, l, w = frame_of(owner)
    with_, without = (render2d.paint(s, {c: v for c, v in CAST.items()}, bk2, cam, 5, 5, w - l, b - t, {}, "cartoon").astype(int) for bk2 in (bk, SimpleNamespace(**{**vars(bk), "actors": {"mina": bk.actors["mina"]}})))
    changed = np.abs(with_ - without).max(axis=2) > 60
    mine = owner[t:b, l:w] == ids["ravi"]
    assert (changed & mine).sum() / mine.sum() > .85
    glow = full["lamp"].sum() / (np.pi * (.14 * .5 / np.tan(np.radians(18)) / 5 * r) ** 2)
    assert glow < 2.5, "the light around a lantern is not the lantern"


# ---------- three plans, the user's own shots, one verdict ----------
def test_the_users_own_shot_is_measured_and_never_changed():
    s, cast, bk = pushed()
    mine = Shot(id="mine", start_beat=s.beats[0].id, type="close_up", subject="ravi", azimuth=12)
    sh, _, bad, change = correct.frame(mine, bk, cast, 0, bk.n, 16 / 9, own=True)
    assert sh == mine and change is None
    s.shots = [mine]
    p = SimpleNamespace(output=Output(quality="custom", height=360), mode="2d")
    s2, sc, bk2, ranges, *_ = production.build_scene(s, cast, {}, p)
    items = production.plan_shots(s2, sc, bk2, ranges, (640, 360), p, __import__("pathlib").Path("."), [], [])
    assert [i["shot"] for i in items] == [mine]


def test_a_missing_phase_gets_one_short_shot_of_its_own():
    s, cast, bk = pushed()
    x = bk.timed[0]
    k = int((x.t0 + x.haul.t_move) * 24) + 6
    sh = lambda i, beat=s.beats[0].id: Shot(id=i, start_beat=beat, type="medium", subject="ravi")
    items = [{"shot": sh("s1"), "a": 0, "b": k, "cam": filmed(k, 40), "bad": []}, {"shot": sh("s2"), "a": k, "b": bk.n, "cam": filmed(bk.n - k, .3), "bad": []}]
    new, log = correct.cut_in(items, bk, cast, 16 / 9, 24)
    assert log and staging.coverage(new, bk, DIMS, thin=True)[0]["phases"][0]["shown"]
    assert new[0]["a"] == 0 and new[-1]["b"] == bk.n and all(p["b"] == q["a"] and len(p["cam"].eye) == p["b"] - p["a"] for p, q in zip(new, new[1:] + new[-1:]) if p is not q)
    assert all(p["b"] - p["a"] >= .85 * 24 - 1 for p in new)


def test_a_missing_action_can_never_look_ready():
    lost = {"not_shown": [{"scene": "s1", "shots": ["s1_s4"], "action": "push", "who": "ravi", "name": "Ravi", "phases": [{"phase": "effort", "must": True, "shown": False, "seconds": 3.2, "shot": "s1_s4", "missing": [{"part": "contact", "why": "covered", "value": .1, "least": .5}], "from": 3, "to": 4}]}]}
    r = critic.readiness([], [], {"pace": {"score": 99}}, {"blockers": []}, Output(quality="custom", height=1080), True, lost)
    assert r["technical"] == "passed" and r["publication"] == "not ready"
    assert r["verdict"]["state"] == "not ready" and r["verdict"]["parts"]["actions"]["state"] == "failed" and r["verdict"]["parts"]["technical"]["state"] == "passed"
    fix = r["verdict"]["parts"]["actions"]["items"][0]
    assert fix["shot"] == "s1_s4" and fix["t"] == 3.2 and "effort" in fix["text"]
    r = critic.readiness([], [], {"pace": {"score": 99}}, {"blockers": []}, Output(quality="custom", height=1080), True, {"not_shown": []})
    assert r["verdict"]["state"] == "waiting for a person" and r["verdict"]["parts"]["person"]["state"] == "open"


# ---------- the fingerprint of a shot ----------
def keyed(n=12, **k):
    prop = {"pos": np.zeros((n, 3)), "roll": np.zeros(n), "axis": np.zeros(n), "held": np.full(n, "", dtype=object), "gone": np.zeros(n)}
    return Bake(24, n, {}, {"p": {**prop, **k}}, [])


def test_every_change_of_the_picture_changes_the_right_shot_only():
    n, s = 12, Scene(title="t", beats=[Beat(kind="pause")])
    key = lambda bk, a=0, b=6: shots.shot_key(s, {}, bk, filmed(b - a), a, b, "2d", (640, 360), {})
    first, second = key(keyed()), key(keyed(), 6, 12)
    late = lambda v, at=9: np.where(np.arange(n) >= at, v, 0.0)
    for name, v in {"axis": np.full(n, .7), "roll": np.full(n, .7), "gone": np.full(n, .33), "pos": np.full((n, 3), .2), "held": np.array(["ravi"] * n, dtype=object)}.items():
        assert key(keyed(**{name: v})) != first, name
    for name in ("axis", "roll", "gone"):
        assert key(keyed(**{name: late(.7)})) == first and key(keyed(**{name: late(.7)}), 6, 12) != second, name
    a, b = (np.array(["".join(["ra", x])] * n, dtype=object) for x in ("vi", "vi"))
    assert key(keyed(held=a)) == key(keyed(held=b)) == key(keyed(held=np.array(["ravi"] * n))), "words count, not where they lie in memory"
    assert key(keyed(roll=np.full(n, -0.0))) == first
    assert key(keyed(axis=np.full(n, .7))) != key(keyed(roll=np.full(n, .7))), "one number in two tables is two different things"


def test_the_same_animation_is_never_rendered_twice():
    s, cast, _ = pushed()
    key = lambda bk: shots.shot_key(s, cast, bk, filmed(20), 0, 20, "2d", (640, 360), {})
    assert key(bake(s, cast, {}, 24)) == key(bake(s, cast, {}, 24))


def test_the_director_goes_near_for_a_handover():
    s = Scene(title="t", beats=[act("ravi", "give", "mina")], marks={"ravi": (-2.6, 0), "mina": (1.2, 0)}, props=[Prop(id="lamp", kind="lantern", size=.14, held_by="ravi")])
    shots_ = director.direct(s, CAST, "2d")
    assert [x.type for x in shots_] == ["establishing", "two_shot"] and shots_[1].at > .3
