# Require explicit media handoff and fresh file state

Subject: BetterCP/M Standard storage assurance, AS-12 through AS-14
Category: Media identity and recovery
History: Proposed
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026 · Implementer documentation and regression work under the corrective campaign. No new device interface or acceptance of residual risk.

## Context

CPMArchives/BetterCPM#827 tracks an unsupported change behind a live device. Changing ABC.DAT to ABB.DAT while moving its first block from 3 to 4 leaves the directory sum unchanged. An open using a fresh file control block can read the new file while the allocator still treats its block as free. The controlled no-reset case reproduced duplicate allocation and overwrite on disposable CCS copies with Standard and both Banked profiles.

## Decision

Document the existing operating procedure and keep the reset cases as a regression. Close files and use the device's supported media-change procedure. For a supported change use a whole disk-system reset or select a different drive, reset the affected drives, and reselect the target. Recreate file control blocks. Keep external modification of mounted media unsupported. On unexpected change stop writing and preserve a copy for recovery.

## Alternatives

Checking a directory listing or the current checksum misses the reproduced case. A stronger checksum still misses data-only changes and would add work on each validation. Rebuilding allocation on every write costs a directory scan and leaves outstanding file state unresolved. A provider generation counter can distinguish announced replacements cheaply, but only if the provider observes each change and invalidates aliases and cached state before further I/O. Defer new interfaces pending a provider contract and measurements of memory use and latency. No compatibility or TPA change is required for the documented procedure.

## Reason

The supported handoff can be tested now. No general notification mechanism was demonstrated for physical disks, writable host files and firmware slices. A successful reset does not recover an already overwritten block.

## Consequences

The operator must coordinate external writers. File close cannot guarantee a physical flush on every device. Interrupted replacements can leave partial files. Preserve working and backup copies until verified. Reconsider device notification when a provider can demonstrate a supported replacement that escapes the existing handoff or when live exchange becomes a requirement.

## Evidence

Run tools/test_media_relogin.py with the cpmsim executable and matching boot disk. Add --banked for Banked. The disposable fixture checks Function 13 and Function 37 with mask 0002h after selecting A. Each uses a fresh FCB, creates AFTER.DAT with Function 22, writes with Function 40 and closes with Function 16. It compares the complete image, including the guard file and block zero fill, then cold reads all three data files.

Standard 1.4.1 and the local combined cpmsim candidate passed both reset sequences. The combined storage builds used #828, #829, #830, #831 and #832 as candidate sources. Standard exercised IBM, CCS, MM800 and DRI988.

Shared totals across both editions, counted once. Combined cpmsim builds passed 90 interruption cases, six additional data or allocation cuts and three partial multi-extent Delete recoveries. RomWBW added eight interruption and Close controls on native HD512 and SD0 FAT16. Across cpmsim and RomWBW all 132 random reads at or beyond the sampled EOF returned 01h. All 44 forced reuse trials recovered the exact 384 blocks in aggregate. Ten cpmsim and four RomWBW utility workflows passed cold verification. Replays used private build scaffolding and the AS-12, AS-13 and AS-14 fixtures. Only the media reset probe is included here. Hardware, torn writes, independent build reproduction and release signoff remain open.
