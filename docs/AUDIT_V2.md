# Version 1 audit, and what version 2 did about it

The whole of version 1 was read and run before anything was changed. What worked was kept: the project format, the queue with resume, locked characters and words, recordings, export, licence gate, the security layer and all tests. Old projects still open.

| Found in version 1 | Effect | Now |
|---|---|---|
| Push and pull lost the object's name, and the object slid by itself | Things moved with nobody touching them | **Fixed.** An object moves only from the moment of contact, with its own weight and friction. A check fails the film if anything moves alone |
| One two-legged body for everybody | A snake or tiger was a person in another colour | **Fixed.** Eight skeletons, 27 kinds of animals and people, each with its own joints and gait |
| One reaching arm switched off all arm swing | Stiff walking | **Fixed.** Each limb is handled alone |
| Four characters at most; "everyone" meant the first two | Group scenes impossible | **Fixed.** No cast limit in the format; tested with six on screen |
| Walk and throw targets were fixed numbers | Same movement in every story | **Fixed.** Targets come from the scene |
| No collisions | People walked through each other | **Fixed.** Paths avoid others; overlaps are measured and the plan is changed |
| Few kinds of shot, always the whole cast, mostly frontal | Looked like a slideshow | **Fixed.** Nine kinds of shot chosen by what the moment is for, reactions, blocked views detected |
| Repairs rendered the same thing again | A fault in the plan could never be cured | **Fixed.** The spot, path, timing or camera is changed, only that part is made again, attempts are limited |
| Cinematic was 3D Cartoon with a colour filter | No real third style | **Fixed.** Own direction, lenses, focus, haze, volumetric light, motion blur from real movement, grading |
| Story writer filled in one template | Every idea became the same story | **Improved.** Built-in writer combines plots; real drafting uses a local language model. See limits in [STATUS.md](STATUS.md) |
| No memory between episodes | Series could not continue | **Fixed.** Series, seasons, episode memory that you can correct |
| Voice emotion was mostly pitch and speed | Flat acting | **Improved.** Breath, tremble, sobbing, roughness, whisper, shout, throat size. Still a generated voice |
| Four moods of music, no development | Music ignored the story | **Fixed.** One theme per film, following the tension |
| Sound tracks were raw, not balanced | Hard to remix | **Fixed.** Four finished stems: dialogue, effects, background, music |
| No import of models or drawings | Only the app's own designs | **Fixed.** Rigged GLB, FBX and BLEND files; layered PNG drawings. No automatic rigging of a flat picture, and the app says so |
| No quality presets | Too many technical choices | **Fixed.** Preview, High Quality Local, Professional GPU |
| ComfyUI and Wan tested only against a stand-in | Claimed more than was proven | **Open.** Still a stand-in, because no suitable GPU was available. Marked experimental everywhere |
| Lemo-Opuscar is only detected | Not an integration | **Unchanged.** It offers no documented interface to call, so the app only says that it is there |

## Tools in the brief that are not built in, and why

- **Wan 2.2 and ComfyUI**: an optional bridge to your own server. Never selected by itself.
- **ToonCrafter, AnimateDiff**: need NVIDIA CUDA and do not keep a character the same between shots.
- **StoryBored**: its queue idea was studied; nothing in it was missing here.
- **OpenToonz**: optional, by hand, on exported PNG frames.
- **Chatterbox** (expressive speech, MIT): not integrated. It needs PyTorch and several GB of memory, marks all sound with a hidden watermark, has no Kannada, and is no longer maintained. Another speech model can be connected through *your own speech server* in the voice settings.
