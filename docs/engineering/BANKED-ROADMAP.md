# BetterCP/M Banked follow-up work

## First utility expansion — STAT and CONFIG

Start with an operator trying to answer three questions. Where does this program run? Which disk will a write reach? What will change at the next boot?

* STAT MEM should distinguish physical RAM, visible memory, TPA, free common space, private reservations and usable extended allocations. Show bank ownership, RSX addresses and stack high-water evidence where measured. Never add shared bytes once per bank. Preserve STAT LOG and ordinary disk/file reports. Report per-volume directory headroom, allocation cost, read-only state and free space without changing the selected drive.
* CONFIG should show active and saved mappings side by side. Expose the provider, format, backing unit, range, system ownership and access mode. Add a preview that checks overlap, missing media, dependencies, paths and bootability. Keep a recoverable previous configuration and distinguish live changes from cold-boot changes. Agree on the FDF and wide-volume contract before freezing new saved fields.
* Explore named configuration profiles, terminal selection, console dimensions, startup behavior, memory reservations, command search paths and RSX policy. Each service owns its settings. CONFIG should query and validate them through published interfaces. Keep future candidates separate from shipped switches.
* Expand remaining utilities from observed tasks. Consider cross-bank copy buffers, multi-volume backups, extended editor workspaces and bank-aware debugger snapshots. Protect the 62 KiB TPA with a measured budget and an application run for each profile.

## Command environment

Follow the existing command-environment architecture proposal and handoff. Preserve raw command recall, variable and alias separation, and explicit persistence boundaries. Coordinate startup, PATH and named directory overrides with configuration profiles. Test batch and interactive behavior together.

## TCAP qualification and expansion

Start from the [direct ABI](TCAP-Direct-ABI.md), [integration results](TCAP-Direct-Integration-Results.md) and [future personalities](TCAP-Future-Personalities.md). Inventory the code and data actually present in each Banked profile. Separate the terminal being emulated from the host renderer. Validate selection, reset, cursor addressing, scrolling, erasure, attributes, line wrapping, keyboard input, incomplete escape sequences, screen resizing and recovery.

Exercise BASIC and ANSI, both splits and NDR ABIs. Check the bank on entry and return, borrowed addresses, callable vectors, nested service calls, stack bounds, warm boots, RSX changes and the full TPA. Adapt storage or calls only where needed. Capture byte streams and compare final cells, cursor position and attributes with independently specified expectations. Include TED editing and restoration after exit. The 1.0.1 direct ANSI adapter and three output probes are preliminary checks.

Prioritize additional personalities by actual user terminals and available manuals. Require reference traces and interactive keyboard/display checks for each advertised model. Track visual verification separately from automated output checks.
