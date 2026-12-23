"""Two bodies and one moment: a chase has two runners, one accident is one fall, and a script's own paths and stops are kept."""
import math
import cv2
import numpy as np
import pytest
from animora.audio import mixer, sfx
from animora.engines import camera, cloth, correct, critic, director, qa, render2d, staging
from animora.engines.camera import Camera
from animora.engines.cloth import hem
from animora.engines.performance import bake
from animora.engines.qa_motion import body_points
from animora.engines.skeleton import J, Dims
from animora.schemas import Appearance, Beat, Character, Output, Project, Prop, Scene, Shot
from animora.story.accidents import merge
from animora.story.screenplay import parse
from animora.story.suggest import apply, suggest


def who(name, rig="human", **k):
    return Character(id=name.lower(), name=name, appearance=Appearance(rig=rig, **k))


def travelled(bk, c):
    return float(np.linalg.norm(np.diff(bk.actors[c].joints[:, 0, :2], axis=0), axis=1).sum())


def act(character, verb, target=None, **k):
    return Beat(kind="action", character=character, verb=verb, target=target, **k)


CAST = {"ravi": who("Ravi"), "moti": who("Moti", "quadruped", species="dog")}


def scene(*beats, marks=None, props=()):
    return Scene(title="t", beats=list(beats), marks=marks or {"ravi": (-1.6, 0), "moti": (.4, 0)}, props=list(props))


@pytest.mark.parametrize("marks", [{"ravi": (-1.6, 0), "moti": (.4, 0)}, {"ravi": (3.6, 0), "moti": (5.6, 0)}], ids=["straight", "turn at the edge"])
def test_a_chase_moves_both(marks):
    s = scene(act("ravi", "chase", "moti"), marks=marks)
    bk = bake(s, CAST, {}, 24)
    a, b = travelled(bk, "ravi"), travelled(bk, "moti")
    assert a > 1.5 and b > 1.5, (a, b)
    lead, tail = (next(x for x in bk.timed if x.beat.character == c) for c in ("moti", "ravi"))
    assert lead.led and lead.t0 < tail.t0 < lead.t1 and abs(lead.t1 - tail.t1) < .5      # one timeline
    gap = np.linalg.norm(bk.actors["ravi"].joints[:, 0, :2] - bk.actors["moti"].joints[:, 0, :2], axis=1)
    assert gap.min() > .45
    found, _ = qa.check_bake(s, CAST, bk)
    assert not [f for f in found if f["level"] == "error"], found


def test_the_next_action_starts_where_the_chase_ended():
    s = scene(act("ravi", "chase", "moti"), act("moti", "jump"), act("ravi", "walk", "moti"))
    bk = bake(s, CAST, {}, 24)
    for c in CAST:
        step = np.linalg.norm(np.diff(bk.actors[c].joints[:, 0, :2], axis=0), axis=1)
        assert step.max() * 24 < 9, f"{c} jumps from one place to another"


def test_an_obstacle_is_gone_round():
    rock = Prop(id="rock1", kind="rock", size=.42, at=(2.2, 0.0))
    s = scene(act("ravi", "chase", "moti"), props=[rock])
    bk = bake(s, CAST, {}, 24)
    for c in CAST:
        assert np.linalg.norm(bk.actors[c].joints[:, 0, :2] - [2.2, 0], axis=1).min() > .42, c


def test_paths_and_stops_of_the_script_are_kept():
    s = scene(act("moti", "run", "3.0,0.8"), act("ravi", "chase", "moti", with_previous=True))
    bk = bake(s, CAST, {}, 24)
    assert not any(x.led for x in bk.timed)
    assert math.dist(bk.actors["moti"].joints[-1, 0, :2], (3.0, .8)) < .35
    assert travelled(bk, "ravi") > 2


@pytest.mark.parametrize("beats", [[act("ravi", "run", "moti")], [act("moti", "hold"), act("ravi", "chase", "moti")]], ids=["run to", "told to wait"])
def test_somebody_who_stands_still_stays(beats):
    bk = bake(scene(*beats), CAST, {}, 24)
    assert travelled(bk, "moti") < .6 and travelled(bk, "ravi") > .3


def falls(text, *names):
    d = parse("Place: meadow\n" + "\n".join(f"{n}: Hello." for n in names) + f"\n[{text}]\n", list(names))
    return [(b["who"], b["verb"]) for s in d.scenes for b in s["beats"] if b["kind"] == "action"]


@pytest.mark.parametrize("name", ["Popo", "Kiro", "Zubeda", "Old Tom"])
def test_one_accident_is_one_fall(name):
    for text in (f"{name} trips and falls.", f"{name} stumbles and falls over the log.", f"{name} slips, tumbles and falls."):
        assert falls(text, name, "Bo") == [(name, "fall")], text


def test_falls_that_are_meant_twice_stay_two():
    assert falls("Asha falls, gets up, then falls again.", "Asha", "Bo") == [("Asha", "fall"), ("Asha", "stand"), ("Asha", "fall")]
    assert falls("Asha falls and falls again.", "Asha", "Bo") == [("Asha", "fall")] * 2
    assert falls("Asha falls. Asha falls.", "Asha", "Bo") == [("Asha", "fall")] * 2
    assert falls("Asha trips and Bo falls.", "Asha", "Bo") == [("Asha", "fall"), ("Bo", "fall")]


# ---- cloth, touch, transfer, visibility, repair ----
MIA = who("Mia", clothing="dress")
ABE = who("Abe", "human", height=1.1)


def test_a_skirt_keeps_its_shape():
    s = scene(act("mia", "run", "2.5,0"), act("mia", "run", "-1.5,0"), act("mia", "sit"), marks={"mia": (-1.5, 0)})
    bk = bake(s, {"mia": MIA}, {}, 24)
    h = hem(bk.actors["mia"].x_cloth)
    assert h["radius"].max() / h["radius"].min() < cloth.CAP + .1          # it was 2.27 when the hem was tied to the knees
    assert h["step"].max() < .05 * Dims(MIA).H


def touching(bk, a, b, k):
    pts, r = body_points(bk.actors[b], Dims(PAIR[b]))
    d = Dims(PAIR[a])
    return min(float((np.linalg.norm(pts[k] - bk.actors[a].joints[k, J[h]], axis=1) - r).min()) - d.limb * 1.2 for h in ("l_hand", "r_hand"))


PAIR = {"mia": MIA, "abe": ABE}


def test_a_hug_is_approach_touch_hold_release_by_both():
    s = scene(act("mia", "hug", "abe"), marks={"mia": (-1.5, 0), "abe": (.8, 0)})
    bk = bake(s, PAIR, {}, 24)
    c = bk.contacts[0]
    assert (c["k1"] - c["k0"]) / 24 > .8, "too short to read"
    for a, b in (("mia", "abe"), ("abe", "mia")):
        assert max(touching(bk, a, b, k) for k in range(c["k0"], c["k1"])) < .07, a
        assert touching(bk, a, b, 0) > .3
        assert touching(bk, a, b, bk.n - 1) > .03, f"{a} never lets go"


@pytest.mark.parametrize("said", [("lamp1", "abe"), ("abe", None)], ids=["the lamp to Abe", "Abe the lamp"])
def test_an_object_changes_hands_without_floating(said):
    ball = Prop(id="lamp1", kind="lantern", size=.12, held_by="mia")
    s = scene(act("mia", "give", *said[:1], to=said[1]), act("abe", "nod"), marks={"mia": (-.9, 0), "abe": (.9, 0)}, props=[ball])
    bk = bake(s, PAIR, {}, 24)
    p = bk.props["lamp1"]
    held = list(p["held"])
    assert held[0] == "mia" and held[-1] == "abe" and "" not in held
    near = [min(np.linalg.norm(bk.actors[c].joints[k, J[h]] - p["pos"][k]) for c in PAIR for h in ("l_hand", "r_hand")) for k in range(bk.n)]
    assert max(near) < .24, "the object is in the air by itself"
    both = [k for k in range(bk.n) if all(min(np.linalg.norm(bk.actors[c].joints[k, J[h]] - p["pos"][k]) for h in ("l_hand", "r_hand")) < .22 for c in PAIR)]
    assert len(both) >= 3, "there is no moment in which both have it"
    after = bake(scene(act("abe", "nod"), marks={"mia": (-.9, 0), "abe": (.9, 0)}, props=[ball.model_copy(update={"held_by": "abe"})]), PAIR, {}, 24)
    assert after.props["lamp1"]["held"][0] == "abe"


def filmed(bk, az=0.0, x=0.0, d=7.0):
    a = math.radians(az)
    eye = np.array([x + d * math.sin(a), -d * math.cos(a), 1.0])
    return Camera(np.tile(eye, (bk.n, 1)), np.tile([x, 0, .7], (bk.n, 1)), np.full(bk.n, 34.0), np.full(bk.n, d), 0.0, 16 / 9)


def pushing(third_at):
    log = Prop(id="log1", kind="log", size=.26, at=(0, 0))
    cast = {**CAST, "bo": who("Bo", height=1.5)}
    s = scene(act("ravi", "push", "log1", to="1.6,0"), marks={"ravi": (-1.2, 0), "moti": (4, 1.2), "bo": third_at}, props=[log])
    return s, cast, bake(s, cast, {}, 24)


def test_a_hidden_push_is_noticed_and_a_visible_one_is_not():
    for at, clear in (((-.3, -1.4), False), ((-3.4, 1.0), True)):
        s, cast, bk = pushing(at)
        dims = {c: Dims(q) for c, q in cast.items()}
        shot = Shot(start_beat=s.beats[0].id, type="wide", subject="ravi")
        found = staging.check_action(shot, filmed(bk), bk, 0, bk.n, dims)
        assert bool(found) != clear, (at, found)
        if found:
            assert "bo" in found[0]["facts"]["covered_by"]


def test_rough_masks_agree_with_the_real_picture():
    """The masks are only a stand-in, so they are held against pictures drawn by the real renderer."""
    s, cast, bk = pushing((-3.4, 1.0))
    dims, cam, k = {c: Dims(q) for c, q in cast.items()}, filmed(bk), bk.n // 2
    W, H = 384, 216
    _, _, full = staging.masks(cam, k, bk, dims, k)
    both = render2d.paint(s, cast, bk, cam, k, k, W, H, {"pieces": []}, "clean").astype(int)
    for c in ("ravi", "moti"):
        rest = bk.actors.pop(c)
        without = render2d.paint(s, cast, bk, cam, k, k, W, H, {"pieces": []}, "clean").astype(int)
        bk.actors[c] = rest
        real = cv2.resize((np.abs(both - without).sum(axis=2) > 60).astype(np.uint8), (192, 108), interpolation=cv2.INTER_AREA) > 0
        mine = full[c][staging.ROWS:2 * staging.ROWS, staging.ROWS:-staging.ROWS]
        if real.sum() > 40:
            assert (real & mine).sum() / mine.sum() > .7 and (real & mine).sum() / real.sum() > .5, c      # long ears, hair and the shadow are left out on purpose


def test_a_bystander_steps_aside_before_the_camera_gives_up():
    s, cast, bk = pushing((-.3, -1.4))
    s.shots = [Shot(id="push1", start_beat=s.beats[0].id, type="wide", subject="ravi", group=["ravi"])]
    found, m = qa.check_bake(s, cast, bk)
    cut = lambda q, b: director.shot_ranges(q, b.timed, b.n, 24)
    s2, bk2, *_, log = correct.restage(s, cast, {}, bk, found, m, 24, 16 / 9, "cartoon", cut)
    dims = {c: Dims(q) for c, q in cast.items()}
    sh, cam, bad, _ = correct.frame(s2.shots[0], bk2, cast, 0, bk2.n, 16 / 9)
    assert not [f for f in bad if f["code"] == "action_hidden"], (log, bad)
    assert staging.coverage([{"shot": sh, "cam": cam, "a": 0, "b": bk2.n}], bk2, dims)[0]["shown"]
    assert s.marks["bo"] == (-.3, -1.4), "the user's own scene was changed"


def test_no_average_hides_a_missing_action():
    craft = {k: {"score": 98, "value": ""} for k in "abcd"}
    lost = {"not_shown": [{"action": "push", "shots": ["s1_s4"], "scene": "s1"}]}
    out = Output(height=1080) if "height" in Output.model_fields else Output()
    r = critic.readiness([], [], craft, {"blockers": []}, out, False, lost)
    assert r["publication"] == "not ready" and r["missing_actions"] == 1 and any("s1_s4" in n for n in r["still_needed"])


def test_effects_and_background_blur_are_independent():
    cam = lambda fov: Camera(np.zeros((1, 3)), np.array([[0, 1.0, 0]]), np.array([fov]), np.ones(1), 0.0, 16 / 9)
    assert render2d.effect_strength("anime") > render2d.effect_strength("anime-soft") > 0
    assert render2d.background_blur(cam(22.0), 0, 720) > render2d.background_blur(cam(38.0), 0, 720) == 0


def test_the_drawing_style_does_not_depend_on_the_skeleton():
    for rig, species in (("human", ""), ("quadruped", "fox"), ("quadruped", "pig")):
        names = {render2d.hand_of(Appearance(rig=rig, drawing=q, **({"species": species} if species else {}))).__name__ for q in ("flowing", "jointed")}
        assert len(names) == 2, rig
    assert Appearance().drawing == "auto"


# ---- stored films ----
def test_two_stored_falls_of_one_accident_are_joined_only_when_the_script_says_so():
    two = lambda: scene(act("ravi", "stumble"), act("ravi", "fall"), act("moti", "nod"))
    s = two()
    assert merge(s, "[Ravi trips and falls]") == 1 and [b.verb for b in s.beats] == ["fall", "nod"]
    for told in ("[Ravi falls, gets up, then falls again]", "[Ravi falls]\n[Ravi falls]", ""):
        s = two()
        assert merge(s, told) == 0 and len(s.beats) == 3, told
    s = two()
    s.beats[1].duration = 2.0                                    # the user has set this one
    assert merge(s, "[Ravi trips and falls]") == 0


def test_story_gaps_are_offers():
    log = Prop(id="log1", kind="log")
    a = scene(Beat(kind="line", character="ravi", text="Everybody, together!"), act("moti", "push", "log1"), props=[log])
    b = Scene(title="The other side", beats=[Beat(kind="line", character="ravi", text="Here we are.")], marks={"ravi": (0, 0), "moti": (1, 0)})
    p = Project(title="t", story="x", characters=["ravi", "moti"], scenes=[a, b])
    before = p.model_dump()
    offers = suggest(p, CAST)
    assert p.model_dump() == before
    kinds = {o["kind"] for o in offers}
    assert "insert_all" in kinds and any(x["verb"] == "push" and x["with_previous"] for o in offers for x in o["patch"].get("beats", []))
    for o in offers:
        if o["kind"] != "note":
            q = apply(p, o)
            assert [x.text for s in q.scenes for x in s.beats if x.kind == "line"] == [x.text for s in p.scenes for x in s.beats if x.kind == "line"]


def test_music_thins_under_a_tender_line_and_comes_back():
    tr = mixer.Tracks(8.0)
    tr.t["music"][:] = 1.0
    mixer.hush(tr, [(3.0, 5.0)])
    v = tr.t["music"][:, 0]
    at = lambda t: v[int(t * mixer.SR)]
    assert at(1) == 1 and at(4) < .5 and at(7.5) == 1 and np.abs(np.diff(v)).max() < 1e-3


def test_a_roar_bites_and_dies_away():
    x = np.abs(sfx.roar(np.random.default_rng(1), 1.2))
    part = lambda a, b: float(np.sqrt((x[int(a * len(x)):int(b * len(x))] ** 2).mean()))
    assert part(.03, .10) > .5 * part(.2, .4) and part(.88, 1.0) < .25 * part(.2, .4)


def test_the_lips_keep_time_while_the_body_holds_a_drawing():
    bk = bake(scene(act("ravi", "wave")), CAST, {}, 24)
    a = bk.actors["ravi"]
    a.face[5], a.face[4] = .9, .1
    b = render2d.spoken(a, 5, 4)
    assert (b.face[4] == .9).all() and (a.face[4] == .1).all() and b.joints is a.joints and render2d.spoken(a, 5, 5) is a


def test_what_is_held_out_is_not_painted_over_by_somebody_behind_it(monkeypatch):
    sc = scene(act("ravi", "wave"), marks={"ravi": (-.6, 0), "moti": (.4, -.1)}, props=[Prop(id="lamp", kind="lantern", at=(0, 0), size=.3)])
    bk, i, order = bake(sc, CAST, {}, 24), 5, []
    bk.props["lamp"]["held"] = ["ravi"] * bk.n
    monkeypatch.setattr(render2d, "stacking", lambda *a: ["ravi", "moti"])               # the dog is painted second
    monkeypatch.setattr(render2d, "draw_prop", lambda *a, **k: order.append("lamp"))
    monkeypatch.setattr(render2d, "hand_of", lambda look: lambda cv, ch, *a: order.append(ch.id) or (lambda: None))
    cam = Camera(np.array([[0, -5, 1.0]]), np.array([[0, 0, 1.0]]), np.array([40.0]), np.array([5.0]), 0, 16 / 9)
    for y, wanted in ((-1.5, ["ravi", "moti", "lamp"]), (-.1, ["ravi", "lamp", "moti"])):
        bk.props["lamp"]["pos"][i] = bk.actors["ravi"].joints[i, J["chest"]] * [1, 0, 1] + [0, y, 0]
        order.clear()
        render2d.paint(sc, CAST, bk, cam, i, 0, 320, 180, {})
        assert order == wanted


def test_whoever_makes_room_for_work_goes_behind_it():
    s, cast, bk = pushing((.6, -.1))
    load = next(iter(bk.props))
    k = int(np.argmax(np.abs(np.gradient(np.asarray(bk.props[load]["pos"])[:, 0]))))
    assert bk.actors["bo"].joints[k, 0, 1] > bk.props[load]["pos"][k][1] + .2, "stands between the work and the audience"


def test_a_long_object_hides_a_face_with_its_whole_length():
    s, cast, bk = pushing((-3.4, 1.0))
    load = next(iter(bk.props))
    bk.logs = {load}
    line = bk.body_of(load, 5)
    assert len(line) > 3 and np.linalg.norm(line[0] - line[-1]) > 3.5 * bk.sizes[load]
    cam, c = filmed(bk), "bo"
    bk.props[load]["pos"][:] = bk.actors[c].joints[:, J["head"]] - [.0, .8, .05]
    bk.props[load]["pos"][:] += (line[0] - line[3])                              # only its end lies in front of the face
    sh = Shot(id="z1", start_beat=s.beats[0].id, type="wide", subject=c, group=[c])
    assert any(f["code"] == "face_hidden" for f in qa.check_camera(sh, cam, bk, 0, bk.n, cast))


def test_a_neighbour_in_a_near_shot_keeps_the_head():
    s = scene(act("ravi", "wave"), marks={"ravi": (-.4, 0), "moti": (.5, 0)})
    bk = bake(s, CAST, {}, 24)
    cam = camera.plan(Shot(id="m1", start_beat=s.beats[0].id, type="medium", subject="moti"), bk, CAST, 0, bk.n, 16 / 9)
    k = bk.n // 2
    q, _ = cam.project(bk.actors["ravi"].joints[k, [J["head"]]], k)
    assert abs(q[0, 0]) > 16 / 18 or q[0, 1] - Dims(CAST["ravi"]).head * .3 > -.5


def test_scenery_does_not_come_and_go_when_somebody_walks(monkeypatch):
    s = scene(act("ravi", "wave"), marks={"ravi": (-.6, 0), "moti": (.4, -.1)})
    bk, seen = bake(s, CAST, {}, 24), []
    bk.actors["moti"].joints[:, :, 1] += np.linspace(0, 3, bk.n)[:, None]             # walks away from the camera, past the plants
    monkeypatch.setattr(render2d.B, "piece", lambda cv, pg, q, *a: seen.append(q["y"]))
    cam, row, rows = filmed(bk), {"pieces": [{"y": y} for y in np.arange(-3, 6, .25)]}, []
    for i in (0, bk.n // 2, bk.n - 1):
        seen.clear()
        render2d.paint(s, CAST, bk, cam, i, i, 320, 180, row)
        rows.append(list(seen))
    assert rows[0] and rows[0] == rows[1] == rows[2]
