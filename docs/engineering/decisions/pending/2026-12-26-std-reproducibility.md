# Account for the remaining Standard 1.4.1 System image differences

Subject: EA-01 and the System to BATCHIO compatibility contract
Category: Engineering assurance
History: Experimental
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026. The owner authorized corrective investigation. The implementer selected this isolated diagnostic. No release exception was authorized.

## Context

On Linux, replacing literal compatibility identifiers in the 1.4.1 rebuild left 98 bytes different on cpmsim and 44 on Model II. The paired Utilities differences were already accounted for. Model 4 and NOAH matched in the earlier comparison.

## Decision

Separate explanation of historical bytes from proof that a toolchain has been reproduced. In an isolated experiment only, hold the original contract generator digest constant and project the historical assembler digest into the verified source contract. Regenerate dependent artifacts and compare the complete disks. Keep actual tool identities and all pairing checks in normal builds.

## Alternatives

Masking bytes could hide unrelated changes. Substituting a historical identity in production would misstate provenance. Running the original assembler remains preferable for independent reproduction.

## Reason

A compatibility identifier can change more than its own stored bytes. Regeneration tests that hypothesis without patching the resulting disk.

## Consequences

The residual differences are explained for these inputs. This does not establish the original build environment or authorize mixing components. Discard the diagnostic products. Retain independent clean builds and matched System and Utilities tests as release requirements.

## Evidence

Using the archived 1.4.1 source and assembler identity edc437faf8b685efe0d408aa18830d844eaf9393f6f1f030187ef720f75433fc from the platform evidence, the compared contracts differed only in assembler_sha256. The Linux assembler actually ran. The diagnostic retained the archived generator identity because its own file is a contract input.

| System | Initial differing bytes | Literal ID occurrences | After regeneration | Published and regenerated SHA-256 |
|---|---:|---:|---:|---|
| cpmsim | 482 | 24 | 0 | cdfd13bfc7987592afc533d94f8ee07e4806623630c533e4783256835a5c1d46 |
| Model II | 434 | 26 | 0 | e5b914d3970ff09f02677479477bab5376b8459b1ccfff07ceb3bbd77e66ebd1 |

The Model II packaging run was repeated with the missing license input restored and produced the same IMD. No experimental code or media accompany this record.
