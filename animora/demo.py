"""The bundled original demonstration film: 'The Last Mango'. Written for this project; no third-party material."""
from .schemas import (Appearance, Beat, Character, MotionStyle, Output, Palette, Project, Prop, Scene, Voice)
from .story.textout import write

ZUZU = Character(
    id="zuzu", name="Zuzu", source="Original character designed for Animora Studio", rights_confirmed=True, locked=True,
    description="A small, round, tangerine creature with long floppy ears and a green sprout on top.",
    personality="Bouncy, honest, easily amazed.", motivation="Wants to share everything, especially snacks.",
    relationships={"grumbo": "best friend, and the only one who laughs at the jokes"},
    appearance=Appearance(height=.98, head=.245, girth=.165, legs=.20, limb=.040, ears="long", topper="sprout", clothing="scarf", tail="puff",
                          brow=.8, palette=Palette(fur="#F58A3C", belly="#FFE4B5", accent="#1FA59A", nose="#5B2A2A", iris="#2E8B57")),
    voice=Voice(voices={"en": "af_bella", "hi": "hf_alpha", "kn": "kn_female"}, pitch=3.6, speed=.90, energy=1.1, expressiveness=1.3),
    motion=MotionStyle(bounce=1.35, weight=.75, exaggeration=1.25))

GRUMBO = Character(
    id="grumbo", name="Grumbo", source="Original character designed for Animora Studio", rights_confirmed=True, locked=True,
    description="A big, pear-shaped, violet-blue grump with stubby horns, heavy eyebrows and a mustard vest.",
    personality="Dry, dramatic, secretly soft.", motivation="Wants one quiet breakfast.",
    relationships={"zuzu": "a menace, and also his favourite person"},
    appearance=Appearance(height=1.55, head=.185, girth=.205, legs=.19, limb=.046, ears="horns", topper="tuft", clothing="vest", tail="none",
                          brow=1.9, palette=Palette(fur="#6C6FC9", belly="#C9C8F2", accent="#E0A526", nose="#2D2A55", iris="#8A5A20")),
    voice=Voice(voices={"en": "am_fenrir", "hi": "hm_omega", "kn": "kn_male"}, pitch=-3.4, speed=.88, energy=1.0, expressiveness=1.0),
    motion=MotionStyle(bounce=.9, weight=1.35, exaggeration=1.05))


def L(i, who, text, emotion="neutral", **kw):
    return Beat(id=i, kind="line", character=who, text=text, emotion=emotion, **kw)


def A(i, who, verb, target=None, **kw):
    return Beat(id=i, kind="action", character=who, verb=verb, target=target, **kw)


def project(mode="2d") -> Project:
    s1 = Scene(
        id="hill", title="Breakfast on the hill", location="meadow", time="morning", weather="clear",
        marks={"zuzu": (-3.6, .1), "grumbo": (.55, 0)}, props=[Prop(id="mango", kind="mango", size=.125, held_by="grumbo")],
        beats=[
            A("b1", "zuzu", "walk", "grumbo", emotion="happy"),
            L("b2", "zuzu", "Grumbo! Is that the last mango?", "excited"),
            L("b3", "grumbo", "No. It is a very small, very orange cat.", "sarcastic"),
            A("b4", "zuzu", "gasp", emotion="surprised", duration=.9),
            L("b5", "zuzu", "It's beautiful!", "excited"),
            L("b6", "grumbo", "Watch. Grumbo never drops breakfast.", "sarcastic"),
            A("b7", "grumbo", "toss_up", "6.2,-0.1", outcome="bonk", emotion="surprised", duration=2.0),
            L("b8", "zuzu", "The cat is escaping!", "surprised", with_previous=True, offset=1.75),
            A("b9", "zuzu", "run", "5.0,0.35", with_previous=True, offset=.35, emotion="excited"),
            A("b10", "grumbo", "run", "3.9,-0.1", with_previous=True, offset=.4, emotion="angry"),
            L("b11", "grumbo", "Come back, breakfast!", "angry", with_previous=True, offset=.1),
        ])
    s2 = Scene(
        id="pond", title="Down by the pond", location="pond", time="sunset", weather="windy",
        marks={"zuzu": (-3.4, .35), "grumbo": (-2.5, -.15)}, props=[Prop(id="mango2", kind="mango", size=.125, at=(1.15, .0))],
        beats=[
            A("c1", "grumbo", "run", "-0.75,-0.1", emotion="angry"),
            A("c2", "zuzu", "run", "-1.75,0.3", with_previous=True, offset=.15, emotion="excited"),
            A("c3", "grumbo", "fall", "0.0,-0.35", duration=2.1, offset=-.40, emotion="afraid"),
            A("c4", "zuzu", "run", "mango2", with_previous=True, offset=.7, emotion="excited"),
            A("c5", "zuzu", "grab", "mango2", emotion="happy"),
            L("c6", "zuzu", "Got it! Want half?", "happy"),
            L("c7", "grumbo", "Half a cat? I would be honoured.", "happy"),
            A("c8", "zuzu", "laugh", emotion="laughing", duration=1.9),
            A("c9", "grumbo", "laugh", with_previous=True, offset=.25, emotion="laughing", duration=1.8),
        ])
    p = Project(id=f"demo_{mode}", title="The Last Mango", mode=mode, story_mode="manual", characters=["zuzu", "grumbo"], scenes=[s1, s2],
                output=Output(music="playful" if mode != "cinematic" else "gentle"))
    p.story = write(p, {c.id: c for c in (ZUZU, GRUMBO)})
    return p
