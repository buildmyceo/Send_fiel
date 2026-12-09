#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
if command -v python3 >/dev/null 2>&1; then
  exec python3 qrdrop.py --tunnel "$@"
elif command -v python >/dev/null 2>&1; then
  exec python qrdrop.py --tunnel "$@"
else
  echo "Python 3 is required. Install Python 3 from https://www.python.org or Homebrew (brew install python)."
  read -r -p "Press Enter to exit..."
  exit 1
fi
