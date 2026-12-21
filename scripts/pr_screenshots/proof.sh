#!/usr/bin/env bash
# Before/after Proof capture. See proof.py --help.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
if [[ -z "${NVM_DIR:-}" ]]; then
  export NVM_DIR="$HOME/.nvm"
fi
if [[ -s "$NVM_DIR/nvm.sh" ]]; then
  # shellcheck disable=SC1091
  . "$NVM_DIR/nvm.sh"
  nvm use 24 >/dev/null 2>&1 || true
fi
exec python3 -u "$DIR/proof.py" "$@"
