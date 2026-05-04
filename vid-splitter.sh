#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PYTHONPATH="$PWD/src" python3 -m vid_splitter.cli "$@"
