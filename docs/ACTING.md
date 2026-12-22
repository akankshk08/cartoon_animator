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

<!--NUMBERS-->
