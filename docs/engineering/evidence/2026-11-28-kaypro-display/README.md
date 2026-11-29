# Kaypro native display and portable utility engineering acceptance

28 November 2026. One Kaypro II/IV implementation; separate SS and DS media.
These are emulator engineering results, not physical-hardware qualification
or release approval. Earlier bring-up and administration records are retained.

## Reproduce

Build fresh II and IV profiles with `tools/build_kaypro.py`. For each generated
image directory (`WORK/profiles/kaypro-ii/kaypro/build/kaypro`, or IV), run:

```sh
python3 -B tools/test_kaypro_display.py --image-dir IMAGE --output FRESH-DISPLAY
python3 -B tools/test_kaypro_display_guards.py --image-dir IMAGE --output FRESH-GUARDS
python3 -B tools/test_kaypro_utilities.py --image-dir IMAGE --output FRESH-UTILITIES
python3 -B tools/test_kaypro_system.py --image-dir IMAGE --output FRESH-CORE
python3 -B tools/test_kaypro_admin.py --image-dir IMAGE --output FRESH-ADMIN
python3 -B tools/test_component_inputs.py
python3 -B tools/test_build_profiles.py
python3 -B tools/test_config_validation.py
python3 -B tools/test_kaypro_geometry.py
```

The supplied VirtualKaypro/JDK/assembler/cpmtools requirements and private
write-DRQ correction remain as described in the adapter README. The harness
adds a read-only VIDEO snapshot for exact cell/rendition checks; it provides
no guest-memory writes, port replacement or host disk-service shortcut.

## Native display

The shared ADM3A and VT52 grammars link to the Kaypro 80x24 backend. Cursor
coordinates remain in the BIOS X/Y fields. Only the 80 visible bytes in each
128-byte video row are copied. Mapped intervals preserve latch and IFF and
use a bounded private high-memory stack; raw keyboard calls stay unmapped.
The optional modules reserve no permanent resident space. Each complete
budgeted display path is 1,249 bytes against the existing 1,280-byte limit.

Per-model display results cover exact cells for direct positioning, ADM3A
reverse rendition/VT52 unsupported rendition, erase-to-line/end-of-screen,
ADM3A insert/delete lines, VT52 reverse/forward scroll and queued identity
reply, and invalid coordinates. Every phase checks the underlying 3,072 RAM
bytes remain A5h and the low caller-stack guard remains unchanged. The guest
checks IFF before and after mapped calls. Both modules survive warm returns
and an ECHO load/call/unload sequence, then render a real full-screen HELP
frame. Unloading restores the 57,344-byte unloaded COM floor.

Admission tests reject an exact-ID provider with the wrong backend bit, a
public native provider, and a foreign private ID. The transient boundary
remains unchanged and no rejected provider appears in RSX LIST. Kaypro native
MCON 1.0 is bit 6 (64) with an exact private checked-system binding.

## Utility data disks and functional scope

The canonical portable builders produce 30 COM utilities and their runtime
companions. The native packing code enforces actual directory/allocation
limits and keeps HELP.LBR and NOAH.OVL beside their owning programs. The set
uses three SS or two DS utility data disks. These data disks have no boot
parameter record. Boot the System Disk and mount a utility disk in B:; do not
use a populated utility disk as SYSGEN's destination.

Every packaged file is independently extracted and compared with its manifest
hash; each shipped COM completes its registry version query without changing
the utility media. Filesystem checks pass. Functional smoke acceptance covers
PIP binary copy, COMPARE equality, MD5SUM versus the host, NOAH add/test/extract
with the overlay found through PATH while invoked from A:, ERA, SUBMIT of two
commands, and TIME's missing-provider response. Independent extraction checks
both the copied and archive-restored binary. These checks do not qualify all
options of every utility merely because their version queries work.

The final core suites and complete CONFIG/SYSGEN administration suites pass
on both models. Native installation verifies all 26 system files, including
the two new display modules, and the complete configured system surface;
installed cold boot inherits saved startup/PDS/IOBYTE settings. Raw BDOS and
CCP remain identical between II/IV (`shared-core.json`). The 14 component-input,
11 profile, three configuration-validation and one geometry tests pass.

The retained utility evidence separates completed identification/media checks
(`versions-result.json`) from the fresh binary workflow (`utilities-result.json`,
`workflow_only: true`). `--workflow-only` skips identification queries but still
verifies every media file before running all file operations. A normal run
performs both phases. The shared command runner matches the complete echoed
command line, so a command name in its result (such as TIME) is not mistaken
for a later echo.

## Evidence and remaining scope

Per-model folders retain exact candidate contracts, utility packing and
installation manifests, footprint reports, provenance, final results and
trimmed observed screens. Candidate status text describes build-time state;
the companion result files record later acceptance. Interactive sessions can
be prepared with `tools/launch_kaypro.py --utility-disk 1 --prepare-only`.
Launcher checks compare both private disks to their intended source hashes.

Native ANSI, complete terminal/keyboard and utility option campaigns,
DUP/SYSBUILD, formatting, cross-format interchange, final disk organization,
startup/sign-on defaults, source/license companions and release packaging
remain separate work. The emulator and original media remain unmodified;
no upstream binary or ROM is bundled, and emulator redistribution conditions
remain unresolved before packaging it.
