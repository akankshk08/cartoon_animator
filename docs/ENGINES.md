# Engines and hardware

Open **This computer** in the app for the live version of this table. It checks your machine each time.

## Capability matrix

| Component | MacBook Air M5, 16 GB | Windows, no NVIDIA card | Role here |
|---|---|---|---|
| 2D engine (Skia) | works | works | 2D Cartoon and Anime, layered drawings |
| Blender 5.3.1 | works, Metal | works, on the graphics card or slowly on the processor | 3D Cartoon and Cinematic, reading GLB, FBX and BLEND |
| Kokoro voices, English and Hindi | works | works | Dialogue |
| Indic Tiny TTS voices, Kannada | works | works | Dialogue |
| Rhubarb 1.14 | optional, needs Rosetta | works | Lip sync of your recordings |
| FFmpeg | works | works | Editing and encoding |
| WORLD vocoder | works | works | Acting in the generated voices |
| Ollama, LM Studio or llama.cpp with a 4B model | optional | optional | Story drafts, translations |
| Your own speech server | experimental | experimental | Other voices; you check their licence |
| Claude Code | optional | optional | Story drafts, translations |
| ComfyUI with Wan 2.2 | experimental, only on another computer | experimental with an NVIDIA card | Replaces the picture of a shot with a generated take |
| OpenToonz | optional | optional | Hand touch-up of exported frames |
| Lemo-Opuscar | detected, left alone | detected, left alone | Your separate tool |
| ToonCrafter | incompatible (CUDA only) | experimental at best, not integrated | |
| AnimateDiff | incompatible (CUDA, 2024 research code) | not integrated | |
| StoryBored | not needed | not needed | Its production queue idea was studied |

"Works" for the Mac rests on automatic tests on Apple-chip Macs at GitHub, not on your own Air. See [STATUS.md](STATUS.md).

## Why Wan is not run on the Air
The 5B model needs a 10 GB file plus an 11 GB text encoder. That does not fit in 16 GB of shared memory next to macOS, and generated clips do not keep a character the same from shot to shot. So the studio animates characters itself and treats generated video as an optional extra. Cinematic does not need it.

To try it on another computer: run ComfyUI there with the files `wan2.2_ti2v_5B_fp16.safetensors`, `umt5_xxl_fp8_e4m3fn_scaled.safetensors` and `wan2.2_vae.safetensors`, and set `ANIMORA_COMFYUI_URL` in `.env`. Renting such a computer costs money, and the studio never does that for you.

## How memory is kept low
One film renders at a time, in its own process. Voices load, speak and are released before pictures start. Blender runs in a process of its own and renders shot by shot. A render does not start with less than 2 GB of free memory or 5 GB of free disk.

## Requirements

| | Smallest | Better |
|---|---|---|
| Mac | Apple chip, macOS 15 | 16 GB memory |
| Windows | 10 or 11, 64-bit, 8 GB memory | An NVIDIA, AMD or Intel graphics card for 3D |
| Disk | 8 GB free | 20 GB free |
