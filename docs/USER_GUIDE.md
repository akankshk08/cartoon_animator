# User guide

## The steps of a film

**Story.** Write or paste a story, or use **Open a file** (TXT, Markdown, PDF, DOCX or JSON). Your words are never changed. Press **Build scenes** to turn the text into scenes. Directions that the studio cannot act out are listed, not silently dropped.
- *Write a draft* makes a first draft from an idea. The built-in writer works offline but is simple. Better drafts come from a language model on your computer (Ollama, LM Studio or llama.cpp, free) or Claude Code (uses your own Claude plan and sends the idea to Anthropic). A local model needs minutes, so it writes in the background; you can leave the page and come back.
- *Suggest* proposes changes such as an emotion or a pause. Nothing changes until you press **Accept**.

**Cast.** Who is in the film. The **Characters** page edits looks, voice and movement, keeps front, side and back reference pictures, and can take the colours from a front picture. **Approve and lock** freezes a character so that no film can change it. See also *Your own models and drawings* below.

**Dialogue.** Hear each line, set emotion, tempo and how it is said (whisper, shout, cry, laugh, breathless, growl), record or upload your own voice, add Hindi or Kannada text. **Lock dialogue** protects the wording.

**Series.** Seasons and episodes, what is always true, and what happened before. After each episode the studio notes what to remember, and you can correct it. New episodes start from there.

**Scenes.** Place, time, weather, props, starting positions and everything that happens, in order.

**Storyboard.** Real frames from the film engine, one per shot. **Make a preview film** gives a quick, small version with sound.

**Camera.** The director chooses shots by itself. Here you can change size, angle, movement, length and transitions, split shots, or ask for a new plan.

**Sound.** The timeline of voices, effects, ambience and music as they are in the film, with volumes. Under it are four finished stems (dialogue, effects, background, music) with the balance of the film, and the raw tracks.

**Render.** Choose a quality: *Preview* (small and quick), *High Quality Local* (Full HD) or *Professional GPU* (4K, for a computer of your own with a strong graphics card). Or set size, shape (16:9 or 9:16), language and subtitles. One film renders at a time. You can cancel and resume; finished shots are kept. If the app or computer stops, the film continues at the next start.

**Report.** Every measurement and correction. A shot that could not be repaired is listed here and can be rendered again by itself. Whether the film is *good* is for you to judge; the report measures only technical quality.

**Export.** The film, subtitles, credits, separate sound tracks, all frames as PNG, or the whole project as a file.

## Writing a story

```
SCENE 1: The harbour (beach, sunset, windy)
[Maya walks to Leo]
Maya (sad): The boat is gone.
(pause)
Leo: No, it is behind you.
[Maya turns]
[Maya gasps]
```

- Scenes begin with `SCENE`, `INT.`/`EXT.`, `ದೃಶ್ಯ` or `दृश्य`.
- Places: meadow, pond, forest, street, room, beach, cave, ruins, snowfield, school. Times: morning, day, sunset, night. Weather: clear, windy, rain, snow.
- Actions go in brackets, one per line, with the name first. Known actions: walk, run, jump, sit, stand, fall, turn, climb, grab, hold, throw, toss up, drop, push, pull, give, dance, wave, point, shrug, laugh, gasp, nod, shake head, look, cheer, facepalm, chase, sneak, stumble, eat, roar, fly, punch, dodge, hug, high five, sniff, cry.
- Animals and people that have their own body: bear, bird, cat, child, cow, crocodile, deer, dinosaur, dog, dragon, elephant, fox, frog, horse, leopard, lion, monkey, mouse, owl, penguin, pig, rabbit, robot, snake, tiger, wolf. Write what somebody is in the story ("Raja is an old tiger") or use the name of the animal.
- There is no limit of four characters. Six on screen are tested; more take longer to draw and are harder to follow.
- Pauses: `(pause)`, `(long pause)` or `(pause 1.5)`.
- Props: mango, apple, ball, box, chest, barrel, book, scroll, lantern, rock, log, stick, egg, gem.
- Emotions: neutral, happy, sad, angry, afraid, surprised, sarcastic, confused, excited, laughing.

## Your own models and drawings

Both are on the page of a character, on the right. Try them with **Try it in a real scene** before you make a film.

**A 3D model** (3D Cartoon and Cinematic): GLB, FBX or BLEND, up to 100 MB, **with a skeleton**. Skeletons named as in Mixamo, Rigify, Unreal or VRM are matched by themselves; for others, choose the bones from a list. The lips move if the model has a jaw bone or mouth shapes. A model without a skeleton moves as one stiff figure. Snakes are not supported.

**A drawing** (2D and Anime): draw the character once from the side, on one canvas, and save each body part as a PNG with a transparent background, all the same size. *Body* and *Head* are needed; arms, legs, tail, eyes and mouths make it live. Let parts overlap a little where they join. The figure turns left and right, and has no front or back view.

**What is not possible:** turning one flat picture into a moving character by itself. Cut the picture into layers in Krita, Photoshop or a similar program, or give a 3D model a skeleton in Blender first.

Write down who made the work and its licence. Without them, commercial export stays blocked.

## Languages

| | Generated voice | Your own recording | Subtitles |
|---|---|---|---|
| English | yes | yes | yes |
| Hindi | yes | yes | yes |
| Kannada | yes, one female and one male; Kannada letters only | yes | yes |

Draft translations need Ollama or Claude Code. Please have a speaker check them.

## Voices of real people

Record yourself, or people who have agreed. The studio asks you to confirm this for each recording. It does not clone voices.

## Style on a Mac Air with 16 GB

Work in *Preview* until the story is right. Then render 2D at 1080p, or 3D at 720p first. For 3D, *Fast, simpler light* is much quicker on a Mac than *Path tracing, best light*. Keep the Mac on its charger; the Air has no fan and slows down when hot.

## Where things are

Everything is in the `data` folder next to the app. Copy that folder to back up your films. To move a film between your Mac and Windows computers, use the project file from **Export** and open it on the Story page.

To remove the studio, delete its folder. Nothing is installed elsewhere.
