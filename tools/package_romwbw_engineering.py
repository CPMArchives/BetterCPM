#!/usr/bin/env python3
"""Bundle accepted RomWBW media, the tested macOS host and matching sources."""
import argparse, gzip, hashlib, io, json, subprocess, tarfile, zipfile
from pathlib import Path
from release_source import source_files, forbidden_digests, verify_members
from romwbw_media import SIZE
from toolchain_distribution import companions

ROOT=Path(__file__).resolve().parents[1]
sha=lambda data:hashlib.sha256(data).hexdigest()
encoded=lambda value:(json.dumps(value,indent=2,sort_keys=True)+'\n').encode()


def archive(path,files,executable=()):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted(files.items()):
            entry=zipfile.ZipInfo(name,(1980,1,1,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED
            entry.external_attr=(0o100755 if name in executable else 0o100644)<<16
            z.writestr(entry,data)
    with zipfile.ZipFile(path) as z:
        if z.testzip() is not None:raise ValueError('ZIP integrity')
        for name,data in files.items():
            if z.read(name)!=data:raise ValueError('archive mismatch: '+name)
    return {'name':path.name,'bytes':path.stat().st_size,'sha256':sha(path.read_bytes())}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('workspace','emulator-root','format-result','system-result','compatibility-result','rom-source','output'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--release-result',type=Path,help='all release gates; produce 1.3 assets instead of an engineering bundle')
    a=p.parse_args();workspace=a.workspace.resolve();image=workspace/'build/romwbw'
    emulator=a.emulator_root.resolve();out=a.output.resolve()
    if subprocess.check_output(['git','diff','HEAD','--name-only'],cwd=ROOT):
        p.error('commit tracked changes before packaging')
    state=json.loads((workspace/'profile-state.json').read_text())['source']
    for name,wanted in state['inputs'].items():
        if sha((ROOT/name).read_bytes())!=wanted:p.error('build source differs: '+name)
    raw=(image/'system.img').read_bytes();binary=emulator/'romwbw_emu/src/romwbw_emu'
    provenance=json.loads((emulator/'provenance.json').read_text());pin=provenance['pins']
    if sha(binary.read_bytes())!=provenance['simulator_sha256']:p.error('emulator differs from provenance')
    if sha((emulator/'emu_avw.rom').read_bytes())!=pin['rom']['sha256']:p.error('ROM differs from pin')
    if 'arm64' not in subprocess.check_output(['file',str(binary)],text=True):p.error('macOS arm64 host required')
    receipts={}
    for name,path in [('format',a.format_result),('system',a.system_result),('compatibility',a.compatibility_result)]:
        d=json.loads(path.read_text())
        if d['status']!='PASS' or d.get('source_image_sha256',d.get('system_sha256'))!=sha(raw):
            p.error('acceptance differs from image: '+name)
        if name!='compatibility' and (d['simulator_sha256']!=sha(binary.read_bytes()) or d['rom_sha256']!=pin['rom']['sha256']):
            p.error('acceptance differs from host: '+name)
        receipts[name]=d
    if receipts['compatibility']['qualified_passes']!=269:p.error('incomplete automatic compatibility acceptance')
    release_proof=None
    if a.release_result:
        from qualify_romwbw_release import REQUIRED
        release_proof=json.loads(a.release_result.read_text())
        if release_proof['status']!='PASS' or release_proof['system_sha256']!=sha(raw) or set(release_proof['gates'])!=REQUIRED or any(r['status']!='PASS' for r in release_proof['gates'].values()):
            p.error('incomplete or different release acceptance')
        if release_proof['simulator_sha256']!=sha(binary.read_bytes()) or release_proof['rom_sha256']!=pin['rom']['sha256']:
            p.error('release acceptance differs from host')
        if not json.loads((image/'candidate.json').read_text()).get('release_candidate'):p.error('release candidate required')
    sources=source_files(ROOT)
    sources={n:d for n,d in sources.items() if n.split('/')[0] in ('src','tools','metadata','third_party','LICENSES') or n in ('LICENSE','README.md','docs/LICENSING.md','docs/SOURCE-BUILD.md','docs/engineering/RomWBW-Block-Device-Interface.md')}
    verify_members(sources,forbidden_digests(ROOT))
    # Retain every byte of the actual native build inputs as a second view.
    for name,wanted in state['inputs'].items():
        data=(workspace/name).read_bytes()
        if sha(data)!=wanted:p.error('prepared source differs: '+name)
        sources['Prepared/'+name]=data
    sources['Prepared/profile-state.json']=(workspace/'profile-state.json').read_bytes()
    sources['Prepared/build/profile/context.json']=(workspace/'build/profile/context.json').read_bytes()
    sources['Prepared/build/profile/layout.inc']=(workspace/'build/profile/layout.inc').read_bytes()
    sources['Prepared/build/profile/profile.inc']=(workspace/'build/profile/profile.inc').read_bytes()
    for project,entry in pin['sources'].items():
        for name,expected in entry['files'].items():
            data=(emulator/project/name).read_bytes()
            patched=provenance.get('patched_sources_sha256',{}).get(project+'/'+name)
            if (sha(data)!=patched if patched else hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=expected):
                p.error('emulator source differs: '+project+'/'+name)
            sources['Host/'+project+'/'+name]=data
    recipe=ROOT/'third_party/romwbw-rom'
    rp=json.loads((recipe/'provenance.json').read_text())
    if sha((recipe/'build_emu_rom.sh').read_bytes())!=rp['sha256']:p.error('ROM build recipe differs')
    sources['Host/romwbw_emu/roms/build_emu_rom.sh']=(recipe/'build_emu_rom.sh').read_bytes()
    if provenance.get('patched_sources_sha256'):
        sources['Host/romwbw-console-transport.py']=(emulator/'romwbw-console-transport.py').read_bytes()
    sources['Host/provenance.json']=(emulator/'provenance.json').read_bytes()
    rom_source=a.rom_source.resolve()
    if subprocess.check_output(['git','rev-parse','HEAD'],cwd=rom_source,text=True).strip()!=rp['upstream_rom_commit']:
        p.error('RomWBW source revision differs')
    upstream=subprocess.check_output(['git','archive','--format=tar',
        '--prefix=RomWBW-3.5.1/',rp['upstream_rom_commit']],cwd=rom_source)
    selected=io.BytesIO();omitted=[];forbidden=forbidden_digests(ROOT)
    with tarfile.open(fileobj=io.BytesIO(upstream),mode='r:') as original:
        with gzip.GzipFile(fileobj=selected,mode='wb',mtime=0) as compressed:
            with tarfile.open(fileobj=compressed,mode='w') as target:
                for member in original:
                    if member.isfile():
                        data=original.extractfile(member).read()
                        if hashlib.sha256(data).digest() in forbidden:
                            omitted.append({'path':member.name,'sha256':sha(data)});continue
                        target.addfile(member,io.BytesIO(data))
                    else:target.addfile(member)
    sources['RomWBW-3.5.1-source.tar.gz']=selected.getvalue()
    sources['RomWBW-source-selection.json']=encoded({'upstream_commit':rp['upstream_rom_commit'],
        'omitted_unrelated_prebuilt_utilities':omitted,
        'note':'Repository redistribution exclusions; selected 512 KiB ROM source and build scripts are unchanged.'})
    verify_members({'RomWBW-3.5.1-source.tar.gz':selected.getvalue()},forbidden)
    sources['ROM-SOURCE.txt']=('RomWBW 3.5.1 banks 1-15 corresponding source is included in RomWBW-3.5.1-source.tar.gz.\nEquivalent upstream download:\n'+rp['source_archive']+'\n'+rp['upstream_rom_source']+'\n\nBank 0 source and complete reproduction recipe are included under Host/romwbw_emu.\nSee Host/romwbw_emu/docs/ROM_ATTESTATION.md and its GPL license.\n').encode()
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    identity={'status':'accepted engineering collection; not a platform release','host':'macOS arm64',
              'source_commit':commit,'prepared_source_revision':state['revision'],'system_sha256':sha(raw)}
    sources['SOURCE-FILES.json']=encoded({n:sha(d) for n,d in sorted(sources.items())})
    sources['SOURCE-IDENTITY.json']=encoded(identity)
    out.mkdir(parents=True,exist_ok=False)
    if release_proof:
        identity['status']='qualified RomWBW 1.3 emulator distribution'
        identity['version']='1.3'
        sources['SOURCE-IDENTITY.json']=encoded(identity)
    source_name='BetterCPM-1.3-RomWBW-Source.zip' if release_proof else 'BetterCPM-RomWBW-Engineering-Source.zip'
    source_record=archive(out/source_name,sources,
                          {n for n in sources if n.startswith('Host/') and ('/tools/' in n or n.endswith('.sh'))})
    prefix='BetterCPM-1.3-RomWBW/' if release_proof else 'BetterCPM-RomWBW-Engineering-macOS-arm64/'
    files={'Media/System.img':raw,'Host/romwbw_emu':binary.read_bytes(),
           'Host/emu_avw.rom':(emulator/'emu_avw.rom').read_bytes(),
           'SYSTEM.SYS':(image/'SYSTEM.SYS').read_bytes(),'diskdefs':(image/'diskdefs').read_bytes(),
           'candidate.json':(image/'candidate.json').read_bytes(),'SOURCE-IDENTITY.json':encoded(identity),
           'Source/BetterCPM-RomWBW-Engineering-Source.zip':(out/source_record['name']).read_bytes()}
    for drive in 'BCD':files['Media/'+drive+'.img']=b'\xe5'*SIZE
    for name,data in companions(ROOT).items():files['Source/'+name]=data
    for name,d in receipts.items():files['Evidence/'+name+'-result.json']=encoded(d)
    files['Evidence/emulator-build.json']=(emulator/'provenance.json').read_bytes()
    files['Run-RomWBW.command']=b'''#!/bin/sh
set -eu
bundle_root="$(cd "$(dirname "$0")" && pwd)"
cd "$bundle_root"
export XDG_CONFIG_HOME="$bundle_root/Host/State"
mkdir -p "$XDG_CONFIG_HOME"
exec "$bundle_root/Host/romwbw_emu" --romwbw="$bundle_root/Host/emu_avw.rom" \\
  --disk0="$bundle_root/Media/System.img" --disk1="$bundle_root/Media/B.img" \\
  --disk2="$bundle_root/Media/C.img" --disk3="$bundle_root/Media/D.img" \\
  --boot=2 --no-config --strict-io "$@"
'''
    files['README.txt']=b'''BetterCP/M RomWBW engineering collection - macOS Apple Silicon

Unzip the complete folder, then double-click Run-RomWBW.command.
The emulator, verified RomWBW 3.5.1 ROM and all media are included.
No Python, assembler, separate emulator installation or network is needed to run.
Try DIR, VER, HELP, or HELLO. To exit, press Ctrl-E and type quit in the debugger.

A: is the protected boot device. To use the supplied blank B: disk:
  CONFIG /LOGICAL=B /UNIT=3 /SAVE
C: and D: use units 4 and 5. Bind them explicitly when wanted.
FORMAT B: initializes every CP/M user area after typed drive confirmation.
SYSGEN B: installs a bootable system onto the empty bound disk.
SYSGEN A: C:BACKUP.SYS exports; SYSGEN C:BACKUP.SYS B: imports.
An import also needs matching dependency files on boot A:.
FORMAT clears the directory and boot record; it does not erase file data securely.

Use one emulator at a time with these writable images. Disk changes persist;
unzip a fresh copy to reset them. The launcher works from any directory.
The unloaded COM capacity is 56 KiB. Banked RSX execution is deferred.

This is an engineering collection, not a published or fully qualified platform
release. Physical boards, other ROM versions, nonzero slices/MBR and remaining
manual/external compatibility procedures are outside its acceptance.
Evidence describes the exact image and host tested. Complete BetterCP/M and
emulator sources, original licenses, build inputs, ROM source directions and
the ROM reproduction recipe accompany the bundle under Source/.
'''
    if release_proof:
        files['README.txt']=files['README.txt'].replace(b'BetterCP/M RomWBW engineering collection - macOS Apple Silicon',b'BetterCP/M 1.3 for RomWBW - tested macOS Apple Silicon host').replace(b'To exit, press Ctrl-E and type quit in the debugger.',b'To stop, close the terminal window.').replace(b'Host emulator exit: Ctrl-E',b'Host emulator exit: close window')
        old=b'This is an engineering collection, not a published or fully qualified platform\nrelease.'
        files['README.txt']=files['README.txt'].replace(old,b'This distribution is qualified for the included emulator configuration.')
        files['README.txt']+=b'\nAll guest control keys are available. For an optional debugger key, launch\nRun-RomWBW.command --escape=^] and use Ctrl-] to enter the debugger.\nFor TED: RSX LOAD ANSISCRN, then RSX LOAD ANSI, then TED filename.\n'
        files['Run-RomWBW.command']=files['Run-RomWBW.command'].replace(b'--boot=2 --no-config',b'--boot=2 --no-config --escape=none')
        files['Source/'+source_name]=files.pop('Source/BetterCPM-RomWBW-Engineering-Source.zip')
        files['Evidence/release-result.json']=encoded(release_proof)
        files['release.json']=(image/'release.json').read_bytes()
    record=archive(out/(prefix.rstrip('/')+'.zip'),{prefix+n:d for n,d in files.items()},
                   {prefix+'Run-RomWBW.command',prefix+'Host/romwbw_emu'})
    ledger={**identity,'status':'PASS; unpacked archive verification pending','archives':[record,source_record],
            'members':{n:{'bytes':len(d),'sha256':sha(d)} for n,d in sorted(files.items())}}
    (out/'PACKAGE.json').write_bytes(encoded(ledger))
    (out/'SHA256SUMS.txt').write_text(''.join(x['sha256']+'  '+x['name']+'\n' for x in (record,source_record)))
    print(out/record['name'])


if __name__=='__main__':main()
