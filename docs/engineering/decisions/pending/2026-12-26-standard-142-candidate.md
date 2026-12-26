# Prepare the Standard 1.4.2 maintenance candidate

Subject: Standard release identity and qualification
Category: Build and distribution
History: Accepted
Implementation: Partial
Assessment: Unassessed
Record: 26 December 2026. The owner approved 1.4.2 qualification. The implementer selected BDOS implementation 1.12 and the test plan. Publication, issue closure and residual risk acceptance are pending.

## Context

Merged through #834, Standard identifies as 1.4.1. This makes corrected media difficult to distinguish from released copies. Version tests retained older 1.4 expectations. The Utilities guest probe assumed a private assembler path.

## Decision

Use 1.4.2 for the maintenance candidate. Advance the BDOS implementation from 1.11 to 1.12, keep its API at 1.2 and regenerate the resident descriptor. Keep publication state separate from the version displayed by the guest. Use matching utilities, a fresh build directory and the documented home-directory assembler. Retain published downloads during qualification.

## Alternatives

Reusing 1.4.1 obscures recovery behavior. An API change would imply a new calling convention. Reusing old acceptance receipts would attach the results to different bytes. No historical baseline or receipt is changed here.

## Reason

The deliberate departures on stale retries and failed writes affect real application recovery. A distinct identity lets operators verify their running system and report failures against the correct build.

## Consequences

Rebuild each pair. The local media tests cannot establish clean distribution archive reconstruction, physical behavior, independent acceptance or approval to publish. Existing disks require a backup and separate verification.

## Evidence

Based on ab19b038. The cpmsim SYSGEN cancellation, installation, cold boot, user file and 1.4.1 return controls passed. Model 4 and Model II passed Z80 install and cold boot with simulated sector and console I/O. Each three-disk set ran extended guest tests using qualify_standard14_utilities.run_guest, including submitted input and companion verification. The build inputs were scoped source reconstructions. Complete distribution and source archive acceptance remain outstanding.

The implementer discarded the first qualification when comparison with the candidate tree revealed stale CONFIG, format and build inputs. Reusing the earlier receipts could hide a disk catalogue regression. Rebuilt from the corrected staged inputs. The linear format and catalogue checks passed, including 107 admitted historical formats and five recorded exclusions. The migration check used a separate historical reference fixture. Repeated all three extended guest runs, both simulated TRS-80 installations, the cpmsim upgrade and return exercise and six cpmsim regression groups. The companion manifests remain provisional. Keep the historical 1.4 packaging receipts frozen. The three internal media sets cannot substitute for verified public distribution bundles.
