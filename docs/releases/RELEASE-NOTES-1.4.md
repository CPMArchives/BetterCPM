# BetterCP/M (Standard) 1.4

**18 December 2026** · [Download v1.4](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.4)

Choose matching System and Utilities ZIPs for cpmsim, TRS-80 Model 4 or the 64 KiB TRS-80 Model II. Documentation and Source are separate downloads. The [1.3 platform packages](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.3) remain available for Altair, IMSAI, Cromemco, RomWBW and Kaypro II and IV.

The eight approved ZIPs retain their original bytes. The startup banner, archive folders and build records still carry candidate labels. The v1.4 release index maps the reviewed names to the public downloads.

Standard 1.4 runs on a non-banked Z80 and
targets CP/M 2.2 compatibility. BetterCP/M Banked 1.0 is a separate project line.

## What changes on cpmsim

The checked System disk now runs the original Digital Research SUBMIT.COM
and XSUB.COM together while keeping the default maximum COM size at
**57,344 bytes**. XSUB lets a submitted job answer a program that reads
a line through BDOS Function 10. A program that polls the keyboard for
each character still needs another input method.

There are two ways to use submitted input.

- **BetterCP/M Utilities** supply XSUB.COM and BATCHIO.RSX. With Utilities
  in B0, put `B0:XSUB B0:` before the program in the submitted job.
  See the [worked ED example](../manuals/Command-and-Utilities-Reference.md#xsub).
- **Original Digital Research tools** were tested separately on cpmsim.
  The tests used external copies. The B0 companion argument above belongs
  to the BetterCP/M implementation. Qualify other ports separately.

The cpmsim tests ran every combination of HISTORY, MCL and VAR twice,
once with ANSISCRN loaded and once without. After XSUB finished, each
configuration recovered its starting capacity. ANSISCRN continued to
occupy 2,816 bytes until unloaded.

## Check a working disk

Use a writable copy. Keep System files, private loaders, CONFIG overlays
and SYSTEM.SYS together from the same build. Back up the destination before
installation. The [User's Guide](../manuals/Users-Guide.md#chapter-3)
covers startup and the [platform record](1.4-PLATFORM-QUALIFICATION.md)
lists the tested image formats.

```text
VER
STAT MEM
RSX LIST
PATH
```

Look for `BetterCP/M 1.4 candidate`. Under the default command environment,
the maximum loadable COM after unloading extensions is 57,344 bytes on
eight targets and 54,272 bytes on Model 4. Model 4 loads ADM3A at startup.
On cpmsim, the 332 KiB System disk uses the companion disk on C for
HELP.LBR. The TRS-80 System disks carry their own copies.

CONFIG menu F still defaults to 192 bytes of HISTORY with MCL and VAR
off. Saving a different layout changes the next cold boot. A warm boot
retains the active layout. Conditional execution and loops remain outside
this release.

## Qualification limits

All nine [emulator configurations](1.4-PLATFORM-QUALIFICATION.md) passed
their platform checks. Model 4 and the 64 KiB Model II passed installation
and cold boot on a Z80 core and in trs80gp. The [archive review](1.4-FROZEN-REVIEW.md) covers the eight ZIPs, including installation and cold boot from the three packaged System disks. Physical hardware remains untested.

The optional protected ROM comparison has a different memory boundary
and command search policy. Its 430 passing generic requirements apply to
the current-only comparison build. See the [scope and acceptance record](1.4-SCOPE-AND-ACCEPTANCE.md)
for the production tests and the remaining differences.
