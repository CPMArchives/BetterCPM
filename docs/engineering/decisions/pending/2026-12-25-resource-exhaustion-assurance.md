# Isolate directory and allocation exhaustion and compare recovery paths

Subject: Family-wide CP/M filesystem acceptance
Category: Engineering assurance and compatibility
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 25 December 2026 · Standard 1.4.1, Banked 1.1 and CP/M 2.2 reference · Owner-authorized AS-09 and reference replay; implementer-selected fixtures and controls
Related: EDR-0860

## Context

Directory-entry exhaustion and data-block exhaustion are separate limits that can fail at different points during file publication. A disk-full condition is not a physical transport error. An apparent failure to reuse a freed resource may instead come from BDOS cursor semantics when switching I/O modes.

## Decision

Independently construct and verify directory-full/data-free and allocation-full/directory-free sacrificial images with deterministic contents, including grouped extent boundaries and an isolated reclaim file. Exercise MAKE, sequential and random writes, existing-record overwrite, slack in an allocated block and a new physical extent. For denied operations record status and inspect resulting contents and allocation maps before and after clean restart; free exactly one relevant resource and retry through a fresh FCB. Run identical COMs and initial images on all three released profiles and three geometry-matched stock DRI profiles. Separate actual status and byte outcomes from the expectation of mixed-mode read-to-write recovery. Preserve failed expectations and use added non-full and write-to-write controls rather than relabeling failures or changing expected outcomes.

## Alternatives

Merely filling a disk and observing a utility error conflates directory and allocation limits and cannot detect collateral corruption. Comparing only return values or only logical file size cannot establish persistence or ownership. Requiring all unused directory slots or free blocks to be byte-identical would conflate permitted deletion residue with corruption. A retry without an independent non-full control would misattribute DRI's mixed-mode behavior to resource exhaustion.

## Reason

The independent baseline derives precise resource availability from the supported geometry and raw directory. Both exhausted and non-exhausted control paths are needed for causal attribution. Retain conventional CP/M return contracts and distinguish a documented limitation, introduced behavior and open defect hypotheses. Fresh FCB tests and raw ownership checks supplement guest readback.

## Consequences

The result qualifies representative ordinary exhaustion and reclaim on one CCS EXM=1 geometry, not every filesystem, media mapping, allocation policy or hardware. It establishes no transactional or power-loss guarantee and does not resolve allocation ownership following physical errors. Preserve exact status differences after denied random extent creation, including Standard's explicit Close FF, for investigation in issue 823; do not infer reachability of the separate unchecked internal Close from this observation. No new recovery policy or production code change authorized.

## Evidence

Engineering Assurance Checkpoint 05: 96 final cases, 66 applicable recovery attempts, 324 raw snapshots and clean shutdowns, five negative raw-oracle checks. All 48 BetterCP/M primary cases and 33 recovery attempts met expectations. Stock DRI passed 45 of 48 primary cases and 27 of 33 recovery attempts; the nine unsuccessful expectations were isolated to the same read-to-write boundary sequence (three non-full controls and six post-exhaustion retries). Conventional write-to-write controls passed including after either resource was reclaimed. All snapshots preserved unrelated entries, allocated data and reserved tracks; every cold pair was byte-identical. DRI retains an empty next extent on no-block failure, BetterCP/M does not. Status FF versus valid Close success on rejected random extent creation is a distinct compatibility observation, not a confirmed integrity defect. The full matrix and reproducible evidence are retained for independent review. No permanent ID assigned.
