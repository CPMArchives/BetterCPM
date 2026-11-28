# RomWBW directory initialization and engineering bundle

28 November 2026; macOS ARM64; pinned romwbw_emu 1.51 / RomWBW 3.5.1.
All four recorded acceptance groups pass on the same system-image hash.

| Group | Passing checks |
| --- | ---: |
| Native FORMAT, installation and error handling | 11 groups |
| Core system acceptance | 15 |
| Independent automatic compatibility suite | 269 assertions |
| Unpacked engineering bundle | 5 groups |

## Native FORMAT

FORMAT.COM is a 1,063-byte transient that initializes the fixed hd512 CP/M
directory. It refuses A:, unsupported syntax, nonzero users and unbound targets.
It requires the selected drive and colon as typed confirmation and revalidates
the binding before writes. It invalidates boot metadata first and compares
every written sector against independent readback, then resets BDOS contexts.
It does not change resident sizes or the default 57,344-byte COM capacity.

The refusal run covers six malformed/protected command forms, an unbound drive
and three nonmatching confirmation answers. Source and all target images remain
byte-for-byte unchanged. The B/C/D positive run starts with files in users zero
and seven. Exact whole-image comparison permits changes only to physical boot
sector 2 and directory sectors 256..287: all directory entries become E5h and
every other byte remains unchanged. BDOS immediately allocates a new file on B:.

The natively formatted B: is reformatted, installed with SYSGEN and cold-booted
as the firmware boot device. HELLO runs, FORMAT.COM is present and B: starts
unbound. The install also exercises the updated complete dependency manifest.
SYSGEN's progress title now displays the actual selected target drive.

The error run gives only the emulator process a 64 KiB host file-size limit,
with SIGXFSZ ignored. The boot-info write is below the limit; the first directory
write is above it. FORMAT reports failure, never success, and a subsequent
HELLO still runs. Host comparison verifies intact directory/file bytes, original
image capacity and zeroed boot metadata. There is no claim of rollback after a
confirmed format or of secure erasure of former file data.

## Engineering package

The macOS ARM64 ZIP contains the tested emulator/ROM, accepted System.img,
three empty work images, SYSTEM.SYS, a self-locating executable launcher,
acceptance receipts and the complete source companion ZIP. The package builder
requires matching media/host/ROM receipts and verifies all staged build-input
hashes, emulator source Git blobs, original notices and redistribution filters.

The source companion contains maintained BetterCP/M sources, every exact
prepared build input, both pinned emulator/core source sets, bank-zero assembly,
the upstream ROM reproduction recipe and RomWBW 3.5.1 sources at commit
27ec33e0078cc63c9d0ee187d40d3752bb874203. The source-selection receipt records
omission of two unrelated prebuilt DIRX.COM copies under the repository's
redistribution filter. The selected 512 KiB ROM source and build scripts are
unchanged. Original licensing and toolchain source/permission companions remain
with the package.

The bundle test verifies both ZIP hashes, every unpacked member, the source
manifest and executable permission bits. It unpacks to a path containing spaces
and launches from a different working directory containing spaces. The packaged
host boots without Python or external files, reports the 56 KiB TPA, binds and
formats B:, and exports a checked SYSTEM.SYS. A second launch restores the saved
mapping and finds the exported file; independent host extraction validates it
against the bundled package contract.

`package-ledger.json` binds every bundle member, archive and accepted image.
`implementation-inputs.json` binds the tested prepared implementation to the
pushed source. Other JSON files retain the complete verdicts; selected console
captures normalize workspace paths and editor redraws. Raw images/captures remain
in build directories. Existing full package/corruption, terminal, mapping and
utility/toolchain evidence remains in its original preceding records rather
than being relabeled as rerun here.

## Status and reproduction

This is a tested engineering collection, not a published platform release.
Remaining manual/external compatibility and wider utility qualification,
physical boards, other ROM versions, nonzero slices/MBR and banked RSX execution
are outside this acceptance. No GitHub release, website change or PR merge is
performed by this step.

Build a fresh RomWBW workspace and run tools/test_romwbw_format.py,
tools/test_romwbw_system.py and tools/qualify_romwbw_compatibility.py against
private copies of that image. Package using tools/package_romwbw_engineering.py
with those receipts, the pinned emulator root and RomWBW source checkout; then
run tools/test_romwbw_engineering_package.py on the output. Each runner accepts
--help and requires a fresh output directory. Tests require no manual guest input.
