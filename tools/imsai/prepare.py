#!/usr/bin/env python3
"""Export and build the pinned serial-only, Z80-only IMSAI simulator."""
import argparse, hashlib, json, os, platform, shutil, subprocess, tarfile
from pathlib import Path
REVISION = '91fd28eb04e675c2127df88ed3f40675e15282e2'
HERE = Path(__file__).resolve().parent

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def replace_once(text, old, new):
    if text.count(old) != 1: raise ValueError('Pinned source mismatch: '+old)
    return text.replace(old,new)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    inputs=p.add_mutually_exclusive_group()
    inputs.add_argument('--source',type=Path,help='exact pinned Git checkout')
    inputs.add_argument('--archive',type=Path,help='verified offline source archive; bundled archive is the default')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); out=a.output.resolve()
    if out.exists(): p.error('output must be a fresh directory')
    out.mkdir(parents=True)
    revision=REVISION
    if a.source:
        source=a.source.resolve()
        revision=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
        if revision != REVISION: p.error('source HEAD must be '+REVISION)
        archive=subprocess.Popen(['git','-C',str(source),'archive',REVISION],stdout=subprocess.PIPE)
        result=subprocess.run(['tar','-xf','-','-C',str(out)],stdin=archive.stdout)
        archive.stdout.close()
        if archive.wait() or result.returncode: raise RuntimeError('source export failed')
    else:
        root=HERE.parents[1]
        manifest=json.loads((root/'third_party/z80pack/imsai-offline.json').read_text())
        archive=a.archive or root/'third_party/z80pack/imsai-offline.tar.gz'
        if manifest['revision']!=REVISION or sha(archive)!=manifest['sha256']:p.error('offline source identity differs')
        with tarfile.open(archive,'r:gz') as source:
            for member in source:
                name=Path(member.name)
                if name.is_absolute() or '..' in name.parts or not (member.isfile() or member.isdir()):p.error('unsafe source member: '+member.name)
            source.extractall(out)
        for name,wanted in manifest['files_sha256'].items():
            if sha(out/name)!=wanted:raise ValueError('offline member differs: '+name)
    original={str(f.relative_to(out)):sha(f) for folder in ['imsaisim','iodevices','z80core'] for f in (out/folder).rglob('*') if f.is_file()}
    header=out/'imsaisim/srcsim/sim.h'; text=header.read_text()
    text=replace_once(text,'#define DEF_CPU I8080','#define EXCLUDE_I8080\n#define DEF_CPU Z80')
    for macro in ['HAS_DAZZLER','HAS_NETSERVER','HAS_APU']:
        text=replace_once(text,'#define '+macro, '#undef '+macro)
    header.write_text(text)
    io=out/'imsaisim/srcsim/simio.c'
    io.write_text(replace_once(io.read_text(),'init_unix_server_socket(&ucons[0], "imsaisim.sio2");','ucons[0].ss = -1; ucons[0].ssc = 0; /* serial-only: no auxiliary listener */'))
    shutil.copy2(HERE/'absent-video.c',out/'imsaisim/srcsim/absent-video.c')
    command=['make','-C','imsaisim/srcsim','-j4','FRONTPANEL=NO','INFOPANEL=NO','PLAT_LDLIBS=','PLAT_LDFLAGS=','PLAT_INCS=','CIV_LIB=','CIV_LDLIBS=',
      'IO_SRCS=absent-video.c diskmanager.c imsai-fif.c imsai-sio2.c imsai-hal.c unix_terminal.c unix_network.c generic-at-modem.c libtelnet.c rtc80.c simbdos.c']
    env=os.environ.copy();env['LC_ALL']='C'
    with (out/'build.log').open('w') as log: subprocess.run(command,cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    protected=['imsaisim/srcsim/simmem.c','imsaisim/srcsim/simmem.h','iodevices/imsai-fif.c','iodevices/imsai-sio2.c','iodevices/imsai-hal.c','imsaisim/roms/mpu-a-rom.hex','imsaisim/roms/mpu-b-rom.hex','imsaisim/disks/library/cpm22.dsk']
    protected=[n for n in protected if n!='imsaisim/disks/library/cpm22.dsk' or (out/n).is_file()]
    for name in protected:
        if sha(out/name)!=original[name]: raise RuntimeError('Protected source changed: '+name)
    changed={n:{'upstream':original[n],'prepared':sha(out/n)} for n in original if sha(out/n)!=original[n]}
    receipt={'revision':revision,'command':command,'host':platform.platform(),'compiler':subprocess.check_output(['cc','--version'],text=True),'make':subprocess.check_output(['make','--version'],text=True),'changes':changed,'protected':{n:sha(out/n) for n in protected},'shim_sha256':sha(HERE/'absent-video.c'),'preparer_sha256':sha(Path(__file__)),'binary_sha256':sha(out/'imsaisim/imsaisim'),'build_log_sha256':sha(out/'build.log')}
    (out/'build-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(out/'imsaisim/imsaisim')
if __name__=='__main__': main()
