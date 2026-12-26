# Deliberate CP/M 2.2 departure — retrying a write after deletion

**BetterCP/M Standard and Banked deliberately refuse a retry that stock CP/M 2.2 accepted.** This prevents a stale file control block (FCB) from recreating part of a deleted file during a random extent switch. This note describes the corrective development builds.

## What changes

Suppose a program writes one record, deletes the file through another FCB, then uses the original FCB to write random record 512. BDOS must close the dirty extent before it can switch to the requested one. The directory entry it needs has disappeared.

| Operation in the CCS test | Stock CP/M 2.2 | Corrected BetterCP/M |
|---|---|---|
| First random write | 03h | 03h |
| Repeat the write through the same stale FCB | 00h | 03h |
| Directory after explicit Close | Extent 4 exists without the earlier extents | File stays deleted |

The first result restores the documented status for failure to close the current extent. **The deliberate departure is the retry.** BetterCP/M preserves the dirty state and cursor. While the original entry is missing, another attempt to switch extents fails before the target extent can be created. Earlier BetterCP/M builds also refused the retry but returned the less specific FFh.

## What applications should do

Treat 03h from random read (33), random write (34) or random write with zero fill (40) as a failed operation. Discard the stale FCB and check the file by name with a fresh FCB. If deletion was intentional, leave it deleted. If the file must be recreated, do so explicitly from a known good copy.

Do not assume this check detects all stale handles. It covers a dirty extent switch with a missing entry. A write within the old extent or reuse of the same filename requires separate consideration. A failed explicit Close or sequential rollover in this scenario still returns FFh.

## Evidence

The stock comparison used three Digital Research CP/M 2.2 BDOS reference configurations on disposable CCS images. Both write functions recreated an isolated later extent in all six stock retry trials. The corrected Standard and Banked 62K and 63K cpmsim trials left the disk unchanged after deletion. The regression in [test_random_status.py](../../tools/test_random_status.py) checks the result of each attempt, the cursor and the disk image.

See the [family investigation](https://github.com/CPMArchives/BetterCPM/issues/823) and the [CP/M 2.2 Operating System Reference Guide](https://bitsavers.org/pdf/xerox/820-II/9R80448_820-II_CPM_2.2_Reference_Jun82.pdf#page=170), Functions 33 and 34.
