#!/bin/bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../lib/common.sh"

if has_cmd brew; then
  log "Homebrew is already installed, skipping."
  exit 0
fi

log "Installing Homebrew"
installer="$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
/bin/bash -c "$installer"
