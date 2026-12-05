# Storage audit evidence

Source identity and inspected-file hashes: [manifest.json](manifest.json).
Interpretation and exact commands: [audit](../../Storage-Correctness-Audit-2026-12-05.md).
Requirements and pending runtime cases: [shared contract](../../Storage-Correctness.md).

`altair/` and `cromemco/` contain fresh standalone physical-driver probe receipts
and exact console transcripts encoded as base64 JSON to preserve CR/LF bytes.
Each transcript includes its decoded-byte SHA-256. The probes use private
scratch images and independently compare whole images. They do not execute the
complete OS or its HOME entry, and do not certify physical hardware. Emulator
and assembler hashes are recorded in each result. Scratch images and binaries
are reproducible intermediates and are not added to the repository.

[bios-build.json](bios-build.json) records the rejected standalone BIOS build.
It is a blocker receipt, not a passing direct-call test. No new runtime results
are claimed for cpmsim, TRS-80 Models II/4, IMSAI, Kaypro or RomWBW in this audit.
Existing qualification evidence remains separate.
