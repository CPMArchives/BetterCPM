# BIOS recoverable-error retry (0392)

2026-09-08. The Model 4 common physical read/write engine now makes at most
three attempts. Recoverable status errors and bounded timeouts cause a force
interrupt, invalidate the remembered head position, and repeat seek/transfer.
A returned write-protect status ends immediately. Persistent errors return the
last nonzero result; exhausted timeouts retain the existing status 1 convention.
Track formatting is not repeated by this wrapper. Other platform adapters are
not changed by this Model 4 repair.

Write inversion is done once before the attempts and reversed on every final
exit. Read normalization remains on successful physical reads only. This avoids
alternating write polarity on retries and leaves the submitted write buffer
unchanged on return.

Resident disk code grows 33 bytes (927 to 960). Extensions and disk code move
33 bytes down into previously unused space following BDOS. Protected boundaries
and the 54,273-byte TPA are unchanged. No bank switching or history reduction.

`tools/test_bios_retry.py` executes the assembled retry/inversion instructions
with controlled single-attempt outcomes. Its 112 cases cover transient CRC,
lost-data and record-not-found outcomes, persistent errors, timeout results,
write protection, 128–1024-byte sectors, inverted writes and stack/status
preservation. DC_TRY and force-interrupt completion are substituted, so these
are deterministic policy tests, not physical controller timing validation or a
rerun of the original operator-injected conformance case. Existing real-emulator
boot and BIOS/BDOS regression tests remain separate checks.

## cpmsim

The Standard 1.x [cpmsim disk adapter](../../src/platform/z80pack/disk.mac)
at `f1124979` implements the current 0392 minimum of ten retries after
the initial attempt. The earlier Model 4 three-attempt result above
does not establish that minimum. Other platforms need separate checks.

At runtime Z_TRANSFER reissues port 13 only for seek (04h), read (05h)
and write (06h) failures. It returns success or any other status
immediately. The last result survives exhaustion. BC is saved and the
command stays in C while B counts down. Drive, track, geometry and DMA
remain set on the synchronous controller. A failed physical write retries
the same staged sector without another preread. Bootstrap reads use a
separate path.

The controller also reports 06h for a read-only image. The adapter cannot
distinguish that case from a transient write failure. Keep the mounted image
stable during I/O because cpmsim resolves the backing file per command.
A failed host write can be partial. Neither retry nor Ignore guarantees
atomicity or rollback.

Each paired image build runs [1,152 port sequences](../../tools/test_z80pack_retry.py)
through the assembled RAM and relocated ROM code. These check the command,
setup ports, final status and flags, preserved registers and stack. The
[emulator results](CPMSIM-ROM-RETURNING-1.x.md#controller-retries-and-bad-sector-recovery)
cover recovery, exhaustion and the BDOS operator choices.
