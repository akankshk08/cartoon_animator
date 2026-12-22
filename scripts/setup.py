"""Second half of the installation: models, lip sync tool and a real test render. Run by the installer; safe to run again."""
from __future__ import annotations
import argparse, hashlib, os, platform, stat, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
KANNADA = "https://huggingface.co/sulabhkatiyar/indic-tiny-tts-kannada/resolve/94eeabb26d06168ea4c9a0e5fe0b0cefa7a65bfa/"
RHUBARB = "https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/Rhubarb-Lip-Sync-1.14.0-"
FILES = [("kokoro/kokoro-v1.0.onnx", KOKORO + "kokoro-v1.0.onnx", "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a", "English and Hindi voices (Apache-2.0)"),
         ("kokoro/voices-v1.0.bin", KOKORO + "voices-v1.0.bin", "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d", "Voice styles (Apache-2.0)"),
         ("kannada/config.json", KANNADA + "config.json", "5176a5db4b2151441b5fbae047245917929f770618d47a8cf0316c10f3a32627", "Kannada voices 1 of 4 (CC BY 4.0)"),
         ("kannada/text_encoder.onnx", KANNADA + "onnx/text_encoder.onnx", "e730135421376088175852c081a6288ee70520fa7a162917cca7a5cd5573c668", "Kannada voices 2 of 4"),
         ("kannada/flow_decoder.onnx", KANNADA + "onnx/flow_decoder.onnx", "0d9d29de65f443c07e3f415537651145ed827c440a81bed8ce6c207570fb522c", "Kannada voices 3 of 4"),
         ("kannada/vocoder.onnx", KANNADA + "onnx/vocoder.onnx", "44d36238a761750447038895ab194e2378f6f4ba2c2d089a4766fa52810ef353", "Kannada voices 4 of 4 (MIT)")]
LIPS = {"Darwin": ("macOS", "f991deacac6c973a14a4431a16a58b842f436531e120cfaea142c87c0d3ab4c5"), "Windows": ("Windows", "62fa416a8d5e382a3828ee4bef358ce520d0b4cabdeaea75a7ac266d098d1fe3"),
        "Linux": ("Linux", "a9a9074862cff47b2d59b8bf399a678a3b0b74f9452ad6ad94cb292913dd8667")}


def digest(f: Path) -> str:
    h = hashlib.sha256()
    with f.open("rb") as r:
        while b := r.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def fetch(url: str, to: Path, want: str, label: str) -> None:
    if to.exists() and digest(to) == want:
        print(f"     {label}: already here")
        return
    to.parent.mkdir(parents=True, exist_ok=True)
    part = to.with_name(to.name + ".part")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as r, part.open("wb") as w:
                total, n, shown = int(r.headers.get("Content-Length") or 0), 0, 0.0
                while b := r.read(1 << 20):
                    w.write(b)
                    n += len(b)
                    if time.time() - shown > 1:
                        shown = time.time()
                        print(f"\r     {label}: {n / 1e6:.0f} of {total / 1e6:.0f} MB ", end="", flush=True)
            print(f"\r     {label}: {n / 1e6:.0f} MB, done            ")
            if digest(part) == want:
                part.replace(to)
                return
            print("     The file arrived damaged. Trying again.")
        except OSError as e:
            print(f"\n     Download interrupted ({e}). Trying again.")
            time.sleep(2 ** attempt)
    part.unlink(missing_ok=True)
    raise SystemExit(f"Could not download {label}. Check your internet connection and run the installer again.")


def lips(models: Path) -> None:
    name, want = LIPS[platform.system()]
    z = models / "rhubarb" / f"{name}.zip"
    fetch(f"{RHUBARB}{name}.zip", z, want, "Lip sync for your own recordings (MIT)")
    with zipfile.ZipFile(z) as f:
        f.extractall(models / "rhubarb")
    from animora.config import settings
    exe = Path(settings.rhubarb)
    if os.name != "nt":
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    try:
        subprocess.run([str(exe), "--version"], capture_output=True, check=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        print("     Note: Rhubarb does not start on this computer. On a Mac it needs Rosetta, Apple's free add-on for older programs:\n"
              "           softwareupdate --install-rosetta\n     Everything else works without it. Recorded lines then use simpler lip sync from loudness.")


def main() -> int:
    a = argparse.ArgumentParser()
    a.add_argument("--no-test", action="store_true", help="skip the test render")
    arg = a.parse_args()
    from animora.config import settings
    for path, url, want, label in FILES:
        fetch(url, settings.models / path, want, label)
    lips(settings.models)
    env = ROOT / ".env"
    if not env.exists():
        env.write_text((ROOT / "config" / "env.example").read_text(encoding="utf-8"), encoding="utf-8")
    if not arg.no_test and subprocess.run([sys.executable, str(ROOT / "scripts" / "selftest.py")]).returncode:
        print("\nThe installation finished, but part of the test failed. See docs/TROUBLESHOOTING.md.")
        return 1
    print("\nAnimora Studio is ready. Open the Start file for your computer.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
