# Recovering from a Bad Sector prompt

This guide applies to builds with the revised BDOS recovery handler. Check the choices on your screen. Older releases may allow Ignore on writes. **Never use Ignore or Return to dismiss a failed write.**

## R/A - Bad Sector

A disk write or directory transfer failed. The program is waiting inside BDOS.

- **R** retries the same operation. Use this only with the original medium still in place. If you can correct a temporary problem without changing the medium, do that first.
- **A** or **Ctrl-C** abandons the operation and warm boots. Unsaved application changes can be lost. Earlier writes may already have reached the disk.
- **I**, **Return** and other unrecognized keys repeat the prompt. Automated jobs that send Return can stall.

A failed directory read also gives this prompt. Continuing with an unreadable directory could damage other files. A write may require the BIOS to read a larger physical sector before replacing one record. If that operation reports a write error, the same rule applies.

## I/R/A - Bad Sector

An ordinary file-data read failed. Retry and Abort work as above. **I** or **Return** continues with unverified data. Use this only for deliberate salvage on a copy. The program may see stale bytes and cannot tell which records were ignored. Keep salvaged output separate from the original.

## After an abort

Stop using the affected medium for new writes. Preserve the entire image or disk before attempting repair. Keep temporary files and backups. Check file lengths, contents and allocation ownership on a separate copy. Confirm the expected version after reopening. A successful boot alone cannot establish that an interrupted update completed.

The handler can respond only to errors reported by the BIOS. It cannot recover lost power, roll back earlier writes, or detect a device that acknowledges data it never stored.
