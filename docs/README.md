# BetterCP/M documentation

Start with the installation guide for your platform, then use the four maintained manuals below. The current stable release is 1.3. The [published v1.3 release](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.3) provides three System packages, three matching Utilities packages, Source and Documentation, with checksums and exact acceptance evidence.

The [maintained platforms and qualification matrix](platform/SUPPORT-1.3.md) covers patched cpmsim and emulated Model 4/64 KiB Model II. Historical 1.0 and 1.0.1 packages retain their own immutable identities and qualification boundaries.

## Standard 1.5 development

[Core REM and ECHO commands](engineering/CCP-ECHO.md) cover script comments, variable expansion and console output.

## Four manuals

| Need | Manual |
| --- | --- |
| Perform everyday tasks and understand BetterCP/M | [User's Guide](manuals/Users-Guide.md): practical Part I, seven conceptual chapters in Part II. |
| Look up a command or utility | [Command and Utilities Reference](manuals/Command-and-Utilities-Reference.md): functional sections, alphabetized entries, separate resident/transient forms. |
| Write applications, CPXs, RSXs or service clients | [Programmer's Guide](manuals/Programmers-Guide.md), with [CP/M 2.2 API](programmers/CPM22-API.md), [BetterCP/M API](programmers/BETTERCPM-API.md), and [coverage/evidence ledger](programmers/REFERENCE-STATUS.md). |
| Adapt BetterCP/M to hardware | [Practical Porting Guide](manuals/Practical-Porting-Guide.md): staged bring-up, technical contracts, installation and qualification. |

## Supporting publications

- Cross-platform storage engineering: [correctness requirements and qualification cases](engineering/Storage-Correctness.md), with the [5 December 2026 port audit](engineering/Storage-Correctness-Audit-2026-12-05.md). Applies to logical addressing, deblocking, cache lifecycle and storage transitions on all platforms.

- Installation: [patched cpmsim](platform/CPMSIM-INSTALLATION.md), [Model 4/trs80gp](platform/MODEL4-INSTALLATION.md), [Model II/trs80gp](platform/MODEL2-INSTALLATION.md), [named System-binding walkthrough](platform/MODEL4-SHIPPED-INSTALLATION.txt).
- Building: [Source Build and Reconstruction Guide](SOURCE-BUILD.md), [System Disk construction](releases/DISTRIBUTION-BUILD.md), [native build material](programmers/BUILD-DISK.md).
- [Standard 1.4 release notes](releases/RELEASE-NOTES-1.4.md), [archive verification](releases/1.4-FROZEN-REVIEW.md) and [publication record](releases/evidence/1.4-publication/publication.json).
- Release: [1.3 release notes](releases/RELEASE-NOTES-1.3.md), [TCAP 2.0 ABI](engineering/TCAP-Direct-ABI.md), [VER disposition](releases/1.1-VER-DISPOSITION.md), [delivered inventory](releases/DISTRIBUTION-MANIFEST.md), and historical [1.0 errata](releases/1.0-ERRATA.md).
- Rights and attribution: [licensing boundaries](LICENSING.md), [component/package inventory](LICENSING-INVENTORY.md), and supplied notices/source companions.
- Publication: [formats, documentation selection and separate provenance](releases/DOCUMENTATION-PUBLICATION.md).

## Current source and release readiness

- [1.3 release notes](releases/RELEASE-NOTES-1.3.md), [focused acceptance gates](releases/1.3-SCOPE-AND-ACCEPTANCE.md), and [publication record](releases/evidence/1.3-publication/publication.json). Published source remains frozen at `51e1092d`; repository documentation updates do not change the downloads.

- [Named directories: operator guide](user/NDR.md) and [engineering/memory contract](engineering/NDR-1.2.md). Shipped in 1.2 and retained in 1.3.

## Authority and history

The [non-documentation lock](releases/non-documentation-lock-1.0/README.md) fixes the five Source/System/Utilities archives, including embedded documentation. Updated manuals and external notes explain obsolete embedded guidance; they do not rewrite those archives or override licenses/known limitations. Source is locked at `30b24a021cc3a90eb725cc3d1760dfe0dc31daa8`, qualification through `2842d0eb0732683d9280a38d576c3dba423cb893`.

Architecture specifications remain technical contracts; dated engineering records remain evidence for their exact inputs. Historical surveys, stage-pending language and the earlier six-package preflight are not current completeness sign-off. The compact Documentation selection includes focused references; omitted source/history links lead to pinned repository records. Complete source and corresponding-source archives remain in the unchanged matching downloads.

The Command and Utilities Reference is the sole command/utility manual. Obsolete Utilities and standalone-command locators have been removed and their internal links updated. Old backup, development FDB 1.01 and PDF/DOCX editions are not current 1.0 manuals. Further programmer/porting expansion and native execution of new documentation examples remain explicitly separate from 1.0 software requirements.

- [Altair Z80 / Tarbell installation](platform/ALTAIR-INSTALLATION.md) and [platform release ledger](releases/ALTAIR-1.3-READINESS.md).

- [Cromemco Z-1 installation](platform/CROMEMCO-INSTALLATION.md), [adapter](../src/platform/cromemco/README.md) and [release candidate ledger](releases/CROMEMCO-1.3-READINESS.md); publication remains separate from qualification.

- [IMSAI Z80 / FIF installation](platform/IMSAI-INSTALLATION.md) and [published additive 1.3 release](releases/IMSAI-1.3-READINESS.md): qualified 56 KiB target with runtime formats; [publication evidence](releases/evidence/imsai-8-publication/README.md).
- [Kaypro II/IV port scope](engineering/Kaypro-II-IV-Port.md), [adapter bring-up](../src/platform/kaypro/README.md), and [initial hardware evidence](engineering/evidence/2026-11-28-kaypro/README.md). Published additive 1.3 platform with separate SS/DS images; see the [release qualification](releases/KAYPRO-1.3-READINESS.md).
