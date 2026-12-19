# CONFIG media filtering and recovery evidence

19 December 2026 · Standard and Banked · proposed feature

The [108-row review](evidence/fdf-media/catalogue.tsv) is research data. No production definition or on-disk structure changes. Both branches' tools/build_fdf_catalog.py produce the same 8,448-byte DISK.FDB as the Standard 1.4.1 cpmsim distribution, SHA-256 06e2d88e30c38bebe4eaf0975a3e302086874e719109dc3898bb72a0f7ded6a5. There are 91 MMF records and 16 MMI records in metadata/DISK.FDF. The release definitions also supply BCPM780. Match by permanent ID and check geometry before reusing evidence.

## Recovery

All 108 describe cylinder count (5 × 35, 74 × 40, 2 × 77, 27 × 80), heads required (53 single, 55 double), recording method (8 FM, 100 MFM), physical sector counts and sector sizes. Use the full descriptors for mixed sizes, boot exceptions and sector IDs. The nominal sector size in the review is insufficient for SUPER formats.

| Evidence | Count | Permitted interpretation |
|---|---:|---|
| profile | 16 | MMI001–016 have corresponding TRSG–TRSV profiles with media, pitch and nominal low-rate MFM information. Use the source for recording context only. |
| named | 2 | MMF029 and MMF030 explicitly identify 8-inch media. Pitch and rate are reference-drive estimates. MMF030 in particular needs independent verification of track zero. |
| device | 1 | MMF025 matches DEC RX50 hardware documentation. |
| family | 66 | Possible diameter and pitch from a related machine or recording family. No rate assigned. No exclusion authority. |
| open | 23 | No sufficiently close profile established in this pass. Obtain original manuals, disk labels, controller settings or measured track captures. |

A dash means unknown. Candidate values describe a possible recording, never an exhaustive set of allowed drives. Nominal rate is in kbit/s. Distinguish the recording at its normal spindle speed from a controller setting at a different RPM. Avoid hard rejection based on any of these provisional physical attributes. In particular, never infer diameter from 80 cylinders or rate from MFM alone.

### Source key

* [TRS definitions](https://trs-80.com/sub-reference-dos-cpm.htm) use the identifiers in the table. Compare cylinder count, sides, recording method, sector counts, allocation and offsets. TRSL and TRSW share the MMI006 layout including the order of ten 512-byte sectors, yet describe 5¼-inch and 3½-inch disks. The latter's printed pitch is questionable and left unknown. The four SUPER entries need BetterCP/M's mixed sector sizes. [Sydex 22DISK manual](https://www.bitsavers.org/pdf/sydex/22Disk_1.34_Sep90.pdf) explains LOW and the 250 versus 300 kbit/s controller distinction.
* FDF means the original names and geometries in metadata/DISK.FDF. [SA800/801 specifications](https://retrocmp.de/fdd/shugart/801/SA800-801_Service_Manual_1982.pdf#page=9) give reference pitch. [UvA Computer Museum](https://ub.fnwi.uva.nl/computermuseum/diskettes.html) describes 8-inch nominal rates and the standard single-sided CP/M recording. Its IBM double-density example has a different first track. It does not certify the DRI double-sided layout.
* [DEC Microsystems Handbook](https://lastin.dti.supsi.ch/VET/sys/PDP-11/PDP-11-73/DIGITAL_Microsystems_Handbook_1985.pdf#page=34) and [DISK/TREND 1987](https://www.electronicsandbooks.com/edt/manual/Hardware/D/Disk%20Trend/Disk%20Trend%201987%20Flexible%20Disk%20Drives%20c20120720%20%5B210%5D.pdf#page=187) document RX50 size, transfer rate and pitch.
* [HxC system list](https://hxc2001.com/floppy/forum/viewtopic.php?t=899) is a secondary index. L numbers refer to text extraction lines on the review date. Search by the machine name, side count and density if numbering changes. Family matches include aliases and variant families. For example the ATR-8000 listing does not resolve its two sector sizes. MMF093–096 are related TRS-80 profiles without release-specific confirmation. BCPM780 shares MMI008 physical geometry in metadata/release-formats.fdf, with different logical tracking and reserved space. It is a virtual image with no required physical diameter.

## Proposed CONFIG behavior

Resolve the selected logical drive to its physical capabilities before building the paginated list. Separate drive limits, controller features and BIOS support. Accept any supported recording variant. Mark partial evidence Possible. Hide only proven incompatibilities by default. Provide Compatible, Possible and All views, a reason for each exclusion and a second validation at assignment time. Search and page over the same filtered IDs. Distinguish reading, writing and formatting. A double-sided drive can accept a single-sided layout if other constraints pass. Require explicit support for double stepping. Ignore mechanical limits on virtual drives unless the driver advertises them.

For Standard, reuse the existing COMPAT checks in src/utilities/config.mac during enumeration. They currently check cylinders and sides after selection. For Banked, separate the installed volume inventory from the full FDB catalogue. CONFIG /MEDIA currently lists installed selectors. Use the provider's binding and capability queries and retain the protected boot mapping. Prototype optional profiles keyed by format ID outside FDF v1. Preserve old readers, stable IDs and the unfiltered FDB editing workflow.

Acceptance cases include a 40-cylinder single-sided drive, a double-sided drive, an 80-cylinder unit with and without double stepping, the two DRI formats, both MMI006 media variants, a virtual drive and an incomplete profile. Verify stable selection across pages and recheck after a drive change.
