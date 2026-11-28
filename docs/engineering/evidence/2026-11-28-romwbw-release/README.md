# BetterCP/M 1.3 RomWBW release qualification

All thirteen release gates and the unpacked download test pass. The source
freeze is `ff5624cb18aa17ff3ea07a3275bebd46e003faf5`. The system image is
`c1e77892ae51d61a50c733ca04d46f42c572c4b9f3f9b63f6d21986342f155f1`.
The native host is the pinned romwbw_emu 1.51/core snapshot with the reviewed
CLI CR/LF correction recorded in its provenance; the ROM remains the pinned
emu_avw RomWBW 3.5.1 image. The launcher reserves no guest control key.

| Gate | Result |
| --- | --- |
| System and owned TPA | 15 checks |
| Install, source/destination readback and faults | 17 checks |
| CONFIG, saved startup/PDS/IOBYTE | 9 checks |
| Native FORMAT and forced directory-write failure | 11 groups |
| System-package export/import and corrupt fixtures | 19 checks |
| Package syntax/protection/disk-full cleanup | 13 checks |
| Four-drive mappings and alternating open files | 11 checks |
| Utility identities and functional smoke | 39 version queries; 8 workflows |
| Shipped editors/codecs/search/native toolchain | 5 groups with host byte oracles |
| Independent automatic compatibility | 269 assertions; zero failures/errors |
| Exact interactive console-input recipes | 30 cards |
| Integrated terminal lifecycle and HELP | 81 commands, ADM3A/VT52/ANSI |
| Utility low-TPA refusal | Both stacks remain in owned COM storage |
| Unpacked download | 5 archive/launcher/persistence groups |

The release image contains 72 files, including ED/TED, six standalone codec
commands, SEARCH, ZSM4/LINK, their notices and source/permission companions.
The private AFILE/ATPA/AIOTEST/AFAILIO programs are not shipped: relevant tests
stage them only onto disposable image copies. HELLO and ECHO/AECHO remain
explicit programming examples. Every shipped file is independently extracted
and compared; fsck.cpm checks the complete filesystem.

The expanded qualification found two integration gaps. The upstream CLI
discarded guest carriage returns, preventing exact CR/LF console behavior.
The opt-in reviewed correction retains them and disables host output newline
postprocessing during guest raw mode; canonical/debugger mode restores the
original terminal settings. TED also required a SCRN 1.1 provider. The RomWBW
ANSISCRN variant has exact private binding and capability 32 and emits through
the protected HBIOS leaf. Its typed editor workflow now saves the expected
document bytes. Other platforms keep their existing transports.

FORMAT/SYSGEN stacks now live inside their loaded COM storage before low-TPA
checks. SYSGEN copies files in 4 KiB batches to avoid rebuilding the shared
allocation map after each 128-byte A/B switch. Source CRC/length checks,
independent destination reopening/readback, reserved-sector verification and
boot-info commit last remain enforced. Text documents have canonical CP/M
CRLF/EOF packaging. These changes do not enlarge the resident reservation or
reduce the default 57,344-byte maximum COM capacity.

`result.json` records an explicit reuse decision. The last harness correction
only staged AFAILIO onto its private destructive-test image. Rebuilding produced
the exact same shipping image and native host, and every other source input
was unchanged. Twelve passing gates were retained with original receipt
hashes; installation/fault acceptance was rerun successfully. The earlier
missing-probe failure was a harness error and is not presented as a passing run.

`release.json` binds all download members and archive hashes; `archive-result`
records the actual unpacked ZIP test. Both the launcher and working directory
contain spaces in that test. It boots, formats and exports, restarts with the
saved binding/file and validates the export independently. The complete
matching source companion is included inside the runnable download and is
also offered separately. It retains the actual prepared inputs, patched host
sources and correction, ROM source/reproduction recipe, notices and original
redistribution selection records.

The host profile/input/registry regressions also pass (11/14/9). Existing
platform behavior and assigned component/OS version numbers are preserved.
No existing 1.3 assets or tag are replaced by the additive RomWBW publication.

Scope is the included emulator configuration and fixed hd512 mapping. Physical
boards, alternate firmware, nonzero slices/MBR, external reader/list/punch
providers and the independent suite's complete 627-item hardware/provider
campaign are not claimed. Absent providers are not turned into passing tests.
Banked RSX execution remains deferred.

Reproduce with `build_romwbw.py --release`, then
`qualify_romwbw_release.py` with its prepared workspace, the corrected pinned
emulator, ROM and pinned independent suite. `package_romwbw_engineering.py`
with `--release-result` produces the versioned public assets only after all
required image/host-bound gates pass. Finally run
`test_romwbw_engineering_package.py` on those exact archives.
