#!/usr/bin/env python3
"""Build BetterCP/M's native build disk and complete-source volumes.

The disks use the MM 80-track, double-sided DATA layout: no reserved system
tracks, 2K allocation blocks, and a 128-entry directory. All files reside in
user zero. SOURCES.DOC records the shortened or disambiguated 8.3 names.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from build_montezuma_extended_790k import RAW_SIZE, build, verify
from build_fdf_catalog import build as build_fdf_catalog
from system_layout import expand_layout


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/trs80"
BLOCK_SIZE = 2048
DIRECTORY_ENTRIES = 128
FIRST_DATA_BLOCK = 2
BLOCK_COUNT = RAW_SIZE // BLOCK_SIZE
MM_800K_SKEW = (0, 2, 4, 6, 8, 1, 3, 5, 7, 9)


def z80pack_raw(logical: bytes) -> bytes:
    """Place logical MM sectors into z80pack's physical image slots."""
    sector_size = 512
    track_size = len(MM_800K_SKEW) * sector_size
    if len(logical) % track_size:
        raise ValueError("MM image is not an integral number of tracks")
    physical = bytearray(len(logical))
    for base in range(0, len(logical), track_size):
        for logical_sector, physical_slot in enumerate(MM_800K_SKEW):
            source = base + logical_sector * sector_size
            target = base + physical_slot * sector_size
            physical[target:target + sector_size] = logical[source:source + sector_size]
    return bytes(physical)


def z80pack_logical(physical: bytes) -> bytes:
    """Undo z80pack_raw for qualification and host-side inspection."""
    sector_size = 512
    track_size = len(MM_800K_SKEW) * sector_size
    if len(physical) % track_size:
        raise ValueError("MM image is not an integral number of tracks")
    logical = bytearray(len(physical))
    for base in range(0, len(physical), track_size):
        for logical_sector, physical_slot in enumerate(MM_800K_SKEW):
            source = base + physical_slot * sector_size
            target = base + logical_sector * sector_size
            logical[target:target + sector_size] = physical[source:source + sector_size]
    return bytes(logical)

BUILD_SOURCES = (
    ("BOOT.MAC", "src/platform/trs80m4/boot.mac"),
    ("STAGE1.MAC", "src/platform/trs80m4/stage1.mac"),
    ("GATEWAY.MAC", "src/system/gateway.mac"),
    ("BDOS.MAC", "src/bdos/unified.mac"),
    ("EXTENS.MAC", "src/system/extens.mac"),
    ("DISK.MAC", "src/bios/disk.mac"),
    ("BIOS.MAC", "src/bios/bios.mac"),
    ("FILELOAD.MAC", "src/system/fileload.mac"),
    ("TABLES.MAC", "src/bios/tables.mac"),
    ("CCPRELOD.MAC", "src/platform/trs80m4/ccprelod.mac"),
    ("RSXSEL.MAC", "src/platform/trs80m4/rsxsel.mac"),
    ("CONFIG.MAC", "src/bios/config.mac"),
    ("RSXLOAD.MAC", "src/system/r3entry.mac"),
    ("RSXRESOL.MAC", "src/system/rsxresol.mac"),
    ("CCP.MAC", "build/ccp/packed.mac"),
    ("CCPALT.MAC", "build/ccp/packed-alt.mac"),
    ("CCPCHK.MAC", "build/ccp/packed-check.mac"),
)

BUILD_INCLUDES = (
    ("LAYOUT.INC", "src/system/layout.inc"),
    ("HARDWARE.INC", "src/platform/trs80m4/hardware.inc"),
    ("M4DISK.INC", "src/platform/trs80m4/m4disk.inc"),
    ("BIOSPLAT.INC", "src/bios/biosplat.inc"),
    ("M4CONS.INC", "src/platform/trs80m4/m4cons.inc"),
    ("M4SCROLL.INC", "src/platform/trs80m4/m4scroll.inc"),
    ("RELOAD.INC", "src/platform/trs80m4/reload.inc"),
    ("VERSIONS.INC", "src/bdos/versions.inc"),
    ("CORE.INC", "build/system/core.inc"),
    ("BIOSLINK.INC", "build/system/bioslink.inc"),
    ("DISKLINK.INC", "build/system/disklink.inc"),
    ("CPXLINK.INC", "build/system/cpxlink.inc"),
)

def text_file(data: bytes) -> bytes:
    """Give a host text file the conventional CP/M text-file ending."""
    text = data.decode("ascii").replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\n", "\r\n").encode("ascii") + b"\x1a"


def archive_text(path: Path) -> bytes:
    """Preserve UTF-8 documentation, keeping the assembler inputs ASCII."""
    data = path.read_bytes()
    if path.suffix.lower() not in (".md", ".txt"):
        return text_file(data)
    text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("\n", "\r\n").encode("utf-8") + b"\x1a"


def submit_file(data: bytes) -> bytes:
    """Remove repository commentary from a native SUBMIT command stream."""
    text = data.decode("ascii").replace("\r\n", "\n").replace("\r", "\n")
    commands = [line for line in text.splitlines()
                if line.strip() and not line.lstrip().startswith(";")]
    if any(len(line) > 126 for line in commands):
        raise ValueError("BUILD.SUB command exceeds the CCP line capacity")
    return text_file(("\n".join(commands) + "\n").encode("ascii"))


def build_source(data: bytes, name: str) -> bytes:
    """Rewrite host-only include stems to canonical CP/M 8.3 names."""
    text = data.decode("ascii")
    # Keep the native INCLUDE instead of duplicating it in every source file;
    # expand_layout must still generate the identical physical-sector tables.
    text = re.sub(r"(?i)INCLUDE(\s+)layout\.inc", r"INCLUDE\1native_layout.inc", text)
    text = expand_layout(text).replace("native_layout.inc", "layout.inc")
    for host, native in (("bioslinks.inc", "bioslink.inc"),
                         ("disklinks.inc", "disklink.inc"),
                         ("cpxlinks.inc", "cpxlink.inc")):
        text = text.replace(host, native)
    return text_file(text.encode("ascii"))


def cpm_name(path: Path, used: set[str]) -> str:
    """Make a stable, unique 8.3 name within one CP/M user area."""
    suffix = path.suffix[1:].upper()
    suffix = {"MD": "DOC"}.get(suffix, suffix)[:3]
    stem = re.sub(r"[^A-Z0-9]", "", path.stem.upper()) or "SOURCE"
    candidate = f"{stem[:8]}.{suffix}" if suffix else stem[:8]
    if candidate not in used:
        used.add(candidate)
        return candidate
    for number in range(1, 100):
        short = (stem[:6] + f"{number:02d}")[:8]
        candidate = f"{short}.{suffix}" if suffix else short
        if candidate not in used:
            used.add(candidate)
            return candidate
    raise ValueError(f"cannot assign CP/M name to {path}")


def source_area(path: Path) -> tuple[int, str]:
    """Keep the native build environment together in ordinary user zero."""
    return 0, "SOURCE"


def install_files(files: list[tuple[int, str, bytes]]) -> bytes:
    """Create a flat CP/M DATA image and install files in 16K extents."""
    raw = bytearray([0xE5]) * RAW_SIZE
    next_entry = 0
    next_block = FIRST_DATA_BLOCK
    for user, filename, content in files:
        stem, _, suffix = filename.partition(".")
        records = (len(content) + 127) // 128
        padded = content.ljust(records * 128, b"\x1a")
        block_total = (len(padded) + BLOCK_SIZE - 1) // BLOCK_SIZE
        extent_total = max(1, (records + 127) // 128)
        content_at = 0
        for extent in range(extent_total):
            if next_entry >= DIRECTORY_ENTRIES:
                raise ValueError("build disk exceeds its 128-entry directory")
            entry = bytearray(32)
            entry[0] = user
            entry[1:9] = stem.ljust(8).encode("ascii")
            entry[9:12] = suffix.ljust(3).encode("ascii")
            entry[12] = extent & 0x1F
            entry[14] = extent >> 5
            entry[15] = min(128, max(0, records - extent * 128))
            blocks_here = min(8, block_total - extent * 8)
            for slot in range(blocks_here):
                if next_block >= BLOCK_COUNT:
                    raise ValueError("build disk exceeds its 800K data area")
                entry[16 + slot * 2:18 + slot * 2] = next_block.to_bytes(2, "little")
                chunk = padded[content_at:content_at + BLOCK_SIZE]
                start = next_block * BLOCK_SIZE
                raw[start:start + len(chunk)] = chunk
                next_block += 1
                content_at += len(chunk)
            start = next_entry * 32
            raw[start:start + 32] = entry
            next_entry += 1
    return bytes(raw)


def extract_files(raw: bytes) -> dict[tuple[int, str], bytes]:
    """Read back the directory; used as an independent build-time check."""
    extents: dict[tuple[int, str], list[tuple[int, int, bytes]]] = {}
    for offset in range(0, DIRECTORY_ENTRIES * 32, 32):
        entry = raw[offset:offset + 32]
        if entry[0] > 15:
            continue
        stem = entry[1:9].decode("ascii").rstrip()
        suffix = bytes(x & 0x7F for x in entry[9:12]).decode("ascii").rstrip()
        name = stem + ("." + suffix if suffix else "")
        number = entry[12] + 32 * entry[14]
        records = entry[15]
        payload = bytearray()
        for slot in range(8):
            block = int.from_bytes(entry[16 + slot * 2:18 + slot * 2], "little")
            if block:
                payload.extend(raw[block * BLOCK_SIZE:(block + 1) * BLOCK_SIZE])
        extents.setdefault((entry[0], name), []).append((number, records, bytes(payload)))
    recovered = {}
    for key, parts in extents.items():
        content = bytearray()
        for _number, records, payload in sorted(parts):
            content.extend(payload[:records * 128])
        recovered[key] = bytes(content)
    return recovered


def find_tools(explicit: Path | None) -> dict[str, Path]:
    if explicit is None:
        vendor = ROOT / "third_party"
        paths = {"ZSM4.COM": vendor / "zsm4/ZSM4.COM",
                 "LINK.COM": vendor / "dri-link/LINK.COM",
                 "license": vendor / "zsm4/LICENSE"}
    else:
        paths = {"ZSM4.COM": explicit / "ZSM4.COM", "LINK.COM": explicit / "LINK.COM",
                 "license": explicit / "zsm4-source/LICENSE"}
    for name, path in paths.items():
        if name == "license" and explicit is not None:
            continue
        if not path.is_file():
            raise SystemExit(f"Missing native build input {path}. Supply --tools DIRECTORY.")
    return paths


def build_docs(mapping: list[dict[str, object]], tools: dict[str, Path]) -> tuple[bytes, bytes]:
    areas = ["USER 0  BUILD SOURCES, BUILD.SUB, DOCS, ZSM4, LINK, BUILD TOOLS"]
    guide = """BETTERCP/M SOURCE AND NATIVE BUILD DISK

This is an MM 80T DS DATA disk: 800K, 512-byte sectors, 2K blocks,
128 directory entries, and no reserved system tracks.  It is intended as
drive B: beside a bootable BetterCP/M system disk in drive A:.  The matching
BetterCPM-Work-80T-DS-800K disk is mounted as drive C: and receives every
intermediate and final build product.

CONTENTS

{areas}

All files are in B0:.  SOURCES.DOC maps each short CP/M filename to its
repository path.

ASSEMBLING A TRANSIENT PROGRAM

  B0:
  B0:ZSM4 B:ERA=B:ERA
  B0:LINK B:ERA[A]

ZSM4 creates ERA.REL and LINK creates ERA.COM.  SOURCES.DOC maps every
shortened CP/M filename back to its repository path.

BUILDING THE OPERATING SYSTEM

BUILD.SUB, the canonical 8.3 source names, and the generated link-symbol
includes form one coherent build snapshot. Run the complete native build in
user zero:

  A0:SUBMIT B:BUILD

BUILD.SUB selects C:, reads sources and tools from B:, and writes all products
to the work disk. CCP.MAC, CCPALT.MAC and CCPCHK.MAC are host-prepared
packed-bootstrap inputs at BB00h, BC01h and BD37h. RLMBUILD reconstructs the
ordinary CCP.RLM carrier from their native links. Complete editable inner CCP
source remains in the source archive. After editing it, repack on the host and
prepare a matching build disk; BUILD.SUB does not include a native compressor.
RESPACK constructs the packed RESIDENT.BIN payload, then
SYSBUILD creates and read-back verifies the 161-record SYSTEM.SYS package.
Move or copy SYSTEM.SYS from C: before using that drive letter for installation.
SYSGEN SYSTEM.SYS D: installs a package on a prepared SYSTEM disk. SYSGEN A: D:
instead obtains the package from an already bootable source disk.

INSTALLING AN EXISTING BUILT SYSTEM

  1. Boot the BetterCP/M system disk in A:.
  2. Use DUP to format a compatible SYSTEM disk in the target drive.
  3. Run SYSGEN and select that target.  SYSGEN copies all 20K of protected
     boot/system content, verifies it, and leaves the CP/M filesystem intact.

NATIVE TOOL IDENTIFICATION

ZSM4.COM SHA256:
  {zsm4}
LINK.COM SHA256:
  {link}
""".format(
        areas="\n".join(areas),
        zsm4=hashlib.sha256(tools["ZSM4.COM"].read_bytes()).hexdigest(),
        link=hashlib.sha256(tools["LINK.COM"].read_bytes()).hexdigest(),
    )
    manifest = ["BETTERCP/M SOURCE FILE MAP", "", "CP/M NAME    SOURCE PATH", ""]
    for item in sorted(mapping, key=lambda row: (int(row["user"]), str(row["name"]))):
        manifest.append(f"{int(item['user']):2}:{str(item['name']):12} {item['source']}")
    return text_file(guide.encode("ascii")), text_file(("\n".join(manifest) + "\n").encode("ascii"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tools", type=Path, help="directory containing ZSM4.COM and LINK.COM")
    parser.add_argument("--output", type=Path,
                        default=OUT / "BetterCPM-Build-80T-DS-800K.dmk")
    args = parser.parse_args()
    tools = find_tools(args.tools)
    subprocess.run([sys.executable, str(ROOT / "tools/build_complete_system.py")],
                   cwd=ROOT, check=True)

    files: list[tuple[int, str, bytes]] = []
    mapping: list[dict[str, object]] = []
    used: dict[int, set[str]] = {user: set() for user in range(16)}
    for name, relative in BUILD_SOURCES:
        source = ROOT / relative
        used[0].add(name)
        files.append((0, name, build_source(source.read_bytes(), name)))
        mapping.append({"user": 0, "area": "NATIVE BUILD", "name": name,
                        "source": relative})
    for name, relative in BUILD_INCLUDES:
        source = ROOT / relative
        used[0].add(name)
        files.append((0, name, build_source(source.read_bytes(), name)))
        mapping.append({"user": 0, "area": "NATIVE BUILD", "name": name,
                        "source": relative})
    build_sub = ROOT / "src/utilities/build.sub"
    used[0].add("BUILD.SUB")
    files.append((0, "BUILD.SUB", submit_file(build_sub.read_bytes())))
    mapping.append({"user": 0, "area": "NATIVE BUILD", "name": "BUILD.SUB",
                    "source": str(build_sub.relative_to(ROOT))})
    for name in ("ZSM4.COM", "LINK.COM"):
        used[0].add(name)
        files.append((0, name, tools[name].read_bytes()))
    for name in ("SUBMIT.COM", "SYSBUILD.COM", "SYSGEN.COM", "RESPACK.COM",
                 "RLMBUILD.COM"):
        used[0].add(name)
        files.append((0, name, (ROOT / "build/utilities" / name).read_bytes()))
    fdb_path = build_fdf_catalog()
    used[0].add("DISK.FDB")
    files.append((0, "DISK.FDB", fdb_path.read_bytes()))
    mapping.append({"user": 0, "area": "FORMAT CATALOGUE", "name": "DISK.FDB",
                    "source": str(fdb_path.relative_to(ROOT))})
    used[0].add("BATCHIO.RSX")
    files.append((0, "BATCHIO.RSX", (ROOT / "build/rsx/BATCHIO.RSX").read_bytes()))
    for name in ("R3PACK.RSX", "R3CACHE.RSX", "R3PLAN.RSX", "R3SLOTS.RSX", "R3SNAP.RSX", "R3CARR.RSX",
                 "R3META.RSX", "R3COORD.RSX", "R3PROF.RSX", "R3KCTX.RSX",
                 "R3KEEP.RSX", "R3KPRE.RSX", "R3FINAL.RSX", "R3DROP.RSX",
                 "R3MOVE.RSX", "R3COMIT.RSX", "R3RESOL.RSX"):
        used[0].add(name)
        files.append((0, name, (ROOT / "build/system" / name).read_bytes()))
    license_path = tools["license"]
    if license_path.is_file():
        files.append((0, "ZSM4.LIC", text_file(license_path.read_bytes())))
        used[0].add("ZSM4.LIC")

    build_doc, sources_doc = build_docs(mapping, tools)
    files.extend(((0, "BUILD.DOC", build_doc), (0, "SOURCES.DOC", sources_doc)))
    # Prepared identity data travels with native sources; no Git is needed in CP/M.
    files.append((0, 'VERSIONS.JSN', text_file(json.dumps({key:{field:row.get(field) for field in ('version','revision','api_version')} for key,row in json.loads((ROOT/'metadata/component-registry.json').read_text())['components'].items()},sort_keys=True).encode())))
    files.append((0, 'IDINPUTS.JSN', text_file(json.dumps({key:row['fingerprint'] for key,row in json.loads((ROOT/'metadata/component-baselines.json').read_text())['records'].items()},sort_keys=True).encode())))
    raw = install_files(files)
    recovered = extract_files(raw)
    for user, name, content in files:
        actual = recovered.get((user, name))
        if actual is None or not actual.startswith(content):
            raise SystemExit(f"read-back failed for {user}:{name}")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(build(raw))
    verify(args.output.read_bytes(), require_blank=False)
    flat = args.output.with_suffix(".img")
    flat.write_bytes(raw)
    z80pack = args.output.with_suffix(".dsk")
    z80pack.write_bytes(z80pack_raw(raw))
    diskdefs = args.output.with_name("diskdefs-build")
    # The .img artifact is already a flat logical-record stream.  Present it
    # to cpmtools as one linear track so libdsk cannot infer two-sided media
    # geometry and reorder alternate tracks behind our back.
    diskdefs.write_text("""diskdef bettercpm-build\n seclen 512\n tracks 1\n sectrk 1600\n blocksize 2048\n maxdir 128\n boottrk 0\n os 2.2\nend\n""")
    report = {
        "format": "MM 80T DS DATA 800K",
        "dmk": args.output.name,
        "flat": flat.name,
        "z80pack": z80pack.name,
        "sha256": hashlib.sha256(args.output.read_bytes()).hexdigest(),
        "files": len(files),
        "directory_entries_used": sum(max(1, ((len(data) + 127) // 128 + 127) // 128)
                                      for _user, _name, data in files),
        "allocation_blocks_used": FIRST_DATA_BLOCK + sum(
            (((len(data) + 127) // 128) * 128 + BLOCK_SIZE - 1) // BLOCK_SIZE
            for _user, _name, data in files),
        "source_map": mapping,
    }
    args.output.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"created {args.output} ({report['files']} files, "
          f"{report['directory_entries_used']}/{DIRECTORY_ENTRIES} directory entries, "
          f"{report['allocation_blocks_used']}/{BLOCK_COUNT} blocks)")
    print(f"{report['sha256']}  {args.output.relative_to(ROOT)}")

    # Native assemblers resolve INCLUDE files on the current output drive.
    # Keep generated products off the nearly full source/tool disk by shipping
    # a separate work disk containing only the coherent include snapshot.
    work_files = []
    for name, relative in BUILD_INCLUDES:
        work_files.append((0, name, build_source((ROOT / relative).read_bytes(), name)))
    work_raw = install_files(work_files)
    work_recovered = extract_files(work_raw)
    for user, name, content in work_files:
        actual = work_recovered.get((user, name))
        if actual is None or not actual.startswith(content):
            raise SystemExit(f"work-disk read-back failed for {user}:{name}")
    work_output = args.output.with_name("BetterCPM-Work-80T-DS-800K.dmk")
    work_output.write_bytes(build(work_raw))
    verify(work_output.read_bytes(), require_blank=False)
    work_output.with_suffix(".img").write_bytes(work_raw)
    work_output.with_suffix(".dsk").write_bytes(z80pack_raw(work_raw))
    print(f"created {work_output} ({len(work_files)} generated includes, "
          f"{BLOCK_COUNT - FIRST_DATA_BLOCK - sum((len(data) + BLOCK_SIZE - 1) // BLOCK_SIZE for _, _, data in work_files)} free blocks)")

    # Keep the complete, commented source tree on as many DATA volumes as it
    # needs. Leave room on every volume for the shared map and readme.
    archive_volumes: list[list[tuple[int, str, bytes]]] = [[]]
    volume_blocks = 0
    volume_entries = 0
    max_source_blocks = BLOCK_COUNT - FIRST_DATA_BLOCK - 16
    max_source_entries = DIRECTORY_ENTRIES - 4
    archive_map: list[dict[str, object]] = []
    archive_used: set[str] = {"README.DOC", "SOURCES.DOC"}
    for source in sorted((ROOT / "src").rglob("*")):
        if not source.is_file() or source.name.startswith("."):
            continue
        name = cpm_name(source, archive_used)
        content = archive_text(source)
        blocks = (len(content) + BLOCK_SIZE - 1) // BLOCK_SIZE
        entries = max(1, ((len(content) + 127) // 128 + 127) // 128)
        if blocks > max_source_blocks or entries > max_source_entries:
            raise ValueError(f"source file cannot fit on one volume: {source}")
        if (volume_blocks + blocks > max_source_blocks or
                volume_entries + entries > max_source_entries):
            archive_volumes.append([])
            volume_blocks = volume_entries = 0
        archive_volumes[-1].append((0, name, content))
        volume_blocks += blocks
        volume_entries += entries
        archive_map.append({"user": 0, "area": "SOURCE",
                            "volume": len(archive_volumes), "name": name,
                            "source": str(source.relative_to(ROOT))})
    archive_doc = ["BETTERCP/M COMPLETE SOURCE SET", "",
                   f"Volumes in this set: {len(archive_volumes)}.",
                   "Together these disks preserve the complete src/ tree.",
                   "Platform README files retain their UTF-8 punctuation.",
                   "Use the build disk, BUILD.SUB and its canonical source",
                   "names to build SYSTEM.SYS. SOURCES.DOC maps every volume.", ""]
    archive_manifest = ["BETTERCP/M SOURCE FILE MAP", "",
                        "VOL USER:CP/M NAME  SOURCE PATH", ""]
    archive_manifest.extend(f"{item['volume']:3} 0:{item['name']:12} {item['source']}"
                            for item in sorted(archive_map, key=lambda row: str(row["name"])))
    shared_files = ((0, "README.DOC", text_file(("\n".join(archive_doc) + "\n").encode("ascii"))),
                    (0, "SOURCES.DOC", text_file(("\n".join(archive_manifest) + "\n").encode("ascii"))))
    for number, volume in enumerate(archive_volumes, 1):
        volume_files = volume + list(shared_files)
        archive_raw = install_files(volume_files)
        recovered = extract_files(archive_raw)
        for user, name, content in volume_files:
            actual = recovered.get((user, name))
            if actual is None or not actual.startswith(content):
                raise SystemExit(f"source read-back failed on volume {number}: {user}:{name}")
        archive_output = args.output.with_name(
            f"BetterCPM-Sources-{number}-80T-DS-800K.dmk")
        archive_output.write_bytes(build(archive_raw))
        verify(archive_output.read_bytes(), require_blank=False)
        archive_output.with_suffix(".img").write_bytes(archive_raw)
        archive_output.with_suffix(".dsk").write_bytes(z80pack_raw(archive_raw))
        print(f"created {archive_output} ({len(volume)} sources)")


if __name__ == "__main__":
    main()
