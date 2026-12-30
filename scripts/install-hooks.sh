#!/bin/bash
# Install the pre-commit hook that keeps business assets out of git.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if ! git rev-parse --git-dir >/dev/null 2>&1; then
  echo "==> Not a git repository, skipping git hooks."
  exit 0
fi
if git config --get core.hooksPath >/dev/null; then
  echo "error: core.hooksPath is set. Call scripts/hooks/pre-commit from your own hook." >&2
  exit 1
fi

hooks="$(git rev-parse --git-path hooks)"
target="$hooks/pre-commit"
if [ -e "$target" ] && ! grep -q tsukaima-asset-guard "$target"; then
  echo "error: $target already exists. Call scripts/hooks/pre-commit from it instead." >&2
  exit 1
fi

mkdir -p "$hooks"
cp scripts/hooks/pre-commit "$target"
chmod +x "$target"
echo "==> Installed the pre-commit hook."
