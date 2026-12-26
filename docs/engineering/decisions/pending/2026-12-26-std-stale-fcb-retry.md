# Deliberate departure from CP/M 2.2 — refuse stale random retries after deletion

Subject: BetterCP/M Standard random access and extent publication
Category: Compatibility and recovery
History: Accepted
Implementation: Implemented
Assessment: Unassessed
Record: 26 December 2026 · Owner approved 03h with continued refusal of stale retries for CPMArchives/BetterCPM#823. The implementer selected the carry-based publication check. Integrated in the corrective branch, pending independent assessment and release.

## Context

A program wrote through one file control block, deleted the file through another and reused the first block for a random operation in a different extent. This deliberately invalidated the original handle. The problem is a logical Close failure. The physical Bad Sector decision applies separately.

## Decision

Deliberately depart from actual CP/M 2.2 retry behavior to prevent a deleted file from reappearing as an isolated later extent. The first 03h follows CP/M. Refusing the repeated switch corrects the observed historical behavior. Return 03h when a random extent switch cannot find the dirty entry to close. Preserve the original cursor and dirty state so a repeated switch still fails while the entry is missing. Keep FFh for the explicit Close failure and the tested sequential rollover. Do not reinterpret valid nonzero directory slots as errors. This decision covers the missing-entry path only.

## Alternatives

Keep FFh for every such failure to avoid changing the existing BetterCP/M status. This loses CP/M's more specific status. Reproduce the observed CP/M status and cursor changes together for exact compatibility. That allowed a repeated write to create an isolated later extent under a deleted name. The accepted combination changes the BetterCP/M status without introducing that effect.

## Reason

The CP/M 2.2 reference guide, Function 33, assigns 03h to inability to close the current extent. The three stock comparator profiles also returned it on Functions 34 and 40. The documented status does not establish that recreating a deleted file on retry is required. No historical application dependency was established.

## Consequences

Code comparing with FFh specifically could miss the failure. A caller retrying on 03h may loop. Callers should discard stale FCBs and reopen by name. No guarantee is made for using a deleted file's block map within its old extent or after reuse of the same name. Authenticating all stale FCBs would be a separate design.

## Evidence

On disposable CCS media, use Function 22 on CEDIRTY.DAT and Function 21 for one record. Delete by name using Function 19 with a second FCB. Set the first FCB's random record to 512. Issue the same operation twice, then Function 16. Repeat separately for 33, 34 and 40. Check the raw directory and a guard file. Also repeat with a fresh Function 15 lookup for extent four between attempts. This extends the dirty-switch fixture in tools/test_random_status.py.

Across the three DRI 2.2 reference configurations the first request returned 03h, S2 became C0h and CR became zero. The second read returned 04h. All six second writes returned 00h. After explicit Close each of those six images contained an active extent four with one record and no preceding extents. Standard and both Banked profiles returned FFh twice with the original dirty state and created no entry. The corrected build returned 03h twice in all nine BetterCP/M cases and left the directory entry deleted. The guard contents survived throughout.

The implementation selects the missing-entry result at Close entry, saves it across the directory search and tests carry on return from publication. It reuses the prepared directory context. Physical errors still pass through Retry or Abort. The three BetterCP/M profiles passed 33 combined fault trials. Standard passed 50 call traces, 27,648 decoder cases, 480 activation cases and the extent-full sample with 34 of 40 private stack bytes used. The assembled BDOS remained 3447 bytes. The historical 1.4 negative control failed both 257-record tests. The combined pre-prototype builds passed all six existing and newly created file cases with writes 129, 127 and 128. The Standard combined XSUB positive control needed the BATCHIO.RSX built with that system. The released Utilities provider was rejected. Use matched System and Utilities for packaging.

The committed regression runs each random function twice on its own deleted FCB. It checks EX, S2, RC, CR, explicit Close, failed target lookup and sequential rollover. The cpmsim host takes a full image after deletion and requires byte identity after the attempts. See docs/user/CPM22-STALE-FCB.md for the application contract.

Reference: [CP/M 2.2 Operating System Reference Guide, Functions 33 and 34](https://bitsavers.org/pdf/xerox/820-II/9R80448_820-II_CPM_2.2_Reference_Jun82.pdf#page=170). These tests establish observed behavior on the named emulator configurations. They do not establish supported use of a deleted FCB.
