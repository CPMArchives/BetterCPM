#!/bin/sh
# Rebuild from extracted Standard 1.4 archives. Never write to the supplied ZIPs.
set -eu
case ${1:?candidate directory} in /*) archives=$1 ;; *) archives=$PWD/$1 ;; esac
case ${2:?fresh build directory} in /*) work=$2 ;; *) work=$PWD/$2 ;; esac
mkdir "$work"
cd "$archives"
shasum -a 256 -c SHA256SUMS.txt
for name in BetterCPM-1.4-Source-candidate BetterCPM-1.4-System-cpmsim-candidate; do
    unzip -q "$name.zip" -d "$work"
done
source="$work/BetterCPM-1.4-Source-candidate/source/BetterCPM"
host="$work/BetterCPM-1.4-System-cpmsim-candidate/host/BetterCPM"
for kit in "$source" "$host"; do
    cd "$kit"
    dep=dependencies
    dest=compact
    if [ "$kit" = "$source" ]; then dep=../dependencies; dest=runtime; fi
    python3 -B tools/build_qualified_cpmsim.py --profile runtime \
        --source "$dep"/z80pack-cpmsim-*.tar --output "$work/$dest"
    for tool in r w mount; do
        upper=$(printf '%s' "$tool" | tr '[:lower:]' '[:upper:]')
        cmp "$work/$dest/z80pack/cpmtools/$tool.com" "$host/../guest-tools/$upper.COM"
    done
done
cd "$source"
export OUT="$work/media" SIM="$work/runtime/z80pack/cpmsim/cpmsim"
for model in cpmsim trs80gp trs80m2; do
    echo "Building $model from the Source ZIP"
    sh tools/qualify_standard14_platforms.sh build "$model" >"$work/$model.log" 2>&1
done
python3 -B tools/build_utilities_disk.py --build --output "$OUT/common" >"$work/common.log" 2>&1
python3 -B tools/build_utilities_disk.py --model2-system "$OUT/trs80m2/systems/trs80m2" \
    --output "$OUT/model2" >"$work/model2.log" 2>&1
(cd "$OUT/trs80gp/work/trs80gp" && python3 -B tools/test_native_build_disk.py) >"$work/native.log" 2>&1
export OUT="$work/ports"
for model in altair cromemco imsai romwbw kaypro-ii kaypro-iv; do
    echo "Building $model from the Source ZIP"
    sh tools/qualify_standard14_platforms.sh build "$model" >"$work/$model.log" 2>&1
done
