"""The web API: validation, protection against other websites, and what the screens rely on."""
import io
import pytest
from animora import store
from conftest import needs_voice


def test_health_and_headers(web):
    r = web.get("/api/health")
    assert r.json()["ok"] and r.headers["x-content-type-options"] == "nosniff" and "default-src 'none'" in r.headers["content-security-policy"] and r.headers["x-request-id"]


def test_other_websites_are_refused(web):
    assert web.get("/api/projects", headers={"Host": "evil.example"}).status_code == 421
    assert web.post("/api/projects", json={"title": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert web.get("/api/projects", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert web.post("/api/projects", json={"title": "x"}, headers={"X-Animora": ""}).status_code == 403


@pytest.mark.parametrize("body", [{}, {"title": ""}, {"title": "x" * 121}, {"title": "x", "mode": "4d"}, {"title": "x", "role": "admin"}, {"title": 5}])
def test_bad_input_is_explained(web, body):
    r = web.post("/api/projects", json=body)
    assert r.status_code == 400 and r.json()["fields"] and r.json()["request_id"]


def test_limits(web):
    assert web.post("/api/projects", content=b"x" * 1_600_000, headers={"Content-Type": "application/json"}).status_code == 413
    codes = [web.post("/api/projects/demo_2d/story/generate", json={"idea": "a cat in a hat"}).status_code for _ in range(14)]
    assert codes[0] == 202 and codes[-1] == 429


def test_unknown_things_are_404_and_ids_are_checked(web):
    for p in ("/api/projects/nope", "/api/jobs/nope", "/api/renders/nope/files/film.mp4", "/api/characters/nope/references/front.png", "/api/zzz"):
        assert web.get(p).status_code == 404, p
    assert web.get("/api/projects/..%2f..%2fetc").status_code in (400, 404)
    assert web.get("/static/../config.py").status_code == 404 or "Settings" not in web.get("/static/../config.py").text
    assert web.get("/some/page").status_code == 200                              # the app draws its own not-found page


def test_project_life(web, film):
    pid, rev, p = film["project"]["id"], film["revision"], film["project"]
    assert [b["kind"] for b in p["scenes"][0]["beats"]] == ["action", "line", "line", "action"]
    p["title"] = "Renamed"
    assert web.put(f"/api/projects/{pid}", json={"revision": rev, "project": p}).json()["revision"] == rev + 1
    stale = web.put(f"/api/projects/{pid}", json={"revision": rev, "project": p})
    assert stale.status_code == 409 and stale.json()["code"] == "CONFLICT"
    assert web.post(f"/api/projects/{pid}/duplicate").json()["project"]["title"] == "Renamed (copy)"
    assert pid in [x["id"] for x in web.get("/api/projects?limit=60").json()["projects"]]
    assert web.delete(f"/api/projects/{pid}").status_code == 204 and web.get(f"/api/projects/{pid}").status_code == 404


def wait_draft(web, base, d):
    import time
    for _ in range(100):
        d = web.get(f"{base}/drafts/{d['id']}").json()
        if d["status"] != "writing":
            return d
        time.sleep(.05)
    raise AssertionError("the draft never finished")


def test_a_draft_is_written_in_the_background(web, film):
    base = f"/api/projects/{film['project']['id']}/story"
    d = wait_draft(web, base, web.post(f"{base}/generate", json={"idea": "a lost lantern", "minutes": 1}).json())
    assert d["status"] == "done" and d["result"]["text"].startswith("Title:")
    assert web.get(f"/api/projects/demo_2d/story/drafts/{d['id']}").status_code == 404            # a draft belongs to its own film
    assert web.post(f"{base}/generate", json={"idea": "a lost lantern", "engine": "gpt"}).status_code == 400


def test_series_remember_and_can_be_corrected(web, film):
    p, pid = film["project"], film["project"]["id"]
    assert web.post(f"/api/projects/{pid}/remember").status_code == 400                           # not an episode yet
    p.update(format="episode", series="Kite Hill", season=1, episode=1)
    web.put(f"/api/projects/{pid}", json={"revision": film["revision"], "project": p})
    m = web.post(f"/api/projects/{pid}/remember").json()
    assert m["project"] == pid and m["summary"]
    row = next(x for x in web.get("/api/series").json()["series"] if x["name"] == "Kite Hill")
    assert row["episodes"] == 1
    d = web.get(f"/api/series/{row['id']}").json()
    d["series"]["memory"][0]["summary"], d["series"]["rules"] = "Corrected.", "Kites can talk."
    assert web.put(f"/api/series/{row['id']}", json={"revision": d["revision"], "series": d["series"]}).json()["series"]["rules"] == "Kites can talk."
    assert web.put(f"/api/series/{row['id']}", json={"revision": d["revision"], "series": d["series"]}).status_code == 409
    assert web.post("/api/series", json={"name": "kite hill"}).status_code == 409 and web.get("/api/series/nope").status_code == 404
    from animora.story import series
    text = series.before(store.get_series(row["id"])[0], 1, 2)
    assert "Corrected." in text and "Kites can talk." in text and not series.before(store.get_series(row["id"])[0], 1, 1, pid).count("Corrected.")


def test_the_screens_get_their_choices_from_the_data_model(web):
    o = web.get("/api/options").json()
    assert {"lion", "snake", "fox", "tiger", "pig", "dinosaur"} <= set(o["species"]) and "chase" in o["verbs"] and "cave" in o["locations"] and [x["id"] for x in o["presets"]] == ["preview", "high", "pro"]


def test_a_waiting_job_can_be_paused_and_resumed(web, film, monkeypatch):
    from animora.api import routes_system
    monkeypatch.setattr(routes_system.hardware, "preflight", lambda mode: [])
    j = web.post(f"/api/projects/{film['project']['id']}/jobs", json={"kind": "preview"}).json()
    j = web.post(f"/api/jobs/{j['id']}/pause").json()
    assert (j["status"], j["stage"]) == ("interrupted", "Paused")
    assert web.post(f"/api/jobs/{j['id']}/resume").json()["status"] == "queued"
    assert web.post(f"/api/jobs/{j['id']}/cancel").json()["status"] == "cancelled"


def test_list_pages(web):
    a = web.get("/api/projects?limit=1").json()
    b = web.get(f"/api/projects?limit=1&before={a['next']}").json()
    assert len(a["projects"]) == len(b["projects"]) == 1 and a["projects"][0]["id"] != b["projects"][0]["id"]
    assert web.get("/api/projects?limit=9999").status_code == 400


def test_scripts_cannot_use_people_outside_the_cast(web, film):
    p = film["project"]
    p["characters"] = p["characters"][:1]
    assert web.put(f"/api/projects/{p['id']}", json={"revision": film["revision"], "project": p}).status_code == 400


def test_approved_characters_cannot_change(web):
    c = next(x for x in web.get("/api/characters").json()["characters"] if x["id"] == "zuzu")
    c["appearance"]["height"] = 2.0
    c["locked"] = False                                                          # pretending does not help
    assert web.put("/api/characters/zuzu", json=c).status_code == 409
    assert web.delete("/api/characters/zuzu").status_code == 409
    assert store.get_character("zuzu").appearance.height == .98


def test_character_life(web):
    c = web.post("/api/characters", json={"name": "Nila"}).json()
    assert web.post("/api/characters", json={"name": "nila"}).status_code == 400
    c["appearance"]["ears"] = "round"
    assert web.put(f"/api/characters/{c['id']}", json=c).json()["appearance"]["ears"] == "round"
    assert web.post(f"/api/characters/{c['id']}/lock", json={"locked": True}).json()["locked"]
    assert web.put(f"/api/characters/{c['id']}", json=c).status_code == 409
    web.post(f"/api/characters/{c['id']}/lock", json={"locked": False})
    pic = web.post("/api/characters/draw", json={"character": c, "view": "side"})
    assert pic.headers["content-type"] == "image/jpeg" and len(pic.content) > 5000
    assert web.delete(f"/api/characters/{c['id']}").status_code == 204


def test_uploads_are_checked_by_content(web):
    from PIL import Image, ImageDraw
    c = web.post("/api/characters", json={"name": "Refa"}).json()
    url = f"/api/characters/{c['id']}/references/front"
    assert web.post(url, files={"file": ("a.png", b"<script>alert(1)</script>", "image/png")}).status_code == 400
    im = Image.new("RGB", (300, 400), "white")
    ImageDraw.Draw(im).ellipse((60, 80, 240, 340), fill="#3355DD")
    b = io.BytesIO()
    im.save(b, "PNG")
    r = web.post(url + "?rights=true", files={"file": ("../../evil.png", b.getvalue(), "image/png")}).json()
    assert r["character"]["references"] == ["front.png"] and r["palette"]["fur"] == "#3355DD" and web.get(url + ".png").status_code == 200
    assert web.post(url.replace("front", "..%2fx"), files={"file": ("a.png", b.getvalue(), "image/png")}).status_code in (400, 404)


def test_recordings_need_consent(web, film):
    import numpy as np, soundfile as sf
    pid, beat = film["project"]["id"], next(b["id"] for b in film["project"]["scenes"][0]["beats"] if b["kind"] == "line")
    b = io.BytesIO()
    t = np.arange(22050) / 22050
    sf.write(b, .4 * np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 3 * t) > 0), 22050, format="WAV")
    url, f = f"/api/projects/{pid}/recordings/{beat}", {"file": ("me.wav", b.getvalue(), "audio/wav")}
    assert web.post(url, files=f).status_code == 400
    assert web.post(url + "?consent=true", files={"file": ("me.wav", b"#EXTM3U\nfile:///etc/passwd", "audio/wav")}).status_code == 400
    assert web.post(url + "?consent=true", files=f).status_code == 200
    line = web.get(f"/api/projects/{pid}/lines/{beat}.wav")
    assert line.status_code == 200 and line.content[:4] == b"RIFF"
    assert web.delete(url).status_code == 200


def test_commercial_export_is_blocked_until_rights_are_clear(web, film):
    pid = film["project"]["id"]
    c = store.get_character(film["project"]["characters"][0])
    c.rights_confirmed = False
    store.save_character(c)
    d = web.get(f"/api/projects/{pid}/licences").json()
    assert not d["commercial_ready"]
    r = web.post(f"/api/projects/{pid}/jobs", json={"kind": "film"})
    assert r.status_code == 400 and "blocked" in r.json()["error"]


def test_unexpected_errors_do_not_leak(web, monkeypatch):
    from animora.api import routes_system
    monkeypatch.setattr(routes_system.hardware, "machine", lambda: 1 / 0)
    r = web.get("/api/system")
    assert r.status_code == 500 and "division" not in r.text and r.json()["request_id"]


def test_generated_takes_need_comfyui(web, film):
    r = web.post(f"/api/projects/{film['project']['id']}/jobs", json={"kind": "take", "shot": "x", "prompt": "wind moves the grass"})
    assert r.status_code == 503 and "ComfyUI is not reachable" in r.json()["error"]


@needs_voice
def test_storyboard_pictures(web, film):
    pid = film["project"]["id"]
    d = web.get(f"/api/projects/{pid}/storyboard").json()
    assert d["total"] > 3 and len(d["shots"]) >= 2
    s = next(x for x in d["shots"] if x["seconds"])["shot"]["id"]
    assert len(web.get(f"/api/projects/{pid}/shots/{s}/frame.jpg").content) > 8000
    assert web.get(f"/api/projects/{pid}/shots/{s}/frame.jpg?at=7").status_code == 400


def test_finished_film_files(web, film, tmp_path, monkeypatch):
    """Export: frames, separate files, and clearing the cache without touching the film."""
    import json, cv2, numpy as np
    from animora import jobs
    from animora.engines import edit
    pid, src = film["project"]["id"], tmp_path / "demo" / "2d"
    src.mkdir(parents=True)
    pics = [tmp_path / f"{i}.png" for i in range(3)]
    for i, f in enumerate(pics):
        cv2.imwrite(str(f), np.full((64, 64, 3), 70 * i, np.uint8))
    edit.encode_frames(pics, src / "film.mp4", (64, 64), 24)
    (src / "report.json").write_text(json.dumps({"status": "passed", "duration_s": .1, "native_resolution": [64, 64], "fps": 24, "language": "en", "mode": "2d", "correction_count": 0, "bytes": 1,
                                                 "technical": {"warnings": [], "errors": []}, "performance": {"total_s": 1, "device": "test"}}))
    monkeypatch.setattr(store, "ROOT", tmp_path)
    store.sample(store.get_project(pid)[0], "2d")
    rid = web.get(f"/api/projects/{pid}/renders").json()["renders"][0]["id"]
    d = jobs.render_folder(rid)
    r = web.post(f"/api/renders/{rid}/frames")
    assert r.status_code == 200 and len(list((d / "frames").glob("*.png"))) == 3
    assert web.get(f"/api/renders/{rid}/files/film.mp4", headers={"Range": "bytes=0-99"}).status_code == 206
    assert web.get(f"/api/renders/{rid}/files/..%2f..%2fproject.json").status_code in (400, 404)
    cache = store.folder(pid) / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "old.mp4").write_bytes(b"x" * 5000)
    assert web.post(f"/api/projects/{pid}/clean").status_code == 200
    assert not (cache / "old.mp4").exists() and (d / "film.mp4").exists()
