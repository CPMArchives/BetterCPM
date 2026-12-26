# Restore File R/O for exact-name Delete and Rename in Standard

Subject: Standard BDOS Functions 19 and 23
Category: File protection and compatibility
History: Accepted
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026 · Owner approved restoring the documented terminal outcome in both editions. Implementation choices belong to the implementer.

## Context

The attribute tests in specifications 80 and 206 verified refusal and accepted a normal FFh return. Stock CP/M 2.2 stopped the transient for a matching protected file on a writable drive. Normal return makes that case indistinguishable from an absent source. The earlier tests remain historical evidence for their original images.

## Decision

For an exact source with a protected directory entry, use the existing File R/O handler and warm boot just as the write operations do. The implementer reused UA_NAME on the protected Delete path. Rename already validates both names. Retain FFh for missing sources, wildcard refusal and existing destinations. Drive protection retains priority. Share the directory change flags to preserve the resident layout.

## Alternatives

Keeping FFh lets a transient perform cleanup but conflicts with the specified outcome. A new policy switch would add a second contract. Changing wildcard handling or making multi-entry operations transactional would broaden the change beyond the approved scope.

## Reason

Applications must be able to rely on whether a call can return. Checking only the on-disk result missed that distinction. The external test observes the diagnostic, absence of a post-call marker, the next prompt and the protected media.

## Consequences

Applications relying on the previous normal return lose that cleanup path. The existing short diagnostic and immediate restart remain. No new acknowledgement key, disk format or allocation policy. Historical pinned ROM replay remains specific to its original inputs. Use the new probe for current 0370 and 0371 acceptance. Mixed-attribute wildcard and interrupted mutations have no new atomicity guarantee.

## Evidence

See CPMArchives/BetterCPM#826, the AS-11 comparison, tools/test_file_ro.py and tools/test_z80pack_attribute_operations.py. Independent review and physical hardware qualification remain open.

The candidate passed on Standard cpmsim and Model II and Model 4 with simulated console and sectors. A separate cpmsim runner exercised the attribute probes across all eight rename masks and protected Delete and write controls.
