# BetterCP/M

**[Standard 1.4.2 candidate](docs/releases/RELEASE-NOTES-1.4.2.md)** — Safer disk writes, accurate random I/O status and batch recovery. The downloads below remain the published versions.

**[BetterCP/M (Standard) 1.4.1](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.4.1) fixes a data integrity issue.** Rewriting an earlier part of a file on a disk with grouped extents could make later records unreadable while the file size still looked correct. Back up your images and install the matching 1.4.1 System and Utilities together for patched cpmsim, TRS-80 Model 4 or 64 KiB Model II. See [all platform downloads](https://cpmarchives.github.io/BetterCPM/#download).

**If you suspect damage, stop writing to the disk and preserve a full image.** The fix prevents the faulty close. Existing directory entries require separate recovery. Read the [maintenance advisory](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-RELEASE-NOTES.md) before attempting repairs.

BetterCP/M is a compact, maintainable CP/M-compatible operating system for Z80-class computers. Download the System package for your platform from [current downloads](#current-downloads), then follow the [quick start](#quick-start) below. Matching Utilities, complete Source and the four-manual Documentation collection are separate downloads. See the [documentation index](docs/README.md).

The project begins with CP/M 2.2 as its compatibility baseline while redesigning the operating system around explicit interfaces, documented state, reproducible builds, portable hardware boundaries, and independently testable subsystems. The objective is not simply to reproduce Digital Research CP/M source code, but to provide a clean and well-specified CP/M environment that remains practical on small 8-bit systems.

All nine Standard targets rebuilt from the 1.4.1 Source ZIP. Installation and cold boot tests used cpmsim and a Z80 core with simulated TRS-80 console and disk I/O. See the [qualification record](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-QUALIFICATION.json). Physical hardware remains untested.

The finalized visual design is defined in the [BetterCP/M Visual Identity standard](specifications/VISUAL-IDENTITY.md).

The [Command and Utilities Reference](docs/manuals/Command-and-Utilities-Reference.md) covers System Disk commands, resident commands, and primary/companion Utilities programs.

> [!IMPORTANT]
> **Deliberate departure from CP/M 2.2 in the development build.**
> After a file is deleted, stock CP/M can recreate a later extent when a
> program retries a random write through a stale file control block.
> BetterCP/M returns `03h` and refuses the repeated extent switch, keeping
> the file deleted. [See the compatibility decision and recovery guidance](docs/user/CPM22-STALE-FCB.md).

## Goals

BetterCP/M is designed around several principles:

- strong CP/M 2.2 application and programming compatibility;
- a compact resident system and at least 56 KiB unloaded TPA on the qualified flat-64K targets, with a documented 53 KiB Model 4 exception;
- clear interfaces between the CCP, BDOS, BIOS, extensions, and hardware-dependent code;
- portable system code separated from machine-specific support;
- reproducible system and disk-image builds;
- explicit, inspectable configuration instead of undocumented system state;
- support for ROM-resident immutable code with mutable system state held in RAM;
- loadable command and resident extensions through CPX and RSX facilities;
- compatibility requirements backed by an executable conformance suite;
- native CP/M development and system-generation paths alongside modern cross-development tools.

BetterCP/M retains the familiar CP/M model of drives, user areas, FCB-based file access, transient `.COM` programs, BDOS calls, and BIOS services while providing a more structured foundation for extending and maintaining the system.

## The AI Elephant in the Room

### Does BetterCP/M Use AI?

Yes. Artificial intelligence has been used extensively in the implementation of BetterCP/M, including the production of its Z80 assembly-language source code. That may mean BetterCP/M is not for you. If you're still interested, read on.

### So Is BetterCP/M Vibe-Coded?

No. BetterCP/M is not [vibe-coded](https://x.com/karpathy/status/1886192184808149383). It is much closer to an [agentic coding](https://martinfowler.com/bliki/AgenticProgramming.html) project.

AI has been used extensively during the implementation phase of BetterCP/M, but the project's goals, scope, compatibility baseline, system design, architecture, interfaces, behavioral requirements, compatibility policy, acceptance criteria, and release requirements are human-directed. AI is used primarily to translate those requirements into code and to assist with analysis, testing, and documentation.

Generated code is not accepted merely because it assembles, boots, or appears to work. BetterCP/M is developed against explicit specifications, compatibility requirements, regression tests, reproducible-build requirements, and qualification criteria.

For a detailed explanation of how artificial intelligence is used in BetterCP/M, its limitations, and the safeguards used around AI-generated code, see [`AI.md`](AI.md).

## Current system

Standard 1.4.1 is available for **patched z80pack `cpmsim`**, **TRS-80 Model 4** and **64 KiB TRS-80 Model II**. It provides a working BetterCP/M BIOS, BDOS, directory services, command processor, transient-program loader, resident commands, CPX command extensions, and relocatable RSX services.

The system supports four physical drives, runtime disk-format assignment, ordinary CP/M drive/user operation, persistent command history, SUBMIT/XSUB operation, configurable disk services, and the standard CP/M file operations exercised by the project's compatibility suite.

Altair uses fixed Tarbell single-density geometry and a combined System/Utilities package; see the [Altair installation guide](docs/platform/ALTAIR-INSTALLATION.md) and [publication record](docs/releases/evidence/altair-1.3-publication/README.md).

CONFIG, DUP, SYSBUILD, and SYSGEN provide the implemented configuration, disk-management, system-generation, and installation path. Disk configuration uses BetterCP/M's FDF/FDB format-description architecture.

The unloaded complete-record COM limit is 57,344 bytes on cpmsim, Model II and Altair, and 54,272 bytes on Model 4. Model 4 startup loads the integrated ADM3A personality; cpmsim, Model II and Altair start with the basic console. Optional RSXs reduce TPA while loaded. See the platform guides for unloading/restoring the startup environment and FDB requirements.

1.1 adds numeric command PATH and TCAP 2.0 integrated ADM3A/VT52/ANSI personality/renderers. TCAP 1.0 was abandoned before release. Existing SCRN/SCX clients retain their separate backends. See the [1.1 release notes](docs/releases/RELEASE-NOTES-1.1.md) and [TCAP 2.0 contract](docs/engineering/TCAP-Direct-ABI.md).

BetterCP/M 1.2 added optional [named directories](docs/user/NDR.md), with a [512-byte protected provider and explicit memory accounting](docs/engineering/NDR-1.2.md). The feature is retained in 1.3. PDS 2.0 now composes HISTORY and optional MCL/VAR at cold boot; CONFIG F saves owner capacities for the next cold boot, and STAT MEM reports their memory cost.

Subsystems are versioned independently. See [`specifications/SUBSYSTEM-VERSIONING.md`](specifications/SUBSYSTEM-VERSIONING.md) and the authoritative assignments in [`metadata/subsystem-versions.tsv`](metadata/subsystem-versions.tsv).
Utility `/VER` output and independent build counters are defined in [`specifications/UTILITY-VERSIONING.md`](specifications/UTILITY-VERSIONING.md), with assignments in [`metadata/utility-versions.tsv`](metadata/utility-versions.tsv).

## IMSAI additive 1.3 release

The IMSAI Z80 / FIF platform has completed IMSAI-6 qualification: all 430 required
compatibility cards pass, with a 56 KiB maximum COM and runtime logical formats.
Matching **1.3** [media](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/BetterCPM-1.3-IMSAI.zip)
and [source](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/BetterCPM-1.3-IMSAI-Source.zip)
packages are published as additive assets; existing downloads and tags are unchanged.
The [publication record](docs/releases/evidence/imsai-8-publication/README.md)
records verified public downloads and preserved release identities. See the [IMSAI installation guide](docs/platform/IMSAI-INSTALLATION.md)
and [release readiness](docs/releases/IMSAI-1.3-READINESS.md). The package includes
the pinned offline serial-only emulator, ROMs, writable-session launcher and
source/notice companions. No physical hardware qualification is claimed.

## Future platforms

The [Platform Roadmap](docs/PLATFORM_ROADMAP.md) records existing baselines,
provisional P0–P3 priorities, and planned or exploratory ports. It distinguishes
bounded emulator validation, preliminary boot reports, and physical-hardware
status; all current testing is emulator-based.

## Current downloads

Choose matching 1.4.1 System and Utilities packages for cpmsim and TRS-80. The Altair download combines System and Utilities and has its own matching Source ZIP. The original platform Utilities ZIPs include primary and NOAH companion media, instructions and license notices.

| Platform | System | Utilities or source |
| --- | --- | --- |
| Patched cpmsim | [System](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-System-cpmsim.zip) | [Utilities](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-Utilities-1.4.1-cpmsim.zip) |
| TRS-80 Model 4 | [System](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-System-Model4.zip) | [Utilities](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-Utilities-1.4.1-Model4.zip) |
| TRS-80 Model II | [System](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-System-Model2.zip) | [Utilities](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-Utilities-1.4.1-Model2.zip) |
| Altair Z80 / Tarbell (1.3) | [System + Utilities](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/BetterCPM-1.3-Altair.zip) | [Matching Altair source](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/BetterCPM-1.3-Altair-Source.zip) |
| IMSAI Z80 / FIF (1.3) | [System + Utilities + launcher](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/BetterCPM-1.3-IMSAI.zip) | [Matching IMSAI source](https://github.com/CPMArchives/BetterCPM/releases/download/v1.3/BetterCPM-1.3-IMSAI-Source.zip) |

[Source](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-Source.zip) · [Four-manual Documentation](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-Documentation.zip) · [Checksums](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-SHA256SUMS.txt) · [Release index](https://github.com/CPMArchives/BetterCPM/releases/download/v1.4.1/BetterCPM-1.4.1-RELEASE.json)

Do not mix releases. An older BATCHIO.RSX can prevent XSUB from loading on cpmsim and Model II. The separate [1.3 platform packages](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.3) remain available for Altair, IMSAI, Cromemco, RomWBW and Kaypro II and IV. Earlier [1.2](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.2), [1.1](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.1), [1.0.1](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.0.1) and [1.0](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.0) downloads remain available and unchanged.

## Earlier release — BetterCP/M 1.0

[BetterCP/M 1.0](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.0) is published as seven ZIP downloads: two System packages, two Utilities packages, packaged Source, Documentation and optional Qualification Evidence. Packaging corrections preserve source and disk-image bytes while updating layouts, instructions and archive hashes; the accepted Documentation ZIP was built separately. Tag `v1.0` identifies qualified software merge `2842d0eb0732683d9280a38d576c3dba423cb893`, while the Documentation archive records commit `549378120a8220cf546deb9c7602cfb3f73b6b0e`.

The two released 1.0 platforms are:

- TRS-80 Model 4 / `trs80gp`;
- z80pack / `cpmsim`.

Both platforms have exact-artifact qualification, installation and file-preservation receipts under the lock. Model 4 qualification used trs80gp; physical Model 4 media transfer, Model 4D/4P and additional platforms remain outside those receipts.

The 1.0 system includes the normalized disk-state and FDF/FDB architecture, CONFIG/DUP/SYSGEN installation path, bounded persistent command history, CPX and RSX extension facilities, ordinary CP/M read-only/system/archive file attributes, and the native BetterCP/M clock-service architecture.

The production BetterCP/M private BDOS namespace occupies Functions 176–196, with current 1.0 services assigned at 176–183. Function 197 is reserved and undefined; 198–199 are non-public test selectors. Historical P2DOS Functions 200/201 remain outside the private namespace and are supplied through the P2DOS compatibility frontend.

Several larger extensions are deliberately outside the 1.0 boundary. These include named directories and PATH, a generalized dynamic PDS, filesystem timestamps, terminal-capability redesign, general bank-aware operation, and additional qualified platforms. They remain possible post-1.0 work rather than hidden prerequisites for the first release.

A bounded [terminal-monitor RSX](docs/architecture/31%20Terminal%20Monitor%20RSX.md)
was accepted for 1.0 on 2026-10-12 and implemented. It supplies a
loadable console personality through BIOS hooks and the existing startup-script
mechanism. The broader terminal-capability redesign remains post-1.0 work.

The authoritative scope and implementation sequence are defined by the [`BetterCP/M 1.0 Roadmap`](docs/releases/1.0-ROADMAP.md) and [`1.0 Implementation Contracts`](docs/releases/1.0-IMPLEMENTATION-CONTRACTS.md).

## 1.0 archive downloads

Get the seven ZIP packages from the [published v1.0 release](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.0):

**For the released build, download [BetterCPM-1.0-Source.zip](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-Source.zip).** This is the prepared Source package with matching source, native build material and the pinned dependency tar needed for offline reconstruction.

GitHub also adds **“Source code (zip)”** and **“Source code (tar.gz)”** automatically at the bottom of the release assets. Those are repository snapshots at tag `v1.0`, not the packaged Source download. They omit the packaged dependency tar and subsequent packaging/layout corrections. Use the named `BetterCPM-1.0-Source.zip` for released-source reconstruction; the automatic snapshots serve repository browsing.

| Package | Download and purpose |
| --- | --- |
| System — cpmsim | [BetterCPM-1.0-System-cpmsim.zip](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-System-cpmsim.zip) — System/work disks, platform instructions and the pinned offline runtime reconstruction kit. |
| System — Model 4 | [BetterCPM-1.0-System-Model4.zip](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-System-Model4.zip) — Bootable System and work DMKs with platform instructions. |
| Utilities — cpmsim | [BetterCPM-Utilities-1.0-cpmsim.zip](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-Utilities-1.0-cpmsim.zip) — Primary Utilities and NOAH companion disks, manuals and instructions for obtaining matching source separately. |
| Utilities — Model 4 | [BetterCPM-Utilities-1.0-Model4.zip](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-Utilities-1.0-Model4.zip) — Matching Utilities and NOAH companion DMKs, manuals and instructions for obtaining matching source separately. |
| Packaged Source | [BetterCPM-1.0-Source.zip](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-Source.zip) — Complete matching source in one consolidated tree, native build material, tools, pinned dependency tar and patches for offline reconstruction. |
| Documentation | [BetterCPM-1.0-Documentation.zip](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-Documentation.zip) — Four manuals, API chapters, examples and supporting guidance in Markdown/text form. |
| Qualification Evidence (optional) | [BetterCPM-1.0-Qualification-Evidence.zip](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-Qualification-Evidence.zip) — Historical qualification archives, engineering receipts and review records; restoration instructions are in the packaged Source ZIP. |

Verify all seven ZIPs against [BetterCPM-1.0-SHA256SUMS.txt](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-SHA256SUMS.txt). The [release notes](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-RELEASE-NOTES.md) and [exact-file index](https://github.com/CPMArchives/BetterCPM/releases/download/v1.0/BetterCPM-1.0-RELEASE.json) record current packaging identities and retained provenance.

Packaging corrections preserve the software source and disk-image bytes while changing ZIP layouts and hashes. All ZIP root folders now match their filenames without `.zip`; System and Utilities images use `images/cpmsim/` or `images/Model4/`. Utilities corresponding source is offered through the separate packaged Source ZIP. Its shared source tree is consolidated, its ZSM4 source archive is retained once, and optional historical evidence is a separate ZIP. Software and utility versions remain unchanged.

Some embedded source/build records retain historical “candidate” or “hold” wording. The published release establishes publication status; historical records do not override current download identities, usage instructions, licenses, known limitations or qualification boundaries. The original software lock records pre-correction archive identities, not current ZIP hashes.

## Quick start

Download the System ZIP for your platform; Utilities are optional and separate. Extract into a new directory, verify checksums, preserve the supplied images and run writable copies. With Utilities, use A: System, B: primary Utilities, C: NOAH companion and D: work. The cpmsim and Model 4 packages include blank work media; without Utilities, use separate writable copies for B:, C: and D:. Model II can boot its System image alone; follow its BCM2SS media instructions.

### Changing media safely

Close files on every drive sharing the medium and select an unaffected
drive. Use the platform's documented disk-change procedure. Exit the
emulator before replacing a backing file from the host. When the
platform has no supported live change procedure, restart from known
media. Reopen files from scratch after the change.

A program managing a supported disk change can use BDOS Function 13
to reset the disk system. For a selective reset, select an unaffected
drive first, use Function 37 with the affected drive mask, then reselect
the target. Construct fresh file control blocks. A reset cannot repair
an earlier overwrite.

**If a disk changed unexpectedly, stop writing.** A plausible directory
listing can coexist with stale allocation data. A new file can overwrite
part of an existing one. Preserve a copy of the affected medium before
attempting recovery. Check file contents and allocation ownership on a
copy before resuming work.

### TRS-80 Model 4 / trs80gp

Follow the [Model 4 installation guide](docs/platform/MODEL4-INSTALLATION.md). Select Model 4 in trs80gp, enable 80-track double-sided drives, and attach the matching DMK copies to physical drives 0–3. For example, with Utilities installed:

```sh
/path/to/trs80gp -m4 \
  -d0 /path/to/system-copy.dmk \
  -d1 /path/to/primary-utilities-copy.dmk \
  -d2 /path/to/companion-utilities-copy.dmk \
  -d3 /path/to/work-copy.dmk
```

The System DMK is `BetterCPM-Distribution-trs80gp-80T-DS-System.dmk`; primary Utilities and companion images are `BetterCPM-Utilities-trs80gp-80T-DS-800K.dmk` and `BetterCPM-NOAH-trs80gp-80T-DS-800K.dmk`. Wait for the A0 prompt after startup loads integrated ADM3A. Physical-media transfer requires a separate hardware-specific procedure; a DMK is an emulator container.

### TRS-80 Model II / trs80gp

Follow the [Model II installation guide](docs/platform/MODEL2-INSTALLATION.md). Use trs80gp 2.5.8, the built-in Model II ROM, 64 KiB RAM and writable BCM2SS single-sided IMD copies. The System boots alone; mount the matching primary Utilities in drive 1 and NOAH companion in drive 2 when needed. Other Model II-family machines, physical hardware and other media are outside this qualification.

### Patched z80pack / cpmsim

Follow the [cpmsim installation guide](docs/platform/CPMSIM-INSTALLATION.md), including host prerequisites. Stock upstream cpmsim is insufficient. The System ZIP includes everything needed to reconstruct the pinned runtime offline; no Utilities or full Source download is needed to boot it.

From the extracted System package's `host/BetterCPM/` directory, build into a new output directory:

```sh
python3 tools/build_qualified_cpmsim.py \
  --source dependencies/z80pack-cpmsim-91fd28eb04e675c2127df88ed3f40675e15282e2.tar \
  --output build/cpmsim-runtime --profile runtime
```

Create `session/disks/` under that directory. Copy the System image `BetterCPM-Distribution-z80pack-332K.dsk` there as `drivea.dsk`, and separate writable work-image copies as `driveb.dsk`, `drivec.dsk` and `drived.dsk`. If using Utilities, replace B: and C: with copies of `BetterCPM-Utilities-z80pack-332K.dsk` and `BetterCPM-NOAH-z80pack-332K.dsk`. Then launch with the matching helpers:

```sh
export PATH="$PWD/build/cpmsim-runtime/z80pack/cpmsim/srctools:$PATH"
"$PWD/build/cpmsim-runtime/z80pack/cpmsim/cpmsim" -z -d "$PWD/session/disks"
```

Keep the generated `environment.json` build receipt. Use a host terminal of at least 80 columns by 24 rows when loading ANSISCRN/ANSI. Default cpmsim startup loads no terminal personality or clock provider. Use `BYE /Y` to exit to the host.

### First commands

At the guest prompt on any supported platform:

```text
:VER /BANNER
DIR A:
PATH
```

With Utilities installed, also inspect `DIR B:` and `DIR C:`. Continue with the [User's Guide](docs/manuals/Users-Guide.md) and [Command and Utilities Reference](docs/manuals/Command-and-Utilities-Reference.md). Read the [1.3 release notes](docs/releases/RELEASE-NOTES-1.3.md), including platform limits and the approved native prepared-input workflow. Use the platform guide for FDB's memory requirements and system installation; copying directory files alone does not install a bootable system.

## Building BetterCP/M

To reproduce the 1.4.1 release, use the matching Source ZIP with its offline build inputs. The commands below build the current checkout, which may differ from the released bytes.

The complete current development image can be generated with:

```sh
python3 tools/build_complete_system.py
```

For an interactive native OS build under trs80gp, prepare fresh media and launch:

```sh
bash tools/start_native_build.sh
```

This rebuilds a coherent source/tool snapshot and creates a boot disk in A:,
the native build kit in B:, a SYSTEM-format work/installation disk in C:,
and a spare data disk in D:. Existing output directories are never overwritten.
Use `--prepare-only` to create media without launching, or supply a new output
directory after that option. Set `TRS80GP` to override the emulator executable.

In user zero, enter `B:` and `SUBMIT BUILD`. SUBMIT may be invoked from B:,
but its temporary command stream uses writable A0:, as required by the CCP.
The invoking user area is preserved; scripts may change drive/user without
changing the queue location.
The build selects C: and produces
verified `SYSTEM.SYS`. Then enter `B:SYSGEN C:SYSTEM.SYS C:` to install it on
that same disk without changing its ordinary files. Do not format C: between
building and installation. The script prints the media directory for later reuse.

Individual subsystem builders and tests remain available under `tools/` for development and qualification work.

BetterCP/M also preserves a native CP/M build path. ZSM4 produces relocatable objects which are linked with Digital Research LINK where applicable, and native results are compared with cross-built binaries where practical.

The source/build disk can be generated with:

```sh
python3 tools/build_source_disk.py
```

Start complete reconstruction with the [Source Build and Reconstruction Guide](docs/SOURCE-BUILD.md). Current development information is available in [`docs/programmers/BUILD-DISK.md`](docs/programmers/BUILD-DISK.md) and the engineering record with their staged-history reading notes.

## Documentation

BetterCP/M distinguishes between the **project/engineering record** and the **published documentation** intended for users, programmers, system developers, and technical readers.

The project record documents architectural decisions, implementation milestones, qualification evidence, current work, and deferred designs. The principal entry points are:

- [Standard 1.4.1 maintenance release](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.4.1)
- [Standard 1.4 scope and acceptance](https://github.com/CPMArchives/BetterCPM/blob/1.x/docs/releases/1.4-SCOPE-AND-ACCEPTANCE.md) and [release notes](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.4)
- [1.3 scope and focused acceptance](docs/releases/1.3-SCOPE-AND-ACCEPTANCE.md) and [release notes](docs/releases/RELEASE-NOTES-1.3.md);
- [`docs/releases/1.0-ROADMAP.md`](docs/releases/1.0-ROADMAP.md) — historical 1.0 scope and work sequence;
- [`docs/releases/1.0-IMPLEMENTATION-CONTRACTS.md`](docs/releases/1.0-IMPLEMENTATION-CONTRACTS.md) — retained 1.0 implementation contracts;
- [`docs/architecture/`](docs/architecture/) — architectural specifications and design record;
- [`docs/architecture/32 BetterCPM Vision and Post-1.0 Direction.md`](docs/architecture/32%20BetterCPM%20Vision%20and%20Post-1.0%20Direction.md) — project-level direction for evaluating post-1.0 evolution;
- [`docs/engineering/`](docs/engineering/) — implementation and qualification record;
- [`docs/programmers/`](docs/programmers/) — current programming and development interfaces;
- [Shared input library](docs/programmers/Shared%20Input%20Library.md) — reusable utility editors, prompts, choices and integration contracts;
- [`docs/compatibility/`](docs/compatibility/) — compatibility requirements and evidence;
- [`docs/platform/`](docs/platform/) — platform specifications and implementation material;
- [`TODO.md`](TODO.md) — project backlog governed by the 1.0 roadmap.

Historical documents are retained when they provide useful design or implementation history. Their historical presence does not override later architecture specifications or the frozen 1.0 contracts.

The published Documentation collection has four principal manuals:

1. **[User's Guide](docs/manuals/Users-Guide.md)** — task-oriented operation followed by seven conceptual chapters.
2. **[Command and Utilities Reference](docs/manuals/Command-and-Utilities-Reference.md)** — functional sections with alphabetized, independently usable resident/transient entries.
3. **[Programmer's Guide](docs/manuals/Programmers-Guide.md)** — application and extension development with linked CP/M 2.2 and BetterCP/M API references, worked examples and explicit stability boundaries.
4. **[Practical Porting Guide](docs/manuals/Practical-Porting-Guide.md)** — staged assessment, build, boot, BIOS/disk/memory integration, installation and qualification. Further hardware examples remain separate expansion.

Installation guides, source reconstruction guidance, release information, licensing and engineering records support these manuals. The Command and Utilities Reference is the sole command/utility manual. Obsolete Utilities and standalone-command locator files have been removed; current links go directly to the maintained entries.

The [non-documentation lock](docs/releases/non-documentation-lock-1.0/README.md) records the original five Source/System/Utilities archives and qualified software. Current packaging identities are recorded in the release index linked above. The accepted Documentation package has its own revision and provenance. Further programmer/porting expansion remains separate from the released 1.0 software baseline.

## Compatibility and testing

BetterCP/M compatibility is defined by documented behavioral requirements rather than by program names or superficial similarity to CP/M.

The system is tested with the separately maintained [**CP/M 2.2 Compatibility Suite**](https://github.com/CPMArchives/cpm-2.2-compatibility-suite), together with subsystem regression tests, platform tests, native/cross-build comparisons, and physical-system qualification procedures.

Historical milestone results retain their exact builds and scope. The November 2 card accounting and Model 4 batch are not universal two-platform passes. Later exact-package installation, native query, offline reproduction and protected-XIP receipts are summarized in the [retained release notes](docs/releases/RELEASE-NOTES-1.0.md) and [five-package lock](docs/releases/non-documentation-lock-1.0/README.md). New documentation checks do not rerun those trials. These receipts establish their stated emulator scope; no physical hardware qualification is implied. Current publication and exact-package acceptance are recorded by the [v1.4.1 release](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.4.1) and its release index.

## Related projects

The CP/M compatibility foundation used by BetterCP/M is maintained in the [**CP/M 2.2 Compatibility Suite**](https://github.com/CPMArchives/cpm-2.2-compatibility-suite).

General CP/M diagnostic and system utilities such as SYSINFO are maintained separately in [**CP/M Tools**](https://github.com/CPMArchives/cpm-tools).

The BetterCP/M cpmsim target requires the [pinned emulator reconstruction](third_party/z80pack/README.md), including geometry interface v2. Runtime and ROM-qualification profiles are distinct.

## License and separate works

Original BetterCP/M software, tools, tests and reusable code examples are
[GPL-2.0-or-later](LICENSE); [COPYING](COPYING) contains the GPL text. Original
documentation prose and illustrations use CC BY 4.0; the complete text is in
[LICENSES/CC-BY-4.0.txt](LICENSES/CC-BY-4.0.txt).
[Documentation licensing](docs/LICENSING.md) explains embedded examples and reuse.
[NOTICE](NOTICE) identifies the scope and separately licensed/historical works.
Third-party material retains its own terms. The release ships BetterCP/M’s native
catalogue and excludes the original Montezuma DISK.FDF from all packages.

See the [family engineering principle](docs/engineering/FAMILY-ENGINEERING.md) for shared CONFIG behavior and platform limits.
