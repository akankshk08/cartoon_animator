"""Tests run against an empty data folder of their own and never touch the user's films."""
import os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.update(ANIMORA_DATA=tempfile.mkdtemp(prefix="animora_test_"), ANIMORA_PORT="8420", ANIMORA_MIN_FREE_DISK_GB="1", ANIMORA_MIN_FREE_MEM_GB="0.5",
                  ANIMORA_OLLAMA_URL="http://127.0.0.1:9", ANIMORA_COMFYUI_URL="http://127.0.0.1:9")

import pytest                                                                     # noqa: E402
from animora import demo, store                                                   # noqa: E402
from animora.audio import voice                                                   # noqa: E402

needs_voice = pytest.mark.skipif(not voice.available("en")[0], reason="voice model not installed")


@pytest.fixture(scope="session")
def app():
    from animora.api.app import create
    return create(queue=False)


@pytest.fixture
def web(app):
    from fastapi.testclient import TestClient
    from animora.api.security import limiter
    limiter.seen.clear()
    return TestClient(app, base_url="http://127.0.0.1:8420", headers={"X-Animora": "1"}, raise_server_exceptions=False)


@pytest.fixture
def film(web):
    """A small new project with two people and one scene."""
    d = web.post("/api/projects", json={"title": "Test film"}).json()
    r = web.post(f"/api/projects/{d['project']['id']}/story/parse", json={"revision": d["revision"], "text": "SCENE 1: Garden\n[Tara runs to Milo]\nTara (excited): Look!\nMilo: At what?\n[Tara laughs]"})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="session")
def people():
    return {c.id: c for c in (demo.ZUZU, demo.GRUMBO)}


@pytest.fixture(scope="session")
def baked(people):
    """The demo film performed and framed, with guessed line lengths, so no voice model is needed."""
    from animora import production
    folder, metrics, problems = store.settings.data / "baked", {"motion": {}}, []
    built, *_ = production.prepare(demo.project("2d"), people, folder, production.Control(), [], problems, metrics, draft=True)
    return built, problems, metrics
