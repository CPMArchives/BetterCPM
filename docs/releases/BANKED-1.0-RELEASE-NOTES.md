# BetterCP/M Banked 1.0 release notes

cpmsim reference system · 19 December 2026

The 1.0 release scope is the supplied three-bank cpmsim system on macOS.
All eight profiles provide 63,488 bytes of TPA. Other hardware and
Standard system disks are outside this qualification.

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

Treat the disk parameter block returned by Function 31 as a read-only
snapshot. Copy the 15 bytes if you need to retain them across queries
or drive selections. Edits through the returned pointer do not change
disk geometry.

BDOS calls the private bank 0 BIOS. A program that patches public BIOS
jumps can miss BDOS disk operations. Do not depend on those hooks to
monitor, filter or redirect file access. Utilities that use direct BIOS
transfers must set up the entire transfer as described above.

Six required independent BIOSTEST cases remain failed on both splits.
0433 expects persistent edits. The other five (0449, 0453, 0454, 0456
and 0458) use public hooks to observe disk operations. The Bank 0
checks verified positioning, track offsets, translation, DMA and write
types on the reference disks. The absent-drive case passed.
See the [private BIOS qualification](../engineering/2.0-STAGE-7.md#private-bios-qualification-after-rc2).
