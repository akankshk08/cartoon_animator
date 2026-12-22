"""Direction, camera, corrections and critique on new stories: nothing here knows any demo film."""
import copy
import numpy as np
import pytest
from animora import production, quality
from animora.engines import camera, correct, critic, director, performance, qa, render2d
from animora.engines.skeleton import J
from animora.schemas import Beat, Output, Project, Prop, Scene, Shot
from animora.story.build import design

FPS = 24


def cast(*names):
    out = {}
    for i, n in enumerate(names):
        c = design(n, i, list(out.values()))
        out[c.id] = c
    return out


def story(chars, heatup=True):
    ids = list(chars)
    a, b = ids[0], ids[1]
    beats = [Beat(id="b0", kind="line", character=a, text="Is that path safe?", emotion="neutral"), Beat(id="b1", kind="line", character=b, text="It was safe yesterday.", emotion="neutral"),
             Beat(id="b2", kind="action", character=a, verb="walk", target="0.5,0"), Beat(id="b3", kind="line", character=b, text="Stop! Listen!", emotion="afraid" if heatup else "neutral"),
             Beat(id="b4", kind="action", character=a, verb="run", target="-2,0") if heatup else Beat(id="b4", kind="action", character=a, verb="look", target=b), Beat(id="b5", kind="line", character=a, text="Run and do not look back!", emotion="afraid" if heatup else "neutral")]
    return Scene(id="s1", location="forest", marks={c: (-2 + 1.9 * i, .4 * (i % 2)) for i, c in enumerate(ids)}, beats=beats)


def test_the_plan_follows_the_story():
    ch = cast("Fox", "Pig")
    hot, calm = (director.plan_scene(story(ch, h), ch) for h in (True, False))
    assert max(hot.tension) > max(calm.tension) + .2 and hot.music != calm.music and hot.lighting and hot.purpose and set(hot.objectives) == set(ch)
    mine = story(ch)
    mine.plan.purpose, mine.plan.music = "They must part", "gentle"
    kept = director.plan_scene(mine, ch)
    assert kept.purpose == "They must part" and kept.music == "gentle", "the user's own plan was replaced"


@pytest.mark.parametrize("mode", ["2d", "3d", "cinematic"])
def test_shots_vary_and_show_the_right_person(mode):
    ch = cast("Fox", "Pig", "Owl")
    sc = story(ch)
    shots = director.direct(sc, ch, mode)
    assert len({s.type for s in shots}) >= 3 and all(s.subject in ch or not s.subject for s in shots)
    by = {b.id: b for b in sc.beats}
    for s in shots:
        if s.type in ("close_up", "medium") and by[s.start_beat].kind == "line" and not s.at:
            assert s.subject == by[s.start_beat].character
    assert not any(x.type == y.type and x.subject == y.subject and x.azimuth == y.azimuth and x.type != "wide" for x, y in zip(shots, shots[1:]))


def test_cinematic_directs_differently():
    ch = cast("Fox", "Pig", "Owl")
    look = lambda m: [(s.type, s.lens, s.move, s.depth_of_field) for s in director.direct(story(ch), ch, m)]
    assert look("cinematic") != look("3d")


@pytest.fixture
def blocked():
    """A bear stands between the camera and the pig that is being filmed."""
    ch = cast("Bear", "Pig")
    bear, pig = ch
    sc = Scene(id="b", marks={bear: (0, -1.6), pig: (0, .6)}, beats=[Beat(id="x", kind="line", character=pig, text="Nobody can see me here.", emotion="sad")])
    return ch, bear, pig, performance.bake(sc, ch, {}, FPS)


def test_a_blocked_view_is_found_and_the_camera_moves(blocked):
    ch, bear, pig, bk = blocked
    shot = Shot(id="s", start_beat="x", type="medium", subject=pig, group=[pig], azimuth=0)
    cam = camera.plan(shot, bk, ch, 0, bk.n, 16 / 9)
    bad = qa.check_camera(shot, cam, bk, 0, bk.n, ch)
    assert bad, "a bear in front of the lens was not noticed"
    better, _, left, change = correct.frame(shot, bk, ch, 0, bk.n, 16 / 9)
    assert change and correct.cost(left) < correct.cost(bad)
    assert better.azimuth != shot.azimuth or better.type != shot.type or better.height != shot.height, "the same shot was only tried again"


def test_whoever_is_nearer_is_drawn_in_front():
    ch = cast("Fox", "Pig")
    near, far = ch
    sc = Scene(id="d", marks={near: (0, -.6), far: (.2, 1.2)}, beats=[Beat(id="x", kind="pause", character=near, duration=1)])
    bk = performance.bake(sc, ch, {}, FPS)
    cam = camera.plan(Shot(id="s", start_beat="x", type="wide", subject=near, group=[near, far]), bk, ch, 0, bk.n, 16 / 9)
    assert render2d.stacking(bk, ch, cam, 5, 5) == [far, near]


def test_listeners_are_alive():
    ch = cast("Fox", "Pig")
    a, b = ch
    sc = Scene(id="l", marks={a: (-1, 0), b: (1, 0)}, beats=[Beat(id="x", kind="line", character=a, text="This is a very long story about a river, a boat and a goat that would not listen to anybody at all.", emotion="excited")])
    bk = performance.bake(sc, ch, {}, FPS)
    head = bk.actors[b].joints[:, J["head"]]
    assert np.ptp(head, axis=0).max() > .01 and np.ptp(bk.actors[b].head, axis=0).max() > .05


def test_a_motion_fault_changes_the_plan_not_the_words():
    """Two people sent to the same spot walk into each other. The repair moves somebody; it never touches a line."""
    ch = cast("Bear", "Elephant")
    a, b = ch
    sc = Scene(id="c", marks={a: (-2.5, 0), b: (2.5, 0)}, beats=[Beat(id="x", kind="action", character=a, verb="walk", target="0,0"), Beat(id="y", kind="action", character=b, verb="walk", target="0.1,0"), Beat(id="z", kind="line", character=a, text="You are on my foot.", emotion="angry")])
    before = copy.deepcopy(sc)
    fixed, bk, found, m, log = correct.settle(sc, ch, {}, FPS)
    assert [q.text for q in fixed.beats] == [q.text for q in before.beats] and [q.verb for q in fixed.beats] == [q.verb for q in before.beats]
    assert all(q["action"] and q["problem"] for q in log)
    gap = np.linalg.norm(bk.actors[a].joints[-1, 0, :2] - bk.actors[b].joints[-1, 0, :2])
    assert gap > .5 and not [f for f in found if f["level"] == "error"]


def test_the_critic_tells_dull_from_lively(tmp_path):
    ch = cast("Fox", "Pig", "Owl")

    def look(sc):
        p = Project(id="crit", title="Critic", mode="2d", scenes=[sc], characters=list(ch), output=Output(quality="custom", height=360))
        built, *_ = production.prepare(p, ch, tmp_path, production.Control(), [], [], {"motion": {}}, draft=True)
        return critic.review(built, FPS)
    a = next(iter(ch))
    dull = Scene(id="dull", location="room", marks={c: (i * 1.5 - 1.5, 0) for i, c in enumerate(ch)}, beats=[Beat(id=f"l{i}", kind="line", character=a, text="And then I counted the next brick in the very long wall.", emotion="neutral") for i in range(8)])
    d, g = look(dull), look(story(ch))
    for k in ("emotional_range", "physical_acting"):
        assert g[k]["score"] > d[k]["score"], k
    assert d["physical_acting"].get("advice")


def test_a_clean_film_is_still_not_called_published():
    r = critic.readiness([], [], {"pace": {"score": 90}}, {"blockers": []}, Output(quality="custom", height=1080), True)
    assert r["technical"] == "passed" and "watch" in r["publication"] and r["still_needed"]
    r = critic.readiness([{}], [], {"pace": {"score": 90}}, {"blockers": ["x"]}, Output(quality="custom", height=360), True)
    assert r["technical"] == "failed" and r["publication"] == "not ready" and len(r["still_needed"]) == 4


def test_quality_presets_never_leave_the_computer():
    hs = [quality.apply(Output(quality=k), "3d").height for k in ("preview", "high", "pro")]
    assert hs == sorted(hs) and len(set(hs)) == 3
    mine = Output(quality="custom", height=540, samples=7)
    assert quality.apply(mine, "3d") == mine


def test_things_need_somebody_to_move_them():
    ch = cast("Fox", "Pig")
    a, b = ch
    sc = Scene(id="t", marks={a: (-1.5, 0), b: (1.5, 0)}, props=[Prop(id="ball", kind="ball", size=.1, at=(-1, 0))], beats=[Beat(id="x", kind="action", character=a, verb="grab", target="ball"), Beat(id="y", kind="action", character=a, verb="throw", target=b)])
    bk = performance.bake(sc, ch, {}, FPS)
    ball = bk.props["ball"]
    moved = np.linalg.norm(np.diff(ball["pos"], axis=0), axis=1) > .002
    first = int(np.argmax(moved))
    reach = min(np.linalg.norm(bk.actors[a].joints[first, J[h]] - ball["pos"][first]) for h in ("l_hand", "r_hand", "head")) - ch[a].appearance.head * ch[a].appearance.height        # a fox carries things in its mouth
    assert moved.any() and reach < .25
