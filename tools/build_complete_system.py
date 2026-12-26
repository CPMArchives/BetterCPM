#!/usr/bin/env python3
"""Rebuild every resident/layout-dependent component before creating a disk."""
import subprocess
import sys
from pathlib import Path
from system_layout import CONTEXT
ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = (
    "fdf_catalog",
    "bdos", "bios", "ccp", "ccpreload", "rsxselect", "rcp_cpx", "hello_cpx",
    "hello_rsx", "echo_rsx", "fdf_rsx", "p2dos_rsx", "frehd_time_rsx", "zprtc_rsx",
    "test_service_rsx", "svctest",
    "stateful_test_rsx", "stattst",
    "rsxloader", "rsxresolver",
    "rsx_runtime_overlays", "fileloader", "system", "utilities", "ed",
    "trs80_boot", "adm3a", "screen_backends", "vt52", "ansi", "system_package",
)
if __name__ == "__main__":
    if CONTEXT:
        raise SystemExit('Checked-profile full-system integration is pending; build individual layout components for now.')
    # SYSBUILD embeds part sizes before the final disk image is assembled.
    import build_trs80_boot as boot
    boot.assemble(Path.home() / "bin/z80asm", boot.SOURCE / "boot.mac",
                  boot.BUILD / "boot.bin", boot.BOOT_ADDRESS)
    for component in COMPONENTS:
        command = [sys.executable, str(ROOT / "tools" / f"build_{component}.py")]
        if component not in ("fdf_catalog", "utilities", "system_package"):
            command.extend(["--assembler", str(Path.home() / "bin/z80asm")])
        subprocess.run(command, cwd=ROOT, check=True)
    from build_release_tcap import release_modules
    release_modules('model4')
    # The ROM/RAM ownership inventory is tied to emitted symbol addresses. Run
    # its drift check only after every resident listing has been regenerated.
    subprocess.run([sys.executable,
                    str(ROOT / "tools/test_rom_ownership_inventory.py"),
                    "--platform", "trs80"],
                   cwd=ROOT, check=True)
