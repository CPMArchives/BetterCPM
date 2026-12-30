# Measure and reduce Bank 2 expansion transfers

Subject: Command latency on the split host
Category: Performance
History: Experimental
Implementation: Experimental
Assessment: Unassessed
Record: 30 December 2026, implementer trial
Related: EDR-1132

## Context

The earlier [history and display trial](https://github.com/CPMArchives/BetterCPM-Banked/pull/122) considered narrowing the persistent window. Host terminal timing hid a much larger increase in guest dispatch cost.

## Decision

Measure from CCP_REM to the following ECP_RESUME on paired cpmsim 63K base driver media. Separately try copying the entered line and only the header and full 256-byte variable table for ordinary expansion when its location and size match. Keep a full window fallback. Retain the longer transfer for variable management and the original history path.

## Alternatives

Copying just the used records would bypass the padding check. Relying on elapsed host time mixes scheduling delay and terminal I/O with actual Z80 execution.

## Reason

Reduce switches without dropping validation or requiring a larger common area. Keep this change optional while the failure path is under review.

## Consequences

These measurements exclude line editing and prompt redraw. They do not establish RomWBW timing. Check corruption handling and mixed command lines before enabling the shorter transfer.

## Evidence

[Counter](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/tools/ccp15/cycles.h) and [paired workload](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/tools/ccp15/cycles.py). ECHO latency took 41,318 T-states on the control, 138,783 on the split host and 76,876 on the shorter transfer path.

[Banked PR 130 candidate](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/docs/engineering/decisions/pending/2026-12-30-ccp-expansion-cost.md)
