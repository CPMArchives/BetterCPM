# Separate closed-file recovery from visibility during interrupted replacement

Subject: Family storage recovery on Standard 1.4.1 and Banked 1.1
Category: Engineering assurance and filesystem integrity
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026 · Owner-authorized AS-14 continuation, implementer-selected stages and checks

## Context

Clean shutdown can publish data and directory state that an interrupted application never completed. Replacing an old file through Delete and Make has a different exposure from creating a new one.

## Decision

Use independent sacrificial media for each stage and stop the running emulator after the guest reports the selected successful call. Separate pre-Close observations from the complete results required after Close. Recover each image with a new emulator process, verify visible data through BDOS and an independent raw decoder, and allocate a second file to check subsequent use.

Add targeted cpmsim stops after completed host writes during allocation, data transfer and multi-extent deletion. In a follow-up on interrupted copies, distinguish recorded blocks beyond EOF from readable data and leaks. Count those blocks in ownership checks, test random reads beyond EOF, and force exact block reuse after Delete with the remaining space filled. Preserve the original parser rejection and rerun outcomes.

## Alternatives

Clean shutdown can conceal pending data. A time-based kill can hit unrelated boot and console activity. Simulating arbitrary hardware damage introduces controller assumptions outside this baseline. First use named checkpoints so stock and BetterCP/M cases can be compared.

## Reason

The chosen checkpoints cover the first allocation, logical extent transitions, final Close and the interval during which replacement has already removed the previous file. Independent raw and guest views distinguish stale records from an unpublished prefix.

## Consequences

The results describe the tested emulators and precise interruption boundaries. Physical power loss and torn writes require separate evidence. All 234 primary cuts followed by fresh guest recovery showed the same visible record counts across the admitted configurations. Both BetterCP/M editions retained one additional allocated block in each of 56 unclosed write cases. Stock had none beyond the published length. All 312 tested random reads at and beyond EOF returned 01h. All 80 applicable delete and reuse checks reclaimed exactly the 800 formerly owned blocks. In six IBM cpmsim cases, an interruption during Delete left later extents after removal of the first. Open failed. A repeated exact-name Delete cleared the remaining entries and permitted verified recreation. This is a shared recovery hazard. Production changes and risk acceptance remain separate decisions.

## Evidence

Private Checkpoint 14 and the AS-14 replay package retain snapshot bytes, transcripts, stage assertions, local sector-write observations and harness corrections. Standard v1.4.1 and Banked banked-v1.1 release media, stock DRI core from z80pack 91fd28eb04e675c2127df88ed3f40675e15282e2, and RomWBW 3.6.0 RCZ80_std with the AS-13 host adapter. Each Banked TPA was exercised on native and FAT16 SD images. Host-write cuts were confined to cpmsim IBM images. No physical hardware or general power-loss guarantee evaluated. Submitted under EDR-0861 for central consolidation.
