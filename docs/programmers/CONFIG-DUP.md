# CONFIG.COM, DUP.COM and SYSGEN.COM

> **Locked 1.0 reading note:** User commands are maintained in the [Command and Utilities Reference](../manuals/Command-and-Utilities-Reference.md#configuration-disks-and-installation). For porting use [disk integration](../manuals/Practical-Porting-Guide.md#disk-integration) and [media installation](../manuals/Practical-Porting-Guide.md#generate-and-install-media). Frozen completion/export descriptions supersede earlier increments; old timings/versions remain historical evidence.


The consolidated engineering contracts are [CONFIG](../engineering/CONFIG%20Specification.md),
[DUP](../engineering/DUP%20Specification.md) and
[SYSGEN](../engineering/SYSGEN%20Specification.md). They distinguish implemented
behavior, pending work and backend qualification. This guide summarizes their
current interfaces; historical measurements below retain their original versions.

CONFIG, DUP and SYSGEN are ordinary transient programs. Utility release/build
identities come from standalone `/VER` and `metadata/utility-versions.tsv`;
DUP's legacy interactive 1.14 title is separate from that identity. They require
BetterCP/M disk ABI 5 and four logical drives. CONFIG needs 43 KiB of
transient space; allow 51 KiB for DUP and its private copy buffer. SYSGEN Build 006 is
5,734 bytes (about 5.6 KiB) and requires 36K TPA for its package buffer.
They add no resident allocation: maximum TPA remains
54,273 bytes when no RSXs are installed.

Run `CONFIG` or `DUP` at the command prompt. Keep the compiled `DISK.FDB` on
the current drive or A:. Both utilities validate and use its 107 admitted
definitions directly; they do not parse the authoritative FDF source or
translate through cpmtools diskdefs. An existing BIOS binding not found in the
database is identified as an unlisted current BIOS format rather than assigned
a guessed name.

## CONFIG

The main menu retains implemented MM letter assignments F through K; A–E
placeholders have been removed. Active drive changes take effect immediately
and survive warm boot. Current direct forms include:

```text
CONFIG /VER
CONFIG /SHOW
CONFIG /STARTUP="SUBMIT STARTUP"
CONFIG /STARTUP=""
CONFIG /PHYSICAL=1 /TRACKS=80 /SIDES=2 /STEP=6
CONFIG /LOGICAL=B /PHYSICAL=1 /FORMAT="MM 80T DS DATA"
CONFIG /LOGICAL=B /UNBIND
CONFIG /EDIT=B /CKS=16
CONFIG /IOBYTE=85
```

`/SHOW` distinguishes active and saved state. `/STARTUP=` confirms and saves
only the next cold-start command; it does not execute it. Drive updates are
active-only and require a separate save-all action to persist. Complete requests
validate before changes. Scalar and single-slot sector-map `/EDIT` fields are implemented. `/DEFAULT`
prepares only `SUBMIT STARTUP` in private pending state and continues in the
startup menu; drive defaults are untouched. Gated peripheral proposals remain open. Explicit size-map edits require
FDF.RSX validation before commit, through both menu I and CLI.

H offers two scopes. Scope A saves pending cold-boot changes only; in the
current implementation that means the optional startup command. Scope B saves
the four active physical definitions and four active logical bindings together
with pending cold-boot changes, whose values take precedence over installed
defaults. Both scopes write the current system disk A:. The all-current scope
uses embedded build/layout/geometry and CRC-32 validation of the immutable
resident carrier before confirmation; SYSGEN.DAT is no longer used or shipped.
It writes only changed
configuration records, and verifies each write. A failed write or comparison
triggers restoration of the original changed records; restoration failures are
reported explicitly. This is not power-loss atomic.
Files, boot loaders and resident executable code are preserved. An ordinary
cold boot then uses the saved settings. H does not install a new system on
another disk and does not persist loaded RSXs: load FDF.RSX again before using
bindings that require it. The z80pack geometry-v2 adapter supports runtime
physical and logical settings for raw images.
The embedded validation descriptors are transient data, not resident RAM.
CONFIG temporarily borrows and then reloads its format catalogue while running H.

J maintains the optional cold-start command. It displays the saved command,
allows a pending replacement or clear operation, and can test the pending
command immediately without changing the disk. H scope A saves only that
pending cold setting; scope B includes it with the active drive configuration.

On a true cold boot, the first reconstructed CCP reads and fully validates the
saved record from protected system media. An enabled command runs once through
the ordinary CCP dispatcher after CPX initialization. The consumed flag is set
before dispatch, so `WARM`, transient termination and CCP reconstruction do not
run it again. Invalid, disabled or failed commands return to the ordinary
prompt without retry. Queueing Ctrl-C during cold initialization suppresses
the command for that boot without erasing the saved setting.

F displays physical drives 0–3. Each drive has six settings:

- Drive size in inches (the present adapter accepts 5).
- Tracks: 35, 40, 77 or 80.
- Sides: 1 or 2.
- Step rate: 6, 12, 20 or 30 ms.
- Motor spin-up in quarter seconds, 0–16.
- Head settling time in milliseconds, 0–255.

Enter keeps the current setting; Ctrl-C returns without applying an edit.
CONFIG rejects a reduction that would invalidate A:. After a successful change,
it detaches incompatible B:–D: bindings and resets their BDOS login state.
The drive count is currently fixed at four by the BIOS ABI; it is displayed,
not editable.

G selects logical drive A–D and then a disk format. Each page displays sixteen
entries A–P. Comma or less-than moves backward; period or greater-than moves
forward. Paging stops at the ends. Enter selects the marked first entry on
the page. Ctrl-C returns to the previous menu.

After checking the format against supported BIOS limits and the available
hardware, CONFIG asks for the physical attachment (0–3), then checks that
specific drive. B and C may have different formats on the same physical drive.
The BIOS remains the final validator; rejected changes leave the binding intact.
A's system binding is protected.

I opens the format workbench. It copies a B-D binding for editing, including
DPB words, geometry, flags, sector IDs and individual sizes. Q applies the
complete working copy; Ctrl-C discards it. The first version exposes dependent
parameters explicitly, without automatic capacity calculations or named-file
saving. See [workbench details](../engineering/FORMAT-WORKBENCH.md).

An incompatible format can exceed hardware capabilities or fail BIOS consistency
checks. The compiled validator now accepts 107 of 112 catalogue definitions;
five source inconsistencies remain under investigation. This count is validation
coverage, not verification of 107 physical formats. Optional FDF.RSX provides
extended ordering and mixed-size mapping. Load it before assigning such formats;
unloading it detaches dependent B-D bindings and restores its TPA allocation.

CONFIG Build 011 stores disk-boot IOBYTE through an explicitly generated
cold-operand descriptor, with confirmed/verified single-record writes and
rollback. It leaves live IOBYTE unchanged. See [cold operand contract](../engineering/CONFIG%20Cold%20IOBYTE.md)
for metadata, scratch ownership, CRC normalization and the immutable-ROM boundary.

## DUP

```text
DUP
DUP /FORMAT drive:
DUP /COPY source: destination:
DUP /CHECK drive:
DUP /VER
```

Direct operations share the interactive engines and return to the CCP after
cleanup. FORMAT and COPY retain mandatory Y/N confirmation; no bypass switch
is defined. CHECK is read-only. `/VER` ignores other arguments and performs no disk work.

A formats a disk using the selected logical drive's current BIOS binding.
Use CONFIG G or I first to choose another format. DUP displays the logical drive,
physical target, and known format name, then requires Y before writing.
Any other response cancels. Physical drive 0 is protected, including aliases.

The formatter generates sector IDs in the FDF skew order, address marks,
CRC commands, erased data and gaps. It supports standard FM/MFM track streams
within the current adapter's 3,125/6,250-byte revolution budgets, and honours
the inverted-data flag. It rejects tracks that cannot fit before requesting
confirmation. No boot system is installed on the formatted disk.

After writing each track, A reads every 128-byte record through the BIOS
and checks for E5 fill. Each read performs a fresh physical-sector read, so
sector CRC errors are detected as well as wrong contents. Verification must
pass before the next cylinder/side is formatted.

Write-track operations receive three bounded attempts. The first failed
command invalidates the BIOS drive-position cache, so a retry after inserting
blank media performs a fresh select, restore and seek. A write-protect result
returns immediately because another attempt cannot make the disk writable.

Progress shows cylinder and side. Ctrl-C aborts between synchronous operations;
the message makes clear that a partly formatted disk remains. Controller errors
stop the operation and display their status. A read or compare failure reports
cylinder, side, sector ID, zero-based record within the surface, and status.
Status 254 is DUP's content mismatch, rather than a controller status.
“Format complete” now means every requested track passed read-back verification.

B copies all sector contents, including reserved tracks, directories, deleted
file remnants and unused space. It is not a file copy or a flux/track clone.
Choose source and destination logical drives. Physical drive 0 is protected as
a destination, and source/destination aliases of the same hardware are rejected.
The confirmation identifies both physical drives.

When bindings differ, B tries the checked BIOS setter with the source format
and destination hardware. Incompatible hardware is rejected before writing.
DUP then offers to format the destination while copying. Declining restores
the original binding without writing media. For each cylinder/side, DUP first
buffers the source, formats and verifies the erased destination track if needed,
writes the buffered contents, and reads them back for comparison. With matching
bindings it copies and verifies without reformatting. Source read failures,
destination errors, compare failures and Ctrl-C stop the copy.

Temporary configuration is restored on completion, cancellation and errors;
BDOS disk state is invalidated for every alias. All BIOS writes are synchronous.
A failed restoration retains the saved binding and prompts to retry instead of
silently returning. After restoration, CONFIG may be needed to access the copied
disk through that logical drive. The source format must already be configured;
there is no format autodetection or single-drive disk-swapping mode.

C scans all configured sectors, including reserved tracks, without writing.
It uses the same record walker as A and B, but accepts arbitrary contents and
continues past unreadable sectors. It reports their locations/status and a final
count, counting each failed physical sector once. Ctrl-C stops the scan. It does
not check directory/allocation consistency or attempt repair.

## SYSGEN

SYSGEN installs BetterCP/M on a prepared B:, C: or D: disk. It accepts:

```text
SYSGEN
SYSGEN source: destination:
SYSGEN [drive:]package destination:
SYSGEN source: [drive:]package
SYSGEN source:
SYSGEN /VER
```

Bare `SYSGEN` retains the interactive running-A: workflow. The drive form
obtains the canonical 160-record system image from a bootable source. The file
form installs a versioned package produced by SYSBUILD or an installed-disk
snapshot exported by SYSGEN. Exact 8.3 names permit a package library. Use CONFIG G to
assign a SYSTEM format to the destination and DUP A to format the media first.
SYSGEN rejects undefined drives, physical drive 0, disk-source/destination aliases,
incompatible bootstrap geometry, and targets with fewer than 160 reserved
records. True data-only formats are refused before confirmation or writes;
a populated compatible SYSTEM format is permitted. Every installation form
requires `Y` at `Proceed (Y/N)?`; command-line selection does not bypass it.
`/VER` ignores other arguments and performs no installation.

SYSTEM.SYS contains 161 records (20,608 bytes): one 128-byte header followed
by the 160-record payload. The header is validated input metadata and is not
installed. The installed payload occupies 20,480 bytes.

The installer copies the canonical 160 128-byte records in the system area. This
includes stage zero, stage one, the resident image, protected reloaders and
controls, the CCP carrier, and the saved persistent defaults. It writes and
immediately reads back each record, compares all 128 bytes, and reports success
only after the complete area agrees. Records 1–159 are written and verified
before record 0. This does not make
installation atomic: an interrupted replacement may retain an old boot record
and a partial system area. No system-area rollback is promised. Ctrl-C
is accepted between records. A stopped or failed target may not boot and should
be reinstalled.

The directory, allocation map and file data begin after the reserved tracks and
remain byte-for-byte unchanged. Ordinary files are not copied. The command
reloader therefore skips a configured CPX that is absent on a newly installed
disk and starts the bare CCP; after the operator copies that CPX onto the disk,
the saved startup profile loads it normally on the next warm boot. A CPX carrier
which opens but fails structural validation remains a hard boot failure.

Before writing, SYSGEN adapts the installed physical-drive-zero descriptor and
A: binding to the prepared target. The target may therefore use a different
CP/M filesystem layout, allocation geometry, or reserved-track count, provided
its bootstrap geometry is compatible and its reserved area holds the complete
20 KiB payload. Records beyond the payload but within a larger reserved area
are left unchanged.

CONFIG H and SYSGEN have separate jobs. CONFIG H saves current settings into
the running A: system without replacing its other system records. SYSGEN copies
that complete, already-configured system to another disk.

`SYSBUILD` composes the versioned `SYSTEM.SYS` input from freshly assembled
components. Its header identifies the package version, platform, payload size,
resident base, and built A: binding. SYSGEN validates the header and exact file
length before it permits installation.

Both Model 4 and z80pack have qualified compatible SYSTEM-target installation
paths. z80pack also has a qualified true data-only refusal case that preserves
the whole target. Runtime format changes and uniform raw formatting are
supported within the adapter's limits; a valid runtime binding alone does not
establish bootstrap compatibility. See the SYSGEN specification and its
conformance qualification for the precise supported boundary.

The UI uses the private inverse-character service when available, with plain
text fallback. Configuration and console calls go through BDOS; sector transfers use the
standard BIOS vectors discovered through page zero. The transients contain no
platform port or hardware memory-map accesses. The write-track stream follows the current BIOS
contract, so it is not an assertion of support for every possible controller.

## Build and tests

`python3 tools/build_disk_utilities.py` creates all three COM files. The complete
build includes them and the compiled 107-entry `DISK.FDB` in the boot image
automatically. The historical FDF catalogues remain host-side source and
conversion evidence; release media no longer carry the transitional text file.

`python3 tools/test_disk_utilities.py` retains a reference check of the legacy
assembly parser and verifies paging, inverse headings, copy/check menus and exits.
Additional `settings`, `format`, and `reject` arguments run the corresponding
emulator scenarios. Every run uses private disk copies. Screen captures are
retained under `build/test-results/disk-utilities/`.

`python3 tools/test_sysgen_install.py` installs onto a disposable formatted
790K SYSTEM image containing a sentinel file. It verifies the expected binding
adaptation, proves that every byte after the reserved area is unchanged, and
then cold boots the installed target without relying on an external CPX file.
`python3 tools/test_sysgen_cross_format.py` qualifies both explicit-drive and
`SYSTEM.SYS` installation onto a target with different filesystem geometry.
`python3 tools/test_z80pack_sysgen_refusal.py` proves that z80pack's current
data-only targets are rejected without changing their image files.

`tools/test_dup_operations.py` exercises copying, check, declined confirmation,
full binding restoration, source/system preservation, reserved-track data and
untargeted-track preservation on private images. Its `same`, `mixed`, `bad`,
`protected`, and `abort` modes cover matching formats, mixed sector sizes, bad
CRCs, write protection and interruption. The mixed case uses FDF.RSX.

`tools/test_z80pack_dup_format.py` qualifies complete uniform raw-media format
and read-back. Its `--unsupported` case loads FDF.RSX, installs a mixed-sector
MM SUPER binding, and proves that the raw backend rejects formatting before
changing any byte of the target image.

The z80pack adapter accepts format binding changes and formats uniform raw
media by writing E5 through the active logical-to-raw mapping. DUP performs its
ordinary record-by-record read-back verification afterward. Optional FDF
conventions and explicit mixed-size maps remain unsupported by the raw
formatter because their mapping service cannot be called recursively from the
disk-configuration API. Copy between matching bindings and read-only checking
use the standard BIOS interface; cross-format copying requires both formats to
be supported by the adapter.

Real-hardware timing and native ZSM4 parity for these new utilities remain
unverified. Tests of other BIOS services are documented separately.

## Formatting regression found during implementation

The first complete 40-cylinder test reached cylinder 32 and returned controller
status 128 (not ready), although the earlier one-track BIOS test passed.
Fetching the control overlay switches to the system disk before each target
track. Re-selecting the target at the same cylinder after the common seek
service fixes this failure. This adds seven bytes to the existing control
overlay (916 bytes total) and no permanent RAM. The public ABI is unchanged;
BIOS implementation is now 1.5.

The target adapter has a timed motor/drive-select latch. Its refresh behaviour
is documented in the [Tandy Model 4 technical reference](https://www.vintagecomputer.net/fjkraan/comp/trs80-4p/doc/Model_4_Technical_Reference_Manual_1985_Tandy.pdf).
The regression verifies all 40 requested tracks, their sector IDs, ID/data
CRCs and erased payloads; untargeted tracks and the system image stay identical.
This is a target I/O fix, not a change to the portable memory arrangement.

The current control overlay occupies 1024 bytes; the 916-byte figure above
records the earlier formatting regression fix. Current BIOS implementation is 1.9.

## Read-back performance and diagnostics

BIOS 1.8 skips the mechanical seek and settling delay when the same physical
drive remains selected at the same cylinder. Failed seeks/restores invalidate
the remembered position before a retry. Drive changes still restore,
seek and settle normally. DUP uses ABI 4 to copy each newly read physical sector
into its own transient buffer. A 512-byte sector now needs one read per pass,
instead of four; a 1024-byte sector needs one instead of eight. Every byte is
still compared after formatting and copying. The cache expires at every track
and pass. z80pack reads 128-byte media directly and stages larger physical
sectors through the shared buffer for deblocking and read-modify-write.
The cache occupies idle write-track workspace, adding no resident memory and
preserving the 54,273-byte TPA without an RSX. z80pack stages larger physical
sectors at size-dependent offsets in the shared buffer, so it advertises no
single stable physical-sector buffer to DUP. DUP uses ordinary BIOS record
reads for verification on that platform.

DUP 1.14 explains CRC, unavailable-sector, not-ready, write-protection and
comparison errors while retaining the numeric status. Formatting failures also
show cylinder and side. Status 1 remains a merged adapter failure: it cannot
reliably distinguish timeout, seek failure and invalid request. DUP now retries
that recoverable result before reporting it. A retry succeeding does not
establish the cause of the earlier failure.

The format display distinguishes writing from verification. Successful surface
verifications are counted independently of cylinder-loop termination, and the
count must match cylinders times sides before completion is reported. A full
80-cylinder double-sided run reports 160 verified tracks. `test_dup_full_format.py`
checks every ID, CRC and erased payload on all 1,600 default-format sectors,
starting with an unformatted container rather than relying on existing sectors.
`test_dup_unformatted.py` also ejects a mounted disk after boot, inserts
trs80gp's internal `unformatted dmk` object, waits for DUP to finish, and
independently checks all 160 generated tracks.

The user's latest MM DUP benchmark is 18 seconds formatting plus 11 seconds
verifying (29–30 seconds total) for an 80-cylinder, double-sided 800K disk.
That run reported one bad sector; the earlier total was 42 seconds. Compare actual confirmation-to-completion
time, not the regression harness's boot, menu or fixed waiting periods.
`test_dup_full_format.py` now waits for the completion display and records that
interval from emulator capture timestamps; its run uses `-turbo`.

Earlier full-disk measurement (BIOS 1.8, DUP 1.12, trs80gp `-turbo`):
341.10 wall seconds from confirmation to completion. All 160 tracks and
1,600 sectors passed independent ID, CRC and erased-data checks, and DUP
returned to CP/M. This remains substantially slower than the user's MM result;
emulator settings must be matched before treating the ratio as definitive.
The format control overlay is still reloaded from the system disk for each
track, causing drive switches and repeated restores/seeks.

MM DUP 2.01 screenshots supplied September 7 show a drive/format listing,
an insertion prompt, and a further destruction warning when it detects a
nonblank disk. Formatting runs upward to track 79; verification runs downward
from 79 to 0. The repeated error is on track 79, at the start of verification;
MM pauses for Enter, continues, then reports one bad sector. This does not
establish whether the media or the write-to-read transition caused the error.
Timing comparisons should exclude the manual error-acknowledgement pause.
BetterCP/M retains the agreed immediate verification after each written track.

DUP 1.13 applies the MM investigation by keeping a private 1K copy of the
adapter's format control image. It restores that image to its advertised
workspace before each track request, avoiding a system-disk read and the
associated drive switching. The standard formatter's validation and error
paths are retained, as are immediate per-track verification and full byte
comparison. Platforms without this capability use ordinary operation 5.
Resident allocation and the maximum 54,273-byte TPA remain unchanged.

The same full 800K regression now measures 50.81 seconds with DUP 1.13,
versus 341.10 seconds with 1.12 (about 6.7 times faster). All 160 tracks and
1,600 sectors pass ID/data CRC and erased-byte checks. This remains slower
than the user's MM run, but retains immediate per-track verification and
byte comparisons. These are emulator wall times, not real-hardware timings.


## Frozen 1.0 completion status

Text FDF, FDF.RSX and the production FDB compiler/reader are implemented.
Normalized bindings do not depend on catalogue availability for runtime meaning.

CONFIG J can inspect, edit, clear, immediately test and save the optional
startup command. Cold boot reads and validates the saved record after command-
environment reconstruction, then dispatches it once through the ordinary CCP
path. It never runs on WBOOT or reconstruction. Its consumed flag is set before
the recovery check and dispatch; failure returns to the prompt without retry;
cold boot clears it; queued Ctrl-C suppresses it for that boot.

DUP backend-capability closure is complete for the two 1.0 platforms. The
Model 4 path qualifies matching-format and cross-format copy/check operations,
including FDF mixed-sector media, and preserves bindings and unaffected media
through cancellation, CRC failure, write protection and interruption. The
z80pack path formats and verifies uniform raw media and rejects mixed-sector
formatting before writing. Native installation and final two-platform release
qualification remain separate Item 5 work.

### Installed-system package export

SYSGEN source: exports to SYSTEM.SYS in the caller DU; an explicit exact
filename selects another package. It preserves protected source payload bytes
and derives header binding metadata from the saved resident carrier. The
160-record payload includes saved configuration, not unsaved live state.

Export verifies SYSGEN.$$$ before publication, confirms replacement of ordinary
existing output, protects RO/SYS files, and uses SYSGEN.BAK to retain old output
until final verification. Existing recovery names are never overwritten. A
failed rename stops without rollback because directory extents may have changed
partially; retain remaining files for recovery. This adds no resident code.
See SYSGEN specification section 32 for exact bounds and failure behavior.


## Shared utility input

CONFIG's startup-command and numeric fields use the shared basic input editor.
For module selection, caller-owned storage, direct-console rendering, prompt
policies and standard-profile APIs, see the [Shared Input Library](Shared%20Input%20Library.md).
The standard profile is available for new clients; CONFIG's qualified Build 014
continues using its explicitly adapted compatibility profile.
