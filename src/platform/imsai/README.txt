IMSAI-7 additive 1.3 release preparation

Use the operator guide docs/platform/IMSAI-INSTALLATION.md and readiness record
for current release packaging. Build assigned identities with:
 python3 -B tools/build_imsai.py --release --collection --work /fresh/build
The release packager requires all 14 exact-media platform gates and 430 required
cards before creating media/source ZIPs. Version remains 1.3; no publication is
performed by preparation. The hardware/core implementation below is retained.

BetterCP/M IMSAI Z80 — IMSAI-5 bootable engineering media

Source baseline: Cromemco 1.3 checkout bbb3bef46b12b8baa94def4e78ba8fad333dd079.
IMSAI-6 compatibility fixes update the shared CCP/BDOS sources. The platform
uses the common core and adds serial reader routing and bounded FIF retries;
no OS version bump is implied by this engineering qualification.
This is an engineering integration, not a published or physical-hardware release.

Build from this repository root:
  python3 tools/imsai/prepare.py --source /path/to/z80pack --output /tmp/imsai-simulator
  python3 tools/build_imsai.py --work /tmp/imsai-system
The emulator source must be at 91fd28eb04e675c2127df88ed3f40675e15282e2.
The OS build uses the recorded assembler at ~/bin/z80asm and creates a fresh,
source-identity-checked imsai-fullram profile. Python 3.10+ is recommended.
The tested host's supplied Python 3.9 also builds the selected path.
No network fetch is performed. The serial simulator requires a C99 compiler,
make, Git and tar. Tests also require POSIX PTYs and cpmtools with raw support.

Candidate location:
  /tmp/imsai-system/profiles/imsai-fullram/imsai/build/imsai
Use a fresh --output for each test. Supply this location as --image-dir,
and /tmp/imsai-simulator/imsaisim/imsaisim as --simulator:
  python3 tools/test_imsai_system.py --image-dir IMAGE --simulator SIM --output /tmp/imsai-system-test
  python3 tools/test_imsai_runtime.py --image-dir IMAGE --simulator SIM --output /tmp/imsai-runtime-test
  python3 tools/test_imsai_adapter.py --image-dir IMAGE --simulator SIM --output /tmp/imsai-adapter-test
  python3 tools/test_imsai_format.py --image-dir IMAGE --simulator SIM --output /tmp/imsai-format-test
Run adapter tests as a non-root user so mode 0444 enforces write protection.
All tests operate on private media copies. The supplied disk images are writable.

Hardware: Z80, bank-zero 64 KiB RAM, MPU-A ROM and FIF 77x26x128 single-sided FM,
A-D. SIO-2 first board channel A: data 02h, status 03h; RX bit 1, TX bit 0.
No cpmsim DMA/geometry ports or host file hooks are used by the adapter.
The tests use the emulator's virtual shutdown port only to end test sessions.

Boot record 0 is 128 bytes at 0000h, entered by the real MPU-A ROM. It explicitly
releases the MPU overlays with OUT F3h,C0h and loads package records 4-7 at
1000h. Stage two loads the common resident at E1D5h from records 8-59 and
enters BIOS F591h. The common checked reloader, control, RSX and CCP carriers
retain their normal package slots. No alternate CCP or BDOS is introduced.
The ordinary 160-record SYSTEM.SYS checked package is generated as engineering
input; native installation and persisted CONFIG are qualified in IMSAI-5; full release qualification remains later work.

Memory: exclusive default TPA limit E106h, allowing a maximum 57,344-byte COM.
Four 80-byte DPH/binding records, a shared 32-byte ALV and a dedicated 128-byte
read stage occupy table space. Four 32-byte CSVs use otherwise unused resident
disk padding, retaining the TPA floor while supporting 128 directory entries.
Failures in sector reads do not publish staged bytes to caller DMA. The xx06h
gateway retains the same 448 whole records (57,344 bytes) for a default COM.

fif.inc validates drives 0-3, tracks 0-76, physical IDs 1-26 and the complete
128-byte DMA span before any controller OUT. FF80h is valid; FF81h and above
are rejected. IM_RESULT retains the raw FIF result; FFh denotes local rejection.
The raw bootstrap reader validates its complete record and DMA span before
starting, then bounds each transfer's completion polling. The standard BIOS
logical sector number is zero-based; disk.mac maps it through binding IDs.

Runtime ABI-5 disk configuration remains available. Physical geometry is fixed;
identical physical setters succeed and unsupported changes return 2. B-D may
change logical formats, physical assignment and disconnect/reconnect. A accepts
only an identical binding. Complete candidates are validated before commit;
commits invalidate derived contexts using the shared BDOS reset service.

Supported logical envelope: SPT 26, one FM side, 128-byte sectors, 77 cylinders,
IDs a permutation of 1-26; 1-16 KiB allocation blocks; valid block/extent masks;
DSM <=249; up to 128 directory entries with canonical leading allocation bits;
CKS 0 or the directory-record count (at most 32); OFF 0-76 and allocation within
the remaining media capacity. Sector transforms, mixed sizes, MFM, banking,
and reserved-surface adapters are explicitly unsupported. Unused binding bytes
must be zero. This is a bounded runtime format implementation, not fixed bindings.

IMSF77.FDF contains the default eight-reserved-track system format, IBM 3740
six-sector skew, 2 KiB-block/128-entry data, and reverse-ID data profiles.
The runtime fixture uses three formats simultaneously, permutes physical drives,
writes and verifies 140-record files, and warm-boots without losing bindings.
Independent cpmtools extraction and filesystem checks verify the byte layout.

ABI-5 formatting parses an FM WD-style stream in the checked control overlay.
It validates all 26 CHRN headers, IDs, size/CRC tokens, data bounds and gaps
before any write. The second pass writes each supplied 128-byte payload via
FIF, following the selected physical assignment. Physical A is protected even
through a logical alias. The unsafe FIF track-format command is not used.
The common DUP retains its original source; its builder selects the eight-inch
track budget for IMSAI. No cached-format or last-physical-buffer pointer is
advertised. I/O failure can leave an already-started format partially written.

Engineering fixtures AAPI, AFILE, ATPA, IRUN, ITRAN and IFORM are test programs,
not proposed distribution utilities. Cross-platform renderer modules are not
admitted as IMSAI backends; IMSAI's distinct backend bit is 32. Integrated
renderer packages, full IOBYTE qualification, broad compatibility and release
packaging remain separate qualification work. Native SYSGEN package/disk
installation and export, saved CONFIG startup/IOBYTE/logical bindings and
MCL/VAR choices are exercised by tools/qualify_imsai_install.py. No physical IMSAI behavior is claimed.

IMSAI-5 native media qualification
After building, run:
  python3 tools/qualify_imsai_install.py --image-dir IMAGE --simulator SIM --output /tmp/imsai-install-test
It installs onto populated private media using native SYSGEN, promotes the
installed disk to physical A and cold-boots it, saves CONFIG defaults, and
independently cold-boots a configured native clone. Whole filesystem and
reserved spare areas must survive installation unchanged. Startup/IOBYTE and
logical format edits are checked against exact byte allowlists. Native
SYSGEN exports the configured SAVED.SYS; its host validation must match the
saved system tracks. Cancelled, bad-package, read-only, protected-drive and
insufficient-reserved-area cases must not change the destination or system A.

The result's media/ directory contains installed, configured and configured-clone
sets, each with disk.map and the ROM configuration. Configured sets preserve
logical B -> physical C (IBM skew) and logical C -> physical B (2 KiB blocks,
128 directory entries); logical D remains the default system format. Their
default command-state choices keep the 56 KiB COM limit. Enabling MCL plus
the largest variable table incurs the shared core's explicit 640-byte charge;
a separate cold boot after disabling them must restore 57,344 bytes.

This is bootable engineering system media, including diagnostics, not the
complete System/Utilities distribution. Use tools/build_imsai_media.py to
build, run native installation qualification and publish a local evidence
directory. No external hosting or release publication occurs.

Launch a media set with:
  python3 tools/launch_imsai.py --media /tmp/imsai-install-test/media/installed --simulator SIM
Native installation expects matching RCP.CPX, R3PACK.RSX and R3CACHE.RSX on
the populated destination. Missing support files must be rejected before
writing any system record. This milestone qualifies that refusal as well.

IMSAI-6 compatibility follow-up:
RDR:TTY (IOBYTE reader selector 0) blocks on the native SIO receiver and returns
one zero-parity ASCII byte. PTR/UR1/UR2 are absent and return immediate Ctrl-Z. BAT console
input delegates to RDR; unsupported console inputs retain EOF. PUNCH is a sink.
This is a serial provider, not a physical paper-tape peripheral claim.

Completed FIF errors get an initial request plus at most ten retries, preserving
the raw final result. Local validation rejects without issuing I/O. A pending
request still has a bounded completion timeout. Failed reads retain caller DMA.

Shared CCP fixes uppercase transient tails, retain TAB for syntax rejection,
select an explicitly qualified execution drive, restore the saved command DU
on RET/Function 0/JP 0, honor public WBOOT interception on error abort,
publish the DRI packed page-4 restart state, and clear
SAVE's private FCB cursor before creating a new output file.

The reloader retains an installed foreign BDOS/WBOOT hook at or above 4000h
below the normal gateway. Its pages are charged to the active TPA, and the
charge is removed after its saved WBOOT is restored. Original DRI XSUB is the
qualified provider; arbitrary third-party resident hooks are not broadly
qualified. Native RSX management remains separate. A bounded, authenticated
packed stage-two carrier frees reconstruction space without resident growth;
temporary decode RAM at 3000h is reclaimed before transient loading.

The current evidence and reproduction instructions are in
../../../../docs/engineering/evidence/imsai-6-fixed/REPORT.txt (workspace evidence)
and docs/engineering/IMSAI-6-Compatibility-Fixes.txt in the source checkout.
