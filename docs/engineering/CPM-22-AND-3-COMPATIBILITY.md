# CP/M 2.2 and CP/M 3 application compatibility

**Engineering investigation · 14 December 2026 · BetterCP/M branch 2.0 at 42e5ced0**

Functions 7 and 8 are the clear replacements in the original BDOS table.
They are insufficient to select CP/M 3 behavior. A single transient that
never calls either function distinguishes the two reference systems through
console, file, user and error behavior. A shared codebase remains practical.
Keep the memory model separate from the application interface and from the
on-disk directory format. This investigation changes no product designation,
version response or production code.

## Measured differences

Four pairs of boots on the same z80pack cpmsim produced identical results
within each system. The [test COM](evidence/cpm-bdos-comparison/compare.mac)
has no version-dependent branches. It runs from B, a freshly constructed
IBM 3740 disk containing the program in directory slot 0 and a one-record
user 0 SYS file in slot 1. The host verifies both complete disks after each
run. Values in the following table apply to these images. The source and
image hashes are in the [results](evidence/cpm-bdos-comparison/results.json).

| CALL 5 experiment | CP/M 2.2 | Banked CP/M 3 reporting 3.1 |
| --- | --- | --- |
| 12, version in HL | 0022h | 0031h |
| 6 with E=FEh and Z pending, then FFh | A=00h, then Z | A=FFh, then Z |
| 110, query delimiter, then set it to ! and print A!B$ with 9 | 00h, printed A!B | 24h, printed A |
| 15, open user 0 SYS file from user 1 | FFh, failed | 00h, opened with F8 set |
| 15, open the same file from user 0 | 01h, slot 1 | 00h, success |
| 32, set user 17 then query before any file access | 17 decimal | 1 decimal |
| 33, read record 65,536 of the one-record file | 06h, beyond range | 04h, extent absent |
| 46, request free space on B | Three DMA sentinel bytes unchanged | 78h 07h 00h, 1,912 free records |
| 75, unassigned selector, HL | 0000h | 00FFh |
| 11 with K pending, then 1 | 01h, then K | 01h, then K |

Two observations warrant separate regression tests. The 2.2 manual describes
FFh for ready on 11 and modulo 16 for user selection. This 2.2 image returned
01h and retained user 17. The CP/M 3 guide describes FFFFh for an unsupported
low selector. This image returned 00FFh for 75. Keep the manual and image
expectations separate. The test establishes the register result for 6/FEh,
not what every 2.2 terminal does with a non-ASCII output byte.

## Existing function numbers

Numbers are decimal. This is a compatibility map for 8080/Z80 programs,
not a claim that every path has been tested. See the 2.2 manual §5 and the
CP/M 3 Programmer's Guide §§2–3, especially the individual function entries.

| Functions | What must be reviewed for CP/M 3 |
| --- | --- |
| 0 | Preserve warm termination, including program results, chaining and cleanup coordinated with the CCP. |
| 1–5, 9–11 | Console modes affect control characters, echo, tab expansion and status. Reader/punch become logical auxiliary streams. Function 9 uses the delimiter set by 110. Function 10 accepts DE=0 for prefilled input at DMA. The banked editor adds recall and editing. |
| 6 | In 2.2 only FFh requests input/status and other values take the output path. CP/M 3 assigns FEh to polling and FDh to blocking input. FFh still polls and consumes available input. |
| 7–8 | The original get/set IOBYTE pair becomes auxiliary input/output readiness. The selected device must supply meaningful status. |
| 12 | An application may choose an entirely different execution path after seeing 31h. Preserve 22h for the native profile until the advertised contract has passed. |
| 13–14, 24–26, 28–29, 37 | Retain drive selection, reset, login, protection and DMA semantics. Test error modes, media changes and per-program defaults, including resets. |
| 15–16, 22 | Successful Open, Close and Make return zero in the 3 guide. A 2.2 client can see the directory slot. Open can fall back to a user 0 SYS file with writes prohibited. Include partial close, interface attributes and the CR=FFh byte-count query. |
| 17–19, 23, 30 | Search still reports slots. Account for metadata, wildcard handling, passwords, the archive bit cleared on writes and the last-record byte count in directory byte 13. Test update and error returns independently of Search. |
| 20–21, 33–36, 40 | Multi-record I/O and error mode change transfers and results. Random addresses extend from 0–65,535 to 0–262,143 in 128-byte units. Check size at the exclusive upper endpoint, sparse files, zero fill and extent rollover. A wider address range alone does not provide a larger disk. |
| 27, 31 | Address-returning functions need an explicit visibility policy. CP/M 3 permits an allocation vector in a different bank and provides 46 for free space. Preserve direct access promised to existing BetterCP/M callers. |
| 32 | CP/M 3 specifies users 0–15. BetterCP/M deliberately supports 0–31. The application view and the interpretation of a disk must be chosen separately. |
| 38–39 | These MP/M compatibility entries return zero on CP/M 3. They do not provide multi-user drive arbitration. |

## Additional BDOS entries

Appendix E of the April 1983 Programmer's Guide lists **28 selectors above
40**. Several are compatibility stubs or depend on an installed component.
Counting selectors overstates the number of independent implementations.

| Selectors | Contract and dependencies |
| --- | --- |
| 41–43 | MP/M compatibility. Test-and-write fails, lock and unlock acknowledge without enforcing record locks. |
| 44–46 | Transfer count of 1–128 records, error policy and free space via DMA. At 128 records the caller span is 16 KiB. Validate the full span before the first write and test partial completion. |
| 47–48 | Chain to another command and flush buffered media. Coordinate termination, pending writes and the CCP. |
| 49–50 | Access fields of the 100-byte System Control Block and invoke BIOS functions through a register parameter block. Provide consistent state, access rules and valid pointers. |
| 59–60 | Overlay loading and RSX requests use the CP/M 3 loader, headers and parameter formats. A native BetterCP/M service lookup does not implement these interfaces. |
| 98–99 | Recover temporary allocations and truncate files. Check the warm path and ownership rules against our early publication of allocated blocks. |
| 100–103, 106 | Directory labels, timestamp/password metadata, extended FCBs and default password. Non-banked CP/M 3 delegates 100 to DIRLBL.RSX, lacks file passwords, returns failure for 103 and ignores 106. |
| 104–105, 107 | Time setting, retrieval and serial identity. Qualify the existing T104C3 clock adapter, including provider absence. Its T104Z8 sibling expects a different buffer layout on the same numbers. |
| 108–112 | Program result, console mode, delimiter, counted console output and counted list output. Define initialization and inheritance at program boundaries. |
| 152 | Filename parsing into an FCB, including delimiters and error results. |

The 28 entries are the published summary's scope. Undocumented utilities,
vendor extensions, particular patches and exact binary compatibility with
every CP/M Plus release are outside this count.

## The disk-format collision

In native BetterCP/M, directory byte 0 values 10h–1Fh are ordinary user
areas 16–31. CP/M 3 uses 16 plus the owning user number to identify an
extended FCB (XFCB) for password metadata. For example, 11h can identify
a user 17 file or a user 1 XFCB. The two meanings cannot be inferred from
that byte alone. Timestamp records (SFCBs, 21h) also occupy every fourth
slot on a prepared directory. See Programmer's Guide §§2.3.5–2.3.7.

In [unified.mac](../../src/bdos/unified.mac), UB_USER masks to five bits.
UB_IUSED and UB_IALIVE accept values below 32. UB_ALLOGIN then examines
the allocation area of those entries. Feeding XFCB bytes to that path
could produce fictitious allocations or a failed login. Conversely,
hiding upper users and rebuilding the allocation map without their blocks
could allow live blocks to be reused. These are source-level risks. The
probe never wrote a password disk or attempted to reproduce corruption.

**Recommendation.** Retain the native 32-user interpretation on existing
BetterCP/M disks. Choose a CP/M 3 directory interpretation separately for
explicitly identified media, checking label flags and metadata consistency.
When interpretation is ambiguous, withhold writes until resolved. A program
switch must never reinterpret mounted media. Test with synthetic user 17
and XFCB fixtures, compare independently computed allocation vectors and
verify that no unrelated block changes. Do this before enabling metadata
writes or claiming CP/M 3 media compatibility.

## Consequences for the current work

- **Shared code.** Keep the filesystem engine and platform interfaces shared.
  Select application behavior at a CCP launch boundary. An RSX can implement
  individual services. Calls that affect subsequent operations need shared
  state and tests across the loader, BDOS and warm return.
- **CCP.** CP/M 3 defines the launching drive at 0050h and command password
  fields at 0051h–0056h. The IMSAI-specific foreign-hook code in
  [pds-worker.mac](../../src/system/pds-worker.mac) and
  [ccp.mac](../../src/ccp/ccp.mac) uses 0050h–0057h. Relocate or isolate
  that state before publishing CP/M 3 fields. Preserve the full native
  user across warm entry even when a transient sees only four user bits.
  Test default FCBs, tail, DMA, search path, SUBMIT and return code.
- **BDOS.** UB_DCIO distinguishes only FFh, UB_PRINT uses a fixed dollar
  delimiter, UB_READLN dereferences the supplied buffer, and UB_RDECODE
  rejects nonzero R2. Passing DE=0 straight to UB_READLN would write into
  page zero. BATCHIO intercepts 10 and 26, so it must agree with the
  selected buffer convention. Audit the native 176–183 and 200–201 routes
  before changing unsupported-call behavior.
- **BIOS and extensions.** The standard BIOS vector expands from 17 to 33
  entries, with device, time, disk and bank services. CP/M 3 directs
  applications to 50 for operations beyond the supported console/list
  vector calls. Full BIOS replacement, CP/M 3 RSX binaries, command syntax
  and Digital Research utility compatibility each need distinct evidence.
  Application compatibility does not require copying DRI's boot image design.
- **Memory.** The 1.x link left seven padding bytes before protected command
  data. The [banked 62 KiB trial](2.0-BANKED-FILES.md) left 336 bytes
  in common. Neither figure measures a CP/M 3 implementation. Derive SCB
  fields from existing state where possible and account for every address
  that must remain caller-visible before budgeting more common space.

The next launch trial can preserve native behavior and add checks for
page-zero ownership and per-program state. Keep the 2.2 baseline and make
the 3.1 profile earn its version response through differential tests.
No separate source branch is implied by these findings.

## Reproduction and sources

Use a z80pack cpmsim directory containing the simulator and the two
original disks in disks/library. The [runner](../../tools/check_cpm_bdos.py)
requires a POSIX pseudo-terminal and Udo Munk's z80asm. It disables
PROFILE.SUB on the disposable A copy so the startup RSXs and terminal
probe cannot alter input. It injects two keys and uses simulator ports for
diagnostics and halt. Only CALL 5 performs the services under comparison.
No Digital Research disk or executable is distributed with this test.

```sh
python3 -B tools/check_cpm_bdos.py "$CPMSIM_DIR" > /tmp/bdos-comparison.json
cmp /tmp/bdos-comparison.json docs/engineering/evidence/cpm-bdos-comparison/results.json
```

- Digital Research, CP/M Operating System Manual, third edition,
  [§5, CP/M 2 System Interface](https://ftpmirror.infania.net/sites/www.gaby.de/cpm/manuals/archive/cpm22htm/ch5.htm)
  and [§6, CP/M Alteration](https://ftpmirror.infania.net/sites/www.gaby.de/cpm/manuals/archive/cpm22htm/ch6.htm).
- Digital Research, [CP/M 3 Programmer's Guide](https://deramp.com/downloads/digital_research/Manuals/CPM3/CPM3_Programmers_Guide_Apr83.pdf),
  April 1983, §§1.6, 2.1–2.4, 3, appendices A and E. See pp. 2-18–2-24
  for directory conventions and 2-35–2-38 for page zero.
- Digital Research, [CP/M Plus System Guide](https://bitsavers.computerhistory.org/pdf/digitalResearch/cpm_plus/CPM_Plus_System_Guide_Jan83.pdf),
  January 1983, §§1.3–1.5 and 3 for memory profiles, BIOS and disk structures.
- BetterCP/M, [clock adapter qualification](207%20Optional%20104-105%20Clock%20Frontends.md)
  and [native compatibility audit](COMPATIBILITY-2026-09-08.md).
