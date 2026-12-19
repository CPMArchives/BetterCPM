# BetterCP/M Banked 1.x release roadmap

Adopted 19 December 2026. These milestone assignments govern Banked development
after [Banked 1.0](https://github.com/CPMArchives/BetterCPM/releases/tag/banked-v1.0).
Banked development continues on `2.0`. The Git branch `1.x` belongs to Standard.

Discuss and document changes to milestone assignments. Implementation details,
command syntax, acceptance tests and release dates remain open. The examples
below describe how to demonstrate each milestone. They make no claims about
features already shipped.

## Requirements for every release

- Preserve CP/M 2.2 application compatibility and the 62 KiB (63,488-byte)
  TPA on the three-bank reference system at both 8000h and C000h splits.
- Document additional RAM requirements for optional features and handle
  insufficient memory without damaging the running session.
- Maintain parity with Standard where practical. Record intentional differences.
- Publish application interfaces with the facilities that use them.
  Update manuals and HELP, and run compatibility and memory regressions.

## Investigation order

Begin five investigations together during 1.1. Study STAT and CONFIG alongside
shared system information, extended memory, TCAP, the command environment and
their memory costs. Trace large-volume requirements at the same time so that
early interfaces can represent later capacities. Delivery follows the sequence
below. The [1.0 architecture roadmap](2.0-ARCHITECTURE-ROADMAP.md) records the
earlier design stages and review policy.

## 1.0.1 — Complete the distribution

Audit the full Standard utility suite, adapt programs for Banked, and supply
manuals, HELP and installation instructions. Document the limits of informational
CPX, read-only MOUNT and offline SYSGEN. Keep incompatible Standard disk tools
off the guest command path. Reserve functional expansion for later releases.

**Demonstration.** Install from the extracted distribution, exercise the utilities,
restart and independently check compatibility, terminal behavior and TPA.

## 1.1 — System services and Banked architecture

- Give applications and bundled tools the same documented extended-memory
  operations. Discover capacity, reserve and release space, transfer data,
  track ownership and reclaim allocations when an application exits.
- Let applications, utilities and command processors query the same read-only
  system information. Return numeric values directly. Define units, resource
  selection and how to distinguish unavailable information from zero.
- Expand STAT to report current memory, banks, RSXs, disks, cache, devices,
  terminal and environment. Use CONFIG for settings and saved configurations.
  Keep comparisons over time in the monitoring tool.
- Coordinate hardware-aware FDF filtering with Standard. Allow several physical
  profiles per logical format. Distinguish drive and controller limits, read
  and write capabilities, virtual images and incomplete evidence. Keep plausible
  formats visible and validate selections when applied.
- Qualify TCAP across bank changes. Establish CCP-independent session storage
  and budget memory for the later command and storage work.

**Demonstration.** A third-party program uses extra memory without managing bank
switching, reports the same free space as STAT for an unchanged drive and
releases its resources on exit.

## 1.2 — Command environment

The operating system preserves the environment. Each CCP determines how to
interpret it. Integrate variables, aliases, ordered collections, protection,
computed system values, PATH, PROMPT and history. Support deferred expansion,
alias arguments, selective saving and restoration, nested EPUSH/EPOP and an
independent PUSH/POP location stack. Document access for replacement CCPs.

Preserve BVAR v1/v2 imports and the distinct replacement and merge behavior
of VAR /LOAD and VAR /MERGE. Respect protected values during restoration.
History and `%COMMAND%` retain exactly what the user typed. Resolve the previous
line before recording the new submission.

**Demonstration.** Restore yesterday's aliases while retaining today's variables.
Change CCPs without losing definitions. A failed import leaves the session intact.

## 1.3 — Automation and scripting

Provide nested IF–THEN–ELSE, compound conditions, string and numeric comparisons,
command results, parameterized system queries, error handling and explicit
environment preservation and restoration.

**Demonstration.** A script checks B: for 100 KiB free, distinguishes insufficient
space from an unavailable drive, handles the copy result and restores temporary
definitions.

## 1.4 — Mass storage

Support independent drive geometries, wider record addressing, larger directories
and banked allocation maps. Qualify FDF, CONFIG, BDOS, BIOS, MOUNT, FDB and
utilities together. Target a small boot drive alongside a native 512 MiB P:
volume for HUMONGOUS RCP/M.

[PR #812](https://github.com/CPMArchives/BetterCPM/pull/812) demonstrated sixteen
simultaneous 8 MiB volumes. Accessing a 512 MiB backing image leaves native
512 MiB filesystem support to be proven.

**Demonstration.** Exercise small A: and large P: together through the last
record, disk-full handling and cold restart. Verify directory and free-space reports.

## 1.5 — BetterDE/BUG

Keep debugger state outside the application's TPA. Support breakpoints, stepping,
register and cross-bank inspection, symbols, disassembly, memory snapshots,
comparisons and reversible patches.

**Demonstration.** Stop a full-TPA program twice and identify the bytes that
changed between stops while preserving the application's workspace.

## 1.6 — TED, HELP and terminal services

Expand TED with larger documents, multiple buffers, undo and redo, split views
and a persistent clipboard. Index HELP and link related topics. Qualify reliable
application suspension and return before adding pop-up help. Expand TCAP
coverage, shared screen routines, screen restoration and limited-terminal support.

**Demonstration.** Switch buffers, consult HELP and return with text, cursor
and terminal state intact.

## 1.7 — File management, archives and backup

Use extended memory for verified COPY and MOVE transfers, single-drive DUP,
larger sorted DIR listings, SEARCH across disks and archives, MOUNT format
identification and registration, and reduced NOAH overlay and temporary-file
use. Cover selective and incremental backup, file and volume restoration,
and deleted-file recovery where allocation permits.

**Demonstration.** Duplicate and verify a disk with one drive and sufficient
memory. Restore selected files and a complete volume from backup.

## 1.8 — System administration and diagnostics

Provide resource monitoring, snapshots and comparisons over time. Include
memory ownership, RSX dependencies and service inventories. Use DIAG to
check correct operation and TRACE to record ordered BDOS, BIOS and RSX
activity. Resolve the naming conflict with MONITOR.COM, which already
switches the Banked console between BASIC and ANSI modes.

**Demonstration.** Show what changed when an RSX loaded, check its state
and trace the relevant calls. STAT continues to report current conditions.
