#!/bin/sh
# Absolute paths, disposable output. Requires the pinned runtime source beside the simulator.
set -eu
if [ "$#" -ne 9 ]; then
    echo "usage: $0 profile demo z80pack simulator suite RMAC.COM compiler-directory NAD.COM new-directory" >&2
    exit 2
fi
profile=$1 demo=$2 z=$3 sim=$4 suite=$5 compiler=$7 nad=$8 out=$9
stock=$z/cpmsim/disks/library/cpm22-1.dsk
images=$out/first
sh tools/qualify_banked_stage7.sh "$1" "$2" "$3" "$4" "$5" "$6" "$out"
run_check() {
    name=$1
    tool=$2
    shift 2
    python3 -B "tools/check_banked_$tool.py" "$@" > "$out/$name.json"
    cmp "$out/$name.json" "docs/engineering/evidence/2.0-stage7/rc2/$name.json"
    echo "$name matched"
}
run_check context rc1_compat --workspace "$profile" --suite "$suite" --simulator "$sim" --images "$out/ccs" --rc2
set -- --images "$images" --simulator "$sim"
run_check guard rc2_guard "$@"
run_check media rc1 "$@"
run_check capacity stage7_capacity "$@" --stock "$stock"
run_check reset stage7_reset "$@" --stock "$stock"
run_check compiler stage7_compiler "$@" --compiler "$compiler"
run_check nad stage7_nad "$@" --nad "$nad" --stock "$stock"
run_check echo stage7_echo "$@" --compiler "$compiler" --stock "$stock"
run_check bios-retry stage7_bios --images "$images" --source "$z"
run_check host-tracks host_tracks
for variant in basic ansi; do
    mkdir -p "$out/saved/$variant"
    ln -s "$images/$variant" "$out/saved/$variant/mixed"
    python3 -B tools/build_banked_modules.py "$profile" --demo "$demo" --monitor "$variant" \
        --media ccs --output "$out/saved/$variant/ccs"
done
run_check saved saved "$profile" --images "$out/saved" --demo "$demo" --simulator "$sim"
# Exercise the legacy fixed maps with the current modular CCP and BIOS.
PYTHONPATH=tools python3 -B - "$out/sets" "$profile" "$demo" <<'PY'
from functools import partial
from pathlib import Path
import shutil
import sys
import build_banked_modules as modules

output, profile, demo = map(Path, sys.argv[1:])
for variant in ('basic', 'ansi'):
    for letters in ('B', 'BDFP', modules.base.LETTERS):
        modules.base.build_set(profile, Path(shutil.which('z80asm')), output/variant/letters,
                               recovery=variant, separate_mapper=True, drive_map=letters,
                               builder_type=partial(modules.Builder, demo=demo))
PY
run_check letters letters "$profile" --images "$out/sets" --demo "$demo" --simulator "$sim"
