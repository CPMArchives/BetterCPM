# BetterCP/M Banked follow-up work

These are future milestones. Release assignments, command syntax and implementation order remain open.

## Shared system information and internal variables

Let each subsystem own its data and expose typed queries to utilities and applications. The command environment can present selected results as read-only internal variables evaluated on demand. Keep them separate from saved user variables. Define units, availability and query cost, especially for disk statistics used in prompts. A missing provider must be distinguishable from a legitimate zero.

Use a single volume's free space as a first test. STAT, an internal variable and a script should agree on the value without changing the caller's drive or user area.

## First utility expansion — STAT and CONFIG

Start with an operator trying to answer three questions. Where does this program run? Which disk will a write reach? What will change at the next boot?

* STAT MEM should distinguish physical RAM, visible memory, TPA, free common space, private reservations and usable extended allocations. Show bank ownership, RSX addresses and stack high-water evidence where measured. Never add shared bytes once per bank. Preserve STAT LOG and ordinary disk/file reports. Report per-volume directory headroom, allocation cost, read-only state and free space without changing the selected drive.
* CONFIG should show active and saved mappings side by side. Expose the provider, format, backing unit, range, system ownership and access mode. Add a preview that checks overlap, missing media, dependencies, paths and bootability. Keep a recoverable previous configuration and distinguish live changes from cold-boot changes. Agree on the FDF and wide-volume contract before freezing new saved fields.
* Explore named configuration profiles, terminal selection, console dimensions, startup behavior, memory reservations, command search paths and RSX policy. Each service owns its settings. CONFIG should query and validate them through published interfaces. Keep future candidates separate from shipped switches.

STAT reports current status. Saving snapshots and comparing previous states belong outside STAT.

## Expanding existing utilities

Evaluate cross-bank buffers for COPY and MOVE, larger editing workspaces for TED, indexed topics for HELP and resident codecs for NOAH. Measure each change against a representative workload and verify the full 62 KiB TPA on each profile.

## Command environment

Follow the existing command-environment architecture proposal and handoff. Preserve raw command recall, variable and alias separation, and explicit persistence boundaries. Coordinate startup, PATH and named directory overrides with configuration profiles. Test batch and interactive behavior together.

### Full IF–THEN–ELSE language

Design conditional execution primarily for scripts. Cover nested branches, multi-command blocks, compound conditions, numeric and string comparisons, file existence and command results. Specify quoting, variable expansion timing and errors with script line numbers. Preserve existing SUBMIT and XSUB behavior.

Test a script that copies a file only when space permits, verifies it only after a successful copy and reports each failure separately. An unselected branch must never run commands or consume queued input.

## BetterDE/BUG

Start with the question “Which bytes changed between these two stops?” Keep debugger state and snapshots outside the application's TPA. Demonstrate two stops in a full-size program, identify changes by bank and address, and resume with registers, stack and bank mappings intact. Evaluate shared symbols with DASM and DSYM.

## New monitoring and diagnostic utilities

| Utility | Responsibility | First proposed test |
|---|---|---|
| MONITOR | Observe changes over time. Evaluate snapshot capture and comparison here. | Account for memory changes when loading and unloading a resident service. |
| DIAG | Check whether a subsystem operates correctly. | Detect a known disk mapping inconsistency on disposable media and identify the affected volume. |
| TRACE | Record the sequence of selected operations. | Follow a BDOS drive selection through the private BIOS to the actual disk transfer. |

Banked already ships MONITOR.COM. Review its existing console controls before deciding whether to extend it or use a separate command. For TRACE, account for the private BIOS path that bypasses public jump-table hooks. Measure overhead and report dropped events.

## TCAP qualification and expansion

Start from the [direct ABI](TCAP-Direct-ABI.md), [integration results](TCAP-Direct-Integration-Results.md) and [future personalities](TCAP-Future-Personalities.md). Inventory the code and data actually present in each Banked profile. Separate the terminal being emulated from the host renderer. Validate selection, reset, cursor addressing, scrolling, erasure, attributes, line wrapping, keyboard input, incomplete escape sequences, screen resizing and recovery.

Exercise BASIC and ANSI, both splits and NDR ABIs. Check the bank on entry and return, borrowed addresses, callable vectors, nested service calls, stack bounds, warm boots, RSX changes and the full TPA. Adapt storage or calls only where needed. Capture byte streams and compare final cells, cursor position and attributes with independently specified expectations. Include TED editing and restoration after exit. The 1.0.1 direct ANSI adapter and three output probes are preliminary checks.

Prioritize additional personalities by actual user terminals and available manuals. Require reference traces and interactive keyboard/display checks for each advertised model. Track visual verification separately from automated output checks.

## CONFIG format selection — shared with Standard

Add a searchable FDF catalogue filtered by the selected drive, controller and provider. Default to compatible and possible entries. Offer all entries with explanations and revalidate assignments. Keep virtual media and physical capabilities distinct. See the [recovery audit and acceptance cases](FDF-MEDIA-RECOVERY.md).
