"""A film without a spoken word can be made. And one made after a change, with old shots still in the cache, must be the same film as one made from nothing."""
import cv2
import numpy as np
import pytest
from animora import production
from animora.schemas import Beat, Output, Project, Prop, Scene
from animora.story.build import design


def film(colour="#E88A2A", rock=(2.6, 1.2)):
    a, b = design("Tiger", 0, [], "tiger").model_copy(update={"id": "a"}), design("Pig", 1, [], "pig").model_copy(update={"id": "b"})
    a.appearance.palette.fur = colour
    s = [Scene(id="s1", marks={"a": (-1.5, 0), "b": (1.5, 0)}, props=[Prop(id="r", kind="rock", size=.3, at=rock)],
               beats=[Beat(id="w", kind="action", character="a", verb="walk", target="0,0"), Beat(id="n", kind="action", character="b", verb="nod")]),
         Scene(id="s2", marks={"b": (0, 0)}, beats=[Beat(id="j", kind="action", character="b", verb="jump"), Beat(id="p", kind="pause", duration=.5)])]
    p = Project(id="cachetest", title="Cache", scenes=s, characters=["a", "b"], output=Output(quality="custom", height=360, fps=24, music="none"))
    return p, {"a": a, "b": b}


def frames(path):
    v, out = cv2.VideoCapture(str(path)), []
    while (r := v.read())[0]:
        out.append(r[1])
    return np.array(out)


@pytest.mark.parametrize("change", [{"colour": "#3A78C8"}, {"rock": (.4, -1.0)}])
def test_warm_and_cold_renders_agree(tmp_path, change):
    quiet = production.Control()
    production.produce(*film(), tmp_path / "warm", tmp_path / "warm" / "one", quiet)
    second = production.produce(*film(**change), tmp_path / "warm", tmp_path / "warm" / "two", quiet)
    production.produce(*film(**change), tmp_path / "cold", tmp_path / "cold" / "two", quiet)
    old, warm, cold = (frames(tmp_path / f / "film.mp4") for f in ("warm/one", "warm/two", "cold/two"))
    assert warm.shape == cold.shape and np.array_equal(warm, cold)
    assert old.shape != warm.shape or (old != warm).any(), "the change is visible"
    n = second["performance"]["shots_from_cache"]
    assert n >= 1, "the untouched second scene is taken from the cache"
