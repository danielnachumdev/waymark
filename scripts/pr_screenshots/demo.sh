#!/usr/bin/env bash
# Isolated local API + Vite for PR screenshots. See demo_stack.py --help.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
# Vite and agent-browser live under nvm on this project's usual setup.
if [[ -z "${NVM_DIR:-}" ]]; then
  export NVM_DIR="$HOME/.nvm"
fi
if [[ -s "$NVM_DIR/nvm.sh" ]]; then
  # shellcheck disable=SC1091
  . "$NVM_DIR/nvm.sh"
  nvm use 24 >/dev/null 2>&1 || true
fi
exec python3 -u "$DIR/demo_stack.py" "$@"
