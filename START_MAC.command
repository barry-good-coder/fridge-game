#!/bin/bash
# Double-click in Finder, or run: bash START_MAC.command
cd -- "$(dirname -- "$0")" || exit 1
fail() {
  printf '\nSetup or launch failed. Read the message above.\n'
  read -r -p 'Press Return to close… ' _fridge_reply
  exit 1
}
if ! command -v python3 >/dev/null 2>&1; then
  printf 'Install Python 3.11 or newer for macOS from https://www.python.org/downloads/macos/\n'
  fail
fi
if [ ! -x '.venv-mac/bin/python' ]; then
  python3 -m venv .venv-mac || fail
fi
FRIDGE_PYTHON='.venv-mac/bin/python'
if ! "$FRIDGE_PYTHON" -c 'import tkinter, CoolProp, numpy, matplotlib' >/dev/null 2>&1; then
  "$FRIDGE_PYTHON" -m pip install --upgrade pip || fail
  "$FRIDGE_PYTHON" -m pip install -r requirements.txt || fail
fi
"$FRIDGE_PYTHON" main.py || fail
