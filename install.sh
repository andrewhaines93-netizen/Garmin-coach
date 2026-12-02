#!/usr/bin/env bash
# Run from extracted folder as a normal user on a private Ubuntu/Debian VM.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
mkdir -p private
chmod 700 private
printf '\nInstallation complete. Follow CLOUD_SETUP.md to configure secrets and sync.\n'
