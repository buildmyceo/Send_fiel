#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
for py in "$(command -v python3 2>/dev/null || true)" /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if [ -n "$py" ] && [ -x "$py" ] && "$py" -c "import sys; assert sys.version_info >= (3, 8)" >/dev/null 2>&1; then
    exec "$py" qrdrop.py --tunnel "$@"
  fi
done
echo "Python 3 not found. Installing latest Python 3 via install.sh..."
bash ./install.sh && exec send --tunnel "$@"
echo "Setup failed."
read -r -p "Press Enter to exit..."
exit 1
