"""Reading, building and suggesting: the user's words must come through unchanged."""
import io, json
import pytest
from animora import demo
from animora.schemas import Project
from animora.story import build, importers, screenplay, suggest, writer


def lines(d):
    return [b["text"] for s in d.scenes for b in s["beats"] if b["kind"] == "line"]


def verbs(d):
    return [b["verb"] for s in d.scenes for b in s["beats"] if b["kind"] == "action"]


def test_dialogue_is_kept_word_for_word():
    said = ["Wait... what?! No, no - NO.", "Its \"fine\", he said; I dont belive him.", "Hmm"]
    d = screenplay.parse("SCENE 1: Forest at night\n" + "\n".join(f"Ana: {x}" for x in said))
    assert lines(d) == said
    assert (d.scenes[0]["location"], d.scenes[0]["time"]) == ("forest", "night")


def test_screenplay_layout():
    d = screenplay.parse("INT. KITCHEN - MORNING\n\nMAYA\n(whispering)\nIs it asleep?\n\nLEO\nIt is a toaster.\n")
    assert lines(d) == ["Is it asleep?", "It is a toaster."] and d.scenes[0]["location"] == "room" and d.characters == ["Maya", "Leo"]


def test_kannada_and_hindi_scripts():
    d = screenplay.parse("ದೃಶ್ಯ 1: ತೋಟ, ಬೆಳಿಗ್ಗೆ\nರವಿ: ಇದು ಕೊನೆಯ ಮಾವು!\nಮೀನಾ: ನನಗೆ ಕೊಡು.")
    assert lines(d) == ["ಇದು ಕೊನೆಯ ಮಾವು!", "ನನಗೆ ಕೊಡು."] and d.scenes[0]["time"] == "morning"
    assert screenplay.parse("दृश्य 1: घर, रात\nराजू: यह क्या है?").scenes[0]["location"] == "room"


def test_actions_and_unknown_directions():
    d = screenplay.parse("SCENE 1: Beach\n[Ana runs to Bo]\n[Bo falls]\n[The sky dreams of cheese]\nAna: Ha!\nBo: Ow.")
    assert verbs(d) == ["run", "fall"] and d.skipped == ["The sky dreams of cheese"]


def test_pauses():
    d = screenplay.parse("SCENE 1: Beach\nAna: Hello.\n(long pause)\n(beat)\n[pause 1.5 seconds]\nAna: Anyone?")
    assert [b.get("duration") for b in d.scenes[0]["beats"]] == [None, 2.0, 1.0, 1.5, None] and not d.skipped
    scenes, *_ = build.build(d, [])
    assert [b.kind for b in scenes[0].beats] == ["line", "pause", "pause", "pause", "line"]


def test_demo_text_reads_back_as_the_same_story():
    p = demo.project("2d")
    d = screenplay.parse(p.story, ["Zuzu", "Grumbo"])
    want = [(b.kind, b.verb, b.text) for s in p.scenes for b in s.beats]
    assert [(b["kind"], b.get("verb"), b.get("text", "")) for s in d.scenes for b in s["beats"]] == want
    assert [(s["title"], s["location"], s["time"], s["weather"]) for s in d.scenes] == [(s.title, s.location, s.time, s.weather) for s in p.scenes]


def test_built_projects_are_valid_and_new_people_look_different():
    scenes, cast, fresh = build.build(screenplay.parse("SCENE 1: Park\nAna: Hi.\nBo: Hello.\nCy: Hey.\nDi: Hoi."), [])
    p = Project(title="x", scenes=scenes, characters=[c.id for c in cast])
    assert Project.model_validate_json(p.model_dump_json()) == p
    assert len({c.appearance.palette.fur for c in fresh}) == 4 and len({c.voice.voices["en"] for c in fresh}) == 4


def test_outline_writer_output_can_be_built():
    d = screenplay.parse(writer.write("a crab opens a hat shop", ["Zuzu", "Grumbo"], 1, "family", "outline"), ["Zuzu", "Grumbo"])
    assert len(lines(d)) >= 6 and len(verbs(d)) >= 4 and not d.skipped


def test_suggestions_change_nothing_until_applied(people):
    p = demo.project("2d")
    p.scenes[0].beats[1].emotion = "neutral"
    before = p.model_dump()
    s = next(x for x in suggest.suggest(p, people) if x["kind"] == "emotion")
    assert p.model_dump() == before
    q = suggest.apply(p, s)
    assert p.model_dump() == before and q.scenes[0].beats[1].emotion == "excited"
    assert [b.text for x in q.scenes for b in x.beats] == [b.text for x in p.scenes for b in x.beats]


def test_locked_dialogue_is_never_split(people):
    p = demo.project("2d")
    p.scenes[0].beats[1].text = "This is a long line. " * 9
    p.dialogue_locked = False
    s = next(x for x in suggest.suggest(p, people) if x["kind"] == "split")
    p.dialogue_locked = True
    assert not [x for x in suggest.suggest(p, people) if x["kind"] == "split"]
    with pytest.raises(ValueError):
        suggest.apply(p, s)


def test_files():
    import docx
    b = io.BytesIO()
    w = docx.Document()
    for t in ("SCENE 1: Market", "Ana: Fresh lemons!"):
        w.add_paragraph(t)
    w.save(b)
    assert lines(screenplay.parse(importers.load("a.docx", b.getvalue())["text"])) == ["Fresh lemons!"]
    assert importers.load("a.txt", "Ana: ನಮಸ್ಕಾರ".encode("utf-16"))["text"].strip() == "Ana: ನಮಸ್ಕಾರ"
    p = demo.project("3d")
    got = importers.load("p.json", json.dumps({"project": p.model_dump(), "characters": [demo.ZUZU.model_dump()]}).encode())
    assert got["project"] == p


def test_pdf():
    text = "Ana: Lemons for sale"
    stream = f"BT /F1 12 Tf 72 700 Td ({text}) Tj ET".encode()
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>", b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, at = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += b"%d 0 obj%s\nendobj\n" % (i, o)
    x = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at) + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % x
    assert text in importers.load("a.pdf", out)["text"]


@pytest.mark.parametrize("name,raw", [("a.pdf", b"hello"), ("a.docx", b"PK\x03\x04junk"), ("a.exe", b"MZ"), ("a.txt", b""), ("a.json", b"{"), ("a.json", b'{"project": {"title": "x", "role": "admin"}}'), ("a.pdf", b"%PDF-1.4 broken")])
def test_bad_files_are_refused_with_a_reason(name, raw):
    with pytest.raises(importers.ImportProblem) as e:
        importers.load(name, raw)
    assert len(str(e.value)) > 10
