# Try It Live! • BetterCP/M Standard 1.4.1

The [Standard site](https://cpmarchives.github.io/BetterCPM/) boots automatically. Click the console or select **Try It Live!** to type. Use the arrows on each Explore card to see examples. At A0> try `VER`, `STAT MEM`, `DIR C:` or `DIR D:`. To copy a file to the blank work disk, enter `PIP B:README.TXT=A:README.TXT` followed by `DIR B:`.

**Expand** and **Return** move the same session between views. Switching to a different tab pauses execution. Reset disks, reloading or leaving the page discards your changes. Use the [downloadable packages](https://cpmarchives.github.io/BetterCPM/#download) for persistent work, other platforms and host transfers.

## Media and emulator

This session uses the BetterJOUR/NAL Z80 interpreter from *At the Prompt 02* and the [Banked browser adapter](https://github.com/CPMArchives/BetterCPM-Banked/tree/101cdd755654d68953457c0e1d97c7a491fd7af6/website/live), adapted to Standard's unbanked cpmsim boot. Terminal escape sequence support is limited. Original code is GPL-2.0-or-later. Third-party works retain their licenses. See the [1.4.1 release](https://github.com/CPMArchives/BetterCPM/releases/tag/v1.4.1) for sources and notices.

The gzip file holds four little-endian 32-bit byte lengths followed by four 368640-byte images, in order. A is the 1.4.1 z80pack distribution, B is a blank work disk, C is Utilities and D is NOAH. The browser verifies the decompressed SHA-256 before booting a writable copy.
