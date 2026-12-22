# Third-party notices

Checked 2026-12-22. Checked against each project's own licence file on the date shown. This inventory is an engineering record, not legal advice.

## skia-python
- Licence: BSD-3-Clause
- Source: https://github.com/kyamagu/skia-python (144.1)
- Role: library
- Commercial use: yes
- Credit: Skia (c) Google Inc.; skia-python (c) Kota Yamaguchi

## NumPy
- Licence: BSD-3-Clause
- Source: https://numpy.org
- Role: library
- Commercial use: yes

## SciPy
- Licence: BSD-3-Clause
- Source: https://scipy.org
- Role: library
- Commercial use: yes

## OpenCV (headless)
- Licence: Apache-2.0
- Source: https://opencv.org
- Role: library
- Commercial use: yes

## FastAPI, Starlette, Uvicorn, Pydantic
- Licence: MIT / BSD-3-Clause
- Source: https://fastapi.tiangolo.com
- Role: library
- Commercial use: yes

## pypdf, python-docx, psutil, soundfile
- Licence: BSD-3-Clause / MIT
- Source: https://pypi.org
- Role: library
- Commercial use: yes

## WORLD vocoder (pyworld-prebuilt)
- Licence: MIT (pyworld), modified BSD (WORLD)
- Source: https://github.com/tsukumijima/pyworld-prebuilt (0.3.6.post1)
- Role: library
- Commercial use: yes
- Credit: WORLD (c) M. Morise; pyworld contributors

## Pillow
- Licence: MIT-CMU
- Source: https://github.com/python-pillow/Pillow (13.0.0)
- Role: library
- Commercial use: yes

## libsndfile (inside soundfile)
- Licence: LGPL-2.1-or-later
- Source: https://github.com/libsndfile/libsndfile
- Role: library
- Commercial use: yes
- Note: Loaded as a separate library that the installer downloads from PyPI.

## imageio-ffmpeg
- Licence: BSD-2-Clause; the FFmpeg program inside it is GPL
- Source: https://github.com/imageio/imageio-ffmpeg (0.8.2)
- Role: library
- Commercial use: yes
- Note: Supplies FFmpeg on computers that do not have it. Downloaded by the installer from PyPI.

## Bricolage Grotesque, Instrument Sans
- Licence: OFL-1.1
- Source: https://fontsource.org
- Role: font, not used by the application
- Commercial use: yes
- Note: Used by the app's own screens, not in films. Licence texts are in animora/web/fonts.

## Noto Sans (Latin, Devanagari, Kannada)
- Licence: OFL-1.1
- Source: https://github.com/notofonts/notofonts.github.io
- Role: font
- Commercial use: yes
- Note: Draws subtitles that are burned into the picture. Films may use it freely; keep the licence text in animora/engines/fonts.

## FFmpeg with x264
- Licence: GPL-2.0-or-later (builds with x264)
- Source: https://github.com/FFmpeg/FFmpeg
- Role: separate program
- Commercial use: yes
- Note: Run as a separate program that the installer downloads. If you ever ship it inside an installer, provide its source and licence.

## Blender (bpy 5.3.1)
- Licence: GPL-3.0-or-later
- Source: https://github.com/blender/blender
- Role: separate program
- Commercial use: yes
- Note: Films made with Blender are yours. animora/engines/worker3d.py, actor3d.py, set3d.py and mesh3d.py import bpy: distribute those files under a GPL-compatible licence.

## Kokoro-82M v1.0 voice model
- Licence: Apache-2.0
- Source: https://github.com/hexgrad/kokoro (model-files-v1.1)
- Role: model
- Commercial use: yes
- Credit: Kokoro-82M by hexgrad

## kokoro-onnx, onnxruntime
- Licence: MIT
- Source: https://github.com/thewh1teagle/kokoro-onnx (0.6.1)
- Role: library
- Commercial use: yes

## phonemizer and espeak-ng
- Licence: GPL-3.0-or-later
- Source: https://github.com/espeak-ng/espeak-ng
- Role: separate process
- Commercial use: yes
- Note: Used only inside the voice worker process. The audio it helps to make is not covered by the GPL.

## Indic Tiny TTS: Kannada (voice model)
- Licence: CC-BY-4.0; its vocoder (Vocos) MIT
- Source: https://huggingface.co/sulabhkatiyar/indic-tiny-tts-kannada (94eeabb)
- Role: model
- Commercial use: yes
- Credit: Kannada voices: Indic Tiny TTS by Sulabh Katiyar (CC BY 4.0). Male voice trained on Rasa, AI4Bharat (CC BY 4.0). Female voice trained on the LIMMITS/SYSPIN corpus, Indian Institute of Science, Bangalore (CC BY 4.0).
- Note: Show the credit in the film or its description. The model's author notes that the source of the female voice does not document the speaker's consent to voice models; the corpus was recorded for speech synthesis. Choose the male voice or a recording if that matters to you.

## Rhubarb Lip Sync
- Licence: MIT
- Source: https://github.com/DanielSWolf/rhubarb-lip-sync (1.14.0)
- Role: separate program
- Commercial use: yes
- Credit: Rhubarb Lip Sync by Daniel S. Wolf

## Lemo-Opuscar
- Licence: Mixed: code MIT, guides and styles CC BY-NC 4.0
- Source: https://github.com/lemomo-ai/lemo-opuscar (439b98a)
- Role: separate program, not used by the application
- Commercial use: films only
- Note: Its licence allows commercial films. It does not allow its guides or style library inside a commercial product, so Animora copies none of it.

## ComfyUI
- Licence: GPL-3.0
- Source: https://github.com/comfy-org/comfyui (3e5ff5a)
- Role: separate program
- Commercial use: yes
- Note: Contacted over the network only. Each model and custom node has its own licence.

## Wan 2.2
- Licence: Apache-2.0
- Source: https://github.com/Wan-Video/Wan2.2 (1ea34ff)
- Role: model
- Commercial use: yes

## ToonCrafter
- Licence: Apache-2.0 code; weights not verified, README calls it research and not a commercial product
- Source: https://github.com/Doubiiu/ToonCrafter (b0c47ff)
- Role: model, not used by the application
- Commercial use: unverified (not verified)

## AnimateDiff
- Licence: Apache-2.0 code; needs a Stable Diffusion base model with its own licence
- Source: https://github.com/guoyww/AnimateDiff (e92bd56)
- Role: model, not used by the application
- Commercial use: unverified (not verified)

## Chatterbox
- Licence: MIT
- Source: https://github.com/resemble-ai/chatterbox (ab55923)
- Role: model, not used by the application
- Commercial use: yes
- Note: Retired by its authors in August 2026. Adds an inaudible watermark to all output. Not integrated.

## IndicF5
- Licence: No licence file in the repository
- Source: https://github.com/AI4Bharat/IndicF5 (13f7c4d)
- Role: model, not used by the application
- Commercial use: unverified (not verified)
- Note: The only listed option with Kannada that was reviewed at source. Needs written licence confirmation first.

## Pedalboard
- Licence: GPL-3.0
- Source: https://github.com/spotify/pedalboard (ef2aa99)
- Role: library, not used by the application
- Commercial use: yes
- Note: Not used: importing it would place the whole application under the GPL. NumPy and SciPy do this work instead.

## StoryBored
- Licence: MIT
- Source: https://github.com/storybored-app/storybored (b368140)
- Role: reference, not used by the application
- Commercial use: yes
- Note: Studied for its queue and workflow-pack design. No code copied.

## jsfxr
- Licence: Unlicense (public domain)
- Source: https://github.com/chr15m/jsfxr (b7b6aa2)
- Role: reference, not used by the application
- Commercial use: yes
- Note: Studied. Animora has its own synthesiser, so no code copied.

## OpenToonz
- Licence: BSD-3-Clause
- Source: https://github.com/opentoonz/opentoonz
- Role: separate program, not used by the application
- Commercial use: yes (not verified)
- Note: Optional manual touch-up of exported frames.
