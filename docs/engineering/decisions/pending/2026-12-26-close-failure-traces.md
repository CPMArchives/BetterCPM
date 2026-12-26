# Separate failed logical Close from physical errors and later explicit Close

Subject: Standard 1.x BDOS and family storage comparison
Category: Compatibility and recovery
History: Proposed
Implementation: Experimental
Assessment: Unassessed
Record: 26 December 2026 · Implementer investigation under the authorized corrective campaign. The owner has not selected a new physical error policy.

## Context

Standard issue #823 raised three questions. An extent switch calls UB_CCORE without inspecting A. An explicit Close after a denied random append returned FFh in Standard and 02h in Banked. A physical write failure followed by Ignore could leave an unpublished update despite a successful return.

## Subsequent disposition

**Deliberate departure from CP/M 2.2.** The [accepted stale FCB decision](2026-12-26-std-stale-fcb-retry.md) preserves the nonlocal exit and selects 03h for a missing dirty entry on a random switch, including retry. Standard PR #832 records the owner's separate decision to remove Ignore for failed writes. The investigation below describes the earlier code and its original findings.

## Decision

Retain the existing nonlocal exit on failed logical Close. Verify it at the public interface. Use the cursor restoration in #829 for a denied activation and keep a valid directory-slot result on subsequent explicit Close. Do not translate all nonzero results into errors. Keep the physical Ignore decision open for the owner.

## Alternatives

Testing A after UB_CCORE would miss the failed lookup, which jumps through UB_BAD and UB_RETA directly to the application. Directory slots 1 through 3 also give valid nonzero results. Forcing 00h on every Close would conceal slot information. Changing physical error handling inside Close alone would leave callers exposed on other transfers.

## Reason

A missing dirty directory entry never reaches extent activation in the tested routines. An ignored BIOS failure goes through UB_IGNOR, which deliberately returns zero. UB_DIRFLUSH then proceeds with its normal checksum and cache updates. Ctrl-C instead clears the pending directory write and enters warm boot. This distinction determines where a future policy change belongs.

## Consequences

The trace locks down the current control flow and characterizes Ignore pending owner review. A program may depend on continued execution to salvage readable portions of damaged media. Continuing after a failed write can report success and discard the application's recovery opportunity. The implementer recommends an explicit retry or abort choice on failed writes, preserving read recovery as a separate decision. No change to retries, console keys or the existing Ignore contract is included here. The original AS-03 and AS-04 runs found different retry behaviour across platforms and additional allocation ownership after failed publication. These require separate review. No independent closure or persistence guarantee is claimed.

## Evidence

Run tools/test_close_control_flow.py after building the Standard BDOS and BIOS. It exercises 50 traces per build across two allocation groups, five scenarios and Functions 16, 21, 33, 34 and 40. All passed on the base, #829 and #829 combined with the #831 BDOS. Missing-entry cases use a synthetic dirty FCB. The BIOS provider is an in-memory fixture. The guest deletion-through-another-FCB case is in tools/test_random_status.py.

Separately, on disposable CCS disks seed a 256-record TARGET.DAT in slot 0 or 2, with a one-block guest probe and a one-block guard. Fill all remaining slots with empty files or all remaining blocks with one dense file. Open TARGET, request record 256 with Function 34, explicitly Close, then reopen and measure size via Function 35. Directory exhaustion gave 05h and data exhaustion gave 02h. All 32 measurements retained 256 records. Stock CP/M 2.2 returned 00h on Close. Released Standard returned FFh. Both Banked profiles, released and combined candidates, and Standard #829 alone and combined returned 00h or 02h according to the fixture slot. The BetterCP/M disk images remained byte-identical. The stock data-full case added an empty extent as in checkpoint 05. These are clean capacity failures, separate from physical I/O faults.
