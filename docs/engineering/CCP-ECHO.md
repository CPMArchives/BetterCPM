# ECHO in the default CCP

Standard 1.5 and Banked 1.0 development · 18 December 2026

`ECHO` writes a line through the normal BDOS console output path. Bare
`ECHO` writes one blank line. It is available before CPX dispatch, including
in startup and SUBMIT commands. It requires no RCP.CPX, RSX or ECHO.COM.
The separately installed Mini shell has its own command set. The ECHO.RSX
test service is unrelated.

With system variables enabled, try the following commands.

```text
VAR TEXT=B[-]:*.TXT
ECHO %TEXT%
ECHO Files matching %TEXT% cost $5
ECHO
```

The first ECHO displays `B[-]:*.TXT`. The second displays
`Files matching B[-]:*.TXT cost $5`. The last prints an empty line.
Standard users can enable variables with CONFIG and a cold boot. The
released Standard 1.4 CCP predates this command.

## Command rules

- Match the whole word without regard to case. Consume one separating
  space and print the remaining bytes, including extra spaces and dollar
  signs, then CR/LF. ON and OFF print as text.
- Normal command acquisition, multiple-command splitting when enabled,
  and one-pass variable expansion still apply. An expansion error follows
  the usual error path. With variables disabled, percent signs are literal.
- Print before named-directory rewriting and command folding. For example,
  `ECHO Lab:Notes.Txt` prints the original spelling even if LAB is defined.
  SUBMIT may already have folded its own input before the CCP reads it.
- Explicit transient prefixes and qualified filenames retain normal lookup.
  `ECHOX` and `ECHO.COM` do not invoke this built-in.

## Verification

Run these commands from the repository root with z80asm installed.

```sh
python3 -B tools/build_ccp.py
python3 -B tools/test_ccp_echo.py
python3 -B tools/test_ccp.py
python3 -B tools/test_var.py
python3 -B tools/test_mcl.py
```

The [focused test](../../tools/test_ccp_echo.py) runs relocated CCP code
with a BDOS output fixture. It checks exact text and line endings, command
boundaries, a 127-byte line, and the argument passed to each monitor
handler. The monitor test uses stand-ins so GO and JUMP cannot transfer
control to arbitrary addresses. The real monitor and parser cases remain
in [test_ccp.py](../../tools/test_ccp.py).

The checked Standard cpmsim CCP occupies 6,621 of its 6,656 disk bytes.
The build keeps the existing carrier format and uses a table for monitor
dispatch. VAR and ECHO share the editor's counted output routine. The
default unloaded application limit remains 57,344 bytes. Enabling VAR
and multiple commands has the usual separate session storage cost.
