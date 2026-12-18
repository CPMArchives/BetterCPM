#!/bin/sh
set -eu
cd "$(dirname "$0")"
key=${1-basic/abi2/8000}
case "$key" in
  basic/abi[12]/8000|basic/abi[12]/C000|ansi/abi[12]/8000|ansi/abi[12]/C000) ;;
  *) echo 'Choose basic or ansi, abi1 or abi2, 8000 or C000 (e.g. basic/abi2/8000)' >&2; exit 2 ;;
esac
unset CFLAGS CPPFLAGS LDFLAGS MAKEFLAGS CPMSIM_ROM_START CPMSIM_STACK_TRACE
sim="$PWD/runtime/cpmsim/cpmsim"
if [ ! -x "$sim" ]; then
  mkdir -p runtime/cpmsim/stage
  (cd runtime/cpmsim/srcsim && make -j4 CC=cc INFOPANEL=NO WANT_SDL=NO MODE=RELEASE DEBUG= ROM_QUALIFY=NO SIM=../stage/cpmsim all)
  if [ "$(uname)" = Darwin ]; then codesign --force --sign - runtime/cpmsim/stage/cpmsim; fi
  mv runtime/cpmsim/stage/cpmsim "$sim"
fi
work="state/$key"
mkdir -p "$work"
if [ ! -e "$work/disks" ]; then
  python3 -B source/tools/banked_disk_set.py "factory/$key" "manifests/$key.json" --copy "$work/disks"
fi
cd "$work"
for name in map a b c d e f g h i j k l m n o p; do
  disk="disks/drive$name.dsk"
  if [ "$name" = map ]; then disk=disks/map.json; fi
  [ -f "$disk" ] && [ ! -L "$disk" ] || { echo "Incomplete working set: $disk" >&2; exit 1; }
done
exec "$sim" -z -m 00 -d disks
