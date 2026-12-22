# Animora Studio 2: implementation report

What was asked: make version 1 a reliable, automated production system for original cartoons, without rebuilding it and without tuning it for the example film. What was found first is in [the audit](AUDIT_V2.md); measured numbers are in [benchmarks](BENCHMARKS.md).

## Completed

| Area | What it does now | Where |
|---|---|---|
| Three modes | 2D Cartoon and Anime, 3D Cartoon, Cinematic. Cinematic has its own directing, lenses, light and grading | `engines/director.py`, `camera.py`, `filmlook.py` |
| Characters | 27 species on 8 rigs, a permanent library, locked designs | `engines/rigs.py`, `anatomy*.py` |
| Your own characters | GLB, FBX and BLEND models with a skeleton: bones are matched, you can correct them, then try the model in a real scene. Drawings in layers become a cut-out puppet | `engines/import3d.py`, `puppet2d.py`, `api/routes_models.py` |
| Story | Your screenplay, your idea, or an episode of a series. Dialogue is kept letter by letter. No limit of four characters. Series memory and season plans | `story/` |
| Direction | Purpose, tension, light and music for each scene; shots chosen from the story; the camera is checked before anything is rendered | `engines/director.py`, `camera.py` |
| Movement and physics | One performance for every renderer: contact, weight, follow-through, collisions. Objects move only when something moves them | `engines/performance.py`, `physics.py` |
| Voices | English, Hindi, Kannada on your computer. Feelings change breath, tremble, roughness and rhythm, not only pitch and volume. Your own recordings are always possible | `audio/` |
| Sound | Effects from what happens in the picture, music that follows the tension, separate stems | `audio/mixer.py` |
| Checking and repair | A fault changes the plan (place, path, time, camera), is measured again and kept only when it is better. Attempts are limited; the rest is reported | `engines/qa*.py`, `correct.py` |
| Three separate verdicts | Technical checks, craft score, and what is still needed before publishing | `engines/critic.py` |
| Unattended work | Queue, pause, resume, checkpoints, one process per job | `jobs.py`, `runner.py` |
| Licences | Every component and asset is listed. Commercial export is blocked while a question is open, also for your own uploads | `licences/` |

## Found by watching the new films, and corrected

The new films were watched, not only measured. The first version of the 3D film passed every check and still had faults:

- An elephant's trunk hung in front of a penguin's face for ten seconds. Trunks and long snouts now count for spacing, contact and framing.
- A speaking close shot showed a bare profile. Near shots now need more of the face than that.
- A penguin's hips reached the ground while it danced. How far a body can crouch now depends on its legs.
- An elephant spun half way round in half a second. Heavy animals now need longer to turn, and the check no longer calls such a big movement "flicker".
- In the Cinematic night cave, faces were too dark to read and the opening in the rock had a stepped edge. Both are corrected.
- A changed Ollama address could have sent a story to another computer while the screen said it stays here. Local engines now refuse any address outside this computer.
- Small dark specks showed where the ends of round body parts were not closed.
- Grey characters were reported as "162 degrees of colour drift". Grey has no hue; that measurement was wrong and is gone.

The faults in movement, framing and measuring have tests in `tests/test_faces.py`, with other scenes than those in the film.

## Changed after a design review of the films

A review found faults in drawing and acting that all checks had passed: stacked body parts, a chase with one runner, one trip played as two falls, a log that looked like a wheel, pushes and hugs hidden from the camera. What changed, with numbers from before and after, is in [drawing and acting](ACTING.md). The craft score calls the number of different actions what it is, variety, not acting; and a missing action can no longer hide behind a good average.

## Validated, and how

See the table in [status](STATUS.md). In short: automated tests on Windows, Mac and Linux at every push, a browser test from an empty story to a downloaded film, and four new films of about a minute from plain screenplays.

## Experimental

Story drafts by a local language model, your own speech server, and ComfyUI or Wan. The last two were **never tried with the real programs**; ComfyUI was tested against a stand-in only.

## What the target computer (MacBook Air M5, 16 GB) cannot change

- 3D and Cinematic need minutes to hours for one minute of film. An Air has no fan, so long renders may slow down. Its real speed is not known yet.
- Photorealism, and AI video models of professional size, do not fit into 16 GB of shared memory in useful time. The Professional GPU preset is meant for a stronger computer. The studio never rents one by itself.
- A flat picture does not become a moving character by itself. It needs layers or a rigged model.
- No check can judge humour, beauty or a good story. A person has to watch the film.
