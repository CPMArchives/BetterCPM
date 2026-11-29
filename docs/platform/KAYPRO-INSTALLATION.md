# BetterCP/M 1.3 — Kaypro II / Kaypro IV (4/83)

This is an additive platform release for the 1983 Kaypro II and Kaypro IV
(4/83). The product target is the Kaypro hardware. The hardware packages use
headerless raw sector images with the matching single-sided or double-sided
Kaypro geometry; they do not require VirtualKaypro. As with the other
BetterCP/M platform releases, no physical hardware test is claimed; the
platform is qualified in emulation. See the
[release readiness record](../releases/KAYPRO-1.3-READINESS.md) for the
qualification boundary.

## Machine and disk sets

Use the Kaypro II profile with a 40-track, single-sided 5.25-inch drive, or the
Kaypro IV (4/83) profile with a 40-track, double-sided 5.25-inch drive. Both
use ten 512-byte sectors per side per track, no sector skew, and fixed A/B
geometry. The IV image is for the 1983 model, not later Kaypro 4/84 models.

Each set contains a System Disk, utility data disks, and a blank Work disk.
The System Disk belongs in A:. Start with the blank Work disk in B:. Utility
disks are data-only and do not contain boot parameters. Keep a separate
writable copy of every master image. If using the optional emulator package,
stop VirtualKaypro before changing B: media.

The release `.img` files are headerless raw sector data, without the
VirtualKaypro footer. The accompanying `IMG.CFG` describes 40 cylinders,
512-byte sectors, ten sectors per track, and the model's one or two heads; it
also specifies the Kaypro sector IDs and physical interleave for FlashFloppy.
Its double-sided definition follows the [FlashFloppy Kaypro DS/DD 40-track
example](https://github.com/keirf/FlashFloppy/blob/master/examples/IMG.CFG#L713-L733):
IDs 0–9 on side 0 and 10–19 on side 1, with interleave 3. The single-sided
definition uses the same side-0 geometry with one head.
The included `diskdefs` describes the BetterCP/M filesystem layout for
cpmtools. `System.ssdd40.img` is for the Kaypro II; `System.dsdd40.img` is for
the Kaypro IV. Utility and Work images use the corresponding suffix.

Use a disk imaging tool that supports this 40-track, 512-byte-sector MFM
geometry to write physical media. The image packages include the raw sector
data and the FlashFloppy mapping, but no host floppy writer is included. See
the [disk image format record](KAYPRO-DISK-IMAGE-FORMAT.md) for geometry and
source provenance.

The separate optional VirtualKaypro package contains `.logdisk` containers
for emulator testing. Its stock WD1793 implementation has a known write-DRQ
status issue. The issue record and proposed correction are included in the
optional emulator package under `docs/platform/`. This does not affect the
Kaypro hardware release.

## Optional VirtualKaypro test setup

Install VirtualKaypro separately and supply the matching ROM from that
installation. The emulator and ROM have their own terms. The tested ROM names
are `81-149c.rom` for Kaypro II and `81-232.rom` for Kaypro IV (4/83).

Example Kaypro II properties, with absolute paths adjusted to the extracted
media and the user's emulator installation:

```properties
kaypro_model = II
monitor_rom = /path/to/VirtualKaypro/roms/81-149c.rom
kbd_att = KayproKeyboard
kaypro_beep =
kaypro_paste_rate = 20
floppy_drive1 = FDD_5_25_SS_ST A
floppy_disk1 = /path/to/Session/drivea.logdisk rw
floppy_drive2 = FDD_5_25_SS_ST B
floppy_disk2 = /path/to/Session/driveb.logdisk rw
```

For the Kaypro IV profile, set `kaypro_model = IV`, use `81-232.rom`, and
change both drive types to `FDD_5_25_DS_ST`. The first drive image should be a
writable working copy of System; the second should be a writable copy of Work.
Launch the user's installed emulator with its `VirtualKaypro.jar` and the
properties file.

The unmodified JAR is known to fail on guest writes. The qualification harness
uses a private WD1793 status correction. This limitation applies to the
optional emulator test setup only, not to physical Kaypro use.

## Operation

The default cold startup runs `SUBMIT STARTUP`, which displays the
`BetterCP/M 1.3 - Kaypro II/IV` sign-on. The normal unloaded COM capacity is
57,344 bytes; check `STAT MEM` after loading optional RSXs.

Use `SYSGEN B:` to install the checked system onto an empty, already formatted
matching disk. Keep utility disks out of B: during SYSGEN. `DUP /INIT B:` is
logical initialization of a preformatted disk; it does not physically format
or securely erase the disk. `DUP /COPY A: B:` clones and verifies the complete
disk, committing the boot record last. `DUP /CHECK B:` checks media read-only.
Physical `/FORMAT` is refused.

For full-screen HELP, mount utility disk 1 in B:, then run:

```text
RSX LOAD ANSI
PATH /A B0:
HELP HELP
RSX UNLOAD ANSI
STAT MEM
```

Keep a utility disk mounted while using programs and their companions. PATH
does not swap disks. TIME reports that no clock provider is loaded.

See the [Kaypro adapter notes](../../src/platform/kaypro/README.md) and the
[1.3 release readiness record](../releases/KAYPRO-1.3-READINESS.md).
