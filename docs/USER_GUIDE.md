# User guide

## The steps of a film

**Story.** Write or paste a story, or use **Open a file** (TXT, Markdown, PDF, DOCX or JSON). Your words are never changed. Press **Build scenes** to turn the text into scenes. Directions that the studio cannot act out are listed, not silently dropped.
- *Write a draft* makes a first draft from an idea. The built-in writer works offline but is simple. Better drafts come from Ollama (free, local) or Claude Code (uses your own Claude plan and sends the idea to Anthropic).
- *Suggest* proposes changes such as an emotion or a pause. Nothing changes until you press **Accept**.

**Cast.** Who is in the film. The **Characters** page edits looks, voice and movement, keeps front, side and back reference pictures, and can take the colours from a front picture. **Approve and lock** freezes a character so that no film can change it.

**Dialogue.** Hear each line, set emotion and tempo, record or upload your own voice, add Hindi or Kannada text. **Lock dialogue** protects the wording.

**Scenes.** Place, time, weather, props, starting positions and everything that happens, in order.

**Storyboard.** Real frames from the film engine, one per shot. **Make a preview film** gives a quick, small version with sound.

**Camera.** The director chooses shots by itself. Here you can change size, angle, movement, length and transitions, split shots, or ask for a new plan.

**Sound.** The timeline of voices, effects, ambience and music as they are in the film, with volumes.

**Render.** Choose size, shape (16:9 or 9:16), language and subtitles. One film renders at a time. You can cancel and resume; finished shots are kept. If the app or computer stops, the film continues at the next start.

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
- Places: meadow, pond, forest, street, room, beach. Times: morning, day, sunset, night. Weather: clear, windy, rain, snow.
- Actions go in brackets, one per line, with the name first. Known actions: walk, run, jump, sit, stand, fall, turn, climb, grab, hold, throw, toss up, drop, push, pull, give, dance, wave, point, shrug, laugh, gasp, nod, shake head, look, cheer, facepalm.
- Pauses: `(pause)`, `(long pause)` or `(pause 1.5)`.
- Props: mango, ball, box, book, lantern.
- Emotions: neutral, happy, sad, angry, afraid, surprised, sarcastic, confused, excited, laughing.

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
