# Kaypro II/IV release qualification

This directory records the exact BetterCP/M 1.3 Kaypro II and Kaypro IV (4/83)
release-identity candidates. The qualification is emulator-only. Guest tests
use VirtualKaypro with a private correction for its WD1793 write-DRQ status
defect. This affects the optional emulator test path; VirtualKaypro is not a
product dependency. The hardware release uses separate raw-sector disk images.
Physical Kaypro hardware has not been qualified.

| Gate | Kaypro II | Kaypro IV |
| --- | --- | --- |
| Cold startup and sign-on | PASS | PASS |
| Shared core and 57,344-byte unloaded COM | PASS | PASS |
| CONFIG, SYSGEN and installed cold boot | PASS | PASS |
| Shipped utility workflows | PASS | PASS |
| ADM3A, VT52, ANSI and HELP | PASS | PASS |
| DUP refusal, guard and initialization cases | PASS | PASS |
| Interrupted copy | PASS | PASS |
| Full clone and cold boot from clone | PASS | PASS |
| Read-only `/CHECK`, with and without protected media | PASS | PASS |

`ii/` and `iv/` contain the retained result JSON for each gate. Disk checks
allow only the normal temporary `$$$.SUB` startup artifact on A:; the full
clone must match the live source byte-for-byte and boot successfully from B:.

The images use distinct release identities and media geometries. No ROM,
emulator, original Kaypro disk or third-party source archive is included.
Physical Kaypro hardware has not been qualified. See
[`docs/releases/KAYPRO-1.3-READINESS.md`](../../../releases/KAYPRO-1.3-READINESS.md)
for scope and package status.
