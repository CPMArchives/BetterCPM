# Banked 1.1 large-disk feasibility

19 December 2026 · baseline e766e6f6 · experimental cpmsim mapper only

**8 MiB on every letter simultaneously is feasible with the 1.0 BDOS and a 62 KiB TPA.** The largest released 1.0 preset is 800 KiB. The experiment bypasses the installed media bindings and does not add a selectable format. The ceiling applies to the allocation area, including the directory. Reserved tracks can increase the image length.

## What sets the limit

In src/bdos/unified.mac, UB_RECMAP shifts the allocation block into a 16-bit record number before UB_POSITION divides by SPT. That gives 65,536 × 128 bytes. Large host offsets belong in the mapper. Treating the last record of a 512 MiB volume this way would alias record 4,194,303 to 65,535. Reject incompatible media before login.

The native provider rebuilds one active allocation vector on drive changes. With 8 KiB blocks the 128-byte vector in src/banked/gates.mac covers 1,024 blocks. The test uses SPT 256, BSH 6, BLM 63, EXM 3, DSM 1023, DRM 255, AL0 128, AL1 0, CKS 0 and OFF 0. The first block holds 256 directory entries. This leaves 8,184 KiB per letter or 127.875 MiB total before system files, extent overhead and allocation rounding. Many small files can exhaust the directory first. The volume limit says nothing about maximum individual file length.

## Evidence

Run with the Banked ABI 2 profile and demo roots, the modified simulator, z80asm and cpmtools with z80pack-hd and z80pack-hdb installed.

```sh
python3 -B tools/check_banked_large.py --profile "$profile" --demo "$demo" --simulator "$sim"
```

[Two identical runs](evidence/banked-1.1/large-disks.json) covered BASIC ABI 2 at 8000H and C000H. The BDOS digest matches the 1.0 CCS build. Common starts at F900H and BOUND remains FCFFH. BIG.COM executed at 63,488 bytes on both boots of each case.

- Packed uses 8 MiB images for B–O and a 16 MiB image with P below A. Controller unit 0 retains the boot image.
- Sparse uses fifteen 512 MiB images. A–O occupy the last 8 MiB of their respective units. P occupies the first 8 MiB of unit 15, shared with A. The last transfer ends at byte 536,870,911. Adjacent guard records and the boot image remain intact.
- Synthetic directories preallocate all except block 1023. The guest checks function 27, allocates that block on A through P, writes 64 records per letter, checks disk-full status 2 and closes. A fresh simulator verifies all records and EOF status 1. The host checks every byte of each mapped volume after both runs. This exercises the boundary without streaming 128 MiB through BDOS. No live media, hot swaps or full storage qualification were involved.

## HUMONGOUS migration gate

The [sysop guide](https://github.com/CPMArchives/rcpm-cpmsim/blob/HEAD/docs/SYSOP-GUIDE.md) and z80pack cpmsim/srccpm3/bios3.mac DPB1 and DPB2 define the compatibility targets. The current CP/M 3 service remains independent.

| Target | Bytes | Block | Allocation vector | Directory entries / records | CP/M 3 CKS |
|---|---:|---:|---:|---:|---:|
| I and J, z80pack-hd | 4,177,920 | 2 KiB | 255 B | 1,024 / 256 | 256 |
| P, z80pack-hdb | 536,870,912 | 16 KiB | 4,096 B | 8,192 / 2,048 | 2,048 |

Host-only synthetic files use the last directory slot and final block of each real geometry. Direct reads succeeded on both. Homebrew cpmtools 2.23 cpmcp recovered P but reported Bad parameter on the smaller image. Keep an independent sector check for I/J. Neither result establishes a Banked mount.

1. Prove a single read-only P filesystem first. Use at least 22 bits for record positions, widen UB_DIRCOUNT, iteration, positioning, cached record numbers and checksum indexing. Test both sides of record 65,536, slot 8,191, block 32,767 and deliberately distinct low-record sentinels. Slicing an existing filesystem discards the relationship between directory and data.
2. Budget private bank space for allocation and checksum state. Widen UB_ALLOGIN clearing and review the builder limits of 128 allocation bytes and 32 checksum bytes. Resolve BDOS function 27 explicitly. Its direct pointer into common memory cannot expose a 4 KiB vector in the present 62 KiB layout. A private vector alone does not provide a compatible public pointer. Audit callers and require an explicit compatibility decision before promising full support.
3. Validate writable I and swappable J at their original geometry. Keep P independently replaceable. Sharing the backing file of A with a removable P would replace A too. Put the two fixed volumes together or provide another host handle. Retain access policy, flush before replacement, validate the candidate before switching, preserve the old mount on failure, invalidate cached state, relog and refresh named directories. Repeat the TPA and mixed BIOS/BDOS tests.

## CONFIG and DISK.FDF

Keep format definitions separate from mount assignments. In tools/fdf_v1.py the record ceiling rejects 1,025 blocks of 8 KiB. Two synthetic 8 MiB floppy descriptions survive FDF/FDB round trips. Neither is suitable for direct installation. With 32 × 1,024 bytes the sector exceeds the current 512-byte buffer. With 64 × 512 bytes the ID list produces an 84-byte binding and overwrites fields in the 64-byte layout. Reject that binding before placement.

Add a versioned linear format with record count, logical geometry, DPB and validation independent of floppy sector IDs. Keep existing v1 floppy definitions readable. Require a capable provider for wide volumes. CONFIG should select the unit, format, base record, length and access policy. Show both volume and backing sizes, validate bounds and overlap with wide arithmetic, and protect boot ownership. Version the saved map and drive query together. The current selector table, six-character media assumptions and fixed A offset of 80 tracks cannot describe these mounts safely. Old software must reject unsupported layouts.
