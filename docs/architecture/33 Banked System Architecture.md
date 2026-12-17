# BetterCP/M Banked 1.0 system architecture

**Stage 5A decision record · 16 December 2026 · branch `2.0`**

This specification defines the Banked subsystem boundaries, ownership rules
and release scope. The [roadmap](../engineering/2.0-ARCHITECTURE-ROADMAP.md)
sets the order of work and the evidence required at each stage. The trial
reports describe individual builds. A decision here does not qualify a
production image or assign a public binary interface.

The [architectural principles](01%20Architectural%20Principles.txt) and
the CP/M 2.2 application contract remain in force. Keep Function 12 at
`22h`, preserve the native 32-user disk format and run existing CP/M
applications without requiring BetterCP/M extensions. Share portable
behaviour with Standard. Standard retains its own releases, RSX 1, PDS,
memory guarantees and platform bindings. Review shared fixes on both
branches. Banked RSX 2.0 has no RSX 1 binary compatibility requirement.

## 1. Composition and ownership

The [logical architecture](34%20Banked%20Logical%20Architecture.md)
defines ten subsystems. Its diagrams show operational dependencies,
system-wide infrastructure and the hierarchy used for subsystem design.
The same numbers identify the owners below.

For each component, make three separate decisions. Choose its build inputs,
its placement in memory and when it may be replaced. Keep the native system
bootable with runtime loading disabled.
Use direct calls for fixed dependencies in the same bank. Use a bank gate
when mapping changes and a managed service binding when a provider can
change. Several responsibilities can share one binary or bank.

| Owner | Contract | Binding and lifetime |
| --- | --- | --- |
| 01 Command Processor (CCP) | Prompt, editing, grammar, command expansion, CPX dispatch and presentation | Resident outside the TPA, replaceable at installation or boot |
| 02 Program Execution | COM loading, application vectors, entry and warm return | Permanent, independent of the selected CCP |
| 03 BDOS | CP/M calls, visible drive/user, FCB and DMA results, errors and compatibility | Permanent CP/M 2.2 implementation |
| 04 System Services | Named directories, search path, variables and other published operations | Owner stays available for the lifetime of its data |
| 05 Filesystem Services | Resolve logical drives, own mount identity and coordinate media changes | Permanent routing and native CP/M support |
| 06 I/O Services | Character and block routing, device discovery, drivers, terminal personality, rendering and capabilities | Permanent routing, built-in or installed drivers, one active monitor and a basic fallback console |
| 07 Module Management (RSX 2.0) | Admit, bind, call and safely retire separately managed code | Boot or runtime according to the component contract |
| 08 Configuration and Initialization | Validate startup settings, apply defaults, own the interactive recovery console and startup log | Recovery choices apply to one boot |
| 09 Memory Management | Memory ownership, mapping, interbank transfers and accounting | Bank manager fixed for the boot |
| 10 Platform BIOS | Hardware operations, bank-selection primitives, interrupt entry, raw boot reads and basic console I/O | Fixed for the boot |

A permanent service can live in a private bank. Keep the implementation
free to change placement without changing the caller's view of an operation.
Expose service operations and bounded results. Avoid dependencies on
another component's internal labels, buffers or bank numbers.

## 2. Build, configuration and startup

The system builder is a host tool. It selects compatible components,
symbols, layout, resource limits and boot order for each installed profile.
The host build produces a complete CP/M 2.2 reference system from maintained
sources. It must be possible to build and boot it without running an
application test to assemble or patch the OS. Preserve experimental builds
as regression controls. Record input identities, selected components,
entry points, bank maps, memory peaks and output hashes.

Validate required code **and data** references, driver identity, unit,
interface compatibility, sizes and placement. Decode the resulting image
and compare actual bindings with requested ones. Reordering linked drivers
must preserve the requested assignments or fail generation. This is the
practical lesson of the TurboDOS system-generation experiment in which
changing link order silently redirected the assigned drives.

CONFIG owns the proposed configuration. Each subsystem validates its
part before activation. Reject an invalid change without disturbing the
working configuration. A future `CONFIG.SYS` can select an installed
profile and supply options through the same validation path. Keep text
syntax open and retain one operational interpretation of each setting.

1. Establish a known mapping, stack, raw boot reader and basic console
   independently of optional services. A driver required to fetch its
   own image must be built in, preloaded or independently reachable.
2. Offer deliberate recovery entry before any configurable module runs.
   Validate the selected configuration and admit required components
   first. A missing required system-disk mapper prevents normal startup.
3. Admit the default group with a defined fallback. An optional failure
   leaves existing services usable. Start the selected resident CCP and
   run the configured cold-start command once.
4. On warm return, reestablish the OS mapping and stack, retire transient
   references, reset caller DMA and transient terminal parsing, validate
   resident bindings and return to the selected CCP. Keep live session
   values. Skip cold-start commands. Enter recovery on damaged bindings.

Follow the [bootstrap policy](../engineering/2.0-RSX-BOOTSTRAP.md) and
[resident lifecycle](../engineering/2.0-RSX-LIFECYCLE.md). The cold
admission trial ends before the CCP starts. Integrated boot, application
execution and warm return remain a separate proof.

### Interactive recovery console

BetterCP/M Banked 1.0 shall provide a minimal interactive recovery console.
Configuration and Initialization owns the dialogue and boot decisions.
The Platform BIOS supplies raw input, output and boot reads. Recovery must
work without the CCP, mounted filesystems, logical A:, the configured
terminal monitor, optional modules or a debugger. A platform must document
how to request recovery during startup, including after a module hung on
the previous boot.

| Condition | Required behaviour |
| --- | --- |
| Operator requests recovery | Enter before applying the suspect configuration or invoking its modules. |
| Invalid startup selection or failed required dependency | Report the failing step and enter recovery. Keep normal startup blocked until a complete required set validates. |
| Failed default group | Record the failure and continue with validated required services and the basic console. |
| Damaged live bindings on warm return | Close dispatch. Reestablish a known boot context for recovery. Never resume the damaged set. |
| Failure before a usable recovery environment exists | Give a raw diagnostic where possible and stop for a restart from known-good media. |

Let the operator inspect startup status and available configuration,
request a minimal boot, temporarily suppress a nonessential module,
retry initialization or reboot. A minimal boot retains all dependencies
of the selected system profile. For example, if the system disk needs
FDF, suppressing FDF cannot recover it. Never guess a sector mapping.
Retry from a known state, validate the entire candidate again and run
cold-start commands only after successful admission.

Overrides expire at the next cold boot. Leave the saved installation
untouched so the operator can test a change before saving it through
CONFIG. Allow for later selection of a last known-good configuration.
Automatic rollback, configuration editing and filesystem repair in the
console are outside 1.0. Command spelling and the entry key remain open.

Recovery shall cost **zero bytes of permanent application TPA**. Reclaim
temporary workspace before launching a program. Evaluate reserved raw boot
records and reuse of boot memory against measured space and failure cases
before fixing image placement. A recovery image must be reachable without
the components it is meant to diagnose.

### Diagnosability

Diagnosability is a system-wide architectural principle. Each subsystem
owns the facts it reports. Publish bounded, read-only queries with defined
availability, result lifetimes and failure responses. Recovery is the
first consumer. System utilities such as `STAT` and independent tools shall
be able to use the same definitions without knowing private layouts.
Report unavailable information explicitly. Never call an uninitialized
or failed provider to explain its own failure.

Configuration and Initialization keeps a bounded startup event log.
Record the step, component, outcome and failure reason where known,
including fallback decisions. Preserve the cause of a failed attempt for
inspection and indicate when history is incomplete. The log records past
events. Consult the current owner for live bindings and allocations.
Essential diagnostics must survive loss of the normal device route.

## 3. Banking and application execution

Use emulated z80pack cpmsim as the reference. In its three-bank trial,
bank 0 holds the private OS, bank 1 the transient and bank 2 resident
providers. Those are profile choices. Keep hardware registers, firmware
reservations and interrupt constraints inside platform adapters. Check
the emulated RomWBW/RC2014 map early. Its Standard sector-staging bank
alone does not establish Banked execution.

- Keep only required vectors, transitions, transfer space, stacks and
  justified compatibility data in protected common memory. Preserve the
  application-owned portion of common RAM on every call. Document each
  exception, size, owner and lifetime.
- Interpret every address in its caller's mapping. Validate the whole span,
  including wrap and split crossings. Keep a private OS DMA area. Transfer
  only the documented input and result bytes, respecting FCB/DMA overlap.
  Preserve the [call and return rules](../engineering/2.0-BANK-CALLS.md)
  for registers, stacks, nested callbacks and refusal paths.
- Require separate evidence for polling and interrupts. A terminal callback
  may run while another service in the same bank is suspended. Give it a
  safe stack and direct backend. Prevent recursive entry through BDOS.
- Target 62 KiB of usable TPA for release. Pursue 63 KiB only where the
  platform permits it without sacrificing features, compatibility,
  extensibility, maintainability or performance. A 62 KiB COM fills
  `0100h–F8FFh`, leaving 1,792 protected bytes. The [NDR trials](../engineering/2.0-CONSOLE-NDR.md)
  leave 304 bytes free with caller buffers and 48 with packed names.
  Recompute these figures on the complete installed profile, including
  temporary allocations during module changes.

The CCP submits the resolved executable, execution context, command tail
and default FCBs. Execution services validate the load, construct page zero,
set up the entry stack, transfer control and report errors or return to a
documented CCP entry. Preserve the full drive/user snapshot. The packed
page-zero byte alone cannot distinguish B15 from B31.

The [console fixture](../engineering/evidence/2.0-console/console.mac)
still uses `CCP_STKTOP`, `CCP_BOOTCMD` and CCP error strings. Replace those
dependencies with the launch and restart contract. The alternate CCP owns
its own stack and messages. Prove source substitution first. Claim drop-in
replacement only after the installed CCP changes with byte-identical
kernel, BDOS and BIOS binaries.

### Extended memory

**Decision · 18 December 2026.** BetterCP/M Banked 1.0 must be aware of
extended memory. The TPA remains the program's ordinary address space.
Extra private RAM can hold data outside that view. Switching banks
changes which bytes the CPU sees at a given address.

Memory Management owns the bank inventory and all reservations. The
platform describes the usable private regions and firmware exclusions.
Count shared RAM once. A fixed profile may declare its reservations at
boot. Account for OS, application and resident service storage before
offering any spare capacity. An optional RSX or debugger must reserve
through the same owner. No component may assume that an unselected
bank is free.

Boot, recovery and normal CP/M operation must work with zero spare
banks. Preserve the TPA target and account for any common code, stack
or buffer costs. Keep bounded transfers and restoration of the caller's
mapping in Memory Management. An optional service can later manage
application handles, quotas and lifetimes.

The [roadmap](../engineering/2.0-ARCHITECTURE-ROADMAP.md#extended-memory-scope)
records the Stage 6 investigation and the provisional Banked 1.1 scope.

## 4. I/O and terminal services

Core I/O supports independently developed physical and virtual devices.
A driver can supply several named instances. CONFIG maps logical roles to
compatible instances. Clients can discover available instances and their
capabilities. Readiness is a separate observation. Adding a device of a
supported class must require no CCP, BDOS or core I/O edits.

Preserve BDOS character semantics, direct BIOS entry points and IOBYTE
selection for `CON:`, `RDR:`, `PUN:` and `LST:`. Additional instances need
no new IOBYTE selectors. Reject unsupported assignments before changing
a route. Review device names alongside PIP operands and named directories
before fixing syntax. Character and block drivers have distinct operations.
The filesystem owns the interpretation of local media.

For a console route, BDOS output and public BIOS console calls must reach
the same active terminal personality. MCON handles the terminal protocol.
The renderer implements display effects. [TCAP 2](../engineering/TCAP-Direct-ABI.md)
offers portable operations for the same provider on eligible routes.
Change the binding and capability facts together while idle. Retain a
raw fallback independent of the monitor. Direct port and video-memory
access bypass these interfaces. Banking alone provides no I/O isolation
or guarantee that a remote session sees such output.

## 5. One route per logical drive

**BetterCP/M Banked 1.0 must support all sixteen logical drives, A: through
P:, simultaneously.** Each letter is independently configurable. An
installation may leave any letters unassigned, including gaps between
assigned drives. Logical capacity is independent of the number of physical
devices, driver instances and filesystem providers.

**Drive tables reside in private banked memory.** Keep the logical drive
map, native drive records, format bindings and per-drive state there.
Adding a drive must consume no additional protected common RAM or reduce
the TPA. Where a CP/M interface returns a pointer, provide a caller-visible
view for its documented lifetime. Never expose an address that becomes
inaccessible on return or maintain a second set of drive tables in common
memory.

The CCP, loader and applications must agree on the effective drive. Validate
each caller in its own context, then resolve an explicit or default drive
through one live binding before acquiring the native
[`UB_CONTEXT`](../../src/bdos/unified.mac). Fail an absent drive cleanly.
An explicit source on another drive must not change where an application
opens an unqualified data file.

For local CP/M media, preserve [disk-state normalization](28%20Disk%20State%20Normalization.txt).
CONFIG uses the existing diskdefs-derived format catalogue to construct
a complete BIOS-owned binding for each native drive. Reference that binding
from the route. Replacing a catalogue must never reinterpret mounted media.
One generic CP/M implementation handles differing formats. Keep the native
BDOS extent and record path, DPB, allocation vector, sector translation and
BIOS selection intact. Preserve the documented visibility and lifetime of
application-facing pointers, including Functions 27 and 31.

The live volume owns mount identity and the lifetime of derived state.
Before detaching, resolve pending writes and active users or refuse the
change. Invalidate obsolete searches, login state, allocation data and
cached sectors on a successful change. Prevent old references from reaching
a replacement medium. Keep the driver and provider available until all
dependent work ends. Apply the [storage correctness requirements](../engineering/Storage-Correctness.md).

A filesystem provider supplies file operations. A USB storage driver
could supply blocks to either CP/M or FAT. A network file service might
supply records without local blocks. Preserve a private dispatch boundary
and direct native calls. After the two-disk proof, test a read-only
provider without disk geometry by loading a fragmented COM and copying
a file to native media through ordinary applications. Use that evidence
before publishing a provider ABI. Foreign media support, a general VFS
and live filesystem replacement are outside the 1.0 release requirements.

## 6. Command environment and persistent state

The default CCP integrates line editing, history, named directories, PATH,
system variables, configurable prompts, multiple commands, substitution,
SUBMIT, XSUB and CPXs with program execution. Keep the CPX command contract
distinct from resident services. An alternate CCP may choose which services
to use. Utilities must be able to access published services independently
of the selected shell.

The CCP formats prompts. CONFIG supplies the cold default and a session
override survives warm return. Use live values and a bounded rendered line
for editing. Preserve plain text on limited terminals. TCAP 2 defines
strong emphasis. General colour needs a separately advertised capability.
The [startup trial](../engineering/2.0-CONSOLE-STARTUP.md) used 192 bytes
of history with variables and multiple command lines disabled. Test the
intended features together before selecting release defaults.

Each data structure has one authoritative owner. Use private storage and
published access operations, preferably with caller buffers. Keep a
required owner resident while clients depend on it. If an optional owner
is removed, its clients must handle absence. Data required beyond removal
needs a defined surviving owner before the transfer can proceed.

| Lifetime | Examples | Boundary |
| --- | --- | --- |
| Application | Caller buffers, open contexts, service grants | Resolve pending work and retire references on termination |
| Command environment | History, queued commands and script progress | Preserve across normal returns and apply cancellation rules on abort |
| Session | Variables, PATH, named directories and prompt override | Preserve across warm return and clear personal state on logout |
| Mount | Native geometry binding, derived allocation state and cache | Resolve writes and invalidate derived state on media change |
| Installation | Saved settings, profile and startup selection | Change only through a validated save or installation |

Retain the PDS worker as a control for initialization, validation and
binding while moving Banked data to its owners. No dedicated shared data
bank, distributed allocator or general state migration protocol is required.

## 7. Module policy

The build selects fixed dependencies. The installation selects a supported
profile. RSX 2.0 owns admission, relocation, discovery, binding and retirement
of independently managed code. The receiving subsystem defines its operations.
A built-in provider can implement the same contract without a loader.

### Independent third-party extensibility

BetterCP/M Banked shall permit third parties to develop, version and
distribute compatible RSX 2.0 modules independently of OS releases.
Published interface definitions, documentation and development tools
must suffice without access to OS source or private build files. Users
must be able to install and run those modules without modifying,
recompiling, relinking or regenerating the operating system. This
requirement applies equally to cold-boot and runtime loading.

A module may introduce a service unknown when the OS was built. The
module declares its identity, compatibility, resource needs, dependencies,
relocation information, entry points, lifetime rules and exported services.
The manager validates these declarations and registers accepted exports.
Applications and other modules discover and call them through the published
service interface. A new service requires neither a dedicated BDOS function
number nor a change to the OS dispatch code.

The prototype's build-selected catalogue can describe the initial set.
An installation must also admit compatible additions absent from that
catalogue. Any required registration or catalogue update must be possible
independently of the OS build. A cold-only addition may require a restart.
The existing compatibility, capacity and dependency checks still apply.

### Admission and lifetime

Choose required, default or optional status separately from load time and
removal policy. A required boot driver can be pinned. A default monitor can
fall back to the basic console. A service loaded on demand can remain until
cold boot. A removable service must prove safe retirement.

Validate the module identity, interface version, platform requirements,
entry points, dependencies and private storage before exposing a candidate
set. Resolve published operations through the service directory. A caller
must be able to detect an absent or incompatible service without touching
the provider's private state. Refuse removal during an active
call, outstanding callback, transfer, mounted dependency or retained binding.
Disable stale grants and require rediscovery after changes. On failure retain
the previous working set. Use the [banked service rules](../engineering/2.0-BANK-SERVICES.md)
and qualify real transitions with the CCP running. Leave the experimental
BRSX format, public identifiers, driver entry points and binary layouts open
until representative modules pass Stage 6. Keep service interfaces independent
of particular bank numbers.

## 8. Family and future compatibility

Allow an operator to select a complete, validated installation through
configuration. Profiles may select different images built from shared
sources. Keep CP/M compatibility, terminal personality, CCP choice and
disk interpretation independent.

- **BetterCP/M+** remains a future [CP/M 3 compatibility](../engineering/CPM-22-AND-3-COMPATIBILITY.md)
  decision. Keep unrelated components free of private BDOS assumptions.
  Never reinterpret a mounted native disk by changing the application
  personality. Reserve no bank for a second BDOS in 1.0.
- **BetterRCP/M** is a future remote-access profile of the common system.
  A remote file requester and a host running a caller's programs have
  different responsibilities. Require communications, authentication,
  authorization and accounting for the remote profile. Keep account,
  connection, session, open-file and lock ownership explicit. An application
  return preserves the login. A disconnect must reconcile writes and locks,
  retire access and clear personal state before the next caller. Preserve
  independent sysop recovery. BetterRBBS can consume that session.
- **BetterDE/BUG** is a prospective, independently released, optional
  bank-resident debugger. Keep application, module and OS service
  boundaries suitable for future instrumentation without redesigning
  unrelated subsystems. Allow an independently installed RSX 2.0 tool to
  consume published diagnostics. Banked 1.0 requires neither the debugger
  nor speculative tracing hooks, reserved debugger memory or a debug ABI.
  Boot, recovery and ordinary operation must work with it absent.

Keep installation and restart boundaries usable by future replacements.
Live CCP or BDOS switching, automatic dependency solving and unrestricted
hot replacement are deferred. A new implementation must identify its
user benefit, memory and call costs, failure path and compatibility tests
before expanding the release scope.
