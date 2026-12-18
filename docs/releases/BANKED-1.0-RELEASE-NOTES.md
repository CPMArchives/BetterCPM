# BetterCP/M Banked 1.0 release notes

RC2 · cpmsim reference system · internal evaluation · release held

## RC2 disk safety correction

Retire the RC1 disk sets. A program could select E through BDOS and
then write to A through a direct BIOS call using stale settings.
RC2 returns status 1 for a direct READ or WRITE with incomplete setup.
No disk transfer occurs. After a BDOS disk operation, select the drive
through BIOS SELDSK, confirm a nonzero DPH and set track, sector and
DMA before transferring. HOME supplies track zero. Ordinary BIOS retries
with an intact address remain supported. Use disposable media for testing.

## CP/M 2.2 compatibility

### BDOS Function 13 (Reset Disk System)

On the reference system, a successful reset returns 00h in A and L.
Stock CP/M 2.2 returned FFh when the current user had a file whose name
began with a dollar sign on drive A. That included `$$$.SUB` and unrelated
files such as `$MARK.DAT`.

A replacement command processor that treats a zero result as proof that
no batch job is pending may skip a job. Check the intended queue file
directly. The supplied Banked SUBMIT uses drive B. Its next command ran
after a reset on all eight reference profiles.

See the [stock comparison and results](../engineering/2.0-STAGE-7.md#function-13-and-dollar-prefixed-files).

### Public disk tables and BIOS hooks

Function 31 refreshes a public copy of the disk parameter block. Edits
made through the returned pointer can disappear on the next query.
BDOS uses private disk calls, so utilities intercepting the public BIOS
jump table may miss disk activity. Six required BIOSTEST cases failed on
both MMU splits. The absent-drive case passed on both splits with P unassigned. See the
[controlled results](../engineering/2.0-STAGE-7.md#rc2-storage-qualification).
