BetterCP/M 1.3 for RomWBW / HBIOS

Qualified configuration: romwbw_emu 1.51, emu_avw RomWBW 3.5.1 ROM,
512-byte sectors, 8 MiB filesystem plus 128 KiB reserved system surface.
56 KiB maximum unloaded COM. Physical hardware is not qualified.

A: is the firmware boot device. Bind the supplied work disks as needed:
  CONFIG /LOGICAL=B /UNIT=3 /SAVE
  CONFIG /LOGICAL=C /UNIT=4 /SAVE
  CONFIG /LOGICAL=D /UNIT=5 /SAVE
FORMAT B: initializes every user area after typed drive confirmation.
SYSGEN B: installs on an empty bound target. A: cannot be formatted/rebound.
SYSGEN A: C:BACKUP.SYS exports the saved system surface without overwriting.
SYSGEN C:BACKUP.SYS B: imports using matching filesystem dependencies on A:.

HELP provides the manuals. RSX LOAD ANSI, VT52 or ADM3A selects a terminal
personality; unload the current personality before selecting another.
The image includes portable editors, archive/compression tools and ZSM4/LINK.
ECHO.RSX, AECHO.COM and HELLO.COM are runnable programming examples.
FDB/DUP/SYSBUILD and floppy format catalogs do not apply to this block target.

TED also needs RSX LOAD ANSISCRN before loading ANSI.
The supplied launcher reserves no guest control keys.
Close its terminal window to stop the emulator. Optional debugger:
Run-RomWBW.command --escape=^]  (Ctrl-] then quit).
