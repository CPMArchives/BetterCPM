#!/usr/bin/env python3
"""Keep a separate writable B disk per MMU split, with one writer at a time."""
import fcntl
from pathlib import Path
import shutil
import subprocess
import sys

SIM = '@SIMULATOR@'


def main():
    split = sys.argv[1] if len(sys.argv) > 1 else '8000'
    if len(sys.argv) > 2 or split not in ('8000', 'C000'):
        sys.exit('Choose 8000 or C000')
    source = Path(__file__).resolve().parent/split
    session = source/'session'
    disks = session/'disks'
    disks.mkdir(parents=True, exist_ok=True)
    with (session/'console.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit('This disk is already running.')
        drive = disks/'driveb.dsk'
        if not drive.exists():
            temp = disks/'driveb.tmp'
            shutil.copyfile(source/'driveb.dsk', temp)
            temp.rename(drive)
        shutil.copyfile(source/'drivea.dsk', disks/'drivea.dsk')
        print('Keeping changes on', drive, flush=True)
        return subprocess.call([SIM, '-z', '-m', '00', '-d', 'disks'], cwd=session,
                               pass_fds=(lock.fileno(),))


if __name__ == '__main__':
    sys.exit(main())
