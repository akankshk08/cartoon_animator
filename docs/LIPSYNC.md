# Lip sync, measured per language

`python scripts/lipsync_eval.py` repeats these measurements. Eight lines per language, spoken by both demo characters.

**Generated voices** use the times at which the voice model speaks each sound, so mouth shapes come from the actual sounds, not from loudness. The remaining offset between those times and the sound was measured by finding the shift at which vowels are loudest and stops quietest:

| Language | Remaining offset | One frame at 24 fps |
|---|---|---|
| English | 20 ms | 42 ms |
| Hindi | 10 ms | 42 ms |

**Your own recordings** have no such times. Rhubarb listens to the recording, and a loudness method is the fallback. Compared with the known times, on the same lines with a natural voice:

| Language | Method | Mouth opening match (1 = same) | Closed lips found on m, b, p |
|---|---|---|---|
| English | Rhubarb | 0.46 | 37 of 38 |
| English | Loudness | 0.35 | 19 of 38 |
| Hindi | Rhubarb | 0.37 | 16 of 28 |
| Hindi | Loudness | 0.27 | 12 of 28 |
| Kannada | Rhubarb | not measured: no Kannada voice with known times was available | |

So: generated English and Hindi are within one frame. English recordings are good. Hindi recordings are only fair, because Rhubarb knows English best. Kannada uses the same method as Hindi and should be judged by eye.

A strongly raised or lowered voice confuses Rhubarb (0.36 and 0.20 on the cartoon voices), so record in a natural voice.
