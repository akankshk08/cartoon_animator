#!/bin/bash
# Installs Animora Studio inside this folder (macOS and Linux). Nothing outside the folder is changed. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."
UV_VERSION=0.11.32
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)  T=aarch64-apple-darwin;      SUM=ed336d0ba49db8ef89b2b41fffa372ce63bd032f22a56f001c265891aec32829 ;;
  Linux-x86_64)  T=x86_64-unknown-linux-gnu;  SUM=aab924fd522efd06f1c5f3b93a243864fc453132c94b2dc49f1371b528a4b967 ;;
  *) echo "This installer supports Macs with an Apple chip and Linux on x86-64. On Windows use 'Install (Windows).bat'."; exit 1 ;;
esac
FREE=$(df -Pk . | awk 'NR==2 {print int($4/1048576)}')
if [ ! -d .venv ] && [ "$FREE" -lt 8 ]; then echo "The installation needs about 4 GB, plus room for films. Only $FREE GB is free. Please free at least 8 GB first."; exit 1; fi
mkdir -p .tools
export UV_CACHE_DIR="$PWD/.tools/cache" UV_PYTHON_INSTALL_DIR="$PWD/.tools/python" UV_NO_CONFIG=1 UV_PYTHON_INSTALL_BIN=0
UV=.tools/uv-$UV_VERSION
if [ ! -x "$UV" ]; then
  echo "1/4  Getting the installer tool"
  curl -fL --retry 3 --progress-bar -o .tools/uv.tar.gz "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$T.tar.gz"
  if command -v shasum >/dev/null; then GOT=$(shasum -a 256 .tools/uv.tar.gz | cut -d' ' -f1); else GOT=$(sha256sum .tools/uv.tar.gz | cut -d' ' -f1); fi
  if [ "$GOT" != "$SUM" ]; then rm -f .tools/uv.tar.gz; echo "The download is damaged (wrong checksum). Please run the installer again."; exit 1; fi
  tar xzf .tools/uv.tar.gz -C .tools && mv ".tools/uv-$T/uv" "$UV" && rm -rf .tools/uv.tar.gz ".tools/uv-$T"
fi
echo "2/4  Python 3.13 (kept inside this folder)"
"$UV" python install 3.13
[ -x .venv/bin/python ] || "$UV" venv .venv --python 3.13 --managed-python
echo "3/4  Engines: drawing, Blender, voices, FFmpeg (about 1 GB)"
"$UV" pip sync requirements.txt --python .venv/bin/python --require-hashes --only-binary :all:
rm -rf .tools/cache
echo "4/4  Voices, lip sync and a test render"
exec .venv/bin/python scripts/setup.py "$@"
