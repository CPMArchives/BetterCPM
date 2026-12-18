#!/bin/sh
# Initial Stage 7 checks. Run at the repository root, with absolute paths.
set -eu
if [ "$#" -ne 7 ]; then
    echo "usage: $0 profile demo z80pack simulator suite RMAC.COM new-directory" >&2
    exit 2
fi
profile=$1 demo=$2 source_tree=$3 sim=$4 suite=$5 rmac=$6 out=$7
mkdir "$out"
for build in first repeat; do
    for monitor in basic ansi; do
        python3 -B tools/build_banked_modules.py "$profile" --demo "$demo" \
            --monitor "$monitor" --output "$out/$build/$monitor"
    done
done
diff -qr "$out/first" "$out/repeat"
images=$out/first
python3 -B tools/check_banked_stage7_install.py --images "$images" --repeat "$out/repeat" \
    --profile "$profile" --simulator "$sim" > "$out/install.json"
python3 -B tools/check_banked_s1.py --images "$images" --simulator "$sim" \
    --stock "$source_tree/cpmsim/disks/library/cpm22-1.dsk" > "$out/s1.json"
python3 -B tools/check_banked_stage7_editor.py --images "$images" --simulator "$sim" \
    --rmac "$rmac" > "$out/editor.json"
python3 -B tools/build_banked_modules.py "$profile" --demo "$demo" --media ccs \
    --output "$out/ccs/basic/ABCDEFGHIJKLMNOP"
python3 -B tools/check_banked_compat.py "$profile" --images "$out/ccs" --suite "$suite" \
    --simulator "$sim" > "$out/compat.json"
python3 -B tools/check_banked_leaf_stack.py --profile "$profile" --images "$images" \
    --source "$source_tree" > "$out/leaf-stack.json"
python3 -B tools/check_banked_module_matrix.py --profile "$profile" --demo "$demo" \
    --images "$images" --source "$source_tree" --transcripts "$out/logs" > "$out/matrix.json"
for file in install s1 editor compat leaf-stack matrix; do
    cmp "$out/$file.json" "docs/engineering/evidence/2.0-stage7/rc2/$file.json"
    echo "$file matched"
done
