# Shared helpers for the macOS install scripts. Compatible with Bash 3.2.
# Source this file from a script; do not run it directly.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCRIPTS_DIR="$REPO_ROOT/scripts"
VENV_PYTHON="$REPO_ROOT/.venv/bin/python"
RENDER_DIR="$REPO_ROOT/packages/render"
RENDER_PACKAGE="@tsukaima/render"
MIN_NODE_VERSION="20.0"
MIN_PNPM_VERSION="12.29"

log() { printf '==> %s\n' "$*"; }

die() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

if [ "$(uname -s)" != "Darwin" ]; then
  die "these install scripts support macOS only."
fi

# Make Homebrew tools visible even when the shell profile has not loaded them.
for brew_bin in /opt/homebrew/bin /usr/local/bin; do
  if [ -x "$brew_bin/brew" ]; then
    case ":$PATH:" in
      *":$brew_bin:"*) ;;
      *) PATH="$brew_bin:$PATH" ;;
    esac
  fi
done
export PATH

cd "$REPO_ROOT"

has_cmd() { command -v "$1" >/dev/null 2>&1; }

# need_script <prerequisite name> <script path relative to scripts/install>
need_script() {
  die "$1 is required. Run scripts/install/$2 first."
}

require_cmd() {
  has_cmd "$1" || need_script "$1" "$2"
}

# version_ge <actual> <minimum>, comparing major and minor.
version_ge() {
  local actual="${1#v}" minimum="$2"
  local a_major="${actual%%.*}" a_rest="${actual#*.}"
  local m_major="${minimum%%.*}" m_rest="${minimum#*.}"
  local a_minor="${a_rest%%.*}" m_minor="${m_rest%%.*}"
  [ "$a_major" -gt "$m_major" ] || { [ "$a_major" -eq "$m_major" ] && [ "$a_minor" -ge "$m_minor" ]; }
}

node_ok() { has_cmd node && version_ge "$(node --version)" "$MIN_NODE_VERSION"; }
pnpm_ok() { has_cmd pnpm && version_ge "$(pnpm --version)" "$MIN_PNPM_VERSION"; }

# install_brew_tool <formula> <check function>
install_brew_tool() {
  local formula="$1" check="$2"
  if "$check"; then
    log "$formula is already installed, skipping."
    return 0
  fi
  require_cmd brew homebrew.sh
  log "Installing $formula with Homebrew"
  brew install "$formula"
  hash -r
  "$check" || die "$formula is still missing or too old on PATH after installing it with Homebrew."
}

require_venv() {
  [ -x "$VENV_PYTHON" ] || need_script "the Python virtual environment" python.sh
}

install_python_dep() {
  local target="$1" prune dep
  require_cmd uv uv.sh
  require_venv
  prune="$("$VENV_PYTHON" "$SCRIPTS_DIR/lib/dependency_check.py" prune-list "$target")"

  local args=(--locked --no-emit-workspace --no-header --no-annotate --quiet)
  for dep in $prune; do
    args+=(--prune "$dep")
  done

  local requirements
  requirements="$(mktemp "${TMPDIR:-/tmp}/tsukaima-req.XXXXXX")"
  trap "rm -f '$requirements'" EXIT
  uv export "${args[@]}" -o "$requirements" >/dev/null
  grep -q "^${target}==" "$requirements" || die "$target was not found in the exported requirements."

  log "Installing $target from uv.lock"
  uv pip install --python "$VENV_PYTHON" --require-hashes -r "$requirements"
}

node_direct_deps() {
  node -e '
    const pkg = require(process.argv[1]);
    console.log(Object.keys({ ...pkg.dependencies, ...pkg.devDependencies }).join("\n"));
  ' "$RENDER_DIR/package.json"
}

install_node_dep() {
  local target="$1" deps dep
  node_ok || need_script "Node.js $MIN_NODE_VERSION or newer" node.sh
  pnpm_ok || need_script "pnpm $MIN_PNPM_VERSION or newer" pnpm.sh
  deps="$(node_direct_deps)"
  grep -qxF "$target" <<<"$deps" || die "$target is not a direct dependency in packages/render/package.json."

  # pnpm removes every dependency left out of the selection, so keep the installed ones.
  local args=(--filter "$RENDER_PACKAGE>$target")
  for dep in $deps; do
    if [ "$dep" != "$target" ] && [ -e "$RENDER_DIR/node_modules/$dep" ]; then
      args+=(--filter "$RENDER_PACKAGE>$dep")
    fi
  done

  log "Installing $target from pnpm-lock.yaml"
  pnpm install --frozen-lockfile "${args[@]}"
}
