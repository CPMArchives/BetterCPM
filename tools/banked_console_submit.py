"""SUBMIT command streams and diagnostic boot for the polling Banked trial."""
from pathlib import Path
import struct

import check_banked_console as console
from check_banked_calls import ROOT, assemble, check
from check_banked_files import equates, RECORD

DATA = ROOT/'docs/engineering/evidence/2.0-console-startup'
SOURCES = [Path(__file__).resolve(), DATA/'faults.mac', DATA/'badqueue.mac']
DEMO = {'RUN': 'hello $1\r\nbig\r\nwho',
        'STOP': 'NDR /LOAD B0:ABSENT.NDR\r\nPATH /DEFAULT\r\nHELLO'}
FAILURES = {'UNKNOWN': 'NOFILE', 'LARGE': 'XL', 'BADPATH': 'PATH /ADD B1:',
            'BADNAME': 'NDR LAB B1:', 'BREAK': 'KEYS'}


def files(work, args, case):
    scripts = DEMO.copy()
    if case == 'batch':
        scripts.update({name: command+'\r\nB0:EXIT' for name, command in FAILURES.items()})
        scripts['GOOD'] = 'PATH\r\nWHO'
        scripts['PARAM'] = 'HELLO $X\r\nB0:EXIT'
    # Each command file fits in one CP/M record. Use the caller's user
    # area for source files and user zero only for the active queue.
    result = []
    for i, (name, text) in enumerate(scripts.items()):
        data = text.encode('ascii')
        check(len(data) < RECORD, 'oversized batch source')
        result.append((19+i, name.ljust(8).encode()+b'SUB', 128+i, data.ljust(RECORD, b'\x1a'), 31))
    if case == 'batch':
        code, _ = assemble(work, args.assembler, 'badqueue', (DATA/'badqueue.mac').read_text(), 256)
        check(len(code) <= 512, 'queue probe size')
        result.append((28, b'BADQUEUECOM', 140, code.ljust(512, b'\0')))
    return result


def inject(work, args, linked, disk, sizes):
    """Install queue faults in a separate non-exported kernel before sealing."""
    ub = linked[4]
    params = equates(**{k: ub[k] for k in ('UB_READ', 'UB_CLOSE', 'UB_BAD', 'UB_PENDING', 'UB_PENDCH')})
    code, labels = assemble(work, args.assembler, 'queuefault', params+(DATA/'faults.mac').read_text(), 0x48a0)
    check(0x4600+sizes['files'] <= 0x48a0, 'fault hook overlaps adapter')
    console.commands.put(disk, 0x48a0, code, 0x4900)
    for number, name in ((16, 'CLOSE'), (20, 'READ')):
        offset = ub['UB_TABLE']+2*number-RECORD
        check(struct.unpack_from('<H', disk, offset)[0] == ub['UB_'+name], 'BDOS vector moved')
        struct.pack_into('<H', disk, offset, labels[name])


def exercise(send, case, path, ioerr, checkpoint):
    """Compare complete replies including every submitted command echo."""
    prompt = console.prompt()
    prefix = '\r\nB31> '
    success = (prefix+'HELLO DEMO.TXT\r\nHello DEMO.TXT\r\n'+
               prefix+'BIG\r\n62 KiB COM passed\r\n'+prefix+'WHO\r\nFrom B1, user 31\r\n')

    def line(command, reply):
        send(command.encode()+b'\r', b' \r\n'+reply.encode()+prompt)
        checkpoint(command)

    if case == 'faults':
        for marker in ('R', 'C', 'KHELLO DEMO.TXT\r\n'):
            line('submit run demo.txt', prefix+marker)
        line('path b1: b0:', 'PATH: B1: | B0:\r\n')
    else:
        line('submit stop', prefix+'NDR /LOAD B0:ABSENT.NDR\r\n'+ioerr+'\r\n')
        line('path', path+'\r\n')
        for script, reply in (('UNKNOWN', '\n?'), ('LARGE', '\r\nFILE WILL NOT FIT\r\n'),
                              ('BADPATH', 'Duplicate PATH entry.\r\n'),
                              ('BADNAME', 'Name exists. Delete it before reassignment.\r\n')):
            line('submit '+script.lower(), prefix+FAILURES[script]+'\r\n'+reply)
        line('submit good', prefix+'PATH\r\n'+path+'\r\n'+prefix+'WHO\r\nFrom B1, user 31\r\n')
        line('submit param', '\r\nError On Line 001 Parameter Error')
        for command in ('badqueue', 'badqueue long'):
            line(command, 'Queue seeded\r\n'+prefix)
        # Wait for actual cooked input to avoid a race with the CCP's
        # earlier pending-key test. EXIT must never run after Ctrl-C.
        send(b'submit break\r', b' \r\n\r\nB31> KEYS\r\nPress a key (cooked): ')
        send(b'\x03', prompt)
        checkpoint('cooked Ctrl-C')
        line('path', path+'\r\n')
    line('submit run demo.txt', success)
