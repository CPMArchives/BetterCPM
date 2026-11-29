# Kaypro II/IV disk image format record

This note records the sector-image format used by the BetterCP/M Kaypro II and
Kaypro IV (4/83) packages. It is suitable for moving into the separate CP/M
disk-images project when that work is picked up.

## Physical geometry represented

| Target | Cylinders | Heads | Sectors per head/track | Bytes per sector | Image bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kaypro II | 40 | 1 | 10 | 512 | 204,800 |
| Kaypro IV (4/83) | 40 | 2 | 10 | 512 | 409,600 |

Sector IDs are zero-based. Side 0 uses IDs 0–9; the IV side 1 continues with
IDs 10–19. Raw image files are headerless sector data, ordered by cylinder,
head, then sector ID. They contain no VirtualKaypro footer. FlashFloppy's
published [Kaypro DS/DD 40-track `IMG.CFG` example](https://github.com/keirf/FlashFloppy/blob/master/examples/IMG.CFG#L713-L733)
specifies 40 cylinders, two heads, ten 512-byte sectors, continuous side IDs,
and a physical interleave of 3. The single-sided II profile uses the same
side-0 sector layout with one head; applying interleave 3 to that profile is
an inference from the DS/DD definition, not a physical-drive measurement.

## What each software source establishes

- VirtualKaypro's `SectorFloppyImage` source parses the image footer and maps
  side/track/sector-ID requests to offsets in the flat image. For its
  interlaced image mode, offsets are ordered cylinder, head, sector index; for
  side 1 it maps IDs 10–19 back to offsets 0–9 within that side. This supports
  the sector-ID and image-file ordering above. It does not simulate rotational
  position around an MFM track, so it does not establish physical interleave.
- FlashFloppy's Kaypro format profile supplies the physical interleave value
  and the raw-image-to-track geometry used in the packages. This is a
  documented emulator/writer profile, not a measurement from a physical disk.
- cpmtools `diskdefs` describes the CP/M filesystem layout and BetterCP/M's
  reserved-track count. Its `skew 0` is filesystem sector mapping; it does not
  describe MFM rotational interleave.

The local VirtualKaypro source archive used for the sector-mapping inspection
is identified in the [WD1793 issue record](KAYPRO-VIRTUALKAYPRO-DRQ-ISSUE.md).
The package includes `IMG.CFG` for FlashFloppy, `diskdefs` for cpmtools, and
the raw `.img` volumes. Physical drives are not available in the project
environment, so all platform qualification is emulator-based, consistent
with the project's other releases.

## BetterCP/M filesystem layout

These are raw Kaypro physical-sector images containing the BetterCP/M Kaypro
filesystem and system layout; they are not stock Kaypro CP/M 2.2 filesystem
images. The II and IV profiles have different reserved-track counts and
allocation geometry, recorded in each package's `diskdefs` and
`DISK-IMAGES.json`.
