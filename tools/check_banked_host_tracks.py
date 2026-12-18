#!/usr/bin/env python3
"""Measure cpmcp behavior on disposable raw images, independently of cpmsim."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from check_banked_stage7_capacity import seed, verify, digest, check


def geometry(work, tracks):
    (work/'diskdefs').write_text(f"""diskdef ibm-3740
  seclen 128
  tracks {tracks}
  sectrk 26
  blocksize 1024
  maxdir 64
  skew 6
  boottrk 2
  os 2.2
end
""")


def transfer(work, image, src, dst):
    return subprocess.run(['cpmcp', '-T', 'raw', '-f', 'ibm-3740', image, src, dst],
                          cwd=work, capture_output=True)


def extract(work, image, tracks, name, expected):
    geometry(work, tracks)
    out = work/'out'
    out.unlink(missing_ok=True)
    result = transfer(work, image, '0:'+name, out)
    data = out.read_bytes() if out.exists() else b''
    return dict(status=result.returncode, bytes=len(data), matches=data == expected,
                prefix=expected.startswith(data), stderr=result.stderr.decode().strip())


def explicit(work, image, files, raw, cylinders, heads):
    # Scope both configuration files to this diagnostic's child processes.
    geometry(work, 77)
    definitions = work/'diskdefs'
    definitions.write_text(definitions.read_text().replace('\nend\n', '\n  libdsk:format bcpm3740\nend\n'))
    (work/'.libdskrc').write_text(f"""[bcpm3740]
description=IBM 3740 geometry control
sides=alt
cylinders={cylinders}
heads={heads}
sectors=26
secbase=1
secsize=128
""")
    def copy(disk, src, dst):
        return subprocess.run(['cpmcp', '-T', 'raw', '-f', 'ibm-3740', disk, src, dst],
                              cwd=work, env=dict(os.environ, HOME=str(work)), capture_output=True)

    out = work/'control.out'
    out.unlink(missing_ok=True)
    read = copy(image, '0:B228.DAT', out)
    data = out.read_bytes() if out.exists() else b''
    check(image.read_bytes() == raw, 'read changed reference')
    result = dict(status=read.returncode, bytes=len(data), matches=data == files['B228.DAT'],
                  stderr=read.stderr.decode().strip())
    if (cylinders, heads) == (77, 1):
        built = work/'explicit.dsk'
        built.write_bytes(b'\xe5'*len(raw))
        for name, content in files.items():
            (work/'input').write_bytes(content)
            status = copy(built, 'input', '0:'+name)
            check(status.returncode == 0, status.stderr)
        actual = built.read_bytes()
        verify(actual, True, files)
        check(actual == raw and result['matches'] and read.returncode == 0, 'explicit geometry mismatch')
        result.update(rebuilt=digest(actual), files=len(files))
    return result


def run(work):
    files = {'SPARE.DAT': b'S'*1024}
    for j in range(0, 240, 12):
        files[f'B{j:03}.DAT'] = b''.join(bytes([i])*1024 for i in range(j, j+12))
    raw = seed(True, files)
    verify(raw, True, files)
    image = work/'reference.dsk'
    image.write_bytes(raw)
    reads = {n: extract(work, image, n, 'B228.DAT', files['B228.DAT']) for n in (77, 78)}
    check(image.read_bytes() == raw, 'extraction changed image')
    # Never write using the deliberately overstated diagnostic geometry.
    geometry(work, 77)
    created = work/'created.dsk'
    created.write_bytes(b'\xe5'*len(raw))
    statuses = []
    for name, data in files.items():
        (work/'input').write_bytes(data)
        statuses.append(transfer(work, created, 'input', '0:'+name).returncode)
    actual = created.read_bytes()
    check(len(actual) == len(raw), 'unexpected image length')
    differences = [i for i, pair in enumerate(zip(raw, actual)) if pair[0] != pair[1]]
    sweep = {}
    for tracks in range(72, 81):
        # One ordinary eight-record file in the last whole allocation block.
        last = (tracks-2)*26//8-1
        sample = bytearray(b'\xe5'*(tracks*3328))
        sample[6656:6688] = b'\0LAST    DAT'+bytes([0, 0, 0, 8, last])+bytes(15)
        skew = [6*i % 26+offset for offset in (0, 1) for i in range(13)]
        for record in range(8):
            track, index = divmod(last*8+record, 26)
            start = ((track+2)*26+skew[index])*128
            sample[start:start+128] = bytes([record])*128
        test = work/'last.dsk'
        test.write_bytes(sample)
        expected = b''.join(bytes([i])*128 for i in range(8))
        sweep[tracks] = extract(work, test, tracks, 'LAST.DAT', expected)
    controls = {f'{c}x{h}': explicit(work, image, files, raw, c, h) for c, h in [(38, 2), (77, 1)]}
    return dict(geometry_controls=controls, cpmcp=digest(Path(shutil.which('cpmcp')).read_bytes()), reference=digest(raw),
                final_file_bytes=len(files['B228.DAT']), extraction=reads, last_block=sweep,
                creation=dict(statuses=statuses, sha256=digest(actual), different_bytes=len(differences),
                              tracks=sorted({i//3328 for i in differences})))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(Path(tmp)), indent=2, sort_keys=True))
