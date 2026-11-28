#!/usr/bin/env python3
"""Native package syntax, C/D protection, and failed-export cleanup."""
import argparse, hashlib, json, shutil, subprocess
from pathlib import Path
from romwbw_media import image
from test_romwbw_system import Terminal


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('image-dir','simulator','rom','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    source=out/'source.img';shutil.copy2(src/'system.img',source)
    shutil.copy2(src/'diskdefs',out/'diskdefs')
    full=out/'full.img';fill=bytes(2044*4096)
    full.write_bytes(image(bytes(20480),b'\0',[('FILL.DAT',fill)]))
    occupied=out/'occupied.img'
    occupied.write_bytes(image(bytes(20480),b'\0',[('KEEP.TXT',b'Keep this file.\r\n')]))
    original=occupied.read_bytes();source_before=source.read_bytes()
    sim=a.simulator.resolve();rom=a.rom.resolve();checks=[]
    cmd=[str(sim),'--romwbw='+str(rom),'--disk0='+str(source),
         '--disk1='+str(full),'--disk2='+str(occupied),'--boot=2',
         '--no-config','--strict-io','--max-instructions=10000000000']
    t=Terminal(sim,out,command=cmd)
    try:
        t.prompt()
        for tail in ('',' B: EXTRA',' A: B: EXTRA',' A: BAD?.SYS',
                     ' A: TOOLONG99.SYS',' A: .SYS',' A: X.',
                     ' SYSTEM.SYS A:',' E:'):
            t.send('SYSGEN'+tail,'User 0; empty hd512 B:/C:/D: target.')
            checks.append('syntax rejected: SYSGEN'+tail)
        t.send('CONFIG /LOGICAL=B /UNIT=3','B: binding updated.')
        t.send('CONFIG /LOGICAL=C /UNIT=4','C: binding updated.')
        t.send('SYSGEN A: C:','SYSGEN refused: destination C: is not empty.')
        t.send('CONFIG /LOGICAL=C /UNBIND','C: binding updated.')
        t.send('CONFIG /LOGICAL=D /UNIT=4','D: binding updated.')
        t.send('SYSGEN D:','SYSGEN refused: destination D: is not empty.')
        checks.append('C and D clone syntax protects nonempty targets')
        t.type_command('SYSGEN A: B:FULL')
        t.expect('SYSGEN export refused/failed',timeout=180);t.prompt()
        t.send('HELLO','ROMWBW TRANSIENT PASS')
    finally:t.close()
    assert occupied.read_bytes()==original,'C/D refusal changed target'
    assert source.read_bytes()==source_before,'failed export changed source'
    def cp(name,destination):
        return subprocess.run(['cpmcp','-T','raw','-f','bettercpm-romwbw',
            str(full),'0:'+name,str(destination)],cwd=out,capture_output=True)
    assert cp('FILL.DAT',out/'FILL.DAT').returncode==0
    assert (out/'FILL.DAT').read_bytes()==fill,'full-disk data changed'
    cp('FULL.SYS',out/'unexpected.sys')
    assert not (out/'unexpected.sys').exists(),'partial export survived failure'
    directory=full.read_bytes()[131072:147456]
    entries=[directory[i:i+32] for i in range(0,len(directory),32)]
    assert not any(e[0]==0 and e[1:12]==b'FULL    SYS' for e in entries)
    assert any(e[0]==229 and e[1:12]==b'FULL    SYS' for e in entries)
    checks+=['disk-full export fails and deletes only its newly created package',
             'omitted package extension defaults to SYS',
             'preexisting full-disk data and source unchanged; transient still runs']
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    (out/'result.json').write_text(json.dumps({'status':'PASS','checks':checks,
        'source_image_sha256':sha(src/'system.img'),'rom_sha256':sha(rom),
        'simulator_sha256':sha(sim)},indent=2)+'\n')
    print('PASS:',out/'result.json')


if __name__=='__main__':main()
