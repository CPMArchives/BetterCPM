# BetterCP/M Banked 1.0 release notes

Development draft · cpmsim reference system

## CP/M 2.2 compatibility

### BDOS Function 13 (Reset Disk System)

On the reference system, a successful reset returns 00h in A and L.
Stock CP/M 2.2 returned FFh when the current user had a file whose name
began with a dollar sign on drive A. That included `$$$.SUB` and unrelated
files such as `$MARK.DAT`.

A replacement command processor that treats a zero result as proof that
no batch job is pending may skip a job. Check the intended queue file
directly. The supplied Banked SUBMIT uses drive B. Its next command ran
after a reset on all eight reference profiles.

See the [stock comparison and results](../engineering/2.0-STAGE-7.md#function-13-and-dollar-prefixed-files).
