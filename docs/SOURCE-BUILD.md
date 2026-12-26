# BetterCP/M Source Build and Reconstruction Guide

This is the build entry point supporting all four manuals. It covers the Standard 1.4 candidate, native development and historical reconstruction procedures for 1.0 through 1.1. Original prose is CC BY 4.0; original reusable code examples are GPL-2.0-or-later. See [licensing](LICENSING.md).

## Standard 1.4 candidate

Use the [platform instructions](releases/1.4-PLATFORM-QUALIFICATION.md#reproduction)
for two matching System builds, then [build and verify the Utilities sets](releases/1.4-UTILITIES-QUALIFICATION.md#reproduce).
Install the selected assembler as `$HOME/bin/z80asm` for the standard platform
and Utilities build commands. Use a writable temporary directory. Python
honors `TMPDIR`. For Utilities and NOAH on cpmsim and Model 4, the default
uses libdsk with explicit raw format. If your cpmtools were built with the
POSIX driver alone, add `--posix-cpmtools` to the
`tools/build_utilities_disk.py` command. This keeps file readback and
filesystem checks enabled. It does not select tools for System builds.

For the 1.4.2 native Model 4 Build disk, the builder uses the bundled
ZSM4 and LINK by default. An explicit `--tools DIRECTORY` selects another
pair. Run `python3 -B tools/test_native_build_disk.py` from the staged
Model 4 tree with POSIX cpmtools first on PATH. The LibDsk build of
cpmcp on the qualification host aborted reading this flat Build image,
including with `-T raw`. This restriction concerns that readback test.

Keep each platform's BATCHIO.RSX with its own System. Rebuild both sets
after changing the assembler or any input covered by the build contract.
Two disks with the same displayed version can have different compatibility
identifiers. Do not transplant identifiers or reuse an old acceptance receipt.

To repeat the
[TRS-80 desktop checks](releases/1.4-PLATFORM-QUALIFICATION.md#reproduce-the-two-trs-80-runs-on-macos),
run the launcher from a macOS session with LaunchServices access.

To build the four-manual candidate from the current commit, run
`python3 -B tools/build_standard14_documentation.py --output build/docs-14`
in a checkout with a fresh output directory. The [release notes](releases/RELEASE-NOTES-1.4.md)
describe the scope. Version 1.3 remains the published release.

## 1.1 source and reconstruction

Use `BetterCPM-1.1-Source.zip`, its SOURCE-IDENTITY.json and SOURCE-FILES.json.
The source tree is `source/BetterCPM/`; `source/dependencies/` contains the pinned
offline cpmsim tar. Preserve all notices and per-package source companions.
Package 1.1 and TCAP API 2.0 are independent of utility/component revisions.

Rebuild the patched runtime with `tools/build_qualified_cpmsim.py --source`
pointing to the packaged tar, `--profile runtime`, and a fresh `--output`.
Build the three Systems with `tools/build_distribution.py --target all`, a
fresh `--work` and `--output`, and `--simulator` pointing to that runtime.
The selected profiles are cpmsim-fullram, the Model 4 layout, and model2-fullram.
The legacy 53 KiB cpmsim profile is only an engineering rejection fixture.
Use the TCAP test Python environment with pyte/wcwidth; native trs80gp 2.5.8
requires normal application/LaunchServices access on macOS.

Build the ordinary Utilities set with `tools/build_utilities_disk.py --build`.
Build Model II Utilities separately using `--model2-system` pointing to its
qualified System generation. Combine the output sets only after refusing
conflicting same-name companions and independently verifying all six Utilities
image inventories. `tools/prepare_release_11_media.py` stages matching System
outputs and adds inspected blank cpmsim/Model 4 work media without changing
System image bytes. Assemble the eight review archives with
`tools/package_release_candidates.py --version 1.1`, all three System paths,
the combined Utilities/inventory, pinned upstream source and runtime receipt.

Fresh builds must be compared with the accepted source, image, carrier and
member hashes. Repeat the exact-image guest, install, DUP, compatibility and
TCAP gates; success of an engineering candidate is not final acceptance.
Never rebuild or overwrite the locked 1.0 or 1.0.1 packages during this process.

## 1.0.1 source and reconstruction

Use the matching `BetterCPM-1.0.1-Source.zip` and its `SOURCE-IDENTITY.json`,
`SOURCE-FILES.json` and release checksums. Package version 1.0.1 does not reset
individual component versions/revisions or replace the Core OS 1.0 milestone.
The [release package specification](releases/1.0.1-RELEASE-PACKAGES.md) and
[release notes](releases/RELEASE-NOTES-1.0.1.md) describe the six downloads,
matched RSX runtime, PIP selectors and optional four-format supplement.

The source tree remains `source/BetterCPM/`; the pinned offline runtime tar is
under `source/dependencies/`. Reconstruct the runtime as below, use fresh build
work/output directories, and follow the current [cpmsim host launch check](platform/CPMSIM-INSTALLATION.md#v101-source-launch-check).
Build both Systems from the same committed source and rebuild Utilities with
`tools/build_utilities_disk.py --build`. Exact reconstructed identities and
package membership must be checked against the 1.0.1 receipts. The supplement
stays separate from the standard 108-entry catalogue.

Release assembly explicitly selects `tools/package_release_candidates.py
--version 1.0.1` with matching System, Utilities, runtime and inventory receipts.
The default 1.0 assembly still refuses the five-package lock. A successful
build alone is not guest qualification, a tag, or publication. Preserve the
existing 1.0 downloads and their historical evidence.

## Reconstructing the locked 1.0 source

Use `BetterCPM-1.0-Source.zip`, whose exact identity is recorded in the [five-package lock](releases/non-documentation-lock-1.0/LOCK.json). Preserve it unchanged and extract a private working copy. Its software source revision is `30b24a021cc3a90eb725cc3d1760dfe0dc31daa8`; the qualification merge contains later receipts, not replacement binaries. Automatic GitHub source downloads omit the packaged dependency tar. A moving main branch cannot be substituted while claiming exact reconstruction of a pinned release.

From the extracted root, `source/BetterCPM/` is the software source tree. `source/dependencies/` contains the pinned offline cpmsim tar and instructions; `source/native-companions/` contains required host tool/source companions. Preserve `SOURCE-IDENTITY.json`, `SOURCE-FILES.json`, notices and internal checksums. Legacy `-candidate` roots/status fields are frozen build records; do not rename members or rewrite those records to make them appear current.

The independent cpmsim System download also has `host/BetterCPM/`, sufficient for the patched runtime, with its dependency tar under `dependencies/`. That kit does not replace the full Source tree for building all BetterCP/M components. Utilities downloads keep their own corresponding-source companions even when Source is available separately.

## Host prerequisites and runtime

Install Python 3, the expected Z80 cross assembler, cpmtools (`cpmcp`, `cpmls`, `fsck.cpm`), Git/tar/make and a C99 compiler. macOS runtime reconstruction uses Command Line Tools including codesign. Emulator execution needs the patched cpmsim runtime or trs80gp as appropriate; automated campaigns can also need Expect. Builders have specific local path defaults: use supported flags and record overrides rather than treating a maintainer path as an installed program.

From `source/BetterCPM/`, reconstruct ordinary cpmsim with a new output directory:

```sh
python3 tools/build_qualified_cpmsim.py \
  --source ../dependencies/z80pack-cpmsim-91fd28eb04e675c2127df88ed3f40675e15282e2.tar \
  --output build/cpmsim-runtime --profile runtime
```

From the independent System host kit, use `dependencies/` instead of `../dependencies/`. Keep `environment.json`, helper binaries and the build logs. The runtime executable is `build/cpmsim-runtime/z80pack/cpmsim/cpmsim`; its `srctools/` must be on PATH when using the guest host-transfer helpers. Stock upstream cpmsim is insufficient. Use the exact ordered patch/input lock; runtime and qualification profiles differ. Do not set ROM instrumentation for ordinary RAM operation. [Full installation/runtime procedure](platform/CPMSIM-INSTALLATION.md).

Host/compiler differences can change emulator executable bytes. Record what was built and tested; a successful compilation is not a new execution qualification result. The frozen offline reconstruction receipts apply to their recorded inputs, not arbitrary moving dependencies.

## Rebuild system and utility artifacts coherently

| Purpose | Entry point from the matching source root | Scope |
| --- | --- | --- |
| Rebuild layout-dependent components | `python3 tools/build_complete_system.py` | Builds the coherent resident/CCP/extensions/utilities/System package path in its implemented order. Not a general target selector. |
| Construct selected cpmsim System media | `python3 tools/build_distribution.py --target z80pack` | Selected System files and platform validation, not the entire six-download release. |
| Construct selected Model 4 System media | `python3 tools/build_distribution.py --target trs80gp` | Matching boot/BIOS, selected filesystem and validation. |
| Build selected utilities | `python3 tools/build_utilities.py` | Component build products; primary/companion image and source-kit recipes have their own recorded packaging inputs. |
| Create native kit/archive volumes | `python3 tools/build_source_disk.py` | Coherent symbols, tools and source mapping, with complete source on separate volumes. |
| Compose SYSTEM.SYS | `python3 tools/build_system_package.py` | Versioned metadata plus 20 KiB payload; installation is separate. |

Do not infer distribution membership by scanning a development disk or `build/`. Selected contents are in the locked image inventories. [System construction details](releases/DISTRIBUTION-BUILD.md) explain isolated snapshots, generated CONFIG fingerprints, outputs and receipt checks. Use `--work`/`--output` only as implemented by that builder; require a fresh work area after changed inputs or failed/incomplete preparation.

To construct Utilities primary and companion media with their source companions, the matching source tree provides:

```sh
python3 tools/build_utilities_disk.py --artifacts . --output build/utilities-disks --build
```

Use a fresh output directory. This produces provisional image reports and a host package, not replacement release downloads. Acceptance options such as `--ddt-acceptance` and `--toolchain-acceptance` bind matching receipts to exact output hashes; use the recorded commands and evidence in the Source/native companion material to reproduce a qualified selection. Do not reuse receipts against changed images. `build_utilities.py` alone is not a promise that every downloadable ZIP was rebuilt. Preserve ZSM4, TED and DASM complete companions, LINK permission/provenance, and any included CP/M Tools source mapping. Never invoke the old six-candidate assembler to replace locked packages during documentation reconciliation.

Keep the original artifacts separate from reconstruction outputs. Compare all eight images, guest utilities, runtime inputs and any ROM/overlay artifacts against their intended receipts before claiming exact reconstruction. A native/cross byte comparison and a boot test prove different properties. No reconstructed output replaces a locked download automatically.

## Native application and system builds

For ordinary applications, follow the [Programmer's Guide](manuals/Programmers-Guide.md) and native [ZSM4/LINK reference](manuals/Command-and-Utilities-Reference.md#zsm4). For the coherent native OS workflow, from the source root use:

```sh
bash tools/start_native_build.sh --prepare-only /path/to/new-native-session
```

The output must be new. Preparation creates A System, B native kit, C System-format work/installation target and D spare DATA. Launch with the matching platform procedure or omit `--prepare-only` using a configured `TRS80GP` executable. The preparation output states the actual directory and workflow. In guest user zero:

```text
B:
SUBMIT BUILD
B:SYSGEN C:SYSTEM.SYS C:
```

Wait for successful SYSTEM.SYS composition/readback before SYSGEN; the build selects C. Keep writable A0 for the authoritative batch queue. Do not format C between building and installation. Cold boot the installed target and verify files/configuration. Coherent generated link definitions prevent mixing addresses from different builds. Older `SUBMIT B:BUILD` descriptions in historical references do not replace this supplied complete preparation path.

## Documentation has a separate build

The frozen Source ZIP cannot contain newly written manuals/tools. Obtain the reviewed documentation revision separately; record it alongside the locked software revision. The documentation-only builder and split-provenance checker are part of this documentation workstream, not new requirements for rebuilding the frozen software. [Publication procedure](releases/DOCUMENTATION-PUBLICATION.md).

Use current Markdown/text originals. Older rendered User/Architecture PDF/DOCX files are withheld, and a developer's printed/exported copy is not an automatically qualified publication. No step here authorizes rebuilding the five archives, changing their embedded instructions, altering software versions, tagging or publishing a release.

## Reconstruction record

Keep source/package/checksum identities, actual tool versions and hashes, patch/input locks, commands, work-directory choices, generated maps, file/image comparisons and execution scope. Preserve failed outputs for diagnosis without falling back to old binaries. Further new-target development belongs to the [Porting Guide](manuals/Practical-Porting-Guide.md) and has its own qualification; it does not expand the locked 1.0 platform list.
