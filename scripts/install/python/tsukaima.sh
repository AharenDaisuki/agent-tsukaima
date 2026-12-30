#!/bin/bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../../lib/common.sh"

require_cmd uv uv.sh
require_venv

missing="$("$VENV_PYTHON" "$SCRIPTS_DIR/lib/dependency_check.py" missing-dep packages/core/pyproject.toml)"
[ -z "$missing" ] || need_script "$missing" "python/$missing.sh"

log "Installing tsukaima in editable mode"
uv pip install --python "$VENV_PYTHON" --no-deps --editable packages/core
