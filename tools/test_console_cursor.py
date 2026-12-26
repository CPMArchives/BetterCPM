"""Exercise the actual CCP redraw, including literal underscores and input consumption."""
import re
from test_ccp import LISTING, cpu, call, symbol, install_bdos

# An EQU in protected history is absolute even when the test CCP relocates.
old_addr = int(re.search(r'^([0-9a-f]{4}) .*CCP_EDOLD +EQU',
                         LISTING.read_text(), re.M | re.I).group(1), 16)
# Function 182 indicates no NDR. Capture Function 2, clobber BC and HL.
provider = bytes.fromhex('79 fe b6 20 03 3e 01 c9 79 fe 02 20 10 2a 00 75 73 23 '
                         '22 00 75 01 00 00 21 00 00 af c9 af c9')
prompt = b'\rA0> '


def fixture(service, cmd=b'', pos=0, old=0):
    m = cpu()
    install_bdos(m, service)
    m.setword(0x7500, 0x7600)
    call(m, symbol('CCP_HINIT'))
    m.mem[old_addr] = old
    m.mem[symbol('CCP_COUNT')] = len(cmd)
    m.mem[symbol('CCP_EDCUR')] = pos
    start = symbol('CCP_DATA')
    m.mem[start:start+len(cmd)] = cmd
    return m


def draw(m, interactive=False):
    if not interactive:
        m.mem[symbol('CCP_EDGET')] = 0xc9
    call(m, symbol('CCP_EDDRAW'))
    return bytes(m.mem[0x7600:m.word(0x7500)])


for cmd, pos, old in [(b'', 0, 0), (b'A_B', 1, 3), (b'X_', 2, 5),
                      (b'', 0, 9), (b'_'*68, 64, 68)]:
    m = fixture(provider, cmd, pos, old)
    got = draw(m)
    expected = prompt + cmd + b' '*(1+max(0, old-len(cmd))) + prompt + cmd[:pos]
    assert got == expected, (got, expected)
    a = symbol('CCP_DATA')
    assert bytes(m.mem[a:a+len(cmd)]) == cmd

# Return one queued byte per direct input request. Leave the sentinel unread.
kbd = bytes.fromhex('79 fe 06 20 09 2a 02 75 7e 23 22 02 75 c9') + provider
for keys, output in [(b'A_B', b'A_B'), (b'AC\x13B', b'ABC'),
                     (b'ABC\x08', b'AB'), (b'ABC\x18Z', b'Z')]:
    m = fixture(kbd)
    m.setword(0x7502, 0x7300)
    m.mem[0x7300:0x7300+len(keys)+2] = keys + b'\r!'
    data = draw(m, True)
    assert data.startswith(prompt + b' ' + prompt), data
    assert data.endswith(prompt + output + b' \r\n'), data
    assert m.word(0x7502) == 0x7301 + len(keys)

# Model Function 178 by recording its marked character with bit 7 set.
rev = bytes.fromhex('79 fe b2 20 0c 7b b7 20 03 3e 01 c9 f6 80 5f 0e 02') + provider
for pos, shown in [(1, b'A\xdfB'), (3, b'A_B\xa0')]:
    got = draw(fixture(rev, b'A_B', pos))
    assert got == prompt + shown + b' ' + prompt + b'A_B'[:pos], got

print('PASS plain redraw, edit input and terminal cursor requests')
