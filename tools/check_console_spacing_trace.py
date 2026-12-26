"""Verify compact command boundaries on an unfiltered cpmsim PTY capture.

Use a fresh disposable System disk with no FRED.DAT or X_Y.DAT. Capture
from startup through an empty Return, DIR FRED.DAT, VER and DIR X_Y.DAT
in that order, then exit normally. Pass the trace filename and optionally
--banked for each Banked profile. Do not use a terminal-normalized log.
"""
import argparse
import re
from pathlib import Path


def verify(data, banked):
    prefix = b'A0 [ROOT]> ' if banked else b'A0> '
    editor = b'\r' + prefix + b' \r' + prefix
    if b'\r' + prefix + b'_ \r' + prefix in data:
        raise ValueError('Fallback cursor was printed')
    parts = data.split(editor)
    if len(parts) != 6:
        raise ValueError(f'Expected five complete empty-editor redraws, saw {len(parts)-1}')
    for command, segment in zip((b'', b'DIR FRED.DAT', b'VER', b'DIR X_Y.DAT'), parts[1:-1]):
        # Inspect the completed echo. Do not fold CR/LF or trim whitespace.
        end = b'\r' + prefix + command + b' \r\n'
        if segment.count(end) != 1:
            raise ValueError(f'Expected one completed echo of {command!r}')
        result = segment.partition(end)[2]
        if not result.endswith(prefix):
            raise ValueError(f'Missing prompt after {command!r}')
        report = result[:-len(prefix)]
        if not command:
            expected = b''
        elif command == b'VER':
            expected = (b'BetterCP/M Banked 1.2' if banked else b'BetterCP/M 1.4.2') + b'\r\n'
        elif banked:
            expected = rb'A0: NO FILE\r\n---- [0-9]+K FREE ----\r\n'
            if re.fullmatch(expected, report):
                continue
        else:
            expected = b'NO FILE\r\n'
        if report != expected:
            raise ValueError(f'Unexpected output after {command!r}: {report!r}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--banked', action='store_true')
    args = parser.parse_args()
    verify(args.trace.read_bytes(), args.banked)
    print('PASS four command boundaries and five complete editor prompts')
