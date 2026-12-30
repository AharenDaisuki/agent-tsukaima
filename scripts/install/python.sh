#!/bin/bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../lib/common.sh"

require_cmd uv uv.sh

if [ -x "$VENV_PYTHON" ]; then
  log "Python virtual environment already exists, skipping."
  exit 0
fi

version="$(tr -d '[:space:]' < .python-version)"
if ! interpreter="$(uv python find --system "$version" 2>/dev/null)"; then
  log "Installing Python $version"
  uv python install "$version"
  interpreter="$(uv python find --system "$version")"
fi

log "Creating .venv with $interpreter"
uv venv --python "$interpreter" .venv
