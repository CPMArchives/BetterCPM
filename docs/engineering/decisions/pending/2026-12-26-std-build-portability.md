# Use the documented assembler and temporary directory across Standard builds

Subject: Standard 1.x System and Utilities build entry points
Category: Build and distribution
History: Proposed
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026. The owner authorized corrective work after Standard #833. The implementer selected explicit driver control and retained compatibility checks. Merge and release remain separate decisions.

## Context

A developer-specific assembler path, a macOS temporary directory and a UTF-8 assumption for listing page headers blocked reconstruction on Linux. POSIX-only cpmtools reject libdsk driver options.

## Decision

Pass the documented home-directory assembler to the affected child builders. Forward the selected assembler to direct assembly children of the cpmsim image builder. Let Python choose temporary storage and decode listing bytes as Latin-1 for symbol extraction. Keep explicit raw libdsk selection by default and add an opt-in POSIX mode for Utilities and its NOAH companion.

## Alternatives

Local path aliases and wrappers conceal missing prerequisites. Skipping unreadable listing bytes changes offsets. Retrying failed media commands with a different driver risks hiding a real failure. Changing compatibility identifiers to match old packages defeats the build contract.

## Reason

Explicit inputs make the build repeatable on a second host while preserving failure reporting and file readback.

## Consequences

The changed image builder participates in the private input digest. Rebuild and verify matching System and Utilities sets. Some standalone legacy scripts still require explicit arguments. This change does not revise historical release archives.

## Evidence

Scoped Linux reconstruction from 28c728ac with a temporary home, assembler in its bin directory and no Python path remapping for builder calls. System builds passed for cpmsim, Model 4 and Model II. Both TRS-80 Z80 install and boot tests passed with the development version checker. Model 4 matched the merged disk on repeat.

The POSIX-only build produced the same four Utilities and NOAH cpmsim and Model 4 images as the independent wrapper run. Both Model II Utilities and NOAH images matched on repeat. System and BATCHIO identifiers agreed on cpmsim and Model II. On cpmsim the matching pair ran the submitted job. A pre-change provider produced Xsub Load Error without executing the body or tail and the next interactive command worked. Random status tests and four Utilities build sequence tests passed.

The test used staged source inputs, an existing simulator and provisional Utilities packages. Independent checkout reproduction, native macOS validation and release qualification remain open.
