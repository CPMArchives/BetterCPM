#!/usr/bin/env python3
"""Exercise fixed-profile DUP INIT/COPY/CHECK on disposable native Kaypro media."""
import argparse,json,shutil,time,hashlib,subprocess,re
from pathlib import Path
from kaypro_control import KayproSession,compile_harness,sha
from kaypro_media import image,parameters
from test_kaypro_hardware import config
from test_kaypro_admin import ready
from test_kaypro_system import command


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    p.add_argument('--phase',choices=('init','refusals','guards','copy','abort','check','protected-check'),action='append')
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    candidate=json.loads((src/'candidate.json').read_text());model=candidate['model'];sides=1 if model=='II' else 2
    params=parameters(sides);directory=params['off']*params['spt']*128
    jar=a.emulator_home/'VirtualKaypro.jar';prov=compile_harness(jar,out/'classes');results=[]
    def prepare(name):
        work=out/name;work.mkdir();shutil.copyfile(src/'disks/drivea.logdisk',work/'drivea.logdisk')
        raw=bytearray(image(sides,bytes(160*128),[('KEEP.BIN',bytes(range(256))*12)]))
        # Distinguish all free sectors too, without changing the active directory/file.
        start=directory+8*params['block']
        for at in range(start,len(raw)-128):raw[at]=(at//512+at%251)&255
        (work/'driveb.logdisk').write_bytes(raw)
        shutil.copyfile(src/'diskdefs',work/'diskdefs')
        return work
    def session(work,missing=False,protected=False):
        disks=[work/'drivea.logdisk']+([] if missing else [work/'driveb.logdisk'])
        cfg=config(a.emulator_home,work,model,disks)
        if protected:cfg.write_text(cfg.read_text().replace('driveb.logdisk rw','driveb.logdisk ro'))
        return KayproSession(jar,out/'classes',cfg,work)
    def without_startup_scratch(after,before):
        """Restore only the deleted $$$.SUB artifact from a cold STARTUP run."""
        normalized=bytearray(after)
        entries=[]
        for at in range(directory,directory+64*32,32):
            entry=after[at:at+32]
            if (before[at:at+32]==b'\xe5'*32 and entry[0]==0xe5 and
                    entry[1:12]==b'$$$     SUB'):
                entries.append((at,entry))
        if not entries:
            return after
        if len(entries)!=1:
            raise AssertionError('Unexpected number of deleted startup scratch entries')
        at,entry=entries[0]
        normalized[at:at+32]=before[at:at+32]
        blocksize=params['block']
        for block in entry[16:32]:
            if block:
                start=directory+block*blocksize
                normalized[start:start+blocksize]=before[start:start+blocksize]
        return bytes(normalized)
    def unchanged_source(work,before):
        after=(work/'drivea.logdisk').read_bytes()
        assert without_startup_scratch(after,before)==before,'Protected source changed outside startup scratch'
    def unchanged_media(work,before):
        after_a=(work/'drivea.logdisk').read_bytes()
        after_b=(work/'driveb.logdisk').read_bytes()
        assert without_startup_scratch(after_a,before[0])==before[0], 'A: changed outside startup scratch'
        assert after_b==before[1], 'B: changed during refusal'
    def note(name,**fields):
        results.append({'case':name,'status':'PASS',**fields});print(f'PASS: Kaypro {model}: {name}',flush=True)
    for phase in a.phase or ['refusals','guards','init','abort','copy','check','protected-check']:
        if phase=='guards':
            for name in ('help','foreign-private-id','wrong-user','wrong-current-drive','write-protected-init'):
                work=prepare(name)
                if name=='foreign-private-id':
                    from build_z80pack_image import symbols
                    offset=symbols(src.parent/'utilities/dup.lst')['KG_ID']-0x100
                    target=work/'foreign-DUP.COM'
                    subprocess.run(['cpmcp','-T','raw','-f','bettercpm-kaypro',str(work/'drivea.logdisk'),'0:DUP.COM',str(target)],cwd=work,check=True)
                    data=bytearray(target.read_bytes());data[offset]^=1;target.write_bytes(data)
                    subprocess.run(['cpmrm','-T','raw','-f','bettercpm-kaypro',str(work/'drivea.logdisk'),'0:DUP.COM'],cwd=work,check=True)
                    subprocess.run(['cpmcp','-T','raw','-f','bettercpm-kaypro',str(work/'drivea.logdisk'),str(target),'0:DUP.COM'],cwd=work,check=True)
                before=[(work/f'drive{x}.logdisk').read_bytes() for x in 'ab']
                with session(work,protected=name=='write-protected-init') as s:
                    s.wait_screen('A0>',45)
                    if name=='help':
                        screen=command(s,'DUP /H','No operation opens the interactive menu.',180)
                        assert 'Empty the directory and disable boot' in screen
                        assert 'Format a physical drive.' not in screen
                    elif name=='foreign-private-id':
                        s.paste('DUP /INIT B:\r');screen=s.wait_screen('DUP requires the matching Kaypro system.',120);ready(s)
                    elif name=='wrong-user':
                        s.paste('USER 1\r');s.wait_screen('A1>',120)
                        s.paste('A0:DUP /INIT B:\r');screen=s.wait_screen('Initialize B: only from A0:.',120)
                        s.wait_screen('A1>',120);s.paste('USER 0\r');ready(s)
                    elif name=='wrong-current-drive':
                        # PATH finds DUP on A0 but an unqualified command runs on B.
                        # An explicit A0: selects A during execution and restores B on return.
                        command(s,'B:',timeout=120)
                        screen=command(s,'DUP /INIT B:','Initialize B: only from A0:.',120)
                        s.paste('A0:DUP /INIT B:\r')
                        screen+='\n'+s.wait_screen('Initialize B: directory and disable boot?',180)
                        s.paste('N')
                        s.wait_screen('B0>',120)
                        command(s,'A:',timeout=120)
                    else:
                        s.paste('DUP /INIT B:\r');s.wait_screen('Initialize B: directory and disable boot?',180)
                        s.paste('Y');screen=s.wait_screen('Initialization failed;',180);ready(s)
                        assert 'KAYPRO INIT PASS' not in screen
                    (work/'screen.txt').write_text(screen)
                unchanged_media(work,before)
                note(name,media_unchanged=True)
        elif phase=='refusals':
            cases=[('physical-format-refused','DUP /FORMAT B:','Usage: DUP',False),
                   ('invalid-unit','DUP /CHECK C:','Usage: DUP',False),
                   ('source-protected','DUP /INIT A:','Physical drive 0 is the protected system disk.',False),
                   ('copy-to-source','DUP /COPY B: A:','Usage: DUP',False),
                   ('missing-media','DUP /INIT B:','Initialization failed;',True)]
            for name,text,marker,missing in cases:
                work=prepare(name);before=[(work/f'drive{x}.logdisk').read_bytes() for x in 'ab']
                with session(work,missing) as s:
                    s.wait_screen('A0>',45);s.paste(text+'\r');s.wait_screen(marker,120);screen=ready(s)
                    (work/'screen.txt').write_text(screen)
                unchanged_media(work,before)
                note(name,media_unchanged=True)
            for op,prompt in [('INIT','Initialize B: directory and disable boot?'),('COPY','Destination contents will be erased.')]:
                name=op.lower()+'-declined';work=prepare(name);before=[(work/f'drive{x}.logdisk').read_bytes() for x in 'ab']
                with session(work) as s:
                    s.wait_screen('A0>',45);s.paste(('DUP /INIT B:' if op=='INIT' else 'DUP /COPY A: B:')+'\r')
                    s.wait_screen(prompt,180);s.paste('N');ready(s)
                unchanged_media(work,before)
                note(name,media_unchanged=True)
        elif phase=='init':
            work=prepare('init');before_a=(work/'drivea.logdisk').read_bytes();before=(work/'driveb.logdisk').read_bytes()
            with session(work) as s:
                s.wait_screen('A0>',45);s.paste('DUP /INIT B:\r');s.wait_screen('Initialize B: directory and disable boot?',180)
                s.paste('Y');screen=s.wait_screen('KAYPRO INIT PASS',180);ready(s);(work/'screen.txt').write_text(screen)
                command(s,'DIR B:',timeout=120)
            unchanged_source(work,before_a)
            expected=bytearray(before);expected[:128]=bytes(128);expected[directory:directory+2048]=b'\xe5'*2048
            assert (work/'driveb.logdisk').read_bytes()==expected,'Initialization changed data outside boot/directory'
            subprocess.run(['fsck.cpm','-T','raw','-f','bettercpm-kaypro','-n',str(work/'driveb.logdisk')],cwd=work,check=True,capture_output=True)
            note('logical-initialization',source_unchanged=True,exact_mutations=True,empty_filesystem=True)
        elif phase in ('copy','abort'):
            work=prepare(phase);before_a=(work/'drivea.logdisk').read_bytes();before_b=(work/'driveb.logdisk').read_bytes()
            with session(work) as s:
                s.wait_screen('A0>',45);s.paste('DUP /COPY A: B:\r');s.wait_screen('Destination contents will be erased.',180)
                s.paste('Y')
                if phase=='abort':
                    s.wait_screen('Cylinder 1',300);s.paste('\x03');screen=s.wait_screen('Operation stopped',120);ready(s)
                    assert 'Copy complete' not in screen
                else:
                    screen=s.wait_screen('Copy complete',1800);ready(s)
                (work/'screen.txt').write_text(screen)
            current_source=(work/'drivea.logdisk').read_bytes()
            unchanged_source(work,before_a)
            after=(work/'driveb.logdisk').read_bytes()
            if phase=='abort':
                assert after[:128]==bytes(128),'Interrupted destination remained bootable'
                assert after!=before_a and after!=before_b
                note('interrupted-copy',source_unchanged=True,boot_invalid=True)
            else:
                assert after==current_source,'Complete native clone differs from the live source disk'
                for letter in 'ab':subprocess.run(['fsck.cpm','-T','raw','-f','bettercpm-kaypro','-n',str(work/f'drive{letter}.logdisk')],cwd=work,check=True,capture_output=True)
                # The clone becomes A: in a new cold session and must execute its programs.
                cold=out/'clone-cold';cold.mkdir();shutil.copyfile(work/'driveb.logdisk',cold/'drivea.logdisk')
                shutil.copyfile(src/'disks/driveb.logdisk',cold/'driveb.logdisk')
                with session(cold) as s:
                    s.wait_screen('A0>',45);command(s,'STAT MEM','Maximum loadable COM: 57344 bytes',180)
                    (cold/'screen.txt').write_text(command(s,'DUP /VER','DUP',180))
                note('complete-raw-clone',source_unchanged=True,byte_identical=True,cold_boot=True,sha256=sha(work/'driveb.logdisk'))
        elif phase in ('check','protected-check'):
            work=prepare(phase);before=(work/'driveb.logdisk').read_bytes()
            with session(work,protected=phase=='protected-check') as s:
                s.wait_screen('A0>',45);command(s,'RSX LOAD ANSI',timeout=180)
                s.paste('DUP /CHECK B:\r');screen=s.wait_screen('Unreadable sectors: 00000',900);ready(s)
                if not re.search(r'Unreadable sectors:\s*0+\b',screen):
                    raise AssertionError('Check did not report zero errors:\n'+screen)
                (work/'screen.txt').write_text(screen)
                command(s,'RSX UNLOAD ANSI',timeout=180);command(s,'STAT MEM','Maximum loadable COM: 57344 bytes',180)
            assert (work/'driveb.logdisk').read_bytes()==before
            note('protected-media-check-with-ANSI' if phase=='protected-check' else 'read-only-check-with-ANSI',target_unchanged=True)
    (out/'result.json').write_text(json.dumps({'status':'PASS','model':model,'compatibility_id':candidate['contract']['compatibility_id'],'provenance':prov,'cases':results},indent=2)+'\n')


if __name__=='__main__':main()
