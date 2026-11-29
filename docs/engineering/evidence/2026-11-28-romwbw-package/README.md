# RomWBW streaming system packages

28 November 2026; macOS ARM64; pinned romwbw_emu 1.51 / RomWBW 3.5.1.
This record extends the four-drive engineering acceptance with native SYSTEM.SYS
export/import. It does not assign a platform release or qualify physical boards.

## Implementation

The build supplies a 131,200-byte SYSTEM.SYS: a 128-byte BCSY 3/3 header and
the complete 128 KiB reserved surface. Native SYSGEN streams this package using
owned TPA buffers; its COM is 4,049 bytes. The resident disk/BIO/file-loader sizes
remain 462/597/145 bytes and the default maximum loadable COM remains 57,344 bytes.
FE00h–FFFFh remains reserved for the HBIOS proxy. Existing platforms retain the
exact BCSY 2/2 envelope and 160-record payload by default.

`SYSGEN A: [file.SYS]` exports without overwriting; `SYSGEN file.SYS B:` imports
onto an empty bound drive, with C:/D: also accepted. The package is a system
snapshot, not a filesystem backup. A matched dependency manifest on boot A:
remains necessary for installation. The saved IOBYTE and startup/PDS records
survive installation; installed B/C/D mappings start unbound.

Admission checks the platform/layout, build identity, A binding, header/payload
CRCs, immutable system CRC, exact record count/EOF, canonical saved block
configuration and valid identical BCST/PDS mirrors. The second import pass
rechecks the header and complete payload before committing boot metadata last.
Export closes and independently reopens its output before reporting success.
CRCs provide integrity and build binding, not cryptographic authentication.

## Acceptance records

All recorded runs pass on the same candidate image.

| Check group | Passing checks |
| --- | ---: |
| Host/native packages and malformed fixtures | 19 |
| Native syntax, C/D protection and disk-full cleanup | 13 |
| Raw installation, manifest extraction and fault checks | 17 |
| Shared CONFIG and saved cold settings | 9 |
| Core system acceptance | 15 |
| Independent automatic CP/M assertions | 269 |

The integrated 81-command terminal lifecycle and HELP through ADM3A, VT52 and
ANSI also pass. The host profile/input/registry runs record 11/14/9 passing tests.

Each result identifies the tested image or implementation inputs. The focused
package runner validates an edited startup command and saved IOBYTE, checks the
export against every reserved source byte, installs the package, compares the
installed reserved area independently, and cold-boots the result. The booted
system runs its saved command, a transient and an ECHO.RSX load/call/unload cycle
and returns to the 56 KiB unloaded TPA.

The twelve malformed fixtures cover header and payload CRCs, foreign identity,
binding, a resealed kernel mutation, saved block checksum, startup checksum,
BCST mirror mismatch, reserved header data, checksummed invalid PDS choices,
truncation and an extra record. Both host and native admission must reject them;
every native rejection requires the entire initially empty destination image to
remain byte-for-byte unchanged.

The separate I/O runner covers nine invalid command forms, nonempty C:/D:
protection and an allocation-full export. Independent extraction verifies the
preexisting filler data; directory inspection verifies deletion of the new
partial SYS file, including the default extension. Source and occupied C:/D:
disks remain unchanged and a subsequent transient still runs. cpmcp can return
zero for a missing match, so absence is checked through both extraction and
directory state rather than relying on its return code.

The original raw-disk installer and shared CONFIG acceptance run on the same
candidate, including host extraction and hashing of every installed manifest
file. The existing 269 independent automatic compatibility assertions, system
acceptance and integrated terminal lifecycle/HELP also pass on this candidate.
Earlier utility/toolchain and four-drive-specific evidence remains in the
four-drive record; those results are not relabeled as new package runs.

`implementation-inputs.json` records equality of the tested staged implementation
and the pushed source. `build.json` records the candidate, layout, module bounds
and complete file inventory; `package-contract.json` records the package masks,
layout, identity and immutable CRC. Result JSON and selected normalized console
captures retain the acceptance evidence. Raw captures and private images remain
in the build directories. The incomplete runs interrupted by Wi-Fi loss are
superseded by the complete runs recorded here.

## Reproduction and limits

Build a fresh candidate with `tools/build_romwbw.py --work <fresh-directory>`.
Run `tools/test_romwbw_package.py`, `tools/test_romwbw_package_io.py`,
`tools/test_romwbw_install.py` and `tools/test_romwbw_config.py`, each with the
resulting `--image-dir`, pinned `--simulator` and `--rom`, and a fresh `--output`.
The system, compatibility and integrated-display runners retain their existing
arguments. Tests always modify private image copies.

Installation requires user zero, an empty exact-capacity hd512 target and the
matched boot-drive dependencies. It is not an in-place upgrade. Reported export
failures attempt to delete only the newly created file; power loss can leave an
incomplete package. Formatting, nonzero slices/MBR support, physical hardware,
other firmware versions, manual/external compatibility procedures and release
packaging remain outside this acceptance. Banked RSX execution remains deferred.
