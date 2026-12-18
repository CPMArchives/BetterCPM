# BetterCP/M Banked 1.0 RC1 package verification

19 December 2026 · macOS arm64 · cpmsim · internal evaluation only

- Source 40db49bd5482ff04fc35e21aac8f73aeb6362875
- BetterCPM-Banked-1.0-RC1.zip, 5,674,862 bytes
- SHA-256 0175d8b5ac742ade01d8d4a0f08f6ad8361228e44d96e745b4cd995076a0c0f8

Two packaging runs matched byte for byte. After fresh extraction to a path
containing a space, all 2,401 checksums verified. Rebuilding from the
included prepared inputs matched all 128 disk images and eight maps.
The first start compiled a byte-identical simulator. Two successive
default launches used the same B disk, reported 63,488 bytes, ran BIG
and halted with EXIT. On the extracted images with the locally compiled
simulator, the [installation and restoration](install.json) and
[media](rc1-media.json) reports matched exactly for all eight profiles.

The [original controlled run](controlled-bios.json) had six required
failures and one absent-drive gap. [Follow-up testing](rc1-compat.json)
closed the gap and identified an unintended write on A. See the
[engineering assessment](../../2.0-STAGE-7.md#rc1-compatibility-investigation).
The archived kit predates this warning. Use disposable media only.
