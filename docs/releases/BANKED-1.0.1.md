# BetterCP/M Banked 1.0.1 · utilities candidate

This engineering build is for testing on macOS with the included patched cpmsim. Use fresh disks and an 80 × 24 ANSI terminal. Install Python 3 and the Apple Command Line Tools. Extract the entire kit to a writable directory, open Terminal there and run

    shasum -a 256 -c SHA256SUMS
    sh Start.command

Press Return to boot. The default profile is basic/abi2/8000. For another profile try `sh Start.command ansi/abi2/C000`. Choose basic or ansi, abi1 or abi2, and 8000 or C000. Keep separate working sets. Start one instance at a time. Type EXIT or BYE to halt. Keep factory untouched. Old state directories lack these utilities.

## First session

At B31 try these commands in order. Use Q to leave a help menu.

    STAT MEM
    STAT LOG
    CONFIG /SHOW
    CONFIG /MEDIA
    MOUNT /L
    HELP PIP
    SUBMIT ASK
    H0:
    PIP NOTES.TXT=E0:DASM.TXT
    TYPE NOTES.TXT
    DIR

The default PATH is B0: E0: F0: G0:. NOAH needs its matching overlay. Select F0: before using it and qualify archive and input names, for example `NOAH /ADD H:NOTES.LBR H:NOTES.TXT` followed by `NOAH /TEST H:NOTES.LBR`. HELP searches the current area and F0. Adjust the path after remapping tools. B31 retains the startup files and a local copy of STAT.

| Factory location | Commands |
|---|---|
| B0 | CONFIG, DIR, LINK, NDR, PATH, RSX, STAT, SUBMIT, XSUB and Banked demonstration and recovery commands |
| E0 | CR, CRCKSUM, DASM, DDT, DLINK, DSYM, DUMP, LZH, MD5SUM, SEARCH, SQ, TED, UNCR, UNLZH, USQ, ZSM4 |
| F0 | COMPARE, HELP, NOAH, PATCH, HELP.LBR and supplemental format files |
| G0 | ADMTST, ANSITST, BYE, COPY, CPX, DUP, ED, ERA, FDB, MOUNT, PIP, R, REN, TIME, TYPE, VER, VT52TST, W |
| H0 | Empty workspace. Use this area for builds and transfers. |

For development, assemble with ZSM4 and link with LINK. DLINK requires B0:LINK.COM and a fresh output name. Use DSYM with its LOG. For host transfers R and W use the simulator working directory under state. Only run trusted programs. W can write host files.

## Differences from Standard

The Standard 1.4.1 manuals in Documentation/Standard-1.4.1 are reference material. Use the table above in place of Standard drive assignments. Treat the following Banked instructions as authoritative. The inventory identifies the original Standard inputs. System internals, startup, RSX packages and platform-specific examples differ.

* STAT MEM accounts for three private banks and one shared region. 8000h gives 128 KiB physical RAM and C000h gives 160 KiB. Both have a 62 KiB TPA. STAT LOG displays startup checks. STAT P: DSK: reports filesystem geometry. CONFIG /SHOW includes reserved tracks in image sizes. CONFIG /MEDIA retains format@unit selectors. CONFIG /SAVE validates a complete assignment for cold boot. Back up before editing. B stays on 1. P and A normally share drivep.dsk. Physical drivea.dsk contains the system.
* MOUNT /L lists assignments. Live replacement and eject are disabled to protect the boot image and shared slices. Inspect the catalogue with FDB G:DISK.FDB and leave with Q. Keep active-drive changes in CONFIG. The FDB editor and hardware-specific workflows have not been qualified here.
* DUP /CHECK D: reads a volume. DUP /COPY H: I: replaces the entire matching I volume and reads it back. DUP /FORMAT I: fills all tracks with E5. These include reserved tracks. Check the destination before answering uppercase Y. A failed write can leave partial data. B is protected. Use factory formats only.
* TIME reads the simulator host clock in factory BCD mode. /PROVIDER identifies it. /SET is unavailable. TED uses direct ANSI output. At TED> type S for screen mode. Ctrl-K X saves and exits. Ctrl-K Q quits with a safeguard. The three terminal tests output sample positioning sequences. Inspect the actual display separately. These checks do not certify TCAP or a terminal personality.
* RSX /L lists Banked providers. Use Banked RSX 2 packages only. XSUB uses Banked batch input. Standard CPX LOAD/UNLOAD, RCP.CPX, BATCHIO.RSX and RSX 1 drivers are incompatible with this fixed CCP profile. CPX LIST reports the fixed profile and TPA. Use the offline procedure below for SYSGEN. No Standard boot tracks or runtime modules should be installed.
* See source/docs/releases/BANKED-1.0-RELEASE-NOTES.md for inherited BIOS hook, disk-table and reset differences. The storage and compatibility qualifications for 1.0 do not constitute a full regression of this build.

## Offline SYSGEN

Stop cpmsim. Save all sixteen disks and the matching map as a single system. Use a new destination for each operation.

    python3 source/tools/banked_sysgen.py export state/basic/abi2/8000/disks MySystem
    python3 source/tools/banked_sysgen.py install MySystem RestoredDisks

The export includes personal files and a checksum manifest. The installer verifies every file. To use a restored set, move the old disks directory to a backup location first, then install into its former path for the same profile. Guest SYSGEN.COM assumes Standard system tracks and is excluded.

## Sources and verification

The modified utility sources accompany this candidate under source. ZSM4 corresponding source is in source/third_party/zsm4/source.tar.gz. See licenses and the documentation notices. To recreate the candidate from the project checkout, use tools/pack_banked_utilities.py with a directory containing the four original archives listed in RELEASE.json and a fresh output path. The source tree inside this kit already has the Banked adaptations applied. Run the guest matrix from the checkout with `python3 -B tools/check_banked_utilities.py KIT SIMULATOR`. Tests use disposable copies and require cpmtools.
