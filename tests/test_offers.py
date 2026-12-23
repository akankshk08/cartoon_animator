"""Offers about the story: one accident or two, a shared effort, and a way across. In three languages, and never on their own account."""
import numpy as np
import pytest
from animora.engines import director, staging
from animora.engines.performance import bake
from animora.engines.skeleton import J, Dims
from animora.schemas import Appearance, Beat, Character, Project, Prop, Scene, Shot
from animora.story.accidents import doubled
from animora.story.screenplay import parse
from animora.story.suggest import apply, suggest
from animora.story.words import TOGETHER, says

fall = lambda c, **k: Beat(kind="action", character=c, verb="fall", **k)
line = lambda c, t: Beat(kind="line", character=c, text=t)
PEOPLE = {c: Character(id=c, name=n, appearance=Appearance(rig="human", height=h)) for c, n, h in (("a", "Alice", 1.1), ("b", "Bob", 1.0), ("c", "Cleo", .8))}


def film(story, *scenes):
    return Project(title="t", story=story, characters=list(PEOPLE), scenes=list(scenes))


STORY = "SCENE 1: meadow\n[Alice trips and falls]\n\nSCENE 2: street\n[Bob falls and falls again]\n"


def two_scenes():
    d = parse(STORY, ["Alice", "Bob"])
    return film(STORY, Scene(title=d.scenes[0]["title"], beats=[fall("a"), fall("a")]), Scene(title=d.scenes[1]["title"], beats=[fall("b"), fall("b")]))


def test_one_persons_accident_is_not_taken_from_anothers_sentence():
    p = two_scenes()
    offers = [o for o in suggest(p, PEOPLE) if o["kind"] == "merge"]
    assert [o["scene"] for o in offers] == [p.scenes[0].id]
    q = apply(p, offers[0])
    assert len(q.scenes[0].beats) == 1 and [b.id for b in q.scenes[1].beats] == [b.id for b in p.scenes[1].beats]


@pytest.mark.parametrize("told,pairs", [
    ("[Alice trips and falls]", 1), ("[Alice stumbles, then falls]", 1), ("[Alice falls and falls]", 0), ("[Alice falls twice]", 0), ("[Alice falls. Alice falls]", 0), ("[Bob trips and falls]", 0),
    ("Alice: I trip and fall all the time.", 0),
    ("[Alice लड़खड़ाती है और गिर जाती है]", 1), ("[Alice गिरती है और फिर से गिरती है]", 0), ("[Alice लड़खड़ाती है। Alice गिरती है]", 0),
    ("[Alice ಎಡವುತ್ತಾಳೆ ಮತ್ತು ಬೀಳುತ್ತಾಳೆ]", 1), ("[Alice ಬೀಳುತ್ತಾಳೆ ಮತ್ತು ಮತ್ತೆ ಬೀಳುತ್ತಾಳೆ]", 0)])
def test_the_script_decides_in_three_languages(told, pairs):
    s = Scene(title="x", beats=[fall("a"), fall("a")])
    assert len(doubled(s, told, {"a": "Alice", "b": "Bob"})) == pairs


def test_a_doubtful_match_is_no_match():
    two = "[Alice trips and falls]\n[Alice trips and falls]"
    s = Scene(title="x", beats=[fall("a"), fall("a"), fall("a")])                 # one of them was joined already, nobody can say which
    assert doubled(s, two, {"a": "Alice"}) == []
    for change in ({"duration": 2.0}, {"offset": .3}, {"target": "1,0"}, {"emotion": "sad"}):
        assert doubled(Scene(title="x", beats=[fall("a"), fall("a", **change)]), "[Alice trips and falls]", {"a": "Alice"}) == []
    assert doubled(Scene(title="x", beats=[fall("a"), line("b", "Oh!"), fall("a")]), "[Alice trips and falls]", {"a": "Alice"}) == []


@pytest.mark.parametrize("told", ["[Popo trips and falls]", "[Popo stumbles, and falls]", "[पोपो लड़खड़ाता है और गिर जाता है।]", "[ಪೋಪೋ ಎಡವುತ್ತಾನೆ ಮತ್ತು ಬೀಳುತ್ತಾನೆ]"])
def test_a_fresh_script_reads_one_accident(told):
    d = parse(told, ["Popo", "पोपो", "ಪೋಪೋ"])
    assert [b["verb"] for b in d.scenes[0]["beats"]] == ["fall"]


def test_joining_keeps_the_users_shots():
    s = Scene(title="x", beats=[fall("a"), fall("a"), line("b", "Oh!")])
    s.shots = [Shot(id="one", start_beat=s.beats[0].id, type="wide"), Shot(id="two", start_beat=s.beats[1].id, type="close_up"), Shot(id="three", start_beat=s.beats[2].id)]
    p = film("[Alice trips and falls]\nBob: Oh!", s)
    q = apply(p, next(o for o in suggest(p, PEOPLE) if o["kind"] == "merge")).scenes[0]
    assert [x.id for x in q.shots] == ["one", "two", "three"] and q.shots[1].start_beat == q.beats[0].id and q.shots[0].at < q.shots[1].at


CALLS = ["Everybody, together!", "सब मिलकर!", "ಎಲ್ಲರೂ ಒಟ್ಟಿಗೆ!"]


def pushing(call=CALLS[0], *after):
    log = Prop(id="log", kind="log", size=.2, at=(0, 0))
    return Scene(title="The river", location="pond", props=[log], marks={"a": (-1.5, 0), "b": (-2.4, .1), "c": (-3.2, 0)},
                 beats=[line("b", call), line("c", "Now."), Beat(kind="action", character="a", verb="push", target="log"), *after])


@pytest.mark.parametrize("call", CALLS)
def test_a_call_for_everybody_offers_one_shared_effort(call):
    p = film("x", pushing(call))
    offers = [o for o in suggest(p, PEOPLE) if o["kind"] == "insert_all"]
    assert len(offers) == 1 and "together" in offers[0]["patch"]["shows"][0]
    q = apply(p, offers[0])
    new = [b for b in q.scenes[0].beats if b.id not in {x.id for x in p.scenes[0].beats}]
    assert {b.character for b in new} == {"b", "c"} and all(b.with_previous and b.kind == "action" and b.target == "log" for b in new)
    assert not [o for o in suggest(q, PEOPLE) if o["kind"] == "insert_all"], "it is not offered again"


def test_ordinary_words_are_no_call():
    assert not says(TOGETHER, "The recall was altogether odd") and not says(TOGETHER, "सबक याद है")


def test_several_people_move_one_load_once():
    helpers = [Beat(kind="action", character=c, verb="push", target="log", with_previous=True, offset=.2) for c in "bc"]
    s, alone = pushing(CALLS[0], *helpers), pushing()
    bk, one = bake(s, PEOPLE, {}, 24), bake(alone, PEOPLE, {}, 24)
    hauls = [x for x in bk.timed if x.haul]
    gives = {round(x.t0 + x.haul.t_move, 3) for x in hauls}
    grips = [x.t0 + x.haul.t_grip for x in hauls]
    assert len(hauls) == 3 and len(gives) == 1 and len({round(g, 2) for g in grips}) == 3 and max(grips) < min(gives)
    path, was = bk.props["log"]["pos"], one.props["log"]["pos"]
    assert np.allclose(path[-1], was[-1]), "three people do not push it three times as far"
    k = int(min(gives) * 24)
    assert np.allclose(path[:k, :2], path[0, :2]) and (np.diff(path[:, 0]) >= -1e-9).all()
    assert sum(e["kind"] in ("roll", "drag") for e in bk.events) == 1
    place = np.array([bk.actors[c].joints[k, J["hips"], :2] for c in "abc"])
    assert min(np.linalg.norm(place[i] - place[j]) for i in range(3) for j in range(i)) > .25
    shots = director.direct(s, PEOPLE, "2d")
    assert any(set(x.group) == set("abc") for x in shots)
    seen = [m for m in staging.moments(bk, {c: Dims(v) for c, v in PEOPLE.items()}) if m.what == "push"]
    assert {m.who for m in seen} == set("abc")


def test_a_way_across_is_offered_only_where_the_set_has_one():
    beyond = Scene(title="The other side", beats=[line("a", "Here we are.")])
    offers = lambda s: [o for o in suggest(film("x", s, beyond), PEOPLE) if o["scene"] == s.id and (o["kind"] == "note" or o["kind"] == "insert_all") and "other side" in o["why"]]
    river = pushing()
    verbs = {b["verb"] for o in offers(river) for b in o["patch"].get("beats", [])}
    assert verbs == {"look"}, "a pond cannot be walked across; what the push achieved can be shown"
    field = pushing()
    field.location = "meadow"
    assert {b["verb"] for o in offers(field) for b in o["patch"].get("beats", [])} == {"look", "walk"}
    for o in offers(field):
        assert not any(b["kind"] == "line" for b in o["patch"]["beats"])
