# Qualify representative workflows with unchanged legacy application binaries and native utilities

Subject: Standard 1.4.1 and Banked 1.1 utility compatibility and persistent storage
Category: Engineering assurance and application compatibility
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026 · Owner-authorized AS-13 continuation; implementer-selected common application corpus, geometry coverage and independent evidence checks

## Context

Earlier assurance exercised individual BDOS calls and media boundaries. Successful API probes do not necessarily establish compatibility of a multi-command application workflow, especially where a utility spans logical extents or publishes edited output and backup files. Native utilities can differ in implementation between editions; a useful comparison controls the legacy application binaries as well as the target media geometry.

## Decision

Use unchanged legacy Digital Research PIP, ED, ASM and LOAD from the pinned stock CP/M 2.2 disk, as well as the released native PIP and native rename/delete commands; explicitly distinguish the applications from the operating-system comparator. On each admitted profile perform a verified 257-record replacement of an existing seven-record destination, a separate native PIP [OV] copy, rename and delete, edit a 132-record text file and check the original backup, assemble a 139-record source, decode Intel HEX independently, load the executable, run it and repeat guest verification after a clean restart. Check the complete active filesystem, allocation ownership, unaffected files and reserved bytes independently. Include Standard's four admitted cpmsim geometries, both Banked profiles' three admitted cpmsim geometries, all twelve original DRI reference combinations, and both Banked RomWBW profiles on native standalone HD512 and fragmented FAT16 SD images. Keep Banked DRI988 unadmitted rather than treating it as a pass. Check the outer FAT container and non-target IDE regions separately. Keep failures and harness corrections visible.

## Alternatives

Synthetic direct BDOS calls alone have already been used but bypass actual legacy utility workflows. Native-only applications conflate utility versions and OS behavior; stock-only tools miss the native PIP and everyday CCP path. Expanding immediately to all utility switches, file managers and platform variants would dilute reproducibility and is deferred; this representative sample is not exhaustive utility certification. Native ED is not exercised here. Do not infer physical controller or interruption recovery from a clean restart.

## Reason

The common unchanged applications control one source of variation while the native path establishes practical everyday behavior. Files larger than 128 records make extent transitions meaningful. Independent seed, raw filesystem and exact Intel HEX/object checks catch apparent success with incorrect bytes or stale allocation ownership. The same executable and exact raw images are checked independently after restart. The RomWBW sample follows AS-12's verified baseline and extends application-level coverage without claiming qualification of all previously tested media variants.

## Consequences

All 26 final groups passed: four Standard, six Banked cpmsim, twelve stock comparator and four Banked RomWBW. All after/cold CP/M snapshots matched byte for byte; the two fragmented FAT16 containers preserved every byte outside the target CP/M image. Five deliberately corrupted results were rejected on replay. No new introduced defect established on this sample. Final results and evidence are retained in Checkpoint 13 and its private companion archive. Earlier supported-path findings and exclusions remain in the defect register; no production patch or release change is authorized by the test selection. Pilot errors due to missing host helper path, interactive erase confirmation and an incorrect ED insertion-position expectation were corrected before the counted runs. These errors are not classified as product faults. Larger application breadth, native ED and other utility versions, all untested switches, hardware and interruption/recovery remain separate work. Test results are an experimental qualification observation, not independent assessment or acceptance of existing defects.

## Evidence

Frozen Standard 1.4.1 and Banked 1.1 release bundles match the prior assurance inventory. Banked release commit https://github.com/CPMArchives/BetterCPM-Banked/tree/77b757ac574e30402049f25d9dee9be3be002607 . Stock CP/M reference core and utilities from z80pack 91fd28eb04e675c2127df88ed3f40675e15282e2; all twelve geometry-adapted stock factory disk hashes match prior assurance. RomWBW 3.6.0 RCZ80_std and EmulatorKit b145b9003d94af73f92cca7f73c0ab1c6be6951d. Private AS-13 evidence includes the actual before/after/cold raw snapshots, independently checked expected files, guest transcripts, build and provenance receipts, source, replay and corrupt-data controls. Pending central consolidation under EDR-0861; no permanent ID assigned.
