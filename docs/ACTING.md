# Character drawing and acting: what the design review changed

A design review of the example films named faults that every automatic check had passed. This page says what was changed, how it was measured, and what is still open. The films in `demo/six` and `demo/anime` are the originals from before the review. The revised versions and a film that shows old and new together are in `demo/review`.

## What you can see

| Before | Now | Where |
|---|---|---|
| Bodies looked like parts pushed into each other | One outline per body. Shoulders and hips blend into the trunk, limbs narrow into hands and paws | `engines/figure2d.py`, `figure_ink.py` |
| Snouts like a ball with a cone; eyes vanished in profile; the dinosaur was mostly teeth | Muzzles are part of the face, the eye stays clear, three larger teeth | `figure_ink.py` |
| A skirt changed from a wedge to a disc | Cloth with its own rest shape. Knees push it locally and it settles later | `engines/cloth.py` |
| In a chase only one person ran | Both run on one timeline, and turn or go round things. Paths and stops written in the script are kept | `engines/pursuit.py` |
| "Trips and falls" became two falls | One stumble, impact and recovery. "Falls, gets up, then falls again" stays two | `story/screenplay.py` |
| The log looked like a wheel | Bark and cut end are seen together, and grooves turn with it | `engines/props2d.py` |
| The body leaned and the log moved | Brace, one or two attempts, movement, sudden release | `engines/physics.py`, `performance.py` |
| Only one person took part in a hug | Both approach, touch, hold and let go. An object in the hand is held aside | `engines/contact.py` |
| A lantern flew from hand to hand | It is held out, both have it for a moment, then it is taken in | `engines/props_track.py` |
| People swayed all the time | Weight goes to one foot and stays there. Heavy characters move seldom, light ones often | `performance.py` |
| Lips waited when the body held a drawing (anime) | The face is drawn on every frame | `render2d.py` |
| Very short beats lost their shot, so a line played over somebody else | The next speaker's shot is kept, and a last look at the previous one is given up | `engines/director.py` |

A character file may name its drawing style (`appearance.drawing`: `toon`, `flowing`, `jointed`). The default, `auto`, keeps the rounded cartoon hand for characters without a species rig, and gives all other bodies the new one. The style does not depend on the skeleton.

## Three separate answers

The report of a film keeps these apart, because a high average must never hide a missing action:

1. **Is it technically sound?** Feet, contact, collisions, flicker, sound level.
2. **Is every action of the script seen?** `engines/staging.py` finds the decisive moment of each push, hug, handover, fall, chase, catch and roar. It draws rough masks of all bodies and objects as the camera sees them and measures how much of the actor, the partner, the object and the point of contact is visible. If a bystander is in the way, the bystander steps aside first, and only then does the camera move. What stays hidden is listed with its shot, and the film is then "not ready".
3. **Does a person like it?** Nobody but a person can answer that.

The masks are discs and thick lines. A test compares them with pictures from the real renderer: at least 70% of the mask lies on the drawn body. Ears and hair are left out. The limits (34% of the actor, 30% of the partner, 38% of the object, half of the contact point) are deliberately low: they find an action that cannot be understood, not one that could be framed better.

## Gaps in a story are offers

Assisted mode points out where words and actions differ: somebody calls "everybody, together" and one person pushes; a scene is called "the other side" and nobody was seen going there; an older film holds one accident as two falls. Nothing changes until you accept.

## Measure it yourself

```
git archive 0260e76 --prefix=old/ | tar -x -C /some/folder
python scripts/acting2d.py reel    --out /some/folder/reel --old /some/folder/old
python scripts/acting2d.py measure --out /some/folder/reel --old /some/folder/old
```

Both versions get the same people, words, voices, camera and picture size, on a plain floor with one line per metre. `reel` draws the clips (some minutes), `measure` takes under a minute. Every clip has a `conditions.json` with the code version, camera and voices.

## What was measured

Before is commit `0260e76`, after is commit `4ca6526`. All numbers are in `demo/review/measurements.json`, and `demo/review/comparison.mp4` shows both versions, the older one above.

| Test clip | Measured | Before | After |
|---|---|---|---|
| Chase | distance run, girl / fox | 2.57 / 0 m | 11.21 / 8.66 m |
| Chase | hem moves at most, per frame | 152 mm | 60 mm |
| Chase | planted foot slides at most, per frame | 0 mm | **4.6 mm (worse)** |
| Hug | largest gap between arms and body | 21.3 cm | 2.5 cm |
| Hug | frames in which the contact is hidden | 22 of 22 | 0 of 22 |
| Handing over the lantern | hem moves at most, per frame | 118 mm | 29 mm |
| Handing over the lantern | frames in which the contact is hidden | 0 of 22 | **3 of 22 (worse)** |
| "Trips and falls", fox and pig | falls | 2 | 1 |
| Pig pushes the log, others around | frames in which the contact is hidden | 39 of 92 | 19 of 91 |
| Dinosaur pushes the log | frames in which the contact is hidden | 3 of 52 | 2 of 52 |
| Dinosaur pushes the log | largest gap, snout to log | 5.8 cm | **6.3 cm (slightly worse)** |
| Mouth shut on m, b and p | four clips | 17 of 17 | 17 of 17 |
| Dive for the mango | planted foot slides at most, per frame | 29.9 mm | 29.9 mm |

The whole films, drawn at 1920 x 1080 on four processor cores, with commit `6c1aed1` (after the clips above, plants stopped coming and going when somebody walks past them):

| | Six animals | Anime |
|---|---|---|
| Length | 78.8 s | 63.3 s |
| Time to make | 18.9 min | 11.2 min |
| Peak memory | 1.76 GB | 1.74 GB |
| Actions of the script that are shown | 6 of 6 | 6 of 6 |
| Technical errors / warnings | 0 / 1 | 0 / 0 |

### Three separate questions

- **Is everything in the script shown?** Counted per action. One missing action is named in the report, whatever the average says.
- **Is the movement technically sound?** Feet, contacts, collisions, frames.
- **Is it good?** Only a person can say. The craft score counts indicators. It is not a verdict, and no number here means that a film is ready to publish.

### Limits and exceptions

- An action counts as shown when enough of the actor, the object and the point of contact is visible at its decisive moment. The limits are in `engines/staging.py`. The masks are rough shapes; a test compares them with the real picture.
- The mango dive slides on purpose: the character throws itself along the ground.
- Voices speaking from outside the picture and reaction shots are allowed and are not counted as faults.

### Still open

- **Heads outside the picture.** In the six-animal film the dinosaur's head is cut off at 0-4 s and 27-29 s. It is far taller than the others; the rule for heads weighs this against the size of the speaker and still chose the closer framing.
- **Log towards the camera.** At about 34 s the end of the log covers the front of the pig for a moment.
- **Crowding.** At 51 s the pig sits in front of the dinosaur's leg during the push. The push itself stays visible.
- **The hug is small.** It is shown in a wide shot at 45-48 s; a closer one would be stronger.
- **Colour warning.** The snake is reported as 77 degrees off its design in the shot at 72 s. The pig walks in front of the snake there; the snake itself is drawn in its own green.
- **For the author to decide.** Nobody is seen crossing the bridge, and "everybody, together" is followed by one animal pushing. The words were not changed. Assisted mode offers both changes.

