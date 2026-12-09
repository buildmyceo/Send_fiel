#!/usr/bin/env bash
set -euo pipefail

# Send_file (QRDrop) Installer (macOS / Linux)
# Installs Send_file to ~/.qrdrop, verifies or installs latest Python 3,
# and registers the global `send` command.

INSTALL_DIR="${QRDROP_HOME:-$HOME/.qrdrop}"
BIN_DIR="$HOME/.local/bin"
QRDROP_REPO="${QRDROP_REPO:-buildmyceo/Send_fiel}"
QRDROP_BRANCH="${QRDROP_BRANCH:-main}"
DOWNLOAD_URL="${QRDROP_DOWNLOAD_URL:-https://github.com/$QRDROP_REPO/archive/refs/heads/$QRDROP_BRANCH.tar.gz}"

TMP_DIR=""
cleanup() {
  if [ -t 1 ]; then
    printf '\033[?25h'
  fi
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

show_welcome_banner() {
  local -a art=(
    '  ____  _____ _   _ ____         _____ ___ _     _____ '
    ' / ___|| ____| \ | |  _ \       |  ___|_ _| |   | ____|'
    ' \___ \|  _| |  \| | | | |      | |_   | || |   |  _|  '
    '  ___) | |___| |\  | |_| |      |  _|  | || |___| |___ '
    ' |____/|_____|_| \_|____/ _____ |_|   |___|_____|_____|'
    '                         |_____|                       '
  )
  local -a palette=(39 45 51 50 48 84 154 226 214 203 205 171 135 99)
  local plen=${#palette[@]}

  if [ ! -t 1 ]; then
    echo ""
    echo "  W E L C O M E   T O"
    for line in "${art[@]}"; do
      echo "$line"
    done
    echo ""
    return
  fi

  printf '\n\033[?25l'
  local frame row_idx cidx line
  for frame in 0 1 2 3 4 5 6 7; do
    if [ "$frame" -gt 0 ]; then
      printf '\033[7A\r'
    fi
    cidx=${palette[$((frame % plen))]}
    printf '  \033[1;38;5;%smW E L C O M E   T O\033[0m\n' "$cidx"
    for row_idx in 0 1 2 3 4 5; do
      cidx=${palette[$(((row_idx + frame) % plen))]}
      line="${art[$row_idx]}"
      printf '\033[1;38;5;%sm%s\033[0m\n' "$cidx" "$line"
    done
    sleep 0.07
  done
  printf '\033[?25h\n'
}

test_real_python() {
  local candidate="$1"
  [ -n "$candidate" ] && [ -x "$candidate" ] || return 1
  "$candidate" -c "import sys, http.server, zipfile; assert sys.version_info >= (3, 8)" >/dev/null 2>&1
}

find_real_python() {
  local cand
  for cand in \
    "$(command -v python3 2>/dev/null || true)" \
    "$(command -v python 2>/dev/null || true)" \
    "/opt/homebrew/bin/python3" \
    "/usr/local/bin/python3" \
    "/Library/Frameworks/Python.framework/Versions/Current/bin/python3" \
    "/usr/bin/python3"
  do
    if test_real_python "$cand"; then
      echo "$cand"
      return 0
    fi
  done
  return 1
}

install_latest_python() {
  local os_name
  os_name="$(uname -s)"
  echo "==> Python 3.8+ not found. Installing latest Python 3..."

  if [ "$os_name" = "Darwin" ]; then
    if command -v brew >/dev/null 2>&1; then
      brew install python
    else
      local py_ver pkg_url pkg_path
      py_ver="$(curl -fsSL "https://www.python.org/downloads/macos/" 2>/dev/null | grep -oE 'Latest Python 3 Release - Python 3\.[0-9]+\.[0-9]+' | head -n 1 | awk '{print $NF}' || true)"
      py_ver="${py_ver:-3.15.3}"
      pkg_url="https://www.python.org/ftp/python/${py_ver}/python-${py_ver}-macos11.pkg"
      pkg_path="${TMP_DIR:-/tmp}/python-${py_ver}.pkg"
      echo "==> Downloading official Python ${py_ver} installer for macOS..."
      curl -fsSL "$pkg_url" -o "$pkg_path"
      echo "==> Running macOS Python installer (may ask for your Mac password)..."
      sudo installer -pkg "$pkg_path" -target /
    fi
  elif [ "$os_name" = "Linux" ]; then
    if command -v apt-get >/dev/null 2>&1; then
      sudo apt-get update && sudo apt-get install -y python3
    elif command -v dnf >/dev/null 2>&1; then
      sudo dnf install -y python3
    elif command -v yum >/dev/null 2>&1; then
      sudo yum install -y python3
    elif command -v pacman >/dev/null 2>&1; then
      sudo pacman -Sy --noconfirm python
    elif command -v zypper >/dev/null 2>&1; then
      sudo zypper install -y python3
    elif command -v apk >/dev/null 2>&1; then
      sudo apk add --no-cache python3
    else
      echo "Error: Could not auto-install Python 3 on this Linux distro. Please install python3." >&2
      return 1
    fi
  else
    echo "Error: Python 3 is required. Download from https://www.python.org/downloads/" >&2
    return 1
  fi
}

show_welcome_banner
echo "==> Installing Send_file (QRDrop)..."

TMP_DIR="$(mktemp -d)"

PYTHON_BIN=""
if ! PYTHON_BIN="$(find_real_python)"; then
  install_latest_python
  PYTHON_BIN="$(find_real_python)" || {
    echo "Error: Python 3 installation failed." >&2
    exit 1
  }
fi

# Use local files if run inside a cloned/downloaded repo folder
SRC_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  CANDIDATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [ -f "$CANDIDATE_DIR/qrdrop.py" ] && [ -d "$CANDIDATE_DIR/web" ]; then
    SRC_DIR="$CANDIDATE_DIR"
  fi
fi

if [ -z "$SRC_DIR" ]; then
  echo "==> Downloading Send_file from GitHub ($DOWNLOAD_URL)..."
  curl -fsSL "$DOWNLOAD_URL" -o "$TMP_DIR/qrdrop.tar.gz"
  mkdir -p "$TMP_DIR/extracted"
  tar -xzf "$TMP_DIR/qrdrop.tar.gz" -C "$TMP_DIR/extracted"
  if [ -f "$TMP_DIR/extracted/qrdrop.py" ]; then
    SRC_DIR="$TMP_DIR/extracted"
  else
    SRC_DIR="$(find "$TMP_DIR/extracted" -maxdepth 2 -name qrdrop.py -exec dirname {} \; | head -n 1)"
  fi
  if [ -z "$SRC_DIR" ] || [ ! -f "$SRC_DIR/qrdrop.py" ]; then
    echo "Error: Downloaded archive did not contain qrdrop.py." >&2
    exit 1
  fi
fi

rm -rf "$INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
cp "$SRC_DIR/qrdrop.py" "$SRC_DIR/qr_gen.py" "$INSTALL_DIR/"
cp -R "$SRC_DIR/web" "$INSTALL_DIR/web"
chmod +x "$INSTALL_DIR/qrdrop.py"

mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/send" <<EOF
#!/usr/bin/env bash
exec "$PYTHON_BIN" "$INSTALL_DIR/qrdrop.py" "\$@"
EOF
chmod +x "$BIN_DIR/send"

# Symlink into standard writable bin dirs so `send` works immediately
for sys_bin in /opt/homebrew/bin /usr/local/bin; do
  if [ -d "$sys_bin" ] && [ -w "$sys_bin" ]; then
    ln -sf "$BIN_DIR/send" "$sys_bin/send"
  fi
done

# Ensure ~/.local/bin is in shell PATH profiles
PATH_LINE='export PATH="$HOME/.local/bin:$PATH"'
for rc in "$HOME/.zshrc" "$HOME/.bashrc" "$HOME/.bash_profile"; do
  if [ -f "$rc" ] || [ "$rc" = "$HOME/.zshrc" ]; then
    touch "$rc"
    if ! grep -Fq '.local/bin' "$rc"; then
      printf '\n# Added by Send_file installer\n%s\n' "$PATH_LINE" >> "$rc"
    fi
  fi
done

echo ""
if [ -t 1 ]; then
  printf '\033[1;38;5;48mWelcome to Send_file — installed successfully!\033[0m\n'
else
  echo "Welcome to Send_file — installed successfully!"
fi
echo "  Installed to : $INSTALL_DIR"
echo "  Python       : $PYTHON_BIN"
echo "  Command      : $BIN_DIR/send"
echo ""
echo "Usage:"
echo "  send                  # Start Send_file and open the webpage"
echo "  send --tunnel         # Start with Anywhere HTTPS Tunnel (works over VPN/5G)"
echo "  send file1.pdf        # Share specific file(s) immediately via QR"
echo ""
if ! command -v send >/dev/null 2>&1; then
  echo "Run 'source ~/.zshrc' (or open a new terminal), then type: send"
else
  echo "You can now type 'send' anytime in your terminal!"
fi
