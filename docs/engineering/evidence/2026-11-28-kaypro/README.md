# Kaypro II/IV initial hardware acceptance

Date: 28 November 2026. Base: `f3117ed8467031bed4fc850f5c24bfd67c6c9963`.
Status: **hardware bring-up PASS on both emulator models**. This is not
BetterCP/M OS acceptance, a release candidate, or a physical-hardware claim.

Run:

```sh
python3 -B tools/test_kaypro_hardware.py --output build/kaypro-hardware-final
```

The unmodified local VirtualKaypro JAR, Java runtime and assembler are
identified by [provenance.json](provenance.json). Each ROM and original disk
hash and each generated disk's before/after hash are in [result.json](result.json).
No original media were modified. No external network was used for the test.

| Check | Kaypro II | Kaypro IV (4/83) |
| --- | --- | --- |
| Original CP/M cold boot, injected DIR, observed directory | PASS | PASS |
| New diagnostic cold boot through stock ROM, no memory injection | PASS | PASS |
| 55/AA writes and reads throughout C000H–FFFFH | PASS | PASS |
| 5A writes and reads under low 16 KiB overlay, excluding 0066H–0067H | PASS | PASS |
| Direct mapped-video text and emulated keyboard `a` | PASS | PASS |
| Two drives, every side: first test sector and final cylinder/sector read | PASS | PASS |
| Two drives, every side: 512-byte write, clear buffer, read and compare | PASS | PASS |
| Invalid unit, cylinder, sector and side rejected | PASS | PASS |
| Whole-image host comparison: only intended sector writes | PASS | PASS |

The guest writes A5H to its result mailbox only after all checks pass.
The mailbox is observed by a read-only host control command. FDC data moves
through the emulated controller using Z80 instructions; the host does not
supply sector data to the guest. The host independently compares complete
resulting files against exactly expected mutations. Screens (with right padding removed) and stopped CPU
states are retained alongside the reports.

The emulator's source archive supplied with the installation predates its
JAR API in several places. The harness was compiled against the actual JAR;
the JAR checksum, rather than an assumed archive revision, identifies this run.

A slower initial polling transfer exposed lost-data behavior, confirming
that emulator controller timing matters. The passing diagnostic uses the
Kaypro's HALT/NMI transfer sequence. Polling during restore and seek is
bounded; data-transfer stalls currently depend on a host deadline. Guest
transfer-abort recovery and CP/M FCB-safe NMI preservation remain prerequisites
for production BIOS integration. The probe owns page zero and is deliberately
not admitted as a production BIOS implementation.

Next: select SS/DS DPBs and reserved system surfaces, integrate the native
adapter with the common checked resident/CCP, preserve the 56 KiB unloaded
COM floor, and qualify both disk sets before broad compatibility/release work.
