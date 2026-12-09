#!/usr/bin/env bash
set -euo pipefail

# QRDrop Installer (macOS / Linux)
# Installs QRDrop to ~/.qrdrop and registers the global `send` command.

INSTALL_DIR="${QRDROP_HOME:-$HOME/.qrdrop}"
BIN_DIR="$HOME/.local/bin"
DEFAULT_TAR_URL="__QRDROP_TAR_URL__"
DOWNLOAD_URL="${QRDROP_DOWNLOAD_URL:-$DEFAULT_TAR_URL}"

echo "==> Installing QRDrop..."

# Ensure Python 3 is available
PYTHON_BIN=""
if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python)"
else
  echo "Error: Python 3 is required. Install it from https://www.python.org or Homebrew (brew install python)." >&2
  exit 1
fi

# Locate local source files if run from an extracted folder or cloned repo
SRC_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  CANDIDATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [ -f "$CANDIDATE_DIR/qrdrop.py" ] && [ -d "$CANDIDATE_DIR/web" ]; then
    SRC_DIR="$CANDIDATE_DIR"
  fi
fi

TMP_DIR=""
cleanup() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

if [ -z "$SRC_DIR" ]; then
  if [ -z "$DOWNLOAD_URL" ] || [ "$DOWNLOAD_URL" = "__QRDROP_TAR_URL__" ]; then
    echo "Error: No local qrdrop.py found and no Supabase download URL configured." >&2
    echo "Pass QRDROP_DOWNLOAD_URL=<your-supabase-public-qrdrop.tar.gz-url> or run ./install.sh inside the extracted folder." >&2
    exit 1
  fi
  TMP_DIR="$(mktemp -d)"
  echo "==> Downloading QRDrop from Supabase Storage..."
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

# Also link into standard writable system PATH dirs so `send` works immediately without opening a new shell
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
echo "QRDrop installed successfully!"
echo "  Installed to : $INSTALL_DIR"
echo "  Command      : $BIN_DIR/send"
echo ""
echo "Usage:"
echo "  send                  # Start QRDrop and open the webpage"
echo "  send --tunnel         # Start with Anywhere HTTPS Tunnel (works over VPN/5G)"
echo "  send file1.pdf        # Share specific file(s) immediately via QR"
echo ""
if ! command -v send >/dev/null 2>&1; then
  echo "Run 'source ~/.zshrc' (or open a new terminal), then type: send"
else
  echo "You can now type 'send' anytime in your terminal!"
fi
