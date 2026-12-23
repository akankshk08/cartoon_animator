# Animora Studio: notes for Claude Code

A local film studio: Python 3.13 (FastAPI on 127.0.0.1) and plain JavaScript modules. No build step, no accounts, no cloud.

## Commands
- Start: `.venv/bin/python -m animora` (Windows: `.venv\Scripts\python.exe -m animora`); stop: add `--stop`; list engines: `--check`
- Tests: `python -m pytest -q` (install `requirements-dev.txt` first). Browser test: `node tests/ui_flow.js`
- Test films in every style: `python scripts/selftest.py`
- After changing `animora/schemas.py`: `python scripts/schemas.py`. After changing `licences/manifest.json`: `python -m animora.licences`

## How it fits together
story text -> `story/` (parse, build, suggest) -> `Project` in `schemas.py` -> `production.py`: voices and lip sync (`audio/`), one performance bake (`engines/performance.py`), director and camera, 2D (`engines/draw2d.py`) or Blender (`engines/worker3d.py`, own process), mix, edit, `engines/qa.py`.
`jobs.py` runs one job at a time in its own process (`runner.py`). `api/` holds routes, `web/` the screens.

`story/series.py` remembers episodes, `story/desk.py` writes drafts in the background. `engines/rigs.py` lists species and skeletons; `anatomy*.py` builds bodies for 2D and 3D; `import3d.py` (Blender process) and `puppet2d.py` move the user's own model or drawing with the same bake.
`engines/correct.py` cures faults by changing the plan (spot, path, timing, camera), `engines/critic.py` scores craft apart from technical checks, `quality.py` holds the three presets.

2D bodies: `engines/figure2d.py` (shapes) and `figure_ink.py` (outline, face); `cloth.py` skirts, `contact.py` hugs, `pursuit.py` chases. `engines/staging.py` checks that the decisive moment of an action is visible; missing ones are named in the report. `story/accidents.py` and `story/gaps.py` only make offers. `engines/phases.py` splits an action into phases (effort, first movement, result); `masks.py` (rough) and `idpass.py` (drawn shapes) say who covers whom; `handshape.py` shapes hands for a grip, support or push; `rigs.manner()` gives every animal its own bearing (the user's sliders win, a locked character stays as it was).
Comparing versions: `python scripts/acting2d.py` (fixed clips, character sheets), `regress2d.py` (scenes of the examples by beat and phase), `short.py` (one finished scene with sound), `lips.py` (mouth against sound in the finished file). See `docs/ACTING.md` before changing 2D bodies or acting.

## Rules
- Never change the user's words, or a locked character. Suggestions apply only after the user accepts them.
- Never show a result that did not come from a real render. Failed checks are reported, never hidden, and tests are never weakened.
- No paid service, no telemetry, no key. Anything that leaves the computer is off until the user chooses it.
- Nothing with an open licence question may be used (`tests/test_engine.py::test_licence_rules`). Do not copy anything from Lemo-Opuscar; never write to its folder.
- `import bpy`, espeak and FFmpeg stay in separate processes (GPL).
- Raise `RENDER_VERSION` in `engines/shots.py` when a change alters the picture, or old cached shots stay in films.
- A repair must change something before it renders again; never retry the same plan.
- Camera, motion and drawing must work for any cast and story. Never special-case a demo film.
- Files from the user are untrusted: check content, store under a name made by the app, keep Blender's script execution off.
- Every request body is a strict Pydantic model. The server listens on 127.0.0.1 only. Keep `Guard` in `api/security.py` in front of every route.
- Database changes are new entries in `store.MIGRATIONS`, each with its undo.
- Files stay under about 300 lines; engine files may be longer when they describe one thing.
