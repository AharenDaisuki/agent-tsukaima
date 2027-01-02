#!/bin/bash
# Install every dependency of this project on macOS, in dependency order.
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/lib/common.sh"

STEPS=(
  homebrew
  uv
  python
  node
  pnpm
  ffmpeg
  python/typer
  python/pydantic
  python/jsonschema
  python/edge-tts
  python/python-dotenv
  python/mcp
  python/langgraph
  python/openai
  python/pytest
  python/ruff
  python/tsukaima
  node/react
  node/react-dom
  node/remotion
  node/remotion-cli
  node/remotion-google-fonts
  node/typescript
  node/types-react
  node/types-react-dom
  chrome-headless-shell
)

for step in "${STEPS[@]}"; do
  /bin/bash "$SCRIPTS_DIR/install/$step.sh"
done

/bin/bash "$SCRIPTS_DIR/install-hooks.sh"

log "All dependencies are installed."
