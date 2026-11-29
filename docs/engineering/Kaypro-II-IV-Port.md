# Kaypro II / IV port scope

Decision: 28 November 2026. Scope clarification: 29 November 2026. Current
status: **additive Kaypro hardware release candidate**, with independent
single-sided and double-sided media. Physical Kaypro hardware has not been
available for direct testing; that limitation will be stated in the release.

Implement one Kaypro II/IV (1983) port from the common BetterCP/M codebase.
Distribute separate single-sided Kaypro II and double-sided Kaypro IV disk
sets. Both use the shared BDOS, CCP, PDS, checked reconstruction and RSX
machinery; required geometry, boot and BIOS differences are selected at build
time. Additional platforms do not imply a new OS version or a BDOS/CCP fork.

VirtualKaypro was selected as the engineering test instrument; it is not the
product target or a user dependency. Its stock WD1793 DRQ-status defect is
corrected in the private qualification harness and tracked separately. Release
media will use raw Kaypro sector images, while optional `.logdisk` images may
be supplied separately for VirtualKaypro users. Kaypro 2X, 1984 models, Kaypro
10 and replacement ROMs remain outside this initial scope.

## Engineering implementation

Both profiles preserve the project-standard minimum of 56 KiB unloaded COM
capacity. The early Kaypro console adapter has a protected stack for video
mapping, so BIOS callers can have their stacks below 4000H. The native disk
adapter performs staged 512-byte reads and 128-byte read-modify-write through
standard Kaypro ports. It never HALTs during controller service and therefore
does not activate the HALT-gated NMI circuit or patch the default FCB at 0066H.
Restore, seek, aggregate DRQ and completion waits are bounded.

The supplied emulator has a write-DRQ status defect. A private controller
class build applies two status-bit corrections. The original source recompiles
to the exact WD1793.class in the supplied JAR, identifying the unchanged
baseline. A regression reproduces the defect with the original class and
checks assertion/clearing with the corrected class. The installed JAR is
unchanged. Guest disk I/O is performed by the Z80/controller; the host harness
provides no guest memory-write or disk-service shortcut.

The port retains fixed media geometry. Function 181 exposes two-drive ABI 5
queries and identical setters through a checked control overlay; changes,
unbinding and formatting are refused. The shared CONFIG startup/PDS/IOBYTE
menus are integrated, and native `SYSGEN B:` installs an empty matching disk
with source/file checks and boot metadata committed last. Ordinary portable
RSXs retain the shared manager. Native ADM3A/VT52/ANSI use a protected-stack,
128-byte-stride video backend and exact private binding; other-platform and
public native providers are refused. There is no clock provider. Separate
native utility data disks are generated from the common portable builders.

See [administration evidence](evidence/2026-11-28-kaypro-admin/README.md) for
configuration persistence and installation checks. Earlier bring-up evidence
retains its original narrower scope. DUP now supports logical initialization
of preformatted B: media, verified A:-to-B: cloning with the boot record
committed last, and read-only checks. Physical formatting is refused because
the installed sector-image backend discards WRITE TRACK data. Broader utility,
terminal, cross-format and release qualification remain pending.

See [implementation and reproduction](../../src/platform/kaypro/README.md)
and [common-core evidence](evidence/2026-11-28-kaypro-core/README.md).

See [native display and utility evidence](evidence/2026-11-28-kaypro-display/README.md)
for the next engineering milestone.

See [ANSI comparison and integrated checks](evidence/2026-11-28-kaypro-ansi/README.md)
for the native ANSI extension and current image cohort.

See [native disk utility checks](evidence/2026-11-29-kaypro-disks/README.md)
for the subsequent image cohort and physical-format capability limit.
