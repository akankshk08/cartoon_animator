# Animora Studio

Turns an idea or a screenplay into a finished cartoon film, on your own computer: voices, lip sync, movement, camera, sound effects, music, editing and quality checks. No account, no subscription, no key.

Three styles: **2D Cartoon and Anime** (drawn), **3D Cartoon** (Blender) and **Cinematic** (Blender with its own directing, film light, lens and motion blur). People, four-legged animals, birds, snakes, dinosaurs and dragons each have their own skeleton. You can also bring your own rigged 3D model or layered drawing.

## Install on a Mac (Apple chip, macOS 15 or newer)

1. Download this project (green **Code** button, **Download ZIP**) and unzip it, for example into Documents.
2. Open the **Terminal** app, type `bash ` (with a space), drag the file `scripts/install.sh` into the window and press Return.
3. Wait for "Animora Studio is ready". It downloads about 1.6 GB and makes a small test film in every style.
4. Double-click **Start (Mac).command**. If macOS blocks it, see [Troubleshooting](docs/TROUBLESHOOTING.md#macos-says-the-file-cannot-be-opened).

## Install on Windows 10 or 11

1. Download the ZIP. Right-click it, choose **Properties**, tick **Unblock**, press OK, then unzip it into a folder with a short path such as `C:\Animora`.
2. Double-click **Install (Windows).bat**.
3. Double-click **Start (Windows).bat**.

The studio opens in your browser at http://127.0.0.1:8420. Only your own computer can reach it. Double-click **Stop** to close it.

## Your first film

Open one of the sample films, or press **New film**, choose a style, write a story, and follow the steps from Story to Export. The [user guide](docs/USER_GUIDE.md) explains each screen.

```
SCENE 1: Garden (meadow, morning)
[Tara runs to Milo]
Tara (excited): Is that the last mango?
Milo: No. It is a very small cat.
[Tara laughs]
```

## Documents

| | |
|---|---|
| [User guide](docs/USER_GUIDE.md) | Every screen, writing stories, voices, languages |
| [Troubleshooting](docs/TROUBLESHOOTING.md) | When something does not work |
| [Status and limits](docs/STATUS.md) | What is proven, what is not, what it cannot do |
| [Report on version 2](docs/REPORT_V2.md) | What was built, validated, and what stays experimental |
| [Version 1 audit](docs/AUDIT_V2.md) | What was wrong in version 1 and what changed |
| [Drawing and acting](docs/ACTING.md) | What the design review changed, how it is measured, what is still open |
| [Engines and hardware](docs/ENGINES.md) | Which engines work on which computer, and why some are left out |
| [Benchmarks](docs/BENCHMARKS.md) | Measured render times, memory and quality of the demo films |
| [Lip sync](docs/LIPSYNC.md) | Measured per language |
| [Licences](docs/LICENCES.md) | What you may do with your films, and [third-party notices](THIRD_PARTY_NOTICES.md) |
| [Project format](docs/schemas) | JSON schemas for projects and characters |

## For developers

See [CLAUDE.md](CLAUDE.md). Tests: `python -m pytest -q`. Every push is installed and tested on macOS (Apple chip), Windows and Linux.
