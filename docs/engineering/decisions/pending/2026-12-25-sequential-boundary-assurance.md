# Qualify sequential file creation and overwrite across physical geometry and extent rollover

Subject: Family-wide filesystem acceptance
Category: Engineering assurance and compatibility
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1 and stock CP/M 2.2 reference · Implementer-selected extension to approved assurance plan and continuing stock comparator
Related: EDR-0860

## Context

Sequential-file confidence on one CCS-format disk does not establish correct byte/word allocation encoding, physical blocking, grouped logical-to-physical extents, or EX-to-S2 rollover. A raw difference in a directory flag is not automatically a functional incompatibility, but should not be discarded without investigation.

## Decision

Extend AS-02/03 to released IBM MMF029 (1 KiB blocks, EXM0), CCS MMF017 (2 KiB, EXM1), MM800 MMI008 (2 KiB, EXM0 and 16-bit block numbers), and DRI988 MMF030 (4 KiB, EXM3) where configuration is actually admitted. Independently seed dense files, create exact endpoint files and overwrite before/at/across block and extent boundaries, including 4095/4096/4097 records and fresh EX31 overwrite through S2 carry. Test overlapping extension and full fresh-FCB byte/EOF readback, preserve all unrelated allocated data and raw records outside target/directory allocations, and recheck after cold restart. Require actual word block numbers above 255 in large MM800 cases. Adapt prior independent reference CBIOS geometry and direct/deblocked physical transfer only, with original DRI CCP/BDOS bytes unchanged, geometry-appropriate enabled/disabled CKS and retry profiles. Verify the assembled translation table byte-for-byte to preclude silent assembler truncation. Reject unadmitted release configurations rather than bypassing format binding.

## Alternatives

Testing only CCS misses EXM0, EXM3, 1/4 KiB blocks and the 16-bit allocation path. A nominally large disk does not prove allocation entries above 255 were used. Equal file size is not proof of correct untouched prefix/suffix or EOF. Byte-identical image layouts are strong additional evidence but need not be stipulated as the only acceptable outcome. An actual on-disk divergence requires isolation, reciprocal cross-reads and explicit remaining mutation-compatibility scope, not automatic normalization.

## Reason

Independent guest and raw-media oracles isolate cursor, extent, allocation ownership and deblocking errors. Different geometries control for those mechanisms without attributing stock behavior to BetterCP/M. At a physical extent exact endpoint the observed trailing entry flag differs in S2 high bit, with identical low extent number, data and block ownership. Test actual emitted images on the other implementation. Carry the precise observation to AS-05/06 for cross-implementation append and update; do not claim a functional defect or prescribe clearing the flag based on this evidence.

## Consequences

224 executed cases pass. Both Banked profiles reject DRI988 format binding, so 28 additional combinations are NOT RUN. Scope is admitted cpmsim media, ordinary dense files in user 0 and clean restarts; no hardware, sparse-file or interrupted-write qualification. A stock-reference harness translation table was silently truncated on DRI988, detected at baseline before modification; the table was split and a compiled-byte assertion added. All other reference boot hashes are unchanged; excluded failed harness diagnostics retained. No production changes or permanent ID.

## Evidence

Engineering Assurance Checkpoint 07: 224/224 primary cases, 448 clean primary shutdowns, 448 independently recomputed raw snapshots, 616 changed target files, all 270 same-size overwrite maps unchanged, 30 MM800 cases with actual allocation numbers above 255, 40 cases with S2 low bits nonzero. Eight oracle negative tests rejected. Final raw media byte-identical across profiles in 34/42 geometry/scenario groups. In the remaining eight, the only difference is S2 byte 14 of an empty trailing directory entry (BetterCP/M 80h, stock 00h). All 44 reciprocal full-data/EOF read controls passed and left the volumes byte-identical. Continue investigation of mutation interoperability, not a demonstrated functional defect. Original unchanged DRI CCP/BDOS SHA-256 37466378becdd8dc931cb3a42c336c0fc436722f1b82d9ca1016ac7fd448d25c. Retain pre-execution plan, fixture and final snapshots, guest logs, source/BIOS diffs, forensic differences and verification; no self-assessment or permanent EDR number.
