# Trial session replacement through a shared command reader

Subject: Banked replacement command processors
Category: Interface
History: Experimental
Implementation: In progress
Assessment: Unassessed
Record: 30 December 2026, implementer trial for the authorized Banked 1.5 programme
Related: EDR-1134

## Context

Offline CCP replacement changes the boot image. The same operation cannot preserve a live shell session across a restart.

## Decision

Trial a trusted one-record command processor in a private Bank 0 slot, with separate staging and a selector published last. Let the replacement call the shared reader and return a line to the existing expansion, protection, CPX and transient services. Keep the built-in processor available. Treat full offline CCP packages as a separate format.

## Alternatives

Replacing the entire host would discard its bindings. Running a transient shell changes the execution context and competes for application memory.

## Reason

The split permits an independent command acquisition loop to use the same environment without serializing definitions and mutable state.

## Consequences

This is a deliberately bounded trial. It requires tests for switching, return, invalid packages, simultaneous extension use and shared definitions. A checksum detects damage and does not authenticate trusted executable code.

## Evidence

[Offline replacement](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/docs/engineering/2026-12-28-current-ccp.md) and [PR 122](https://github.com/CPMArchives/BetterCPM-Banked/pull/122). The session interface is experimental.

[Banked PR 130 candidate](https://github.com/CPMArchives/BetterCPM-Banked/blob/4fa88acb8ea14cb1e64633c9fdb91cd45651a996/docs/engineering/decisions/pending/2026-12-30-ccp-session.md)
