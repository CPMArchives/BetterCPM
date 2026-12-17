# Full-TPA COM loading

2026-09-08. Replaces the 47.75 KiB loading restriction recorded in the earlier
compatibility campaign. The default COM file limit is now 424 CP/M records:
54,272 bytes (53 KiB). The TPA remains 54,273 bytes; a COM file is stored in
128-byte records, leaving one byte unused at this boundary.

The CCP parses the filename and opens it as before, then prepares the default
FCBs and command tail while its command line still exists. It copies the open
FCB into the protected module reader's idle 36-byte FCB, selects the physical
buffer as staging DMA, and transfers control to a protected system-stack entry.
The module reader's code remains intact: no overlay restoration is needed.

At loader handoff, after restoring the caller's DU from any temporary
qualified or fallback lookup, the CCP writes the caller's default-drive number
(0=A through 15=P) to page-zero byte 0004h. This is the transient-entry drive
byte, not a packed user/drive value. BDOS Functions 25 and 32 remain authoritative
for live drive/user state, including BetterCP/M users 16..31. Validation V003
corrected an uninitialized 0004h; the eight added CCP bytes leave its allocation,
resident BIOS/BDOS sizes and unloaded 53K TPA unchanged.

Validation V004 corrected a distinct cross-user extent bug. The CCP captures the
actual opened-file user (including A0 fallback), restores the caller for CPX
shutdown, then reselects the lookup user for the protected sequential reader.
Every physical extent therefore belongs to the opened file's user. The saved
caller user is restored before execution or a returning load failure.

Reserved page-zero CCP workspace 0046h/0048h holds the saved user and active
lookup marker. Successful EOF disarms recovery before entering the COM. If a
final BIOS I/O error is abandoned with Ctrl-C, the stable WBOOT entry invokes
EXT+15 to restore the caller before reconstructing the command environment;
that path does not depend on the overwritten CCP or abandoned call frames.
An ordinary program's later user selection is preserved because recovery is
already disarmed. No new public BDOS or BIOS interface is introduced.

The permanent reader loads one 128-byte record into protected buffer memory,
checks the inclusive last destination byte against the active ECB_TPATOP,
and copies only fitting records into the TPA. EOF permits execution; other
read results and oversized records enter warm boot without executing a partial
image. User number and DMA=0080h are restored on either exit.

The paired cpmsim ROM and RAM builds [call 0100h from the protected gateway](CPMSIM-ROM-RETURNING-1.x.md#direct-ccp-return-without-wboot).
Entry RET resumes the call and reconstructs the CCP without BIOS WBOOT.
The standalone RAM system tracks and other platforms using the original
gateway save the target of the public page-zero WBOOT jump as the return
address. Both paths bypass a transient's temporary page-zero hook and
survive a completely overwritten CCP. A program must provide its own stack
for deep use because the initial protected return stack is small.

The active ceiling includes installed RSXs: it is read at run time, not taken
from the default 53 KiB constant. CPXs and the CCP are reconstructible; RSXs,
persistent history, and the protected core are above the applicable ceiling.

The gateway uses its existing initialization padding for entry/exit code.
Private adapter vectors are packed at EXT+3 (login), +6 (open), +9 (read), with
+12 entering the COM reader and +15 recovering abandoned lookup context; all
source consumers move together. Extensions
grow from 399 to 425 bytes, consuming 26 previously spare bytes after BDOS.
No TPA, history, sector buffer or drive capacity is removed. Builder checks
protect the FCB and gateway entry offsets. These are private internal entries,
not changes to the standard BIOS vectors or CP/M BDOS calls.

Failed loads after handoff now warm boot because the CCP may already be gone.
They may already have prepared page-zero arguments; they never launch the
partial program. Missing-file failures before handoff still follow the CCP's
ordinary path. Error text for the protected failure path is not yet added.

## Evidence

`build/compatibility/load-boundary-20260908-082021/` contains private emulator
images, patterned COM fixtures, recorded screens and fixture parameters.
FIT: 424 records loaded and independently checked byte-for-byte beyond its
initial code record, printed LOADOK FIT, then warm-booted and ran VER.
OVER: 425 records did not execute and returned to a working prompt that ran VER.

`tools/test_ccp_load_results.py` runs assembled CCP and protected handoff code
with deterministic EOF/read-error providers, testing status 1, 2, FF and a
nonterminating record stream. Checks include default arguments on successful
launch, no execution on failure, warm-boot handoff and caller-user restoration.
The BIOS retry, BIOS-vector and unified-BDOS tests also pass on the new layout.

The old `test_system.py` harness still fails at its pre-existing EF03h warm-boot
address expectation. `test_ccpreload.py` still uses obsolete fixtures and fails
at DFFEh after correcting its entry addresses. These results are not counted as
passes; real-emulator warm reconstruction is tested by the boundary workflow.

The real trs80gp RSX-manager regression also passed: ordered loading, chaining,
warm restoration, middle unloading, and TPA restoration.

A second maximum-size run used RET instead of JP 0 and successfully rebuilt
the command environment and ran VER. The fresh `build/z80pack-full-tpa` target
passed cpmsim boot, DIR, transient/warm return, B–D create/write/close/open/read,
DUP copy/check, RSX load/unload, and 53 KiB TPA checks; cpmtools independently
verified the written files. Full-size patterned-file boundary testing was on
trs80gp; the z80pack run was the normal distribution regression.

The later `tools/test_ret_termination.py` probe replaces page zero's WBOOT
target before returning from its entry point.  It proves that entry RET does
not invoke that public hook, that the command environment is reconstructed,
and that a following VER command runs.  This closes compatibility item 0509
without changing the 54,273-byte TPA or any resident allocation.

## V004 memory and regression qualification (2026-10-16)

The correction adds 25 CCP bytes (5,475 / 5,632; 488 relocations), without
changing its allocation. Gateway remains 248 bytes and extensions 425 bytes;
BIOS and BDOS are unchanged. Shared extension return code, a paired adjacent
drive/user save, and a shared oversize finish fund the protected abort path.
The builder rejects nonadjacent core drive/user state. Gateway restores DMA by
writing the exact linked core field, and uses JP (HL) for CCP resumption.

The ROM address inventory changes from 800 to 799 immutable code operands
(gateway 24, extensions 55). Dual shifted-layout discovery leaves no unresolved
targets or unexplained changed bytes; the independently regenerated relocation
and guarded execution tests remain required. Measured protected stack use is
24/32 system, 28/40 BDOS and 18/64 reconstruction loader. These are observed
margins, not proofs of all possible paths.

Full-TPA patterned loads from lookup users 0 and 7 pass repeated RET, JP 0 and
Function 0 returns from A0, B3 and B31 on cpmsim. The tests prepaint memory first;
oversized input never executes. A one-shot READ fault after the load reaches
C000h and overwrites the CCP prefix confirms Ctrl-C reconstruction restores
B31 after loading from B7. A0 fallback and program-selected user preservation
are separately exercised. The validation ledger records platform evidence and
remaining campaign scope.
