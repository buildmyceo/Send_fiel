#!/usr/bin/env bash
set -euo pipefail

# QRDrop Installer (macOS / Linux)
# Installs QRDrop to ~/.qrdrop and registers the global `send` command.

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

show_welcome_banner
echo "==> Installing Send_file (QRDrop)..."

PYTHON_BIN=""
if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python)"
else
  echo "Error: Python 3 is required. Install it from https://www.python.org or Homebrew (brew install python)." >&2
  exit 1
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
  TMP_DIR="$(mktemp -d)"
  echo "==> Downloading QRDrop from GitHub ($DOWNLOAD_URL)..."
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
      printf '\n# Added by QRDrop installer\n%s\n' "$PATH_LINE" >> "$rc"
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
