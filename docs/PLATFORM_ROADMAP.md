# Platform roadmap

See the [Standard 1.4 qualification record](releases/1.4-PLATFORM-QUALIFICATION.md)
for candidate results and pending TRS-80 checks as of 17 December 2026.

Status reviewed: 29 November 2026. [BetterCP/M 1.3 is published](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.3);
[maintained platforms](platform/SUPPORT-1.3.md) and the
[publication record](releases/evidence/1.3-publication/publication.json) define
the released emulator scope. Future priorities below remain provisional.

This is a provisional platform inventory and planning order. It does not add
release gates or certify support. The [1.0 roadmap](releases/1.0-ROADMAP.md)
and [implementation contracts](releases/1.0-IMPLEMENTATION-CONTRACTS.md) retain
authority over 1.0 scope.

## Priorities and evidence

- **P0 — existing baselines:** maintain released Model 4, cpmsim and Model II
  configurations and their source/image-bound evidence.
- **P1 — near term:** integrate or investigate the reported ports and close
  specific boot/status gaps.
- **P2 — planned:** select reproducible configurations, then implement and test.
- **P3 — exploratory:** retain candidates without starting a port investigation.

All P0–P3 assignments are provisional, not commitments, dates, or release
assignments. All current testing is emulator-based. No physical-hardware
validation is claimed for any port. cpmsim and MyZ80 are emulator-native
targets: physical-hardware validation is **N/A**, rather than an outstanding
test against an equivalent physical machine.

“Emulator-validated” means only the behavior covered by retained evidence for
an identified build and configuration. A reported boot is preliminary evidence,
not compatibility qualification. “Hardware-validated” requires separate results
from a named physical machine, peripherals and media; emulator results cannot
supply that status.

## Platform inventory

| Platform | Priority | Current status and emulator evidence | Physical hardware | Next step |
| --- | --- | --- | --- | --- |
| TRS-80 Model 4 / trs80gp | P0 | Published 1.3 baseline; focused emulator acceptance and installation/cold-boot evidence retained. Unloaded COM floor 54,272 bytes. | Not validated | Maintain the released baseline and rerun relevant checks for changed inputs. |
| z80pack cpmsim | P0 | Published 1.3 emulator-native baseline with offline reconstruction and focused acceptance. Requires the pinned patched emulator, including geometry interface v2. Unloaded COM floor 57,344 bytes. | N/A | Maintain reconstruction and evidence for the exact tested images/emulator. |
| TRS-80 Model II | P0 | Published, maintained 1.3 baseline: 64 KiB, trs80gp, BCM2SS single-sided eight-inch IMDs, focused install/cold-boot acceptance and 57,344-byte unloaded COM floor. | Not validated | Maintain the released configuration and its exact-media evidence; other models/media remain separate candidates. |
| TRS-80 Model 4D | P1 | Preliminary emulator boot success reported; no separate Model 4D qualification established. | Not validated | Reproduce with identified emulator, ROM, drive configuration and image, then run applicable platform checks. |
| TRS-80 Model 4P | P1 | ROM/boot failure reported in emulation; cause unresolved. | Not validated | Record and reproduce the boot failure before choosing a bootstrap/adapter change. |
| Kaypro II / IV (1983) | P0 | Published additive 1.3 packages for the 1983 hardware models, with separate SS and DS raw-sector media. Both pass startup, common-core/57,344-byte TPA, CONFIG/SYSGEN installation, shipped utility workflows, native display, 22-case ANSI qualification, and the 17-case DUP/media acceptance in VirtualKaypro with a private write-DRQ correction. Raw-sector package readback, archive integrity and hashes pass. No physical hardware validation. | Not validated | Maintain the published additive packages and their separate exact-media evidence. VirtualKaypro remains an optional test tool with a documented stock write-DRQ defect, not a product dependency. See the [release ledger](releases/KAYPRO-1.3-READINESS.md), [port scope](engineering/Kaypro-II-IV-Port.md), and [release evidence](engineering/evidence/2026-11-29-kaypro-release/README.md). |
| MyZ80 1.24 under DOSBox-X | P2 | Planned emulator-native target; no BetterCP/M boot or qualification claimed. | N/A | Pin MyZ80 1.24, DOSBox-X and guest configuration; examine boot, disk and console interfaces and establish reproducible tests. |
| z80pack IMSAI, Z80 configuration | P0 | IMSAI-6 qualified: all 430 required cards, exact DRI abort path/state, 57,344-byte COM, native reader, runtime formats and installation. IMSAI-7 qualifies exact release media; IMSAI-8 publishes the additive 1.3 assets with verified downloads. | Not validated | Maintain the [published IMSAI packages](releases/evidence/imsai-8-publication/README.md) and [qualification](releases/IMSAI-1.3-READINESS.md). Maintain the [pinned configuration](platform/IMSAI-INSTALLATION.md). |
| z80pack Altair, Z80 configuration | P0 | Published 1.3 emulator baseline as of 28 November 2026: Z80, 64 KiB, 88-2SIO and fixed Tarbell single-density geometry. Seven focused acceptance gates pass, including 269 compatibility assertions, configuration/installation, screen personalities, native tools and the four-volume distribution. | Not validated | Maintain the published configuration and [exact publication evidence](releases/evidence/altair-1.3-publication/README.md); see the [Altair implementation](../src/platform/altair/README.md). |
| Cromemco Z-1 | P0 | Published additive 1.3 serial z80pack platform: 64 KiB, FDC UART and four 8-inch SSSD drives. | Not validated | Maintain the [published source/image-bound record](releases/CROMEMCO-1.3-READINESS.md). |
| RomWBW / HBIOS | P0 | Published add-on to 1.3 for the pinned macOS ARM64 romwbw_emu 1.51 / RomWBW 3.5.1 configuration. Thirteen release gates pass, including 269 compatibility assertions, 72 shipped files, four-drive HBIOS mapping, installation, terminal/editor workflows and an unpacked download test. 57,344-byte unloaded COM capacity. | Not validated | Maintain the exact released configuration and evidence. Other firmware, hardware and nonzero slices remain outside scope; banked RSX execution is deferred. See the [installation guide](platform/ROMWBW-INSTALLATION.md) and [release evidence](engineering/evidence/2026-11-28-romwbw-release/README.md). |
| TRS-80 Model 12 | P3 | Exploratory. The Model II system image failed to boot on an emulated Model 12 with a reported ROM-level error. Exact message and cause are not established. | Not validated | Retain the observation; defer boot-protocol investigation until an actual Model 12 port is undertaken. |
| TRS-80 Model 16 | P3 | Exploratory; no BetterCP/M boot or qualification evidence established. | Not validated | Select the Z80-side CP/M environment and emulator configuration when this port is taken up. |

MyZ80, Model 12 and Model 16 remain future targets with no BetterCP/M port
work started. Kaypro, Cromemco and RomWBW have additive published 1.3 packages;
IMSAI is qualified and published as an additive 1.3 platform; IMSAI-8 verifies
the downloads and preservation of existing assets and tags. The Model 12 image trial
was a compatibility experiment, not the start of a port. Model 4D and Model 4P
have preliminary boot observations only; no dedicated port effort or
qualification is established. Model II is now an integrated, maintained release
baseline; the earlier third-party-port report is historical.

Altair is now a published emulator platform. Its controller/console, exact-media
acceptance and publication records are retained separately from the earlier
bring-up evidence. Physical hardware remains unqualified.

The Model 4D, Model 4P and Model 12 observations above are
maintainer-reported planning inputs from the design discussion, not newly
reproduced results or repository qualification receipts. Their recording here
does not establish that a BIOS, disk format or boot ROM is the cause of a failure.

## Evidence and configuration notes

Current release evidence is the [1.3 frozen record](releases/1.3-FROZEN-REVIEW.md)
and [publication ledger](releases/evidence/1.3-publication/publication.json). See
also the historical [release conformance record of 2 November 2026](engineering/Release-Conformance-2026-11-02.md).
It distinguishes suite passes, controlled/external checks, observations,
exclusions and profile differences; it does not claim 627 passes, physical-device
qualification or final release acceptance. See also the
[Model 4 installation notes](platform/MODEL4-INSTALLATION.md),
[cpmsim installation notes](platform/CPMSIM-INSTALLATION.md) and
[cpmsim adapter documentation](../src/platform/z80pack/README.md).
The [baseline platform specification](platform/Baseline%20Platform%20Specification.txt)
explains why cpmsim success alone does not establish hardware portability.

The [September third-platform assessment](engineering/POST-1.0-THIRD-PLATFORM-ASSESSMENT.md)
is source-level feasibility work, not a port validation record. It favored
Cromemco as a conventional third platform and discussed Altair/Tarbell and
IMSAI/FIF tradeoffs. That assessment remains useful background; this provisional
inventory now records the independently published Cromemco/RomWBW additions;
it does not adopt the assessment's earlier proposed OS version numbers.

For Z80 capability, upstream z80pack
[IMSAI I/O source](https://github.com/udo-munk/z80pack/blob/bb92b240c4c8ff0fda7d80dc23ab5ad0b0077f33/imsaisim/srcsim/simio.c)
and [Altair I/O source](https://github.com/udo-munk/z80pack/blob/bb92b240c4c8ff0fda7d80dc23ab5ad0b0077f33/altairsim/srcsim/simio.c)
include CPU switching to Z80, with build-time exclusions affecting availability.
This verifies a source capability, not a tested launch configuration. Record the
selected build options and CPU mode explicitly; historical machine names and
stock CP/M disk boot success are insufficient evidence for running BetterCP/M.

RomWBW is published as an additive BetterCP/M 1.3 emulator platform using
[avwohl/romwbw_emu](https://github.com/avwohl/romwbw_emu). The bundled native
host and Z80 core derive from verified upstream snapshots. Release scope and
limits are recorded in the [installation guide](platform/ROMWBW-INSTALLATION.md)
and [release qualification](engineering/evidence/2026-11-28-romwbw-release/README.md).
HBIOS is implemented in C++; no physical hardware or real-driver qualification
is claimed.

Kaypro II/IV is a published additive hardware release. The private
VirtualKaypro write-DRQ correction is a test-harness detail; stock VirtualKaypro
remains an optional emulator limitation, not a product blocker. The published
hardware packages use raw Kaypro sector images. No physical hardware
qualification is claimed. See the [release ledger](releases/KAYPRO-1.3-READINESS.md),
[port scope](engineering/Kaypro-II-IV-Port.md), and
[platform adapter notes](../src/platform/kaypro/README.md).

## Shared core and advancement criteria

Maintain one shared BetterCP/M core across ports. Keep machine-specific
bootstrap, console, disk/controller, memory-map and optional clock behavior
behind the existing platform/BIOS interfaces. Integrating a third-party port
must not create a separate CCP/BDOS/core fork. Any required common-interface
change needs its own justified design and regression evidence.

Before advancing a platform from a report or plan to emulator-validated status,
retain the source revision, emulator build/options, ROM identity, image hashes,
drive/controller setup, commands, expected results and actual transcripts.
Cover cold/warm boot, console and transient execution, file read/write and
integrity, applicable disk configuration/media/error behavior, and relevant
compatibility/regression checks. State exclusions explicitly and keep boot-only,
bounded functional validation and release qualification distinct. Physical
hardware results, if later supplied, must be recorded separately.

This document records future work. Open an actionable issue only when a bounded
piece of port work is selected; the inventory itself does not require speculative
issues or changes to the shared core.

## Related post-1.0 architecture work

The [Functional Commonality and Shared-Library Architecture Audit](releases/1.0-ROADMAP.md#functional-commonality-and-shared-library-architecture-audit)
is a separate read-only workstream covering utility functionality, duplicated
code and independently implemented equivalent or overlapping capabilities.
It will produce prioritized, source-referenced recommendations with behavioral,
memory/TPA and compatibility tradeoffs. It does not change the platform
priorities above, add pre-1.0 scope, or authorize refactoring or port changes.

The public 1.3 asset inventory was read during IMSAI-7 and retained at
[existing-publication.json](releases/evidence/imsai-7/existing-publication.json).
It confirms Kaypro II/IV, Cromemco and RomWBW publication; no IMSAI asset was
uploaded or existing asset replaced by this preparation.

IMSAI-8 subsequently published the four qualified IMSAI assets. The
[publication record](releases/evidence/imsai-8-publication/README.md) confirms
37 total assets, with all 33 earlier assets and all seven tags preserved.
