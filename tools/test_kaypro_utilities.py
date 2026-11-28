#!/usr/bin/env python3
"""Exercise the shipped native utility disks and portable binary-file workflows."""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path
from kaypro_control import KayproSession,compile_harness,sha
from kaypro_media import image
from test_kaypro_hardware import config
from test_kaypro_system import command
from component_registry import utility_identities


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--display',choices=('ADM3A','VT52','ANSI'),help='load this native personality for the binary workflow')
    p.add_argument('--workflow-only',action='store_true',help='skip already-recorded version queries; still verify media and the complete binary workflow')
    p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    candidate=json.loads((src/'candidate.json').read_text());model=candidate['model'];sides=1 if model=='II' else 2
    manifest=json.loads((src/'utilities-manifest.json').read_text());registry=utility_identities()
    jar=a.emulator_home/'VirtualKaypro.jar';provenance=compile_harness(jar,out/'classes');queried=[];files={}
    def cpm(work,*args):
        subprocess.run(['cpmcp','-T','raw','-f','bettercpm-kaypro',*map(str,args)],cwd=work,check=True)
    for item in manifest['disks']:
        work=out/Path(item['disk']).stem;work.mkdir()
        shutil.copyfile(src/'disks/drivea.logdisk',work/'drivea.logdisk')
        shutil.copyfile(src/'disks'/item['disk'],work/'driveb.logdisk')
        shutil.copyfile(src/'diskdefs',work/'diskdefs')
        before=sha(work/'driveb.logdisk');screens=[]
        for name,entry in item['files'].items():
            target=work/name;cpm(work,work/'driveb.logdisk','0:'+name,target)
            if sha(target)!=entry['cpm_sha256']:raise AssertionError('Utility media hash differs: '+name)
            files[name]=target.read_bytes()
        if not a.workflow_only:
            with KayproSession(jar,out/'classes',config(a.emulator_home,work,model,[work/'drivea.logdisk',work/'driveb.logdisk']),work) as s:
                s.wait_screen('A0>',45)
                for filename in item['files']:
                    if not filename.endswith('.COM'):continue
                    name=filename[:-4]
                    screen=command(s,'B:'+name+' /VER',timeout=180)
                    version,revision=registry['RCP' if 'Resident RCP' in screen else name]
                    expected=f'{name} {version} ({revision:03d}'
                    if expected not in screen:raise AssertionError('Version query differs: '+name+'\n'+screen)
                    screens.append(screen);queried.append(name)
                    print(f'PASS: Kaypro {model}: {name} /VER',flush=True)
        if sha(work/'driveb.logdisk')!=before:raise AssertionError('Version query changed utility media')
        (work/'screens.txt').write_text('\n--- screen ---\n'.join(screens))
        subprocess.run(['fsck.cpm','-T','raw','-f','bettercpm-kaypro','-n',str(work/'driveb.logdisk')],cwd=work,check=True,capture_output=True)
    work=out/'binary-workflow';work.mkdir();shutil.copyfile(src/'diskdefs',work/'diskdefs')
    shutil.copyfile(src/'disks/drivea.logdisk',work/'drivea.logdisk')
    fixture=bytes(range(256))*9
    selected=[(name,files[name]) for name in ['PIP.COM','COMPARE.COM','MD5SUM.COM','NOAH.COM','NOAH.OVL','ERA.COM','TIME.COM']]
    selected += [('INPUT.BIN',fixture),('SMOKE.SUB',b'HELLO\r\nHELLO\r\n\x1a')]
    (work/'driveb.logdisk').write_bytes(image(sides,(src/'system-tracks.bin').read_bytes(),selected))
    screens=[]
    with KayproSession(jar,out/'classes',config(a.emulator_home,work,model,[work/'drivea.logdisk',work/'driveb.logdisk']),work) as s:
        s.wait_screen('A0>',45)
        if a.display:screens.append(command(s,'RSX LOAD '+a.display,timeout=180))
        for text,marker in [('PATH /A B0:',None),('PIP B:COPY.BIN=B:INPUT.BIN',None),
                ('COMPARE B:INPUT.BIN B:COPY.BIN','FILES IDENTICAL'),
                ('MD5SUM B:COPY.BIN',hashlib.md5(fixture).hexdigest()),
                ('NOAH /ADD B:SMOKE.ARK B:INPUT.BIN',None),
                ('NOAH /TEST B:SMOKE.ARK','INPUT.BIN: CRC OK'),('ERA B:INPUT.BIN',None),
                ('NOAH /X /Y B:SMOKE.ARK B:','extracted and verified.'),
                ('TIME','No TIME provider is loaded')]:
            screens.append(command(s,text,marker,timeout=360))
            print(f'PASS: Kaypro {model}: {text}',flush=True)
        s.paste('SUBMIT B:SMOKE\r')
        import time
        end=time.monotonic()+180
        while time.monotonic()<end:
            screen=s.screen()
            if screen.count('KAYPRO STARTUP PASS')==2:break
            time.sleep(.1)
        else:raise AssertionError('SUBMIT did not run both commands:\n'+screen)
        screens.append(screen)
        if a.display:
            screens.append(command(s,'RSX UNLOAD '+a.display,timeout=180))
            screens.append(command(s,'STAT MEM','Maximum loadable COM: 57344 bytes',180))
    for name in ['INPUT.BIN','COPY.BIN']:
        target=work/name;cpm(work,work/'driveb.logdisk','0:'+name,target)
        if target.read_bytes()!=fixture:raise AssertionError('Independent binary extraction differs: '+name)
    (work/'screens.txt').write_text('\n--- screen ---\n'.join(screens))
    (out/'result.json').write_text(json.dumps({'status':'PASS','model':model,'compatibility_id':candidate['contract']['compatibility_id'],
        'utility_versions':queried,'workflow_only':a.workflow_only,'display':a.display,'all_media_files_independently_verified':True,'binary_io_sha256':hashlib.sha256(fixture).hexdigest(),
        'checks':['PIP copy','COMPARE equality','MD5 agrees with host','NOAH PATH overlay add/test/extract','ERA','TIME missing provider','SUBMIT two commands','independent extracted binary comparison'],
        'provenance':provenance},indent=2)+'\n')


if __name__=='__main__':main()
