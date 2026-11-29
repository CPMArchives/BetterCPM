BetterCP/M 1.3 -- IMSAI Z80 / FIF platform package

Prepared additive platform release; publication is separate. No OS version bump.
Extract the complete archive. Python 3 is required. On macOS arm64 double-click
Run-IMSAI.command, or run python3 Run-IMSAI.py. The tested native simulator is
bundled; other hosts can build it offline with make and a C99 compiler.

First launch creates persistent writable Session disks:
 A System, B blank Work, C Utilities-1, D Utilities-2.
Normal launches preserve all four images. To mount Utilities-3 explicitly:
 python3 Run-IMSAI.py --d Utilities-3
Replaced working utility images are backed up in Session/Backups. A/B remain.

The real MPU-A ROM boots a Z80 with 64 KiB RAM, SIO-2 and four fixed 8-inch
FIF drives. Default maximum COM: exactly 57,344 bytes (56 KiB).
Runtime logical formats, skew/IDs, supported allocation/directory sizes,
physical assignments and persisted CONFIG remain supported. Geometry is
77x26x128, one FM side. No banking, 8080, graphics or physical-hardware claim.

Try DIR, STAT MEM, PATH C0: D0:, HELP PIP. BYE /Y exits. Basic HELP uses the
Choice (< > Q) prompt. Matching ANSI/ADM3A/VT52 personalities are optional;
unload them to reclaim their allocation. RDR:TTY is zero-parity serial input;
unassigned reader routes return Ctrl-Z. PUNCH is a documented sink.

Read IMSAI-INSTALLATION.md for CONFIG, native SYSGEN, formats and rebuilding.
Download the matching BetterCPM-1.3-IMSAI-Source.zip. SOURCE-IDENTITY.json,
IMSAI-RELEASE.json and SHA256SUMS-IMSAI-1.3.txt bind source, media and receipts.
All third-party notices and ZSM4 corresponding source/LINK permission travel
with this package. Do not separate those companions from redistributed media.
