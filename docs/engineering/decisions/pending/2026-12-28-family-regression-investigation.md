# Trace missing behavior before redesigning it

Subject: BetterCP/M Standard and Banked
Category: Engineering practice
History: Proposed
Implementation: In progress
Assessment: Unassessed
Record: 28 December 2026. Family guidance proposed for review following the owner's request to begin with historical investigation.
Related: EDR-0861

## Context

A feature can be present in inherited source without being reachable in the built system. Treating its absence as a new architecture problem obscures prior work and can mistake an incomplete port for a regression.

## Decision

Propose a common investigation rule for Standard main, Standard 1.x and Banked main. Trace the last verified working baseline, divergence, intent and authorization. Compare actual builds where available, assess restoration first and specify a behavior-based regression test. Document uncertainty if a historical build cannot be recovered.

## Alternatives

Relying on individual practice leaves a recurring gap. Requiring a complete historical bisect even without comparable binaries could block useful diagnosis. The proposed rule asks for the strongest supported boundary and an account of missing evidence.

## Reason

A passing command exit status can conceal a missing implementation. Checking the effect on the user-visible result gives a stronger baseline.

## Consequences

This adds a short evidence obligation for missing or broken behavior. It requires no new approval gate, automation, permanent numbering or runtime change.

## Evidence

The Banked interactive console study at 1d33015f records an empty CPX profile. Standard v1.4.1 on cpmsim switches DIR between resident and transient implementations on RCP unload and load. The Banked 1.3 integration control does not. This comparison motivates the rule without assuming that an earlier Banked release lost a working loader.
