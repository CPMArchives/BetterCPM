# BetterCP/M Banked 1.0 logical architecture

**Adopted 16 December 2026 · Ten principal subsystems**

The logical architecture identifies who does the work when a user enters
a command, a program requests a service or the system starts. The three
diagrams answer different questions.

- [Overall logical architecture](#overall-logical-architecture) shows how requests move through the OS.
- [System-wide infrastructure](#system-wide-infrastructure) shows how the system configures, extends and supports those operations.
- [Architectural hierarchy](#architectural-hierarchy) groups the [ten principal subsystems](#ten-principal-subsystems) by responsibility.

The numbers identify logical owners throughout this document and the
[Banked system architecture](33%20Banked%20System%20Architecture.md).
Several owners can share a binary, a source tree or a bank. A single
subsystem can also contain several independently distributed modules.
Placement and replacement policy are separate decisions.

This is the Banked 1.0 design. The [engineering roadmap](../engineering/2.0-ARCHITECTURE-ROADMAP.md)
tracks implementation and qualification. For example, the Stage 5B
[reference build](../engineering/2.0-REFERENCE-BUILD.md) uses B: for file
operations and a fixed NDR catalogue. The design requires sixteen logical
drives and independent third-party extension.

## Overall logical architecture

Read an arrow from the caller to the service it uses. The labelled launch
and return arrows show transfers of control. The user, applications and
hardware sit outside the OS. The CP/M application interface is the contract
at the point where a program requests a service.

```mermaid
flowchart TD
    User["User"] --> CCP["01 Command Processor (CCP)"]
    CCP --> Exec["02 Program Execution"]
    Exec -->|Starts| App["CP/M application"]
    Exec -.->|Warm return| CCP
    CCP --> BDOS["03 BDOS"]
    Exec -->|Reads COM file| BDOS
    App -->|CP/M system calls| BDOS
    CCP --> Shared["04 System Services"]
    BDOS --> Shared
    BDOS -->|Files and records| FS["05 Filesystem Services"]
    BDOS -->|Character requests| IO["06 I/O Services"]
    FS -->|Local block requests| IO
    IO --> BIOS["10 Platform BIOS"]
    BIOS --> HW["Hardware"]
    classDef outside fill:#e5e7eb,stroke:#8994a3,color:#253246
    classDef command fill:#dbeafe,stroke:#608bc4,color:#173761
    classDef services fill:#d1fae5,stroke:#43977b,color:#124b36
    classDef platform fill:#ffedd5,stroke:#cf9050,color:#743b12
    class User,App,HW outside
    class CCP,Exec command
    class BDOS,Shared,FS,IO services
    class BIOS platform
```

The diagram follows the ordinary BDOS paths. CP/M programs can also call
public BIOS entry points directly. A BIOS console call and a BDOS console
call must reach the same active terminal personality. Direct hardware
access can bypass both. A provider that supplies remote records may have
no local block device.

### Following a command

Suppose the prompt is `B31>` and the user enters `BIG`.

1. **Interpret.** The CCP checks its own commands and offers the command
   to its configured CPXs in order. If none accepts it, the CCP looks for
   `BIG.COM` using the applicable search rules. A CPX that handles the
   command can finish here without launching a COM program.
2. **Launch.** The CCP passes the resolved program and the caller's context
   to Program Execution. The loader uses BDOS file operations to check
   the size, read records and close the executable. Loader and application
   file requests use the same logical drive bindings.
3. **Run.** Program Execution prepares the CP/M entry environment and hands
   control to the program. When BIG prints its result, BDOS sends the
   character request to I/O Services. The program can make that request
   independently of which CCP launched it.
4. **Return.** Program Execution retires the transient's references,
   restores the OS context and hands control back to the selected CCP.
   The CCP renders the next prompt. A warm return preserves the full
   drive and user number, including the distinction between B15 and B31,
   and skips cold startup.

## System-wide infrastructure

The dashed arrows describe responsibilities that apply across multiple
subsystems. The solid arrow shows where Memory Management obtains the
machine-specific operations it needs. The host system builder prepares
the installation before boot and sits outside the running OS.

```mermaid
flowchart TD
    Config["08 Configuration and Initialization"]
    Manager["07 Module Management (RSX 2.0)"]
    Memory["09 Memory Management"]
    subgraph Operations["Operational subsystems"]
        direction TB
        Command["01 Command Processor and 02 Program Execution"]
        Calls["03 BDOS and 04 System Services"]
        Devices["05 Filesystem Services and 06 I/O Services"]
        Command ~~~ Calls ~~~ Devices
    end
    Config -.->|Applies validated settings| Operations
    Manager -.->|Manages eligible extensions| Operations
    Memory -.->|Provides memory and transfers| Operations
    Memory -->|Uses mapping primitives| BIOS["10 Platform BIOS"]
    classDef infrastructure fill:#ede9fe,stroke:#9676ce,color:#452879
    classDef command fill:#dbeafe,stroke:#608bc4,color:#173761
    classDef services fill:#d1fae5,stroke:#43977b,color:#124b36
    classDef platform fill:#ffedd5,stroke:#cf9050,color:#743b12
    class Config,Manager,Memory infrastructure
    class Command command
    class Calls,Devices services
    class BIOS platform
```

Consider an independently supplied serial driver. CONFIG proposes its
assignment to `LST:`. RSX 2.0 checks the module and its dependencies,
loads it and publishes its entry points. Memory Management supplies the
required storage and mapping. I/O Services checks that the device accepts
output, activates the route and sends characters to it. RSX 2.0 must keep
the driver available while the route or an operation depends on it.

The same device contract can be implemented by a built-in driver.
Ordinary output requires no new installation decision. Command extensions
use the CCP's own dispatch contract.

### How recovery and diagnostics fit

Suppose the configured monitor fails during startup. Configuration and
Initialization records the failure, RSX 2.0 admits the validated required
set alone and I/O Services falls back to the basic BIOS console. At the
prompt, the startup log can explain **why** the monitor failed while the
live device assignment tells the operator **which console is active now**.

The [diagnosability principle](33%20Banked%20System%20Architecture.md#diagnosability)
applies across the ten subsystems. The recovery console, `STAT` and a
future BetterDE/BUG can ask the same owners for the same facts. For
example, Memory Management reports the memory map and bank ownership,
Module Management reports admission and active services, and I/O Services
reports device assignments. During early recovery only a subset may be
available. The bootstrap can still report its own progress and failures.

## Architectural hierarchy

Here the lines mean **belongs to**. The four groups organize the ten
subsystems for study. They introduce no extra dispatch layers. The numbers
are stable references, independent of boot order and BDOS function numbers.

```mermaid
flowchart LR
    OS["BetterCP/M Banked"]
    OS --- Commands["Command and execution"]
    OS --- Services["Operating system services"]
    OS --- Infrastructure["System infrastructure"]
    OS --- Platform["Platform abstraction"]
    Commands --- CCP["01 Command Processor"]
    Commands --- Exec["02 Program Execution"]
    Services --- BDOS["03 BDOS"]
    Services --- Shared["04 System Services"]
    Services --- FS["05 Filesystem Services"]
    Services --- IO["06 I/O Services"]
    Infrastructure --- Manager["07 Module Management"]
    Infrastructure --- Config["08 Configuration and Initialization"]
    Infrastructure --- Memory["09 Memory Management"]
    Platform --- BIOS["10 Platform BIOS"]
    classDef root fill:#173761,stroke:#173761,color:#ffffff
    classDef command fill:#dbeafe,stroke:#608bc4,color:#173761
    classDef services fill:#d1fae5,stroke:#43977b,color:#124b36
    classDef infrastructure fill:#ede9fe,stroke:#9676ce,color:#452879
    classDef platform fill:#ffedd5,stroke:#cf9050,color:#743b12
    class OS root
    class Commands,CCP,Exec command
    class Services,BDOS,Shared,FS,IO services
    class Infrastructure,Manager,Config,Memory infrastructure
    class Platform,BIOS platform
```

## Ten principal subsystems

### 01 Command Processor (CCP)

The replaceable CCP owns the user interface and command language. It
formats the prompt, edits input, recalls history, expands variables,
processes multiple commands and substitutions, and integrates SUBMIT
and XSUB. It recognizes built-ins, dispatches Command Processor Extensions
(CPXs) and resolves transient commands. **CPXs belong inside the command
environment.** Independently authored CPXs extend the selected CCP's
vocabulary. An alternate CCP may choose its own extension mechanism.

### 02 Program Execution

Program Execution owns the transition from a resolved command to a
running application and back. It validates the load, prepares page zero,
the command tail, default file control blocks (FCBs), entry vectors and
stack, and transfers control. It reports load errors and handles
termination and warm return through a documented CCP entry point.
This responsibility survives replacement of the CCP. The
[execution model](09%20Program%20Execution%20Model.txt) allows one
transient program at a time.

### 03 BDOS

BDOS interprets and dispatches CP/M system calls. It owns caller-visible
drive and user state, FCB and DMA behaviour, results, errors and the
extended system-call conventions. Banked 1.0 preserves CP/M 2.2 semantics
and the Function 12 response of `22h`. A file request carries these
semantics into Filesystem Services. Character requests go to I/O Services.

### 04 System Services

This subsystem publishes facilities shared across programs and command
processors, including named directories, PATH and system variables.
An application can consult a published value regardless of the selected
CCP. For example, System Services supplies the value of a variable and
the CCP decides how to expand it in a prompt. Each additional service
needs an identified owner, interface and lifetime.

### 05 Filesystem Services

Filesystem Services resolves logical drives, selects providers, owns
mount identity and coordinates media changes and invalidation. All
sixteen drives A: through P: can be configured independently and used
simultaneously. Drive tables reside in private banked memory.

The native CP/M provider uses the BIOS-owned binding constructed for each
drive from the diskdefs-derived catalogue. Different native formats share
one implementation. Additional providers belong within this subsystem.
The [drive contract](33%20Banked%20System%20Architecture.md#5-one-route-per-logical-drive)
leaves FAT and network filesystems as future options.

### 06 I/O Services

I/O Services owns device discovery, capabilities, assignments, routing,
redirection, readiness and buffering. Character I/O, block I/O, serial
communications, terminal services and device drivers are parts of this
subsystem. For console output the monitor interprets the terminal protocol,
the renderer produces display effects and TCAP exposes portable operations.

The Platform BIOS supplies a basic console before the normal monitor
or any optional module starts. I/O Services retains this raw fallback
if the selected monitor fails. If a required system-disk mapper fails,
normal startup stops and the same console can report the cause. The
[RSX bootstrap trial](../engineering/2.0-RSX-BOOTSTRAP.md) prints a
diagnostic and halts in that case. The Banked 1.0 design adds the
interactive recovery dialogue under subsystem 08.

### 07 Module Management (RSX 2.0)

RSX 2.0 manages admission, loading, relocation, registration, discovery,
binding, activation and safe retirement. It checks compatibility and
dependencies and enforces the module's lifetime rules. The receiving
subsystem defines what the extension does.

Third parties must be able to develop, distribute and install compatible
modules, including new services, without rebuilding the OS. This applies
to both boot-time and runtime loading. A module can remain resident for
the entire boot. The [module policy](33%20Banked%20System%20Architecture.md#7-module-policy)
sets the conditions for removal and replacement.

### 08 Configuration and Initialization

CONFIG owns proposed settings and saved installation choices. Each
subsystem validates the part it will operate. Startup establishes basic
recovery access, activates required and default components, applies
device and drive assignments, starts the selected CCP and runs the
cold-start command once. Invalid changes leave the working configuration
intact. A future `CONFIG.SYS` can select a profile through these same
checks. Its text syntax remains open.

This subsystem owns the [interactive recovery console](33%20Banked%20System%20Architecture.md#interactive-recovery-console).
An operator can interrupt startup before configured modules run or
enter recovery automatically on a required startup failure. From there
the operator can inspect the failed attempt, select a minimal viable
configuration and retry without editing the saved installation.

### 09 Memory Management

Memory Management discovers available memory, allocates banks and tracks
ownership of application space, common memory, private OS storage and
module allocations. It manages mapping, address validation and transfers
between banks. The platform supplies the operations to change the hardware map.
Physical bank numbers and split addresses belong to individual platform
profiles.

Banked 1.0 requires [extended-memory awareness](33%20Banked%20System%20Architecture.md#extended-memory)
within this subsystem. Memory Management is the single authority for
reservations, including those requested by RSXs and a future debugger.
A platform with no spare banks remains usable. A future allocation
service can build on this inventory without changing the CP/M application
interface or adding an eleventh subsystem.

### 10 Platform BIOS

The Platform BIOS supplies machine initialization, firmware interfaces,
hardware access, bank-selection primitives, interrupt entry and basic
recovery I/O. It isolates platform-specific operations behind defined
interfaces. For instance, I/O Services chooses the device for a logical
role and the platform supplies the hardware operations the driver needs.

## Persistent system state

Each data structure has one authoritative owner. Other components use
published operations to read or change it. State can survive a program
return without being written to disk. The lifetime of each value determines
when it must be retained, invalidated or reconstructed.

| State | Logical owner | Lifetime and handling |
| --- | --- | --- |
| Command history, queued commands and script progress | 01 Command Processor or its designated history service | Preserve history on warm return. Apply command cancellation rules on abort. |
| Execution context and application grants | 02 Program Execution, coordinated with each granting service | Restore the caller's context and retire transient references on termination. |
| Current drive, user area and caller DMA | 03 BDOS | Preserve the full drive/user context across warm return. Reset transient DMA. |
| Named directories, PATH and system variables | 04 System Services | Retain live session values on warm return. Clear personal state on logout. |
| Prompt override | 01 Command Processor | Use the session override until cleared. CONFIG supplies the cold default. |
| Logical drive routes, mount identity and derived allocation state | 05 Filesystem Services | Resolve outstanding work before detaching. Invalidate stale state on media change. |
| Native geometry and physical unit binding | 10 Platform BIOS | Maintain the validated native binding referenced by the logical route. |
| Active device assignments and terminal state | 06 I/O Services | Keep validated routes on return. Reset transient terminal parsing. |
| Service directory, module registrations and dependencies | 07 Module Management | Publish valid entries only. Retire obsolete grants and require rediscovery after changes. |
| Saved configuration, installation profile and startup selection | 08 Configuration and Initialization | Persist on validated save or installation. Apply defaults on cold start. |
| Startup log and temporary recovery choices | 08 Configuration and Initialization | Keep bounded history through warm returns. Clear it and discard temporary choices on the next cold boot. |
| Memory allocations and ownership records | 09 Memory Management | Retain storage while its owner needs it. Reclaim it on safe retirement. |

If clients still need a value, keep its owner resident or arrange a
surviving owner before removal. A client of an optional service must
handle its absence. The Persistent Data Segment (PDS) is one possible
storage mechanism. The [Banked state rules](33%20Banked%20System%20Architecture.md#6-command-environment-and-persistent-state)
retain the existing PDS worker as a reference for initialization and
validation without assigning all persistent data to a central store.
