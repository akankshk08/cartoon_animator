# Status and limits

## Proven, and how

| What | Evidence |
|---|---|
| 2D Cartoon, Anime, 3D Cartoon and Cinematic make real films | Four example films made from plain screenplays by the normal path, plus *The Last Mango*. Results in [benchmarks](BENCHMARKS.md) |
| Different bodies | A test moves each of 27 animals and people through running, pushing, lifting and eating, and checks feet, contact and collisions. Another test compares their outlines |
| Six characters on screen | The six-animal film: lion, snake, fox, tiger, pig and dinosaur |
| Faults are found and repaired | Tests damage finished work on purpose, block the camera, and send people into each other. The plan is changed, not only rendered again. What cannot be repaired is reported |
| Your own models and drawings | Tests read a rigged person as GLB, FBX and BLEND, match the bones, render a real frame and look for the model in it. The same for a drawing in layers |
| Films survive a stop | A test cancels, resumes and closes the studio in the middle of a render, and the film still finishes |
| Actions of the script are really seen | The decisive moment of each push, hug, handover, fall, chase, catch and roar is checked against body masks, and the masks against real pictures ([drawing and acting](ACTING.md)). A hidden action is named with its shot and the film is "not ready" |
| Words are kept | Tests compare dialogue letter by letter, in English, Hindi and Kannada |
| Screens work | A browser test goes from a new story to a downloaded film |
| Installs on Windows, Mac (Apple chip) and Linux | Every push runs the real installer and all tests on GitHub's machines ([workflow](../.github/workflows/ci.yml)) |

## Experimental

- **Story drafts by a local language model.** Tried with a real 4B model on a computer without a graphics chip: a scene with three people was usable; a story with six took about 12 minutes and had a weak ending. Treat drafts as drafts.
- **Your own speech server.** The connection exists; no such server was tried.
- **ComfyUI and Wan.** Tested against a stand-in server only, never against a real model.

## Not proven

- **Your own MacBook Air M5.** GitHub's Macs have Apple chips but are virtual machines. Speed, heat and Metal on your Air are unknown until you run it. The installer ends with a test that tells you.
- **4K with the Professional GPU preset.** It is a setting; no 4K film has been made.
- **Models from many different programs.** Bone names of Mixamo, Rigify, Unreal and VRM are tested as lists of names; only one real model was animated.
- **How the voices sound to a Kannada or Hindi speaker.** Nobody has judged them yet.

## Limits by design

- **The look is a clean cartoon**, not the quality of a feature film studio or a television anime studio. Faces are simple, and hands have few details. Cinematic means directing, light, lens and grading, not photorealism.
- **A flat picture cannot become a moving character by itself.** You cut it into layers or bring a rigged model.
- **Generated voices act, but a person acts better.** Breath, tremble, sobs, whisper, shout and rough voices are added to a neutral voice. For the most important lines, record somebody.
- **Kannada voices are few: one female, one male**, and they read only Kannada letters.
- **Ten places, fourteen props and 39 actions.** Directions beyond these are listed as skipped, so you can reword them.
- **Physics is calculated for animation** (weight, gravity, friction, contact, collisions). Skirts have a simple cloth movement; there is no full cloth, water or crowd simulation.
- **Music and effects come from the studio's own synthesiser.** They follow the story, but are simpler than recorded music. Use the stems to replace the music.
- **3D is slow without a graphics chip**: hours for a minute of film.
- **Checks measure faults and craft, not taste.** A film that passes every check can still have a weak joke. "Ready" always means ready for a person to watch.
- **One user, one computer.** There is no login. Other people who use the same computer at the same time could open the studio's address.
