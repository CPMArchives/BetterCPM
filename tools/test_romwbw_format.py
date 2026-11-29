#!/usr/bin/env python3
"""Format private B/C/D disks, verify write bounds, then install and cold boot."""
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
from romwbw_media import image, SIZE
from test_romwbw_system import Terminal


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('image-dir','simulator','rom','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    source=out/'source.img';shutil.copy2(src/'system.img',source)
    shutil.copy2(src/'diskdefs',out/'diskdefs')
    targets=[out/(d+'.img') for d in 'BCD']
    for disk in targets:
        raw=bytearray(image(bytes(20480),b'\0',[('KEEP.TXT',b'Existing user-zero file.\r\n')]))
        raw[:131072]=bytes((i*7+3)&255 for i in range(131072))
        disk.write_bytes(raw)
        keep=out/'keep.txt';keep.write_bytes(b'Existing user-seven file.\r\n')
        subprocess.run(['cpmcp','-T','raw','-f','bettercpm-romwbw',str(disk),str(keep),'7:KEEP.TXT'],cwd=out,check=True)
    sim=a.simulator.resolve();rom=a.rom.resolve();checks=[]
    def start(name,boot='2',fault=False):
        folder=out/name;folder.mkdir()
        cmd=[str(sim),'--romwbw='+str(rom),'--disk0='+str(source),
             *['--disk'+str(i+1)+'='+str(d) for i,d in enumerate(targets)],
             '--boot='+boot,'--no-config','--strict-io','--max-instructions=40000000000']
        if fault:
            code='import resource,signal,os,sys; signal.signal(signal.SIGXFSZ,signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE,(65536,65536)); os.execv(sys.argv[1],sys.argv[1:])'
            cmd=[sys.executable,'-c',code,*cmd]
        return Terminal(sim,folder,command=cmd)
    before=[d.read_bytes() for d in targets];source_before=source.read_bytes()
    t=start('refusals')
    try:
        t.prompt()
        for tail in ('',' A:',' E:',' B',' B: /Y',' B: EXTRA'):
            t.send('FORMAT'+tail,'A: protected.')
        t.send('FORMAT B:','FORMAT failed; no verified empty disk.')
        t.send('CONFIG /LOGICAL=B /UNIT=3','B: binding updated.')
        for reply in (b'N\r',b'C:\r',b'B:EXTRA\r'):
            t.type_command('FORMAT B:');t.expect('Type that drive and colon to confirm:')
            os.write(t.master,reply);t.expect('FORMAT cancelled; disk unchanged.');t.prompt()
    finally:t.close()
    assert [d.read_bytes() for d in targets]==before
    assert source.read_bytes()==source_before
    checks+=['six invalid/protected command forms refused without writes',
             'unbound target refused without writes','three nonmatching confirmations cancel without writes']
    t=start('initialize')
    try:
        t.prompt()
        for i,drive in enumerate('BCD'):
            t.send(f'CONFIG /LOGICAL={drive} /UNIT={i+3}',drive+': binding updated.')
            t.type_command('FORMAT '+drive+':');t.expect('Type that drive and colon to confirm:')
            os.write(t.master,(drive+':\r').encode());t.expect('ROMWBW FORMAT PASS');t.prompt()
            expected=bytearray(before[i]);expected[1024:1536]=bytes(512);expected[131072:147456]=b'\xe5'*16384
            assert targets[i].read_bytes()==bytes(expected),drive+' format changed bytes outside directory/boot metadata'
            checks.append(drive+': all user entries cleared, boot invalidated, every other byte preserved')
        t.send('PIP B:CHECK.TXT=A:README.TXT')
        t.send('DIR B:CHECK.TXT','CHECK')
        t.send('RSX LIST','TPA available: 56K')
        t.type_command('FORMAT B:');t.expect('Type that drive and colon to confirm:')
        os.write(t.master,b'B:\r');t.expect('ROMWBW FORMAT PASS');t.prompt()
        t.type_command('SYSGEN B:');t.expect('ROMWBW SYSGEN INSTALL PASS',timeout=1200);t.prompt()
        checks+=['BDOS can allocate a file immediately after formatting',
                 'formatting preserves 56 KiB unloaded TPA','SYSGEN installs onto the natively formatted target']
    finally:t.close()
    assert source.read_bytes()==source_before
    t=start('installed-boot',boot='3')
    try:
        t.prompt();t.send('HELLO','ROMWBW TRANSIENT PASS')
        t.send('DIR FORMAT.COM','FORMAT');t.send('CONFIG /SHOW','B: unbound')
    finally:t.close()
    checks.append('formatted-and-installed disk cold-boots with FORMAT.COM installed')
    # Force an actual host EFBIG on directory writes; metadata is below the limit.
    targets[0].write_bytes(before[0]);t=start('write-failure',fault=True)
    try:
        t.prompt();t.send('CONFIG /LOGICAL=B /UNIT=3','B: binding updated.')
        t.type_command('FORMAT B:');t.expect('Type that drive and colon to confirm:')
        os.write(t.master,b'B:\r');t.expect('FORMAT failed; no verified empty disk.',timeout=60);t.prompt()
        assert b'ROMWBW FORMAT PASS' not in t.data
        t.send('HELLO','ROMWBW TRANSIENT PASS')
    finally:t.close()
    failed=targets[0].read_bytes();assert len(failed)==SIZE
    assert failed[131072:]==before[0][131072:]
    assert failed[1024:1536]==bytes(512)
    checks.append('directory write failure propagates without success; target remains nonbootable and files intact')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    (out/'result.json').write_text(json.dumps({'status':'PASS','checks':checks,
        'source_image_sha256':sha(src/'system.img'),'rom_sha256':sha(rom),
        'simulator_sha256':sha(sim)},indent=2)+'\n')
    print('PASS:',out/'result.json')


if __name__=='__main__':main()
