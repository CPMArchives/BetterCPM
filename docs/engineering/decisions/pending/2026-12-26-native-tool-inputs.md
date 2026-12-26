# Use the bundled native build tools by default

Subject: Standard 1.4.2 Model 4 native build and complete source disks
Category: Build and distribution
History: Accepted
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026. Engineering Assurance implementation under delegated maintenance authority.
Related: EDR-0387, EDR-0452, EDR-0488

## Context

The documented native disk test stopped before assembly on a clean source export. The default search only considered two private host directories. The export already supplies ZSM4, LINK and their license information.

## Decision

Resolve the default inputs from third_party/zsm4 and third_party/dri-link. Check both binaries on the resulting disk against the packaged inputs and require ZSM4.LIC. Keep the explicit --tools directory option for existing callers. Qualify the flat image with POSIX cpmtools on this host.

## Alternatives

Creating private directories would conceal a broken distribution. Requiring another download adds an uncontrolled build input. Removing explicit overrides would break existing automation. Skipping the independent cpmcp read would weaken the check.

## Reason

The native build should work from the offered source with the stated host prerequisites. Bundled inputs have provenance and a fixed identity.

## Consequences

The default no longer follows changes to a developer's private installation. Different tool versions require an explicit override. This change affects host construction of native media. It leaves the operating system and the flat disk format unchanged.

## Evidence

Run tools/test_native_build_disk.py in the staged trs80gp tree after the Standard platform build. The original default reported missing ZSM4 and LINK. The revised test passed with POSIX cpmtools, including BUILD.SUB, RESPACK, Work and full source volume checks. This host's LibDsk cpmcp aborted reading the flat Build image even with -T raw. EDR-0488 concerns the Altair format and does not establish Model 4 compatibility. Desktop launch and physical hardware remain outside this test.
