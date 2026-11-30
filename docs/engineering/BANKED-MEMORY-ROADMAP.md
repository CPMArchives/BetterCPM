# Banked-Memory Architecture and RomWBW Roadmap

**Status:** Proposed engineering direction for review; no release assignment  
**Scope:** Shared BetterCP/M memory architecture, first developed on z80pack cpmsim and designed to support RomWBW/RC2014.

## Direction

Banked memory is foundational work for a substantially fuller RomWBW/RC2014 integration. The goal is to make the shared BetterCP/M core able to use banked memory across different platform models, while retaining CP/M 2.2 application compatibility.

The first implementation and fast iteration environment is cpmsim. Its bank model is a development aid, not the architecture contract. The design must account from the outset for RomWBW's bank windows, fixed common memory, HBIOS-owned banks, interrupt behavior, and service interfaces. Each platform selects its memory backend at build time through validated assembler/build-profile settings. Platform switches select mechanics; they do not select separate CCP or BDOS implementations.

The initial banked configuration has a **minimum unloaded maximum-loadable-COM target of 61,440 bytes (60 KiB)**. This is a floor, not a ceiling. Higher capacity, including a possible 62 KiB target, should be pursued where measured layouts permit. The placement goal is to put as much OS and resident-service code/data as practical into alternate banks, leaving only unavoidable gateways, shared state, stacks, interrupt-critical code, and platform-required areas in common memory. Capacity and resident costs must be measured separately for the unloaded default and for loaded services; a bank-resident extension should not be assumed to consume TPA merely because it is installed.

This work preserves existing release assets and tags. It does not imply an automatic OS version change. Emulator results do not establish physical-hardware qualification.

## Milestones

### 1. Establish the memory contract and baseline

Document current memory ownership and lifetimes across cold boot, command processing, BDOS calls, transient loading and return, WBOOT, CPXs, RSXs, DMA, and interrupts. Record exact current COM capacity and resident allocations for the selected cpmsim and RomWBW builds.

Define bank ownership, fixed/common regions, mapping windows, cross-bank calls and copies, stack and state rules, interrupt safety, error recovery, and how callers pass buffers. Distinguish what is common OS policy from platform mapping mechanics. Establish a placement rule that favors alternate-bank residency where code and data can be safely reached without violating the CP/M application contract; identify the necessary common-memory exceptions.

**Complete when:** a reviewed design maps the required OS operations onto both cpmsim and RomWBW without assuming that their physical banking models are identical.

### 2. Prove bank mechanics in cpmsim

Create a small isolated proof program before refactoring BetterCP/M. Exercise selecting and restoring banks, verifying data isolation and persistence, making controlled calls across mappings, and checking register/stack/state preservation. Observe interrupt behavior and document any simulator limits.

**Complete when:** the proof is repeatable, source/build/configuration are pinned, and its results show which shared bank operations can be tested under cpmsim.

### 3. Define the bank-aware RSX and resident-extension contract

Design RSXs as BetterCP/M's forward-looking framework for resident OS extensions and device drivers across supported platforms. RomWBW/RC2014 is the initial integration target, not the boundary of the framework. The intended developer model is: when a supported platform provides a usable interface to a device, a developer can provide an RSX for it without forking the CCP/BDOS. This applies to modern RomWBW/RC2014 devices and to historical-platform peripherals, including optional TRS-80 Model IV add-on cards when the platform adapter or emulator exposes the required interface. Examine device discovery, driver initialization/shutdown, ownership, service publication, capabilities, dependencies, load/unload rollback, and diagnostics alongside the current RSX lifecycle, loader, image format, entry points, callbacks, resident state, stacks, and TPA access. Determine how RSX code and data execute from alternate banks while transient programs retain their expected CP/M 2.2 memory view; keep only the small dispatch gateways and state that truly must remain in common memory. Review the resident-service registry as well: its current callable-address model may need bank-aware service handles and a gateway rather than direct bank-local addresses. Define class-specific service contracts instead of treating all hardware as character I/O: character devices may use read/write-character operations, block devices need sector/device operations, clocks need time operations, and display/video or other supported device classes need their own appropriate APIs. An RSX can provide one or more typed services, with HBIOS or direct register access hidden behind the provider. Do not assume current RSX binaries or service advertisements can be moved into banks unchanged. The existing BetterCP/M RSXs are project-owned, and no third-party BetterCP/M RSX binary-compatibility obligation has been identified. Therefore, backward compatibility with today's RSX contract must not constrain the banked design: an explicitly versioned, incompatible **RSX 2.0** contract is acceptable if it materially improves bank residency, device extensibility, or safe dispatch. Assess the rebuild/migration cost for current modules, and define how older RSXs behave on nonbanked and banked builds during any transition.

**Complete when:** the design defines a practical developer path for bank-resident OS extensions and device-driver RSXs; specifies typed service contracts for each supported device class; explicitly chooses whether banked builds retain, adapt, or replace the current RSX and resident-service contracts; specifies any RSX 2.0/service-ABI versioning and migration path; and supports a bounded implementation without forking the shared CCP/BDOS.

### 4. Add a shared bank manager with a cpmsim backend

Implement the agreed memory interface in the shared source tree and add a cpmsim banked backend selected by the build profile. Keep platform mechanics behind that boundary. Retain builds for current nonbanked platforms and validate that invalid backend/layout combinations fail at build time.

**Complete when:** banked cpmsim and existing nonbanked targets build from the same CCP/BDOS sources, with the current compatibility contracts passing.

### 5. Refactor the OS for bank-resident code and data

Move code and data incrementally, prioritizing resident services and RSX bodies that can execute from alternate banks. Keep small entry gateways and only the state required for safe dispatch in common memory. Define bank-local stack/data handling and safe access to transient buffers. Prove cold/warm initialization, transient execution and return, WBOOT reconstruction, extension load/unload, and failure recovery.

**Complete when:** at least one meaningful service executes from a bank through the shared interface and survives the normal system lifecycle without changing CP/M 2.2-visible behavior.

### 6. Meet and improve the TPA floor

Measure maximum COM load capacity directly using the established full-TPA overwrite and return checks. Account for the bank manager, gateways, tables, stacks, buffers, copied state, and the common-memory cost of installed extensions. Report bank occupancy separately from TPA loss.

**Complete when:** unloaded banked cpmsim provides at least 61,440 bytes maximum loadable COM capacity and relevant compatibility/system regressions pass. Record larger results separately; pursue higher capacity where useful. Optional-service configurations report their individual TPA costs.

### 7. Implement and qualify the RomWBW memory backend

Implement the same shared operations using RomWBW's bank-management facilities and real firmware semantics. Qualify on a reproducible named RC2014 configuration with actual RomWBW firmware. Check HBIOS calls, bank ownership, interrupt behavior, buffer transfers, and recovery while BetterCP/M and transient programs are active.

**Complete when:** the banked core passes the defined memory/lifecycle tests on the selected emulator and firmware, with exact revisions, ROM/media hashes, configuration, commands, and transcripts retained. State emulator-only scope explicitly.

## Capability tracks after banked execution

These tracks are separate projects with their own design, memory accounting, and acceptance gates. They may proceed in parallel when their prerequisites are met; “full RomWBW integration” is not one release gate.

### RomWBW storage integration

Investigate HBIOS disk inventory, unit selection, slice and partition interpretation, sector geometry, bounds, write protection, and error handling. Keep physical-device/slice selection in the platform adapter and CP/M filesystem geometry/format selection in BetterCP/M's disk architecture.

**Complete when:** a caller can identify and bind a supported RomWBW device/slice, perform bounded CP/M reads and writes, and retain those mappings across reboot. Test multiple slices, invalid ranges, read-only cases, and injected I/O failures on the named configuration.

### Character devices and console routing

Add device discovery and selection for available character devices, including multiple serial providers where RomWBW exposes them. Define how console status/input/output, IOBYTE routing, and provider absence work.

**Complete when:** console selection and routing persist as specified, fail safely for absent devices, and pass interactive input/output and interrupt tests on the reference configuration.

### Clock and RTC service

Define a clock provider interface and connect it to the RomWBW RTC when available. Keep no-provider behavior valid on platforms without an RTC.

**Complete when:** time query/set behavior, invalid/unavailable providers, and persistence or conversion rules are tested independently of the CP/M filesystem timestamp feature.

### Banked resident services and developer support

Treat bank-resident RSXs as the preferred extension mechanism for new device support and OS services when practical. Identify useful candidates—hardware drivers, larger system utilities, optional services, overlays, or developer tools—and decide per component whether it belongs in common memory, an alternate bank, or a transient utility. Keep cross-bank dispatch machinery small, expose documented stable interfaces, and make a new RSX the normal route for adding supported device capabilities across both modern and historical targets. Document interfaces and provide examples, diagnostics, and a developer workflow.

**Complete when:** each selected service has explicit loading/ownership rules, measured memory and TPA costs, unload/recovery behavior, and a tested developer-facing contract.

## Later architectural investigation: task switching

Banked task switching is a possible later use of this architecture, not part of the initial banked-memory acceptance. It requires a separate design for CPU-state capture, per-task stacks and BDOS context, resource sharing, reentrancy, interrupt scheduling, and task termination/recovery.

**Complete when:** a separate feasibility proposal demonstrates that these costs and compatibility consequences are justified. No multitasking claim follows merely from successful bank switching.

## Guardrails

- Retain one shared BetterCP/M CCP/BDOS core.
- Preserve the documented CP/M 2.2 application contract.
- Keep 60 KiB as the minimum unloaded maximum-loadable-COM target; pursue higher measured capacity where practical.
- Account for fixed common memory, HBIOS reservations, bank manager code/data, stacks, gateways, and optional allocations.
- Preserve current published assets and tags; do not infer an OS version bump.
- Separate cpmsim model evidence, actual-firmware emulator evidence, and physical-hardware evidence.
- Assign release versions only after a capability is designed and qualified.
