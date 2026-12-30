#!/bin/bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../lib/common.sh"

ffmpeg_ok() { has_cmd ffmpeg && has_cmd ffprobe; }
install_brew_tool ffmpeg ffmpeg_ok
