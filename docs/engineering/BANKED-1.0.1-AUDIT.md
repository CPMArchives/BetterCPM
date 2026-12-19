# Banked 1.0.1 utility audit and qualification

The comparison set contains 48 distinct COM names from the published Standard 1.4.1 cpmsim system and two companion images. The build verifies their source ZIP digests and rejects an inventory mismatch. The candidate ships 47 guest names and an offline system installer. See the [kit guide](../releases/BANKED-1.0.1.md) for drive locations. This is a functional sample of every utility. No claim of complete option, hardware or failure coverage is implied.

| Commands | Implementation and guest evidence |
|---|---|
| CONFIG, DIR, NDR, PATH, RSX, STAT, SUBMIT, XSUB | Banked clients. Verify the active and installed maps, invalid B reassignment, directory listing, loaded names, default path, NDR resident identity, physical RAM totals, disk characteristics, log and two scripted input lines. STAT is now reachable outside user 31. |
| PIP, COPY, REN, TYPE, ERA | Rebuilt selector paths for 16 drives. Exercise explicit H0 and P0, verified copy, rename, text display and confirmation before erasing. |
| NOAH, HELP | Matching rebuilt overlay and reader. Create and test an LBR on H from F0, read PIP and CONFIG help from H0 via F0. |
| CR, UNCR, SQ, USQ, LZH, UNLZH, COMPARE | Released executables. Three round trips across I through N, COMPARE and host byte checks. |
| CRCKSUM, MD5SUM, SEARCH, DUMP, PATCH | Released executables. Check report, known digest, case-insensitive match, initial bytes and full patched output. |
| ED, TED | ED reads and abandons. TED uses a private ANSI rendering adapter. Open, display, edit, replace, exit and verify saved content via TYPE. Physical terminal behavior remains open. |
| ZSM4, LINK, DLINK, DSYM, DASM, DDT | Assemble and run a tiny program. Capture a second link with a fresh output name, import its report, inspect executable bytes and dump a data file. Keep the pinned LINK at B0. |
| FDB | Open the 108-format Standard catalogue and exit. No approval for applying Standard active-drive bindings. |
| DUP | New logical BIOS client. Read C and D, reject different formats and B destination, cancel, copy H to I and format I. Compare full images after each operation. |
| R, W, BYE | Host file round trip in temporary working directory and normal simulator halt. |
| VER, TIME | Report Banked release and read local RTC80. Check host date, provider and SET refusal. TIME preserves the Gregorian year through decimal printing. Check the shared Standard implementation separately. |
| ADMTST, ANSITST, VT52TST | Direct terminal output probes. Only the output label is asserted. No visual or TCAP certification. |
| MOUNT | Read-only logical mapping. Check upper slice and reject live eject. Standard physical slot A holds the Banked boot store. |
| CPX | Report the fixed command profile and TPA. Reject load and unload. Standard Function 176 would interpret an unsupported zero response as success. |
| SYSGEN | Host export and install of all sixteen images plus map. Restore matched byte for byte. Existing destination and modified drive P were rejected. Standard guest system tracks are incompatible. |

## Reproduction

Use the four archives in tools/pack_banked_utilities.py, Python 3, the project's z80asm, cpmtools and the simulator built by the kit launcher. Choose fresh paths.

    python3 -B tools/pack_banked_utilities.py "$downloads" "$kit"
    python3 -B tools/check_banked_utilities.py "$kit" "$simulator"
    python3 -B tools/check_banked_rc2_guard.py --images "$kit/factory" --simulator "$simulator"
    python3 -B tools/check_banked_rc1.py --images "$kit/factory" --simulator "$simulator"

The [96-step run](evidence/banked-1.0.1/utilities.json) includes startup and interactive exchanges. It ran on eight profiles and repeated with the simulator compiled from the extracted archive. Profile receipts cover factory media. The script digest covers the step sequence. Output is checked at runtime, including the variable clock date. The [BIOS guard](evidence/banked-1.0.1/guard.json) checks nine stale contexts twice per profile. The [media replay](evidence/banked-1.0.1/media.json) tests replacement and grouped extent closure on disposable copies. These are focused checks. The complete independent compatibility suite and terminal-personality matrix remain separate.
