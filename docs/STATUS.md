# Status and limits

## Proven, and how

| What | Evidence |
|---|---|
| 2D Cartoon, 3D Cartoon and Cinematic make real films | Three half-minute example films in `demo/`, each inspected frame by frame ([benchmarks](BENCHMARKS.md)) |
| Installs and works on Windows, Mac (Apple chip) and Linux | Every push runs the real installer, all tests, a small film in every style, and start and stop on GitHub's machines ([workflow](../.github/workflows/ci.yml)) |
| Faults are found and repaired | Tests damage finished work on purpose: black, noisy, frozen, missing and recoloured frames, teleporting, sliding and sinking characters, overlapping bodies, lost subjects, clipped or late sound. A damaged shot is made again by itself; one that cannot be repaired is reported |
| Films survive a stop | A test cancels, resumes and closes the studio in the middle of a render, and the film still finishes |
| Words are kept | Tests compare dialogue letter by letter, in English, Hindi and Kannada |
| Screens work | A browser test goes from a new story to a downloaded film, and checks 14 screens at phone width |

## Not proven

- **Your own MacBook Air M5.** GitHub's Macs have Apple chips but are virtual machines. Speed, heat and Metal on your Air are unknown until you run it. The installer ends with a test that tells you.
- **ComfyUI and Wan.** The connection is tested against a stand-in server only, never against a real model.
- **Story drafts with Ollama and Claude Code.** Ollama is tested against a stand-in; Claude Code has not been tried from inside the app.
- **Opening the finished files in OpenToonz.**

## Limits by design

- **Characters are built from settings** (proportions, ears, horns, clothes, colours). A reference picture gives the colours and stays beside the character for you to compare. The studio cannot turn a drawing or photo into a moving character.
- **The look is a clean cartoon.** It is not the quality of a feature film studio, and Cinematic means film light, lens and grading, not photorealism.
- **Generated voices carry little emotion.** Emotion changes speed, loudness and pitch, plus face and body. For real acting, record the lines.
- **Kannada voices are few: one female, one male.** They read in a calm voice and only Kannada letters. The model's author measured the male voice as the weaker one. No Kannada speaker has judged them here yet.
- **Six places, five props and 27 actions.** Directions beyond these are listed as skipped, so you can reword them.
- **Physics is calculated for animation** (weight, gravity, balance, contact, swinging ears and scarves). There is no cloth, water or crowd simulation.
- **Music and effects are made by the studio's own synthesiser.** They fit the timing, but they are simple. You can export the sound tracks and replace the music.
- **Technical quality is measured, taste is not.** A film that passes every check can still have a weak joke. Watch it.
- **One user, one computer.** There is no login. Other people who use the same computer at the same time could open the studio's address.

## Ideas for later
More places, props and body types; your own music files; importing 3D characters.
