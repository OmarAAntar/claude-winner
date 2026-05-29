#!/usr/bin/env bash
set -euo pipefail

# Install root is named after the repo (not the skill) so the per-skill symlinks
# below never collide with it.
PLUGIN_DIR="$HOME/.claude/skills/claude-winner"
VENV="$PLUGIN_DIR/.venv"

echo "Installing Claude Winner..."

# -- Python version check -----------------------------------------------------
if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 is not on PATH. Install Python 3.10+ and re-run." >&2
  exit 1
fi

PY_VER="$(python3 -c 'import sys; print("{}.{}".format(sys.version_info[0], sys.version_info[1]))')"
PY_OK="$(python3 -c 'import sys; print(1 if sys.version_info >= (3, 10) else 0)')"
if [ "$PY_OK" != "1" ]; then
  echo "Error: Claude Winner requires Python 3.10 or newer. Found Python ${PY_VER}." >&2
  echo "Install a newer Python (https://www.python.org/downloads/) and re-run." >&2
  exit 1
fi

# -- Copy repo into the plugin dir, excluding noisy paths ---------------------
mkdir -p "$PLUGIN_DIR"
if ! command -v rsync >/dev/null 2>&1; then
  echo "Error: rsync is required but not found on PATH." >&2
  echo "macOS: rsync ships with the OS. Linux: install via apt/dnf/pacman." >&2
  exit 1
fi

rsync -a \
  --exclude='.git' \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  --exclude='.venv' \
  --exclude='node_modules' \
  --exclude='.DS_Store' \
  ./ "$PLUGIN_DIR/"

# -- Bootstrap the virtualenv -------------------------------------------------
python3 -m venv "$VENV"
"$VENV/bin/pip" install --quiet --upgrade pip
"$VENV/bin/pip" install --quiet -r requirements.txt

# -- Register skills ----------------------------------------------------------
# Symlink each skills/* directory as a sibling so Claude Code discovers it.
# `-n` stops ln from nesting the link inside an existing symlinked dir.
SKILLS_TARGET="$HOME/.claude/skills"
mkdir -p "$SKILLS_TARGET"
for skill in skills/*/; do
  name=$(basename "$skill")
  ln -sfn "$PLUGIN_DIR/skills/$name" "$SKILLS_TARGET/$name"
done

echo "Claude Winner installed. Use /winner <product-url> to start."
