# BetterCP/M Standard 1.4.2 maintenance candidate

For patched cpmsim, TRS-80 Model 4 and 64 KiB Model II. Publication is pending.

## Before upgrading

Save a verified copy of the complete old system and data media. Install on a fresh copy, using the matching System and Utilities sets. Never mix BATCHIO.RSX across builds. Check VER and STAT MEM after cold boot. Verify personal files independently before retiring the old copy. These changes do not repair prior damage.

## Deliberate departures from actual CP/M 2.2

- A retry through a stale FCB after deletion can recreate an orphan extent on historical systems. BetterCP/M keeps rejecting the operation with 03h while the original entry is missing. Discard the FCB. See the [worked example](../user/CPM22-STALE-FCB.md).
- A failed write or directory transfer offers Retry or Abort. Ignore and Return repeat the prompt. An unattended job that sends Return may wait indefinitely. An ordinary data read still supports Ignore for salvage. See [recovery steps](../user/DISK-ERROR-RECOVERY.md).

## Other corrections

Function 33 distinguishes a missing extent, an unmapped record and the end of the addressable range. Exact-name Delete and Rename honor the File R/O diagnostic. Failed XSUB activation cancels the submitted job. Ctrl-C pending at submitted-command acquisition is handled separately from editing inside an application.

Reset and reselect a changed drive before opening files. The OS cannot reliably detect an unannounced media swap. A successful retry cannot reverse earlier physical writes.

## Build and evidence

Use the [source guide](../SOURCE-BUILD.md) and matching utilities. The 1.4.1 assembler identity comparison explains historical image differences. It does not establish reproduction on the original build host. Qualification uses emulators and simulated sector and console I/O. Hardware and desktop launch behavior are separate claims.
