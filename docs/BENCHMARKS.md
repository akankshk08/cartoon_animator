# Benchmarks

Every number was measured by the studio itself, while it made these films. The films are in `demo/`.

## New stories, about one minute each

| | Six animals, 2D Cartoon | Anime |
|---|---|---|
| Film | The Bridge of Six | The Lantern Race |
| Result of all checks | passed | passed |
| Length | 78.2 s | 60.5 s |
| Native picture size | 1920 x 1080, 24 fps | 1920 x 1080, 24 fps |
| Shots | 40 | 31 |
| **Visual**: errors / warnings | 0 / 0 | 0 / 1 |
| Flicker, highest shot (0 = none) | 1.81 | 3.45 |
| Longest frozen picture | 0.0 s | 0.0 s |
| **Consistency**: largest colour drift of a character | 27 degrees (scene light included) | 41 degrees (scene light included) |
| **Movement**: largest foot slide | 6 mm | 0 mm |
| **Interaction**: hand to object, largest gap | 0 mm | 0 mm |
| **Lip sync**: lines timed from speech sounds | 14 of 14 | 12 of 12 |
| **Sound**: loudness, peak | -16.0 LUFS, -1.5 dBFS | -16.0 LUFS, -1.5 dBFS |
| Voice above music and effects | 16 dB | 16 dB |
| Automatic corrections | 10 | 3 |
| **Render time**, whole film | 8.0 min | 6.2 min |
| Per 3D frame | - | - |
| **Peak memory** | 1.75 GB | 1.89 GB |
| Rendered on | processor (2D) | processor (2D) |
| Craft score (indicators, not taste) | 90 | 90 |
| Weak points it found itself | life | - |
| **Licences**: commercial use | nothing blocks it | nothing blocks it |

## *The Last Mango* in each style

| | 2D Cartoon | 3D Cartoon |
|---|---|---|
| Result of all checks | passed | passed |
| Length | 29.4 s | 29.4 s |
| Native picture size | 1920 x 1080, 24 fps | 1280 x 720, 24 fps |
| Shots | 13 | 13 |
| **Visual**: errors / warnings | 0 / 0 | 0 / 2 |
| Flicker, highest shot (0 = none) | 0.59 | 1.12 |
| Longest frozen picture | 0.0 s | 0.0 s |
| **Consistency**: largest colour drift of a character | 18 degrees (scene light included) | 57 degrees (scene light included) |
| **Movement**: largest foot slide | 30 mm | 30 mm |
| **Interaction**: hand to object, largest gap | 0 mm | 0 mm |
| **Lip sync**: lines timed from speech sounds | 8 of 8 | 8 of 8 |
| **Sound**: loudness, peak | -16.0 LUFS, -1.5 dBFS | -16.0 LUFS, -1.5 dBFS |
| Voice above music and effects | 16 dB | 15 dB |
| Automatic corrections | 0 | 0 |
| **Render time**, whole film | 3.6 min | 68.6 min |
| Per 3D frame | - | 5.57 s |
| **Peak memory** | 1.66 GB | 1.08 GB |
| Rendered on | processor (2D) | CPU |
| **Licences**: commercial use | nothing blocks it | nothing blocks it |

## How to read this

- These films were made on a rented Linux computer with 4 processor cores, 16 GB of memory and **no graphics chip**, while tests were running on it as well. Render times are therefore on the high side. Your computer writes its own numbers into the quality report of every film.
- **Not measured on a MacBook Air M5.** On that computer Blender uses the graphics chip, so 3D should be clearly faster, but nobody has timed it yet. The installer makes one small film per style and prints the real speed of your computer.
- The 3D and Cinematic films are native 1280 x 720 with 6 samples per pixel. 1080p has 2.25 times as many pixels and takes about that much longer. Nothing was upscaled.
- The colour notices are Grumbo's violet fur in orange sunset light. We looked at those shots: the design is right, the light changes it. The studio still reports them, because it cannot tell light from paint.
- Memory is the largest amount used by the studio and the programs it started.
- Technical checks say nothing about acting, humour or beauty. Watch the films for that.

