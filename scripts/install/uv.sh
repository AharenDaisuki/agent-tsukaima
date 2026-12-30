#!/bin/bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../lib/common.sh"

uv_ok() { has_cmd uv; }
install_brew_tool uv uv_ok
