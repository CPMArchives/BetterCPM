# BetterCP/M (Standard) 1.4.1

**Data integrity update · 18 December 2026**

Install the matching 1.4.1 **System and Utilities** together for cpmsim,
TRS-80 Model 4 or 64 KiB Model II. Back up your images first. Boot from
a fresh writable copy and check VER for 1.4.1. Keep the original images
until you have verified your data. Do not mix 1.4 and 1.4.1 system files,
loaders, overlays or BATCHIO.RSX. In particular, XSUB could not load the
old service on the updated cpmsim and Model II disks.

## What changed

On formats where one directory entry covers several logical extents,
rewriting an earlier part of a file could make later records in that
entry unreadable. The file could still report its original size.
BDOS 1.11 now saves the allocation map without shortening the later
extent. The BDOS interface is unchanged. ECHO and REM remain on the
separate 1.5 development line.

The published 1.4 cpmsim disk and the 1.5 development snapshot both
reproduced the fault on a CCS disk with EXM 01h. After writing records
129, 127 and 128 in that order, a 257-record file returned premature
EOF at record 255. Records 129 through 255 were hidden. With 1.4.1 all
257 records matched the expected data after a cold start and record
257 returned EOF. The only change in the two test images was the
first directory entry’s record count. Earlier releases and separate
platform downloads have not been tested for this defect.

## If a file may already be affected

Stop writing to the original disk and preserve a full disk image before
trying to recover anything. Compare a copy against a known-good backup
or independently verified record data. A size check alone cannot confirm
that all records are readable. Restore verified data to fresh media.

This update prevents the faulty close. It does not repair existing
directory entries. The payload survived in the controlled test, but that
does not establish recoverability on another disk. Never set every short
record count to 128. Short extents can be valid.

## Test coverage

All nine Standard targets built. The release covers three System disks
and their matching Utilities pairs. Installation, cold boot and Utilities
checks used cpmsim and a Z80 core with simulated TRS-80 disk and console I/O.
The macOS desktop emulator and physical hardware were not requalified
for this patch. The four manuals describe the 1.4 feature set. Follow this
advisory for 1.4.1 installation and recovery.
