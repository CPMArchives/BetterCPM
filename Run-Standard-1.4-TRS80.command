#!/bin/zsh
set -eu
cd "${0:A:h}"
export PATH="$HOME/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
exec python3 -B tools/run_standard14_trs80.py "$@"
