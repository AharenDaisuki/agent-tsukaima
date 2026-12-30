#!/bin/bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../lib/common.sh"

node_ok || need_script "Node.js $MIN_NODE_VERSION or newer" node.sh
remotion_bin="$RENDER_DIR/node_modules/.bin/remotion"
[ -x "$remotion_bin" ] || need_script "@remotion/cli" node/remotion-cli.sh
[ -e "$RENDER_DIR/node_modules/remotion" ] || need_script "remotion" node/remotion.sh
[ -e "$RENDER_DIR/node_modules/react" ] || need_script "react" node/react.sh
[ -e "$RENDER_DIR/node_modules/react-dom" ] || need_script "react-dom" node/react-dom.sh

log "Ensuring Chrome Headless Shell is available"
cd "$RENDER_DIR"
"$remotion_bin" browser ensure
