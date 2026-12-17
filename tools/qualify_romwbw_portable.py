#!/usr/bin/env python3
"""Exercise shipped editors, codecs, search and native toolchain against host oracles."""
import argparse,hashlib,json,os,shutil,subprocess
from pathlib import Path
from romwbw_media import image
from test_romwbw_system import Terminal
from qualify_utilities_toolchain import probe_sources


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('image-dir','simulator','rom','output'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    shutil.copy2(src/'system.img',out/'system.img');shutil.copy2(src/'diskdefs',out/'diskdefs')
    body=(b'ABRACADABRA\r\n'*200)[:2304];seed=b'ALPHA\r\nBETA\r\n'
    files=[*probe_sources().items(),('EDIT.TXT',seed+b'\x1a'),('TED.TXT',seed+b'\x1a')]
    pairs=[('SQ','USQ','SQDATA','BQN'),('CR','UNCR','CRDATA','BZN'),('LZH','UNLZH','LZHDATA','BYN')]
    files += [(stem+'.BIN',body) for _,_,stem,_ in pairs]
    (out/'work.img').write_bytes(image(bytes(20480),b'\0',files))
    (out/'extract.img').write_bytes(image(bytes(20480),b'\0',[]))
    cmd=[str(a.simulator.resolve()),'--romwbw='+str(a.rom.resolve()),'--disk0='+str(out/'system.img'),
         '--disk1='+str(out/'work.img'),'--disk2='+str(out/'extract.img'),
         '--boot=2','--no-config','--escape=none','--strict-io','--max-instructions=12000000000']
    checks=[];t=Terminal(a.simulator.resolve(),out,command=cmd)
    try:
        t.prompt();t.send('CONFIG /LOGICAL=B /UNIT=3','B: binding updated.')
        t.send('CONFIG /LOGICAL=C /UNIT=4','C: binding updated.')
        for enc,dec,stem,ext in pairs:
            t.send(f'{enc} B:{stem}.BIN B:');t.send(f'{dec} B:{stem}.{ext} C:')
        checks.append('three shipped compressor/expander pairs return to CCP')
        t.type_command('ED B:EDIT.TXT');t.expect(r'\*')
        os.write(t.master,b'#A\r');t.expect(r'\*')
        os.write(t.master,b'BSALPHA\x1aGAMMA\x1a\r');t.expect(r'\*')
        # ED edits the B: file. WBOOT restores the invoking A: drive.
        os.write(t.master,b'E\r');t.prompt('A')
        t.send('SEARCH "GAMMA" B:EDIT.TXT','GAMMA')
        checks.append('ED reads, substitutes and saves; SEARCH finds the edited text')
        t.send('RSX LOAD ANSISCRN');t.send('RSX LOAD ANSI')
        t.type_command('TED B:TED.TXT');t.expect('TED>')
        t.type_command('SU /ALPHA/DELTA/');t.expect('TED>')
        t.type_command('W');t.expect(r'replace\? [(]Y/N[)] \[N\]:');os.write(t.master,b'Y');t.expect('TED>')
        t.type_command('EX');t.prompt();t.send('RSX UNLOAD ANSI');t.send('RSX UNLOAD ANSISCRN')
        checks.append('TED edits and saves through the shipped integrated ANSI personality')
        t.send('B:',drive='B')
        # Use A0 fallback so the toolchain runs in the B: source directory.
        for name in ('MAIN','PART'):t.send('ZSM4 '+name+'='+name,'Errors: 0',drive='B')
        t.send('LINK CHECK=MAIN,PART[A]',drive='B');t.send('CHECK','TOOLCHAIN OK',drive='B')
        assert b'MODULE OK' in t.data and b'TOOLCHAIN FAILED' not in t.data
        t.send('ZSM4 BAD=BAD','Errors: 1',drive='B')
        checks.append('shipped ZSM4 macros/includes/indexed code, LINK relocation and executable output; invalid source diagnosed')
    finally:t.close()
    def extract(disk,name):
        path=out/name
        subprocess.run(['cpmcp','-T','raw','-f','bettercpm-romwbw',str(out/disk),'0:'+name,str(path)],cwd=out,check=True)
        return path.read_bytes()
    for _,_,stem,_ in pairs:assert extract('extract.img',stem+'.BIN')==body,stem
    assert extract('work.img','EDIT.TXT').rstrip(b'\x1a')==b'GAMMA\r\nBETA\r\n'
    assert extract('work.img','TED.TXT').rstrip(b'\x1a')==b'DELTA\r\nBETA\r\n'
    checks.append('independent host extraction matches every codec byte and both editor results')
    (out/'result.json').write_text(json.dumps({'status':'PASS','checks':checks,
        'system_sha256':hashlib.sha256((src/'system.img').read_bytes()).hexdigest()},indent=2)+'\n')
    print('PASS:',out/'result.json')


if __name__=='__main__':main()
