# VirtualKaypro WD1793 DRQ status issue

Status: **reported to the emulator author; awaiting a response** (2026-11-29).
This defect affects guest writes when using the stock VirtualKaypro emulator.
VirtualKaypro is a test tool, not the product target, so the defect does not
block the BetterCP/M Kaypro II/IV hardware release.

## What happens

With the unmodified VirtualKaypro JAR, a cold boot of the writable BetterCP/M
Kaypro II system disk reaches startup and reports `Bad Sector` when the guest
tries to write. The same WD1793 behavior applies to the Kaypro IV profile.

The controller raises its internal DRQ signal (`drqRaised_m = true`) but does
not set `stat_DataRequest_c` in its status register. The Kaypro driver polls
that status bit to determine when it can transfer a byte. As a result, the
guest sees no data request even though the controller has raised one. The
reported status read at port `10h` is `00`; the DRQ bit is bit 1.

## Reproduce

### Guest-level reproduction

1. Configure VirtualKaypro as a Kaypro II, using its `81-149c.rom` ROM.
2. Attach the BetterCP/M Kaypro II `System.logdisk` from the optional
   VirtualKaypro test-media package as writable drive
   A and `Work-Blank.logdisk` as writable drive B. The attachment in the
   original report also includes the full BetterCP/M disk sets for the Kaypro
   II and Kaypro IV (4/83).
3. Cold boot with the stock, unmodified JAR. During startup, BetterCP/M
   attempts a guest disk write and VirtualKaypro reports `Bad Sector`.

For Kaypro IV, use `kaypro_model = IV`, ROM `81-232.rom`, and the matching
double-sided drive type. The controller-level check below does not depend on
disk geometry or ROM selection.

### Controller-level reproduction

Compile `tools/kaypro/FdcDrqCheck.java` against the stock `VirtualKaypro.jar`,
then run it with both the compiled class and JAR on the classpath:

```sh
javac -cp VirtualKaypro.jar tools/kaypro/FdcDrqCheck.java
java -cp tools/kaypro:VirtualKaypro.jar FdcDrqCheck
```

Expected output from the unmodified JAR:

```json
{"signal_raised":true,"raised_status":0,"consumed_status":0}
```

The check calls `raiseDrq()`, reads the WD1793 status register, then writes
`5Ah` to its data register. `raised_status` is the status register's DRQ bit
(masked with `02h`); it remains clear on the stock implementation.

## Local correction and verification

The two-line proposed correction mirrors the internal DRQ signal into the
status register: set `stat_DataRequest_c` in `raiseDrq()` and clear it in
`lowerDrq()`. The patch is kept at
[`patches/virtualkaypro-wd1793-drq-status.patch`](patches/virtualkaypro-wd1793-drq-status.patch).

With the corrected class taking precedence over the JAR, the controller check
reports:

```json
{"signal_raised":true,"raised_status":2,"consumed_status":0}
```

The original status mismatch was reproduced against the installed stock JAR;
the patch was dry-run checked against the exact `WD1793.java` source from the
local `vkaypro.tgz` archive. The local qualification harness also checks both
the stock and corrected classpaths and runs the Kaypro guest disk-write
acceptance. It leaves the installed JAR and source archive unchanged. The
source file used for the patch is pinned by SHA-256
`acbf068a77f638c6893348d25240114d4b3d0b74d98aadd95a081ffa0a4958c6`.

The patch is diagnostic and qualification material; BetterCP/M does not ship
VirtualKaypro, its ROMs, or its source. The proposed change was emailed to the
emulator author with the repro disk sets and controller check on 2026-11-29.
The issue remains relevant to anyone who wants to test this Kaypro release in
the affected emulator. It is not a requirement for use on a Kaypro machine.
See the [Kaypro 1.3 release readiness record](../releases/KAYPRO-1.3-READINESS.md).
