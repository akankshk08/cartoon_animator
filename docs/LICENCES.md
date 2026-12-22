# Licence report

This is a careful reading of the licences, not legal advice. The checked list is `licences/manifest.json`; the full text is in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

**Your films.** Everything the studio uses to make a film allows commercial use: the drawing and 3D engines, the Kokoro voices (Apache-2.0), the Kannada voices (CC BY 4.0: keep the credit that the studio writes next to the film), the sounds and music (made by the studio's own code), and the demo characters and story. Each film gets `credits.txt` and a rights check. While a character, picture or recording has no confirmed rights, the Export page says that commercial use is blocked, and a film with *For commercial use* switched on does not start.

**The app itself.** If you ever sell or hand out the app:
- The files that load Blender (`worker3d.py`, `actor3d.py`, `set3d.py`, `mesh3d.py` in `animora/engines`) must be under the GPL, version 3 or later. FFmpeg and espeak are also GPL and run as separate programs. Offer their source.
- Films are not affected by the GPL.

**Not used, because the licence is open or does not allow it**

| | Why |
|---|---|
| Lemo-Opuscar guides and styles | CC BY-NC 4.0. Its films may be commercial, but its library may not be part of a product. Nothing is copied and your installation is never changed. |
| IndicF5 | No licence file in its repository |
| ToonCrafter, AnimateDiff | Terms of the model files not confirmed |
| Pedalboard | GPL would cover the whole app; own code is used instead |
| Indic Parler-TTS, Indic-Speak | Not reviewed yet |
