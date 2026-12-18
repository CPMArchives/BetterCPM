# REM and ECHO in the default CCP

Standard 1.5 and Banked 1.0 development · 18 December 2026

## REM for script comments

In the default CCP, use `REM` on its own line in a SUBMIT file.

```text
REM Define %TEXT% before the first search
VAR TEXT=*.TXT
REM An undefined %NAME% or a lone 100% is safe here
ECHO Searching for %TEXT%
```

The example uses system variables. REM itself works with variables on or
off. The CCP recognises the literal word before variable expansion and
named-directory processing. It resumes the command loop without printing
anything or cancelling the script. The usual display of submitted commands
still applies. SUBMIT processes its own parameters before the CCP sees them.

Bare `REM`, mixed case and leading spaces are accepted. Follow the word with
a space or end the command there. `REMARK`, `REM.COM` and `:REM` retain normal
command lookup. Write REM directly so the CCP can skip expansion.

At the interactive prompt, multiple-command processing checks quotes and
splits the line first when enabled. In `REM note;ECHO Ready`, ECHO still
runs. A submitted record or a single-command prompt treats the rest of
that line as the comment, including any semicolons.

## ECHO for console output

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

### ECHO command rules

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

## Implementation

REM, ECHO and VAR share the whole-word matcher. REM tests the original
command, ECHO tests the expanded command and VAR uses the folded command.
Sharing the matcher reduced the assembled cpmsim CCP by five bytes in
each edition compared with the ECHO-only change. REM needs no workspace.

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
with a BDOS output fixture. It checks silent REM dispatch with variables
enabled and disabled, exact text and line endings, command
boundaries, a 127-byte line, and the argument passed to each monitor
handler. The monitor test uses stand-ins so GO and JUMP cannot transfer
control to arbitrary addresses. The real monitor and parser cases remain
in [test_ccp.py](../../tools/test_ccp.py).

## Banked cpmsim integration

The [variable tests](../../tools/check_banked_variables.py) exercise ECHO
during cold startup, after an NDR load, with a variable in command position
and with multiple commands on BASIC and ANSI. The default Stage 6 CCP
occupies 8,694 bytes in its 8,704-byte slot. The CRC uses another two
bytes, leaving 8 bytes. The application still has 63,488 bytes.

| Default Stage 6 command source | Availability |
| --- | --- |
| CCP | VAR, [ALIAS](2.0-STAGE-6.md#command-aliases-in-the-default-banked-ccp), REM and ECHO |
| CCP monitor | GET, JUMP, PEEK (P), POKE, SAVE and GO dispatch to the shared handlers |
| CPX | PROMPT |
| B0 transient | DIR.COM |
| Standard RCP commands absent from this disk | ERA, TYPE, REN, USER, CLS, VER, COPY and MOVE |

The low-memory monitor handlers inherit the Standard CPU address view.
The Banked CCP executes in Bank 0. Before claiming monitor parity, verify
the application bank and the common area on both splits for each memory
operation and the complete entry and return paths for GO and JUMP.
The command names alone do not establish that guarantee. Use ordinary
COM launch for Banked application tests. Earlier isolated COPY and MOVE
trials do not put these programs on the Stage 6 disk.
