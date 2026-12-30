# Trial direct CPX state ownership in the recovered CCP allocation

Subject: Dynamic CPX 2.0
Category: Memory architecture
History: Experimental
Implementation: In progress
Assessment: Unassessed
Record: 30 December 2026, implementer experiment for Banked 1.5
Related: EDR-0325, EDR-0365

## Context

The optional CVAL provider consumes one of the seven service admissions. The Banked CPX profile already supports four names and preserves their order during reconstruction.

## Decision

Trial four equal 128-byte records in the 540-byte Bank 0 range. Keep records aligned with the profile during explicit removal. Permit cooperating handlers to acquire a bounded record using the normalized profile name and a state schema after successful initialization. Use a separate build from the diagnostic that complements all recovered bytes.

## Alternatives

A dedicated bank changes the hardware floor. An optional RSX displaces an application service. Keeping pointers into reconstructed transient modules does not survive maximum-sized programs.

## Reason

The 512-byte allocation fits in one recovered span and avoids additional mapping changes or service gates.

## Consequences

This is a cooperative interface for trusted packages. Verify removal, stale state, initialization failure, capacity, nested sessions, ownership and interrupted operations. No guarantee for arbitrary self-modifying packages follows.

## Evidence

[Provider trials](https://github.com/CPMArchives/BetterCPM-Banked/pull/117) and [reclaimed memory](https://github.com/CPMArchives/BetterCPM-Banked/pull/122). No production admission policy has changed.

[Banked PR 130 candidate](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/docs/engineering/decisions/pending/2026-12-30-ccp-state-owner.md)
