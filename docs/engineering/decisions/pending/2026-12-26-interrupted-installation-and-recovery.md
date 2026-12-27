# Separate interrupted installation from verified recovery

Subject: Standard 1.4.1 and Banked 1.1 installation
Category: Engineering assurance
History: Experimental
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026 · Owner authorized AS-16. The implementer selected boundaries and checks.

## Context

A clean boot after installation leaves the condition of partially written media unknown. RomWBW instructs operators to restore a complete backup after an interruption.

## Decision

Measure completed writes on disposable emulator images, preserve the interrupted state before any restart, and check restoration against the pre-boot image. Keep failure before confirmation, interrupted writing, clean reinstallation and successful cold boot as separate outcomes.

## Alternatives

Timed stops can miss the intended write. Boot alone cannot establish file integrity. A slice-only comparison would overlook changes elsewhere on the device. Physical power interruption remains separate.

## Reason

Sequencing by completed host writes gives reproducible boundaries without modifying the guest. Restoration can be evaluated even when a partially updated image still boots.

## Consequences

The observations cover emulator write boundaries. Device caches, torn sectors and physical power loss remain unassessed.

## Evidence

AS-16 evidence using the frozen releases and Checkpoint 15 fixtures. Submitted under EDR-0861 for central consolidation.

Standard SYSGEN resumed from the trusted source by starting the installation again. Eleven interrupted destinations matched the respective uninterrupted controls after retry. In both RomWBW layouts a copy interrupted after the first directory sector of a same-release repair booted and passed MAX62 while retaining the pre-existing altered VER.COM. A fresh installation without its last boot-label write did not boot. Use whole-backup restoration as specified in the Banked release guide. Successful application execution alone is insufficient evidence of completion. Tests cover emulator and simulated sector boundaries. Cross-release installation and physical power loss remain open.
