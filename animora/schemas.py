"""The scene schema: the one format every engine reads and writes."""
from __future__ import annotations
import re, uuid
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator

Mode = Literal["2d", "3d", "cinematic"]
Lang = Literal["en", "hi", "kn"]
Emotion = Literal["neutral", "happy", "sad", "angry", "afraid", "surprised", "sarcastic", "confused", "excited", "laughing"]
Verb = Literal["walk", "run", "jump", "sit", "stand", "fall", "turn", "climb", "grab", "hold", "throw", "toss_up", "drop",
               "push", "pull", "dance", "wave", "point", "shrug", "laugh", "gasp", "nod", "shake_head", "look", "give", "cheer", "facepalm",
               "chase", "sneak", "stumble", "eat", "roar", "fly", "punch", "dodge", "hug", "high_five", "sniff", "cry"]
ShotType = Literal["establishing", "wide", "medium", "close_up", "extreme_close_up", "over_shoulder", "two_shot", "reaction", "insert"]
Move = Literal["static", "push_in", "pull_out", "pan", "tilt", "track", "crane_up", "orbit", "rack_focus", "shake", "dolly", "crane_down"]
Location = Literal["meadow", "pond", "forest", "street", "room", "beach", "cave", "ruins", "snowfield", "school"]
TimeOfDay = Literal["morning", "day", "sunset", "night"]
Weather = Literal["clear", "windy", "rain", "snow"]
Rig = Literal["toon", "human", "biped", "quadruped", "snake", "dinosaur", "bird", "dragon"]
PropKind = Literal["mango", "ball", "box", "book", "lantern", "rock", "log", "barrel", "apple", "chest", "egg", "scroll", "stick", "gem"]
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
ID = r"^[a-z0-9_-]{1,48}$"


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Palette(Strict):
    fur: str = "#F28C38"
    belly: str = "#FFE3B8"
    accent: str = "#2F9C95"
    nose: str = "#4A2B2B"
    iris: str = "#3B7A57"
    pattern: str = Field("#4A2E22", description="stripes, spots, mane or hair")
    cloth2: str = Field("#46506E", description="trousers, skirt or second cloth")

    @field_validator("*")
    @classmethod
    def hexes(cls, v: str) -> str:
        if not HEX.match(v):
            raise ValueError("colours must look like #A1B2C3")
        return v.upper()


class Appearance(Strict):
    rig: Rig = Field("toon", description="skeleton family; each has its own anatomy, gaits and way of holding things")
    drawing: Literal["auto", "toon", "flowing", "jointed"] = Field("auto", description="how 2D films draw this body, whatever its skeleton: toon = rubber-hose cartoon, flowing = one soft outline, jointed = every body part outlined; auto = toon for the toon skeleton, flowing for all others")
    species: str = Field("", max_length=40)
    build: Literal["slim", "athletic", "barrel", "pear", "round"] = "athletic"
    length: float = Field(0, ge=0, le=6, description="body length / height for animals; 0 = usual for the species")
    snout: Literal["button", "short", "long", "pig", "jaw", "serpent", "beak", "human"] = "button"
    pattern: Literal["none", "stripes", "spots", "bands", "scales"] = "none"
    hair: Literal["none", "mane", "crest", "short", "long", "spiky", "bun", "curly"] = "none"
    height: float = Field(1.0, ge=0.3, le=3.2)
    head: float = Field(0.23, ge=0.06, le=0.34, description="head radius / height")
    girth: float = Field(0.17, ge=0.03, le=0.32, description="body radius / height")
    legs: float = Field(0.24, ge=0.0, le=0.60, description="leg length / height")
    limb: float = Field(0.045, ge=0.01, le=0.10, description="limb radius / height")
    ears: Literal["long", "round", "pointed", "horns", "flop", "human", "none"] = "long"
    topper: Literal["sprout", "tuft", "cap", "none"] = "none"
    clothing: Literal["scarf", "vest", "shirt", "dress", "cape", "none"] = "none"
    glasses: bool = False
    tail: Literal["puff", "long", "tuft", "brush", "curl", "heavy", "none"] = "none"
    brow: float = Field(1.0, ge=0.4, le=2.2)
    cheeks: float | None = Field(None, ge=-1, le=1, description="narrow to full cheeks; empty = a small difference of the character's own")
    palette: Palette = Palette()


class Voice(Strict):
    engine: Literal["kokoro", "recording", "server"] = Field("kokoro", description="kokoro = the bundled local voices for every language; server = a speech server on this computer")
    server_voice: str = Field("", max_length=80)
    voices: dict[Lang, str] = {"en": "af_bella", "hi": "hf_alpha", "kn": "kn_female"}
    pitch: float = Field(0, ge=-8, le=8, description="semitones")
    formant: float | None = Field(None, ge=-8, le=8, description="throat size in semitones: higher = smaller body; empty = follows the pitch")
    speed: float = Field(1.0, ge=0.6, le=1.6)
    energy: float = Field(1.0, ge=0.4, le=1.6)
    expressiveness: float = Field(1.0, ge=0, le=2)
    pause: float = Field(0.18, ge=0, le=1.5, description="seconds of silence after each line")


class MotionStyle(Strict):
    bounce: float = Field(1.0, ge=0, le=2)
    weight: float = Field(1.0, ge=0.4, le=2, description="heavier characters move slower and land harder")
    exaggeration: float = Field(1.0, ge=0.3, le=2)
    carriage: float | None = Field(None, ge=-1, le=1, description="how the head is carried, low to high; empty = the character's own")
    ears_late: float | None = Field(None, ge=-1, le=1, description="ears that follow at once, or late and long; empty = the character's own")
    tail_curl: float | None = Field(None, ge=-1, le=1, description="a hanging tail to one curled up; empty = the character's own")


class Model(Strict):
    """A rigged or static model the user supplied. Licence and author are required before commercial export."""
    file: str = Field(pattern=r"^model_[0-9a-f]{12}\.(glb|fbx|blend)$")
    licence: str = Field("", max_length=200)
    author: str = Field("", max_length=200)
    bones: dict[str, str] = Field({}, description="studio joint -> bone name in the file")
    scale: float = Field(1.0, gt=0, le=1000)
    turn: float = Field(0, ge=-360, le=360, description="degrees, when the model does not face forward")
    facts: dict = Field({}, description="what the inspection found: skeleton, faces, mouth")


class Art(Strict):
    """The user's own drawing, cut into layers, for 2D films."""
    parts: list[Literal["body", "head", "near_arm", "near_forearm", "far_arm", "far_forearm", "near_leg", "near_shin", "far_leg", "far_shin", "tail", "eyes_open", "eyes_closed", "mouth_closed", "mouth_small", "mouth_open", "mouth_round"]] = []
    version: str = Field("", max_length=40)
    faces: Literal["right", "left"] = "right"
    licence: str = Field("", max_length=200)
    author: str = Field("", max_length=200)


class Character(Strict):
    id: str = Field(default_factory=lambda: new_id("char"), pattern=ID)
    name: str = Field(min_length=1, max_length=40)
    description: str = Field("", max_length=2000)
    personality: str = Field("", max_length=1000)
    motivation: str = Field("", max_length=1000)
    relationships: dict[str, str] = {}
    appearance: Appearance = Appearance()
    voice: Voice = Voice()
    motion: MotionStyle = MotionStyle()
    references: list[str] = []
    model: Model | None = None
    art: Art | None = None
    pronounce: dict[str, str] = Field({}, description="word -> how this character should say it")
    source: str = Field("original", max_length=200, description="who made this design; used by the licence report")
    rights_confirmed: bool = False
    locked: bool = False

    @field_validator("name")
    @classmethod
    def clean(cls, v: str) -> str:
        v = v.strip()
        if not v or any(c in v for c in "[]():\n"):
            raise ValueError("names cannot contain brackets, colons or line breaks")
        return v


class Prop(Strict):
    id: str = Field(pattern=ID)
    kind: PropKind = "ball"
    size: float = Field(0.13, ge=0.04, le=1.2, description="radius in metres")
    mass: float | None = Field(None, gt=0, le=2000, description="kilograms; empty = from kind and size")
    colour: str = "#F6A21E"
    at: tuple[float, float] | None = None
    held_by: str | None = None

    @field_validator("colour")
    @classmethod
    def hexc(cls, v: str) -> str:
        if not HEX.match(v):
            raise ValueError("colours must look like #A1B2C3")
        return v


class Beat(Strict):
    """One line of dialogue, one physical action, or one pause."""
    id: str = Field(default_factory=lambda: new_id("b"), pattern=ID)
    kind: Literal["line", "action", "pause"]
    character: str | None = None
    # line
    text: str = Field("", max_length=600)
    translations: dict[Lang, str] = {}
    emotion: Emotion = "neutral"
    delivery: Literal["", "whisper", "shout", "cry", "laugh", "breathless", "growl"] = Field("", description="how the line is said, on top of the mood")
    recording: str | None = None
    # action
    verb: Verb | None = None
    target: str | None = Field(None, max_length=48, description="character id, prop id or 'x,y' in metres")
    to: str | None = Field(None, max_length=48, description="where a pushed, pulled or thrown object ends up: 'x,y' in metres, or a character")
    outcome: Literal["", "catch", "bonk", "slip"] = ""
    reason: str = Field("", max_length=300, description="why the character does this; written by the director, shown in the plan")
    # timing
    duration: float | None = Field(None, ge=0.1, le=30)
    with_previous: bool = False
    offset: float = Field(0.0, ge=-5, le=10)

    @model_validator(mode="after")
    def complete(self):
        if self.kind == "line" and not (self.character and self.text.strip()):
            raise ValueError("a line needs a character and text")
        if self.kind == "action" and not (self.character and self.verb):
            raise ValueError("an action needs a character and a verb")
        return self


class Shot(Strict):
    id: str = Field(default_factory=lambda: new_id("shot"), pattern=ID)
    start_beat: str
    at: float = Field(0, ge=0, le=.95, description="how far into the beat the shot starts, for reactions and inserts in the middle of a line")
    type: ShotType = "medium"
    subject: str | None = None
    group: list[str] = Field([], max_length=12, description="who must be in frame; empty = everybody near the subject")
    lens: float | None = Field(None, ge=8, le=80, description="vertical angle of view in degrees; empty = usual for the shot type")
    move: Move = "static"
    azimuth: float = Field(0, ge=-75, le=75, description="degrees around the subject; the 180-degree line is never crossed")
    height: Literal["eye", "low", "high"] = "eye"
    depth_of_field: float = Field(0.0, ge=0, le=1)
    transition: Literal["cut", "dissolve", "fade"] = "cut"
    note: str = Field("", max_length=300)


class ScenePlan(Strict):
    """The director's plan. Made automatically, editable, and used by camera, lighting, sound and quality checks."""
    purpose: str = Field("", max_length=400)
    objectives: dict[str, str] = Field({}, description="character id -> what they want in this scene")
    emotion: Emotion = "neutral"
    tension: list[float] = Field([], max_length=200, description="0..1 per beat")
    lighting: str = Field("", max_length=200)
    music: Literal["", "playful", "gentle", "tense", "epic", "wonder", "sad", "triumph"] = ""
    transition: str = Field("", max_length=80)


class Scene(Strict):
    id: str = Field(default_factory=lambda: new_id("scene"), pattern=ID)
    title: str = Field("Scene", max_length=120)
    location: Location = "meadow"
    time: TimeOfDay = "day"
    weather: Weather = "clear"
    marks: dict[str, tuple[float, float]] = {}
    props: list[Prop] = []
    beats: list[Beat] = []
    shots: list[Shot] = []
    plan: ScenePlan = ScenePlan()
    storyline: str = Field("", max_length=80)
    _hand_framed: bool = PrivateAttr(False)          # while a film is made: these shots are the user's own, so nothing re-frames them


class Mix(Strict):
    """Fader positions; 1 is the automatic level."""
    dialogue: float = Field(1.0, ge=0, le=2)
    vocal: float = Field(1.0, ge=0, le=2)
    music: float = Field(1.0, ge=0, le=2)
    foley: float = Field(1.0, ge=0, le=2)
    cartoon: float = Field(1.0, ge=0, le=2)
    ambience: float = Field(1.0, ge=0, le=2)


class Output(Strict):
    aspect: Literal["16:9", "9:16"] = "16:9"
    height: Literal[360, 540, 720, 1080, 1440, 2160] = 1080
    fps: Literal[24, 25, 30] = 24
    language: Lang = "en"
    subtitles: Literal["off", "soft", "burned"] = "soft"
    music: Literal["playful", "gentle", "tense", "epic", "wonder", "sad", "triumph", "auto", "none"] = "playful"
    mix: Mix = Mix()
    commercial: bool = True
    quality: Literal["preview", "high", "pro", "custom"] = Field("custom", description="preset; see quality.py")
    look: Literal["cartoon", "anime"] = Field("cartoon", description="2D drawing style")
    physics: Literal["cartoon", "grounded"] = "cartoon"
    renderer: Literal["cycles", "eevee"] = Field("cycles", description="3D modes: cycles = best light, eevee = much faster on a Mac GPU")
    samples: int = Field(16, ge=4, le=256, description="Cycles samples for 3D modes")

    @property
    def size(self) -> tuple[int, int]:
        """(width, height); `height` is the short side for vertical video as well."""
        long = round(self.height * 16 / 9 / 2) * 2
        return (long, self.height) if self.aspect == "16:9" else (self.height, long)


class Project(Strict):
    id: str = Field(default_factory=lambda: new_id("proj"), pattern=ID)
    title: str = Field("Untitled", min_length=1, max_length=120)
    format: Literal["standalone", "short_film", "episode"] = "standalone"
    series: str = Field("", max_length=120)
    season: int = Field(1, ge=1, le=99)
    episode: int = Field(1, ge=1, le=999)
    audience: Literal["preschool", "kids", "family", "teen"] = "family"
    mode: Mode = "2d"
    story_mode: Literal["generated", "assisted", "manual"] = "manual"
    story: str = Field("", max_length=200_000, description="the user's own words, never rewritten by the app")
    dialogue_locked: bool = True
    characters: list[str] = []
    scenes: list[Scene] = []
    output: Output = Output()

    @model_validator(mode="after")
    def unique_ids(self):
        ids = [x.id for s in self.scenes for x in (s, *s.beats, *s.shots)]
        if len(ids) != len(set(ids)):
            raise ValueError("scene, beat and shot ids must be unique")
        return self


class EpisodeMemory(Strict):
    """What later episodes must know about one finished episode. The user can correct every word."""
    project: str = Field(pattern=ID)
    season: int = Field(1, ge=1, le=99)
    episode: int = Field(1, ge=1, le=999)
    title: str = Field("", max_length=120)
    summary: str = Field("", max_length=2000)
    threads: list[str] = Field([], max_length=12, description="questions and promises that are still open")


class PlannedEpisode(Strict):
    season: int = Field(1, ge=1, le=99)
    episode: int = Field(1, ge=1, le=999)
    title: str = Field("", max_length=120)
    logline: str = Field("", max_length=600)


class Series(Strict):
    id: str = Field(default_factory=lambda: new_id("series"), pattern=ID)
    name: str = Field(min_length=1, max_length=120)
    premise: str = Field("", max_length=2000)
    tone: str = Field("", max_length=400)
    rules: str = Field("", max_length=2000, description="facts of this world that never change")
    plan: list[PlannedEpisode] = Field([], max_length=200)
    memory: list[EpisodeMemory] = Field([], max_length=500)
