#!/bin/sh
# Run from repository root. Arguments: cpmsim profile, demo directory, new output.
set -eu
profile=$(cd "$1" && pwd)
demo=$(cd "$2" && pwd)
mkdir "$3"
out=$(cd "$3" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R src tools "$work/"
for dir in metadata third_party specifications; do ln -s "$PWD/$dir" "$work/"; done
for count in 3 4 5; do
    sed -e "s/count = len(owners)$/count = $count/" \
        -e "s/spare_banks=\[\]/spare_banks=list(range(3, count))/" \
        tools/build_banked_modules.py > "$work/tools/build_banked_modules.py"
    sed "s/LD A,3$/LD A,$count/" src/banked/mmu-init.inc > "$work/src/banked/mmu-init.inc"
    sed "/IN A,(20)/{n;s/CP 3$/CP $count/;}" src/banked/system.mac > "$work/src/banked/system.mac"
    for monitor in basic ansi; do
        python3 -B "$work/tools/build_banked_modules.py" "$profile" --demo "$demo" \
            --monitor "$monitor" --output "$out/$count/$monitor"
    done
done
