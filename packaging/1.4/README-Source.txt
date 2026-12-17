BetterCP/M (Standard) 1.4 source candidate

The software under source/BetterCPM is the distributable source of the
qualified disks. SOURCE-FILES.json lists its hashes. The full development
repository contains historical reference material excluded from this kit.
For the updated manuals and platform results use the Documentation candidate.
The source tree retains its original documentation at the media freeze.
SOURCE-IDENTITY.json records one host tool update. build_source_disk.py
preserves UTF-8 punctuation in platform README files on the complete
source volumes. The historical snapshots in native-companions retain
the original tool. Use the editable tree for native disk generation.

Keep source/native-companions with this package. It includes the native
sources, upstream permissions, build notes and source snapshots for the
utilities. The emulator source tar in source/dependencies contains the
pinned upstream inputs for an offline build.

Prerequisites include Python 3 with pyte and wcwidth, z80asm in ~/bin,
a C compiler, make, Git for applying patches, cpmtools and Expect.
On macOS the runtime build uses codesign. Start in source/BetterCPM
and use a new absolute output directory outside this tree.

    set -e
    export OUT="$(mktemp -d)"
    python3 -B tools/build_qualified_cpmsim.py --profile runtime \
      --source ../dependencies/z80pack-cpmsim-*.tar --output "$OUT/runtime"
    export SIM="$OUT/runtime/z80pack/cpmsim/cpmsim"
    for model in cpmsim trs80gp trs80m2; do
      sh tools/qualify_standard14_platforms.sh build "$model"
    done
    python3 -B tools/build_utilities_disk.py --build --output "$OUT/common"
    python3 -B tools/build_utilities_disk.py \
      --model2-system "$OUT/trs80m2/systems/trs80m2" --output "$OUT/model2"

To check the native Build, Work and source volumes, run

    (cd "$OUT/trs80gp/work/trs80gp" && python3 -B tools/test_native_build_disk.py)

Compare the three System images and six Utilities images with the SHA-256
values in the matching archive set. Build reports contain host information
and can differ. These commands do not launch trs80gp.
