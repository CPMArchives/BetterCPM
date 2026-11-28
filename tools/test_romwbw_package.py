#!/usr/bin/env python3
"""Host and native streaming package acceptance on private emulator images."""
import argparse, hashlib, json, os, shutil, struct, subprocess
from pathlib import Path
from checked_system_package import crc, make as envelope, validate as check_envelope
from romwbw_system_package import make, validate, SIZE as PREFIX
from romwbw_media import SIZE, configuration
from startup_record import build as startup
from test_romwbw_system import Terminal


def reseal(package):
    b=bytearray(package)
    struct.pack_into('<H',b,96,crc(b[128:]))
    struct.pack_into('<H',b,126,crc(b[:126]))
    return bytes(b)


def damaged(package, contract):
    result={}
    def change(name,at,value=1,seal=False):
        b=bytearray(package);b[at]^=value
        result[name]=reseal(b) if seal else bytes(b)
    change('header-crc',20)
    change('payload-crc',128+60000)
    change('foreign-identity',80,seal=True)
    change('binding',16,seal=True)
    change('resealed-kernel',128+60000,seal=True)
    change('config-checksum',128+2048+100,seal=True)
    change('startup-checksum',128+128+12,seal=True)
    change('startup-mirror',128+32896+16,seal=True)
    change('header-reserved',10,seal=True)
    b=bytearray(package)
    record=bytearray(b[256:512]);record[145]=4
    struct.pack_into('<H',record,12,0)
    struct.pack_into('<H',record,12,-sum(struct.unpack('<128H',record))&65535)
    b[256:512]=record;b[128+32896:128+33152]=record
    result['invalid-pds']=reseal(b)
    result['truncated']=package[:-128]
    result['extra-record']=package+bytes(128)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('image-dir','simulator','rom','output'):
        p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args();image=a.image_dir.resolve();out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    c=json.loads((image/'romwbw-package.json').read_text())
    factory=(image/'SYSTEM.SYS').read_bytes();validate(factory,c)
    checks=['factory host package admitted']
    # Existing platforms must retain their exact BCSY 2/2 byte format.
    payload=bytes(20480)
    old={'system_base':0xe000,'a_binding_offset':1024,'masks':[],
         'compatibility_id':'00'*16,'normalized_crc':crc(payload)}
    expected=bytearray(128);expected[:10]=b'BCSY\x02\x02'+struct.pack('<HH',160,0xe000)
    struct.pack_into('<H',expected,96,crc(payload))
    struct.pack_into('<H',expected,126,crc(expected[:126]))
    assert envelope(payload,old)==bytes(expected)+payload
    check_envelope(bytes(expected)+payload,old)
    checks.append('BCSY 2/2 default envelope byte parity')
    bad=damaged(factory,c)
    for name,data in bad.items():
        try:validate(data,c)
        except ValueError:pass
        else:raise AssertionError('host accepted '+name)
    checks.append('host rejects all twelve damaged/foreign packages')
    source=out/'source.img';source.write_bytes((image/'system.img').read_bytes())
    target=out/'target.img';target.write_bytes(b'\xe5'*SIZE)
    workdisk=out/'packages.img';workdisk.write_bytes(b'\xe5'*SIZE)
    shutil.copy2(image/'diskdefs',out/'diskdefs')
    sim=a.simulator.resolve();rom=a.rom.resolve()
    def terminal(name,boot='2'):
        folder=out/name;folder.mkdir()
        return Terminal(sim,folder,command=[str(sim),'--romwbw='+str(rom),
            '--disk0='+str(source),'--disk1='+str(target),'--disk2='+str(workdisk),
            '--boot='+boot,'--no-config','--strict-io','--max-instructions=60000000000'])
    def cp(*args):
        subprocess.run(['cpmcp','-T','raw','-f','bettercpm-romwbw',*map(str,args)],cwd=out,check=True)
    def run(t,cmd,marker):
        t.type_command(cmd);t.expect(marker,timeout=1200);t.prompt()
    t=terminal('export')
    try:
        t.prompt()
        t.send('CONFIG /LOGICAL=B /UNIT=3 /SAVE','Block configuration saved and verified.')
        t.send('CONFIG /LOGICAL=C /UNIT=4 /SAVE','Block configuration saved and verified.')
        for cmd,prompt,marker in [
            ('CONFIG /STARTUP="HELLO"','Save pending cold-boot changes on system disk A:',
             'Pending cold-boot changes saved and verified.'),
            ('CONFIG /IOBYTE=85','Save disk-boot IOBYTE','Disk-boot IOBYTE saved; live unchanged.')]:
            t.type_command(cmd);t.expect(prompt);os.write(t.master,b'Y');t.expect(marker);t.prompt()
        run(t,'SYSGEN A: C:BACKUP.SYS','ROMWBW SYSGEN EXPORT PASS')
    finally:t.close()
    exported=out/'BACKUP.SYS';cp(workdisk,'0:BACKUP.SYS',exported)
    backup=exported.read_bytes();validate(backup,c)
    assert backup[128:]==source.read_bytes()[:PREFIX]
    assert backup!=factory
    checks.append('native export captures edited startup, saved IOBYTE and drive bindings exactly')
    before=workdisk.read_bytes();t=terminal('overwrite-refusal')
    try:
        t.prompt();run(t,'SYSGEN A: C:BACKUP.SYS','SYSGEN export refused/failed')
    finally:t.close()
    assert workdisk.read_bytes()==before
    checks.append('existing package export refused without disk changes')
    # Import the edited package, retaining the exact matched A: dependency files.
    t=terminal('import')
    try:
        t.prompt();run(t,'SYSGEN C:BACKUP.SYS B:','ROMWBW SYSGEN INSTALL PASS')
    finally:t.close()
    expected=bytearray(backup[128:]);expected[2048:2560]=configuration(iobyte=85)
    assert target.read_bytes()[:PREFIX]==bytes(expected)
    checks.append('native import restores exact reserved surface with B/C/D reset to unbound')
    t=terminal('imported-boot',boot='3')
    try:
        t.expect('ROMWBW TRANSIENT PASS');t.prompt()
        t.send('CONFIG /SHOW','A: HBIOS unit 3')
        t.send('CONFIG /SHOW','B: unbound')
        t.send('CONFIG /SHOW','C: unbound')
        t.send('CONFIG /SHOW','D: unbound')
        t.send('CONFIG /SHOW','Live IOBYTE (decimal): 85')
        t.send('HELLO','ROMWBW TRANSIENT PASS')
        t.send('RSX LOAD ECHO');t.send('AECHO','Hello from ECHO.RSX')
        t.send('RSX UNLOAD ECHO');t.send('RSX LIST','TPA available: 56K')
    finally:t.close()
    checks.append('imported disk cold-boots, runs saved startup/transient/RSX and retains 56 KiB TPA')
    shutil.copy2(target,out/'imported.img')
    print('PASS: native export/import, cold startup and RSX lifecycle',flush=True)
    # Each malformed file gets a pristine target; admission must do zero writes.
    bad=damaged(backup,c)
    for index,(name,data) in enumerate(bad.items()):
        filename=f'BAD{index}.SYS'
        path=out/filename;path.write_bytes(data)
        cp(workdisk,path,'0:'+filename)
        target.write_bytes(b'\xe5'*SIZE);before=target.read_bytes()
        t=terminal('reject-'+name)
        try:
            t.prompt();run(t,'SYSGEN C:'+filename+' B:','SYSGEN failed; destination is not an installed system.')
        finally:t.close()
        assert target.read_bytes()==before,name+' changed target'
        checks.append('native rejects '+name+' before target writes')
        print('PASS: native rejects '+name,flush=True)
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    (out/'result.json').write_text(json.dumps({'status':'PASS','checks':checks,
        'source_image_sha256':sha(image/'system.img'),'simulator_sha256':sha(sim),
        'rom_sha256':sha(rom),'package_sha256':sha(exported)},indent=2)+'\n')
    print('PASS:',out/'result.json')


if __name__=='__main__':main()
