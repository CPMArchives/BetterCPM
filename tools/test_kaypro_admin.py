#!/usr/bin/env python3
"""Verify shared CONFIG persistence and an independently bootable native installation."""
import argparse,json,re,shutil,subprocess,time,hashlib
from pathlib import Path
from kaypro_control import KayproSession,compile_harness,sha
from test_kaypro_hardware import config
from startup_record import parse,choices
from test_kaypro_system import command


def ready(s,timeout=120):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        screen=s.screen();last=screen.rstrip().splitlines()
        if last and re.fullmatch(r'A0> *[_ ]*',last[-1].strip()):return screen
        time.sleep(.1)
    raise AssertionError('No prompt:\n'+screen+'\n'+s.request('DEBUG','DEBUG'))


def send(s,text,marker,timeout=120):
    s.paste(text+'\r');screen=s.wait_screen(marker,timeout)
    # Wait for processing beyond the result; avoid stale prompts while input is queued.
    time.sleep(.15)
    return screen


def choose(s,key,timeout=120):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        lines=s.screen().rstrip().splitlines()
        if lines and re.search(r'Your choice: \[.\]',lines[-1]):
            time.sleep(.1)
            s.paste(key)
            return
        time.sleep(.1)
    raise AssertionError('Menu choice prompt did not become ready')


def check_copy(image,work,paths=None):
    work.mkdir()
    result=[]
    for i,letter in enumerate('ab'):
        dst=work/f'drive{letter}.logdisk'
        shutil.copyfile(paths[i] if paths else image/f'disks/drive{letter}.logdisk',dst)
        result.append(dst)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    a=p.parse_args();image=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    candidate=json.loads((image/'candidate.json').read_text());model=candidate['model'];base=candidate['layout']['SYSTEM']
    manifest=json.loads((image/'install-manifest.json').read_text());io=manifest['io_operand_offset']
    home=a.emulator_home.resolve();jar=home/'VirtualKaypro.jar'
    prov=compile_harness(jar,out/'classes');(out/'provenance.json').write_text(json.dumps(prov,indent=2)+'\n')
    work=out/'configuration';paths=check_copy(image,work);screens=[]
    def session(folder,media):return KayproSession(jar,out/'classes',config(home,folder,model,media),folder)
    def note(message):print(f'PASS: Kaypro {model}: {message}',flush=True)
    try:
        with session(work,paths) as s:
            s.wait_screen('A0>',45)
            send(s,'CONFIG /SHOW','Saved logical-drive bindings:');screens.append(ready(s))
            if 'C:' in screens[-1] or 'D:' in screens[-1]:raise AssertionError('CONFIG exposed nonexistent drives')
            note('two-drive CONFIG /SHOW')
            before=paths[0].read_bytes()
            send(s,'CONFIG /PHYSICAL=1 /TRACKS=80','geometry is fixed');ready(s)
            if paths[0].read_bytes()!=before:raise AssertionError('Unsupported geometry command wrote media')
            note('fixed-geometry setter refused without media changes')
            send(s,'CONFIG /STARTUP="HELLO"','Save pending cold-boot changes')
            s.paste('Y');s.wait_screen('Pending cold-boot changes saved and verified.');ready(s)
            if parse(paths[0].read_bytes()[128:384],system_base=base)!='HELLO':raise AssertionError('Startup not saved')
            send(s,'CONFIG /IOBYTE=85','Save disk-boot IOBYTE (Y/N)?')
            s.paste('Y');s.wait_screen('Disk-boot IOBYTE saved; live unchanged.');ready(s)
            if s.memory(3,1)!=bytes([149]):raise AssertionError('Live IOBYTE changed before cold boot')
            if paths[0].read_bytes()[io]!=85:raise AssertionError('Cold operand was not saved')
            note('saved startup and IOBYTE, live unchanged')
            active=s.memory(base-8,6)
            send(s,'CONFIG','Kaypro: fixed A/B geometry')
            choose(s,'F');s.wait_screen('Pending choices H/M/V: 2 0 0')
            choose(s,'B');s.wait_screen('Pending choices H/M/V: 2 1 0')
            choose(s,'C');s.wait_screen('Pending choices H/M/V: 2 1 1')
            if s.memory(base-8,6)!=active:raise AssertionError('PDS menu changed live owners')
            choose(s,'\x03');s.wait_screen('Kaypro: fixed A/B geometry')
            choose(s,'S');s.wait_screen('Save pending cold-boot changes only')
            choose(s,'A');s.wait_screen('Save pending cold-boot changes on system disk A:')
            s.paste('Y');s.wait_screen('Pending cold-boot changes saved and verified.')
            s.wait_screen('Push ENTER for menu.');s.paste('\r');s.wait_screen('Save pending cold-boot changes only')
            choose(s,'\x03');s.wait_screen('Kaypro: fixed A/B geometry');choose(s,'\x03');ready(s)
            if s.memory(base-8,6)!=active:raise AssertionError('Saving PDS moved live owners')
            screens.append(s.screen());note('shared PDS pending/save menus preserve live state')
        raw=paths[0].read_bytes()
        if choices(raw[128:384],system_base=base)!=(2,1,1):raise AssertionError('PDS choices not saved')
        if parse(raw[128:384],system_base=base)!='HELLO' or raw[io]!=85:raise AssertionError('Saved settings clobbered each other')
        cold=out/'cold-and-install';cold_paths=check_copy(image,cold,paths)
        with session(cold,cold_paths) as s:
            s.wait_screen('KAYPRO STARTUP PASS',45);ready(s)
            if s.memory(3,1)!=bytes([85]):raise AssertionError('Saved IOBYTE not applied')
            text='HELLO;HELLO'
            s.paste(text+'\r')
            end=time.monotonic()+120
            while time.monotonic()<end:
                screen=s.screen();echo=screen.upper().rfind(text)
                output=screen[echo+len(text):] if echo>=0 else ''
                if output.count('KAYPRO STARTUP PASS')==2:
                    screens.append(ready(s));break
                time.sleep(.1)
            else:raise AssertionError('MCL did not execute both commands:\n'+screen)
            note('cold startup, IOBYTE, saved PDS and MCL')
            s.paste('SYSGEN B:\r')
            for marker in ('Copying verified system files...','Reopening and verifying installed files...',
                           'Writing verified system area; boot record commits last...','KAYPRO SYSGEN INSTALL PASS'):
                screens.append(s.wait_screen(marker,timeout=900));note(marker)
            ready(s)
        expected=cold_paths[0].read_bytes()[:20480]
        installed=cold_paths[1].read_bytes()
        if installed[:20480]!=expected:raise AssertionError('Installed system surface differs from configured source')
        (cold/'diskdefs').write_text((image/'diskdefs').read_text())
        for name,entry in candidate['files'].items():
            target=cold/('verified-'+name)
            subprocess.run(['cpmcp','-T','raw','-f','bettercpm-kaypro',str(cold_paths[1]),'0:'+name,str(target)],cwd=cold,check=True)
            if sha(target)!=entry['cpm_sha256']:raise AssertionError('Installed file differs: '+name)
        subprocess.run(['fsck.cpm','-T','raw','-f','bettercpm-kaypro','-n',str(cold_paths[1])],cwd=cold,check=True,capture_output=True)
        note('independent installed-file and filesystem verification')
        boot=out/'installed-cold';boot_paths=check_copy(image,boot,[cold_paths[1],image/'disks/driveb.logdisk'])
        with session(boot,boot_paths) as s:
            s.wait_screen('KAYPRO STARTUP PASS',45);ready(s)
            if s.memory(3,1)!=bytes([85]):raise AssertionError('Installed IOBYTE differs')
            send(s,'CONFIG /SHOW','Saved logical-drive bindings:');screens.append(ready(s))
            # Re-running against a populated destination must refuse before changing it.
        note('installed media cold boot with inherited settings')
        refusal=out/'nonempty';ref_paths=check_copy(image,refusal,[image/'disks/drivea.logdisk',cold_paths[1]])
        before=ref_paths[1].read_bytes()
        with session(refusal,ref_paths) as s:
            s.wait_screen('A0>',45);send(s,'SYSGEN B:','SYSGEN refused: B: is not empty.');ready(s)
        if ref_paths[1].read_bytes()!=before:raise AssertionError('Nonempty refusal modified destination')
        note('nonempty target refused unchanged')
        # Source file corruption must be found before destination boot invalidation.
        bad=out/'bad-file';bad_paths=check_copy(image,bad)
        raw=bytearray(bad_paths[0].read_bytes())
        directory=(200 if model=='II' else 240)*128
        for at in range(directory,directory+2048,32):
            if raw[at+1:at+12]==b'HELLO   COM':
                block=raw[at+16];bs=1024 if model=='II' else 2048
                raw[directory+block*bs+12]^=1;break
        else:raise AssertionError('HELLO corruption fixture not found')
        bad_paths[0].write_bytes(raw);blank=bad_paths[1].read_bytes()
        with session(bad,bad_paths) as s:
            s.wait_screen('A0>',45);send(s,'SYSGEN B:','SYSGEN failed;',timeout=300);ready(s)
        if bad_paths[1].read_bytes()!=blank:raise AssertionError('Corrupt-source preflight modified target')
        note('corrupted source file refused before target writes')
        result={'status':'PASS','model':model,'compatibility_id':candidate['contract']['compatibility_id'],
                'startup':'HELLO','saved_iobyte':85,'saved_pds_choices':[2,1,1],
                'configured_source_sha256':sha(cold_paths[0]),'installed_image_sha256':sha(cold_paths[1]),
                'installed_files':list(candidate['files']),'nonempty_refused_unchanged':True,
                'corrupt_file_refused_before_writes':True,'geometry_setter_refused_unchanged':True,
                'installed_cold_boot':True}
        (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    except Exception as error:
        (out/'result.json').write_text(json.dumps({'status':'FAIL','model':model,'error':str(error)},indent=2)+'\n')
        raise
    finally:(out/'screens.txt').write_text('\n--- screen ---\n'.join(screens))


if __name__=='__main__':main()
