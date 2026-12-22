"""Story text and lines never leave the computer through an engine that is described as local."""
import pytest
from animora.audio import speech_server
from animora.config import settings
from animora.story import models


@pytest.fixture
def no_network(monkeypatch):
    def fail(*a, **k):
        raise AssertionError("a request was sent")
    monkeypatch.setattr("urllib.request.urlopen", fail)


@pytest.mark.parametrize("url", ["http://192.168.1.20:11434", "http://example.com", "http://127.0.0.1.example.com:80", "http://localhost@example.com"])
def test_other_computers_get_nothing(monkeypatch, no_network, url):
    for key in ("ollama_url", "llm_url", "speech_url"):
        monkeypatch.setattr(settings, key, url)
    for m in (models.Ollama(), models.LocalServer()):
        assert not m.ready()[0]
        with pytest.raises(models.WriterError, match="this computer"):
            m.ask("s", "a secret story")
    assert not speech_server.ready()[0]
    assert "this computer" in speech_server.say({"text": "a secret line", "voice": "", "speed": 1})["error"]


@pytest.mark.parametrize("url,ok", [("http://127.0.0.1:1", True), ("http://localhost:1", True), ("http://[::1]:1", True), ("http://0.0.0.0:1", False), ("", False)])
def test_what_counts_as_this_computer(url, ok):
    assert models.local(url) is ok
