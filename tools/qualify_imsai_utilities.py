#!/usr/bin/env python3
"""Smoke shipped IMSAI utilities, overlay PATH, HELP and native toolchain."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from imsai_media import image
from test_imsai_system import Terminal
from qualify_utilities_toolchain import probe_sources


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True)
    p.add_argument('--simulator',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    collection=json.loads((src/'release/collection.json').read_text())
    volumes={v['volume']:v for v in collection['volumes']}
    def mount(label):return (src/'release'/volumes[label]['image']).read_bytes()
    def work(name,c,d=None,files=()):
        w=out/name;w.mkdir();(w/'disks').mkdir();(w/'disks/disk.map').write_text(''.join(f'drive{d}.dsk\n' for d in 'abcd'))
        for letter,data in [('a',mount('System')),('b',image(bytes(20480),files)),('c',mount(c)),('d',mount(d) if d else image(bytes(20480),[]))]:
            (w/f'disks/drive{letter}.dsk').write_bytes(data)
        shutil.copy2(src/'system.conf',w/'system.conf');shutil.copy2(src/'release/diskdefs',w/'diskdefs')
        return w
    def start(w):
        t=Terminal(a.simulator.resolve(),w);t.prompt();t.send('PATH C0: D0:');return t
    registry={parts[0]:(parts[1],int(parts[2])) for line in (Path(__file__).resolve().parents[1]/'metadata/utility-versions.tsv').read_text().splitlines()[1:] if (parts:=line.split('\t'))}
    queried=[]
    for volume in volumes:
        w=work('versions-'+volume,volume);t=start(w)
        try:
            for row in volumes[volume]['included']:
                name=row['name']
                if not name.endswith('.COM') or name[:-4] not in registry:continue
                before=len(t.data);t.send('C:'+name[:-4]+' /VER')
                output=t.data[before:]
                assert b'Bad command' not in output and b'Unknown option' not in output,(name,output)
                version,revision=registry[name[:-4]]
                expected=f'{name[:-4]} {version} ({revision:03d}'.encode()
                assert expected+b')' in output or expected+b'-dev)' in output,(name,expected,output)
                queried.append({'name':name,'sha256':row['sha256']})
        finally:t.close()
    w=work('overlays','Utilities-1','Utilities-3',files=[('INPUT.BIN',bytes(range(256)))])
    t=start(w)
    try:
        t.send('RSX LOAD C:ANSI')
        assert b'RSX module or profile error' not in t.data,'ANSI load failed'
        t.cursor=len(t.data);t.type_command('HELP PIP');t.expect('Q Exit')
        os.write(t.master,b'Q');t.prompt()
        t.send('NOAH /ADD B:SMOKE.ARK B:INPUT.BIN')
        t.send('NOAH /TEST B:SMOKE.ARK','INPUT.BIN: CRC OK')
        t.send('ERA B:INPUT.BIN')
        t.send('NOAH /X /Y B:SMOKE.ARK B:','extracted and verified.')
        t.send('RSX UNLOAD ANSI')
        for personality,drive in [('ADM3A','C'),('VT52','D')]:
            begin=len(t.data);t.send('RSX LOAD '+drive+':'+personality)
            assert b'RSX module or profile error' not in t.data[begin:],personality+' load failed'
            t.cursor=len(t.data);t.type_command('HELP PIP');t.expect('Q Exit')
            os.write(t.master,b'Q');t.prompt()
            t.send('RSX UNLOAD '+personality)
        t.send('STAT MEM','Maximum loadable COM: 57344 bytes')
    finally:t.close()
    extracted=w/'extracted.bin'
    subprocess.run(['cpmcp','-T','raw','-f','bettercpm-imsai',str(w/'disks/driveb.dsk'),'0:INPUT.BIN',str(extracted)],cwd=w,check=True)
    assert extracted.read_bytes()==bytes(range(256))
    w=work('toolchain','Utilities-2','Utilities-3',list(probe_sources().items()));t=start(w)
    try:
        t.send('B:',drive='B')
        t.send('ZSM4 MAIN=MAIN','Errors: 0',drive='B')
        t.send('ZSM4 PART=PART','Errors: 0',drive='B')
        t.send('LINK CHECK=MAIN,PART[A]',drive='B')
        t.send('CHECK','TOOLCHAIN OK',drive='B')
        assert b'MODULE OK' in t.data and b'TOOLCHAIN FAILED' not in t.data
    finally:t.close()
    # Exercise all six compression utilities on binary records, and compare
    # independent filesystem extraction after native create/delete/expand.
    codec_results=[]
    for encoder,decoder,extension in [('SQ','USQ','BQN'),('CR','UNCR','BZN'),('LZH','UNLZH','BYN')]:
        files=[('INPUT.BIN',bytes(range(256))*4)]
        if encoder=='CR':
            member=next(v for v in volumes.values() if any(x['name']=='CR.COM' for x in v['included']))
            extracted=out/'CR.COM'
            subprocess.run(['cpmcp','-T','raw','-f','bettercpm-imsai',str(src/'release'/member['image']),'0:CR.COM',str(extracted)],cwd=out/'versions-System',check=True)
            files.append(('CR.COM',extracted.read_bytes()))
        w=work('codec-'+encoder,'Utilities-2','Utilities-3',files);t=start(w)
        try:
            t.send(('B:' if encoder=='CR' else 'C:')+encoder+' B:INPUT.BIN B:',encoder+': complete.')
            t.send('ERA B:INPUT.BIN')
            t.send('D:'+decoder+' B:INPUT.'+extension+' B:',decoder+': complete.')
            t.send('C:MD5SUM B:INPUT.BIN')
            assert hashlib.md5(bytes(range(256))*4).hexdigest().encode() in t.data.lower()
            t.send('STAT MEM','Maximum loadable COM: 57344 bytes')
        finally:t.close()
        extracted=w/'INPUT.BIN'
        subprocess.run(['cpmcp','-T','raw','-f','bettercpm-imsai',str(w/'disks/driveb.dsk'),'0:INPUT.BIN',str(extracted)],cwd=w,check=True)
        assert extracted.read_bytes()==bytes(range(256))*4
        codec_results.append({'encoder':encoder,'decoder':decoder,'roundtrip_sha256':hashlib.sha256(extracted.read_bytes()).hexdigest()})
    w=work('batch','Utilities-2','Utilities-3',[('INPUT.BIN',bytes(range(256))),('SMOKE.SUB',b'PIP B:COPY.BIN=B:INPUT.BIN\r\nSTAT MEM\r\n\x1a')]);t=start(w)
    try:
        t.send('SUBMIT B:SMOKE','Maximum loadable COM: 57344 bytes')
    finally:t.close()
    subprocess.run(['cpmcp','-T','raw','-f','bettercpm-imsai',str(w/'disks/driveb.dsk'),'0:COPY.BIN',str(w/'COPY.BIN')],cwd=w,check=True)
    assert (w/'COPY.BIN').read_bytes()==bytes(range(256))
    result={'status':'PASS','system_sha256':volumes['System']['sha256'],'utility_versions':queried,'codecs':codec_results,
            'checks':['all registry-versioned shipped COM queries','HELP PIP through PATH and all three integrated screen personalities','NOAH overlay PATH add/test/extract','native ZSM4 macro/include and multi-module LINK execution','56K restored after ANSI unload','SQ/USQ, CR/UNCR, LZH/UNLZH binary roundtrips and MD5 oracle','SUBMIT runs PIP binary copy and STAT MEM']}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n');print('PASS: IMSAI shipped utility smoke')


if __name__=='__main__':main()
