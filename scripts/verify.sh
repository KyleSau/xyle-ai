#!/usr/bin/env bash
# POSIX wrapper for the cross-platform verification runner.
# Forwards all arguments to scripts/verify.mjs and propagates the exit code.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec node "$SCRIPT_DIR/verify.mjs" "$@"
