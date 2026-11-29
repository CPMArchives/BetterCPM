#!/usr/bin/env python3
"""Verify archive contents, launch from a spaced path, persist and export."""
import argparse, hashlib, json, os, subprocess, zipfile
from pathlib import Path
from romwbw_system_package import validate
from test_romwbw_system import Terminal


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--package-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();package=a.package_dir.resolve();out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    ledger=json.loads((package/'PACKAGE.json').read_text());checks=[]
    for record in ledger['archives']:
        data=(package/record['name']).read_bytes()
        assert len(data)==record['bytes'] and hashlib.sha256(data).hexdigest()==record['sha256']
    bundle=out/'Unpacked kit';bundle.mkdir()
    path=package/ledger['archives'][0]['name']
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        for entry in z.infolist():
            assert not Path(entry.filename).is_absolute() and '..' not in Path(entry.filename).parts
        z.extractall(bundle)
        roots=list(bundle.iterdir());assert len(roots)==1;root=roots[0]
        for name in ('Run-RomWBW.command','Host/romwbw_emu'):
            mode=z.getinfo(root.name+'/'+name).external_attr>>16
            assert mode&0o111==0o111
            (root/name).chmod(mode&0o777)
    for name,record in ledger['members'].items():
        data=(root/name).read_bytes()
        assert len(data)==record['bytes'] and hashlib.sha256(data).hexdigest()==record['sha256'],name
    source_zip=root/'Source'/ledger['archives'][1]['name']
    with zipfile.ZipFile(source_zip) as z:
        manifest=json.loads(z.read('SOURCE-FILES.json'))
        for name,wanted in manifest.items():assert hashlib.sha256(z.read(name)).hexdigest()==wanted,name
        assert 'RomWBW-3.5.1-source.tar.gz' in z.namelist()
        assert 'Host/romwbw_emu/src/emu_hbios.asm' in z.namelist()
        assert 'Host/romwbw_emu/roms/build_emu_rom.sh' in z.namelist()
    checks+=['both archive hashes and every unpacked member match ledger',
             'source manifest and complete ROM/emulator source companions present',
             'launcher and emulator ZIP executable permissions retained']
    elsewhere=out/'Different working directory';elsewhere.mkdir()
    simulator=root/'Host/romwbw_emu';command=[str(root/'Run-RomWBW.command'),'--max-instructions=10000000000']
    def start(name):
        work=out/name;work.mkdir();return Terminal(simulator,work,command=command,cwd=elsewhere)
    t=start('first-launch')
    try:
        t.prompt();t.send('HELLO','ROMWBW TRANSIENT PASS')
        t.send('RSX LIST','TPA available: 56K')
        t.send('CONFIG /LOGICAL=B /UNIT=3 /SAVE','Block configuration saved and verified.')
        t.type_command('FORMAT B:');t.expect('Type that drive and colon to confirm:')
        os.write(t.master,b'B:\r');t.expect('ROMWBW FORMAT PASS');t.prompt()
        t.type_command('SYSGEN A: B:TEST.SYS');t.expect('ROMWBW SYSGEN EXPORT PASS',timeout=180);t.prompt()
    finally:t.close()
    checks.append('unpacked launcher boots from an unrelated directory with spaces; FORMAT and export pass')
    t=start('second-launch')
    try:
        t.prompt();t.send('CONFIG /SHOW','B: HBIOS unit 3')
        t.send('DIR B:TEST.SYS','TEST');t.send('HELLO','ROMWBW TRANSIENT PASS')
    finally:t.close()
    subprocess.run(['cpmcp','-T','raw','-f','bettercpm-romwbw',str(root/'Media/B.img'),
                    '0:TEST.SYS',str(out/'TEST.SYS')],cwd=root,check=True)
    candidate=json.loads((root/'candidate.json').read_text())
    validate((out/'TEST.SYS').read_bytes(),candidate['system_package'])
    checks.append('saved mapping and exported file survive restart; host validates exported package')
    result={'status':'PASS','checks':checks,'bundle_sha256':ledger['archives'][0]['sha256'],
            'source_image_sha256':ledger['system_sha256']}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS:',out/'result.json')


if __name__=='__main__':main()
