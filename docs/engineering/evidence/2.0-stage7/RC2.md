# BetterCP/M Banked 1.0 RC2 package verification

19 December 2026 · macOS arm64 · z80pack cpmsim · internal evaluation

- Source 51aade7b917cad72d556b30509dc7e5d2056cbbe
- BetterCPM-Banked-1.0-RC2.zip, 5,730,014 bytes
- SHA-256 a6855948d167ead6520b5605a7528d322d0471af7c9c7753e853758b177e5073

Two packaging runs matched. The ZIP passed CRC verification. All 2,427
manifest entries verified after extraction to a path containing a space.
All 128 factory images and eight maps matched the installation receipts
and a fresh rebuild from the kit. The launcher built a simulator identical
to the pinned runtime. Two launches reused the same working B image,
reported 63,488 bytes, ran BIG and reached System halted through EXIT.

[All 18 qualification reports](rc2/) reproduced byte for byte. A separate
replay using the extracted simulator and disks matched the guard, media
and installation reports. With the external independent suite, the kit's
sources, prepared inputs and simulator also reproduced the CCS images
and controlled comparison. See [storage qualification](../../2.0-STAGE-7.md#rc2-storage-qualification).

The RC1 wrong-drive write did not recur. The remaining required BIOSTEST
failures are 0433, 0449, 0453, 0454, 0456 and 0458 on both splits.
These are retained in the reports. No compatibility waiver or public
release approval is implied.
