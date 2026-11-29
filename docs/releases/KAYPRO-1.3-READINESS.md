# BetterCP/M 1.3 Kaypro II/IV release readiness

Status: **release candidate; emulator qualification and package checks pass; publication pending**.
This is an additive platform for BetterCP/M 1.3; it does not replace or alter
the existing 1.3 assets. The candidate covers the 1983 Kaypro II and Kaypro IV
(4/83), with distinct single-sided and double-sided media. Guest acceptance has
been run in VirtualKaypro using a private correction for an emulator status
bug. No physical Kaypro is available, so physical-machine testing is not
claimed.

## Qualification

| Gate | Kaypro II | Kaypro IV |
| --- | --- | --- |
| Assigned release identity, cold startup and sign-on | PASS | PASS |
| Shared core, BIOS file I/O, RSX lifecycle and 57,344-byte unloaded COM | PASS | PASS |
| CONFIG persistence, SYSGEN, independent installed-file readback and installed cold boot | PASS | PASS |
| Shipped utility identification and binary/archive workflows | PASS | PASS |
| Native ADM3A and VT52 renderers | PASS | PASS |
| Native ANSI renderer, 22-case exact comparison and HELP integration | PASS | PASS |
| DUP refusals, guards, initialization, interruption, full clone/cold boot, and read-only checks on protected media | PASS | PASS |

The exact inputs and retained results are recorded in
[`engineering/evidence/2026-11-29-kaypro-release/`](../engineering/evidence/2026-11-29-kaypro-release/).
The records are tied to the listed compatibility identities. Startup creates and
deletes the ordinary CP/M `$$$.SUB` scratch file; the DUP refusal checks allow
only that isolated, deleted file and its data block.

Rebuild the assigned-identity media from a fresh work directory with:

```sh
python3 -B tools/kaypro_release.py --model II --work build/kaypro-release-ii
python3 -B tools/kaypro_release.py --model IV --work build/kaypro-release-iv
```

## VirtualKaypro test-tool issue

The installed VirtualKaypro JAR does not set the WD1793 status-register DRQ
bit when it raises the controller's DRQ signal. With the unmodified JAR, a
guest write fails with `Bad Sector` (`DRQ=true`, status `00`) during startup.
This is a defect in that emulator and affects only use of the optional
VirtualKaypro test media. VirtualKaypro is not the Kaypro product target and is
not required by Kaypro owners to use the release.

Qualification uses a private, regression-checked controller class built from
the local VirtualKaypro source archive. The original JAR, source archive, ROMs
and original disks remain unmodified and are not included in this project. The
two-line status correction and a reproducible report were emailed to the
emulator author on 2026-11-29; a response is pending. The patch is preserved
with the [issue record](../platform/KAYPRO-VIRTUALKAYPRO-DRQ-ISSUE.md), and
passes the isolated WD1793 regression as well as guest disk-write acceptance.
This upstream report is not a Kaypro release gate.

The former review packages contain VirtualKaypro `.logdisk` containers, so
they are not suitable as the hardware release artifacts. The release builder
has been updated to publish headerless raw sector images in the Kaypro II and
Kaypro IV geometries, with an optional separate VirtualKaypro media package.
The hardware-format images pass filesystem readback and package checks; each
candidate output includes its package ledger and checksums. Raw geometry and
its source provenance are recorded in the
[disk image format note](../platform/KAYPRO-DISK-IMAGE-FORMAT.md). As with the
other BetterCP/M releases, platform acceptance is emulator-based because no
physical hardware is available; physical-machine testing is not a separate
publication gate. Existing 1.3 release assets remain unchanged.

## Fixed release scope

- Kaypro II, 40-track, 5.25-inch, single-sided double-density media.
- Kaypro IV (4/83), 40-track, 5.25-inch, double-sided double-density media.
- Fixed A/B geometry, native 512-byte sector transfers, 57,344-byte unloaded
  complete-record COM capacity.
- One System Disk and three utility data disks for II; one System Disk and two
  utility data disks for IV; a matching blank Work disk template.
- Native DUP supports logical `/INIT`, verified `/COPY`, and read-only `/CHECK`.
  Physical `/FORMAT` is refused because the tested image backend discards
  WRITE TRACK data.
- Kaypro 2X, 1984 models, Kaypro 10, other geometries, physical formatting and
  clock providers are outside this release scope. No physical-machine test is
  claimed, consistent with the emulator-based qualification boundary used for
  BetterCP/M releases. Raw sector images are supplied for the listed Kaypro
  geometries.

See [the port implementation and reproduction notes](../../src/platform/kaypro/README.md)
and [the fixed-profile disk acceptance](../engineering/evidence/2026-11-29-kaypro-disks/README.md).
