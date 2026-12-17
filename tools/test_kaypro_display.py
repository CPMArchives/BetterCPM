#!/usr/bin/env python3
"""Check native TCAP/legacy cells, protected mapping, HELP and RSX relocation."""
import argparse,json,shutil,time,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from build_ccp import assemble
from kaypro_media import image
from kaypro_control import KayproSession,compile_harness
from test_kaypro_hardware import config
from test_kaypro_system import command
ROOT=Path(__file__).resolve().parents[1]


def fixture(out,personality):
    data=[]
    text="""        ASEG
        ORG 0100H
        LD SP,02000H
        XOR A
        LD (07000H),A
        LD HL,03000H
        LD DE,03001H
        LD BC,3071
        LD (HL),0A5H
        LDIR
        LD A,05AH
        LD (01F80H),A
        CALL T2_OPEN
        OR A
        JP NZ,FAIL
        DI
        LD A,1
        CALL T2_EMIT
        LD A,I
        JP PE,FAIL
        EI
        NOP
        LD A,1
        CALL T2_EMIT
        LD A,I
        JP PO,FAIL
        LD BC,0050AH
        CALL POS
        LD DE,PLAIN
        CALL SAY
        LD A,4
        CALL T2_EMIT
"""
    text+=('        CP 2\n' if personality=='VT52' else '        OR A\n')+'        JP NZ,FAIL\n'
    text+="""        LD DE,BOLD
        CALL SAY
        LD A,5
        CALL T2_EMIT
        LD DE,ENDING
        CALL SAY
        LD A,1
        CALL WAIT
        CALL FILL
        LD BC,00A05H
        CALL POS
        LD A,1
        CALL LEGACY
        LD A,2
        CALL WAIT
        CALL FILL
        LD BC,00603H
        CALL POS
        LD A,2
        CALL LEGACY
        LD A,3
        CALL WAIT
        CALL FILL
        LD BC,00500H
        CALL POS
        LD A,3
        CALL LEGACY
        LD A,4
        CALL WAIT
        CALL FILL
        LD BC,00500H
        CALL POS
        LD A,4
        CALL LEGACY
        LD A,5
        CALL WAIT
        LD BC,01800H
        LD A,2
        CALL T2_EMIT
        CP 3
        JP NZ,FAIL
        LD BC,00050H
        LD A,2
        CALL T2_EMIT
        CP 3
        JP NZ,FAIL
"""
    if personality=='VT52':
        text+="""        LD E,27
        CALL CHAR
        LD E,'Z'
        CALL CHAR
"""
        for value in [27,47,75]:
            text+=f"        CALL INPUT\n        CP {value}\n        JP NZ,FAIL\n"
    text+="""        LD A,6
        CALL WAIT
        LD A,1
        CALL T2_EMIT
        LD A,7
        LD (07000H),A
        JP 0
FAIL:   LD A,0FFH
        LD (07000H),A
        JP 0
POS:    LD A,2
        CALL T2_EMIT
        OR A
        JP NZ,FAIL
        RET
SAY:    LD C,9
        JP 5
CHAR:   LD C,2
        JP 5
WAIT:   LD (07000H),A
INPUT:  LD E,0FFH
        LD C,6
        CALL 5
        OR A
        JR Z,INPUT
        RET
FILL:   LD A,1
        CALL T2_EMIT
"""
    for row in range(24):
        text+=f'        LD BC,{row*256}\n        CALL POS\n        LD DE,ROW{row}\n        CALL SAY\n'
        data.append(f"ROW{row}: DB '{chr(65+row)*10}','$'")
    text+='        RET\nLEGACY:\n'
    if personality=='ADM3A':
        text+="""        LD HL,CODES
        DEC A
        LD E,A
        LD D,0
        ADD HL,DE
        LD E,(HL)
        JP CHAR
CODES: DB 23,24,28,29
"""
    else:
        text+="""        CP 3
        JR Z,REVERSE
        CP 4
        JR Z,SCROLL
        PUSH AF
        LD E,27
        CALL CHAR
        POP AF
        LD E,'J'
        CP 1
        JP Z,CHAR
        LD E,'K'
        JP CHAR
REVERSE:
        LD BC,0
        CALL POS
        LD E,27
        CALL CHAR
        LD E,'I'
        JP CHAR
SCROLL: LD BC,01700H
        CALL POS
        LD E,10
        JP CHAR
"""
    text+="PLAIN: DB 'PLAIN$'\nBOLD: DB 'BOLD$'\nENDING: DB 'END$'\n"+'\n'.join(data)+'\n'
    text+=(ROOT/'src/utilities/common/tcap2.inc').read_text()+'\n        END\n'
    return assemble(Path.home()/'bin/z80asm',text,out/(personality+'.bin'),out/(personality+'.lst'),0x100)


def expected(personality,phase):
    rows=[bytearray(b' '*80) for _ in range(24)]
    if phase==1:
        rows[5][10:22]=b'PLAIN'+(bytes(c|128 for c in b'BOLD') if personality=='ADM3A' else b'BOLD')+b'END'
    else:
        for i in range(24):rows[i][:10]=bytes([65+i])*10
        if phase==2:
            rows[10][5:]=b' '*75
            for i in range(11,24):rows[i][:]=b' '*80
        elif phase==3:rows[6][3:]=b' '*77
        elif phase==4:
            at=5 if personality=='ADM3A' else 0
            rows.insert(at,bytearray(b' '*80));rows.pop()
        elif phase in (5,6):
            at=5 if personality=='ADM3A' else 0
            rows.pop(at);rows.append(bytearray(b' '*80))
    return b''.join(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    candidate=json.loads((src/'candidate.json').read_text());model=candidate['model'];sides=1 if model=='II' else 2
    jar=a.emulator_home/'VirtualKaypro.jar';prov=compile_harness(jar,out/'classes')
    def exercise(personality):
        work=out/personality;work.mkdir()
        shutil.copyfile(src/'disks/drivea.logdisk',work/'drivea.logdisk')
        probe=fixture(work,personality)
        payload=(src/'system-tracks.bin').read_bytes()
        utility=json.loads((src/'utilities-manifest.json').read_text())['disks'][0]
        # HELP and its library are copied byte-for-byte from the first utility disk.
        shutil.copyfile(src/'diskdefs',work/'diskdefs')
        files=[('SCREEN.COM',probe)]
        for n in ['HELP.COM','HELP.LBR']:
            target=work/n
            subprocess.run(['cpmcp','-T','raw','-f','bettercpm-kaypro',str(src/'disks'/utility['disk']),'0:'+n,str(target)],cwd=work,check=True)
            files.append((n,target.read_bytes()))
        (work/'driveb.logdisk').write_bytes(image(sides,payload,files))
        with KayproSession(jar,out/'classes',config(a.emulator_home,work,model,[work/'drivea.logdisk',work/'driveb.logdisk']),work) as s:
            s.wait_screen('A0>',45)
            command(s,'PATH /A B0:',timeout=180)
            command(s,'RSX LOAD '+personality,timeout=180)
            print(f'PASS: Kaypro {model}: {personality} admitted',flush=True)
            command(s,'RSX LIST',personality,180)
            s.paste('B:SCREEN\r')
            for phase in range(1,7):
                deadline=time.monotonic()+90
                while time.monotonic()<deadline:
                    status=s.memory(0x7000,1)[0]
                    if status==255:raise AssertionError(personality+': guest mapping/IFF/admission failure')
                    if status==phase:break
                    time.sleep(.1)
                else:raise AssertionError(personality+': phase timeout '+str(phase)+'\n'+s.screen())
                raw=s.video();visible=b''.join(raw[i*128:i*128+80] for i in range(24))
                want=expected(personality,phase)
                (work/f'phase-{phase}.txt').write_text(s.screen())
                if visible!=want:
                    at=next(i for i,(x,y) in enumerate(zip(visible,want)) if x!=y)
                    raise AssertionError(f'{personality} phase {phase}: cell {divmod(at,80)} got {visible[at]:02x}, want {want[at]:02x}')
                if s.memory(0x3000,3072)!=bytes([0xa5])*3072:raise AssertionError('Video operation changed shadow RAM')
                if s.memory(0x1f80,1)!=b'\x5a':raise AssertionError('Low stack guard changed')
                s.paste('x')
                print(f'PASS: Kaypro {model} {personality}: native phase {phase}',flush=True)
            deadline=time.monotonic()+90
            while s.memory(0x7000,1)!=bytes([7]) and time.monotonic()<deadline:time.sleep(.1)
            command(s,'RSX LOAD ECHO',timeout=180)
            command(s,'AECHO','Hello from ECHO.RSX',180)
            command(s,'RSX UNLOAD ECHO',timeout=180)
            print(f'PASS: Kaypro {model}: {personality} survives RSX relocation',flush=True)
            s.paste('B:HELP HELP\r');s.wait_screen('HELP',180)
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                screen=s.screen()
                if 'Q Exit' in screen:break
                time.sleep(.1)
            else:raise AssertionError('HELP full-screen frame missing:\n'+screen)
            (work/'help-screen.txt').write_text(screen)
            print(f'PASS: Kaypro {model}: {personality} HELP frame',flush=True)
            s.paste('q');time.sleep(.2)
            command(s,'RSX UNLOAD '+personality,timeout=180)
            command(s,'STAT MEM','Maximum loadable COM: 57344 bytes',180)
            print(f'PASS: Kaypro {model}: {personality} unloaded, 56 KiB restored',flush=True)
        return {'personality':personality,'status':'PASS','phases':6,'shadow_ram_unchanged':True,'low_stack_guard':True,'iff_preserved':True,'help_frame':True,'relocation_and_unload':True}
    with ThreadPoolExecutor(max_workers=2) as pool:
        checks = list(pool.map(exercise, ['ADM3A','VT52']))
    (out/'result.json').write_text(json.dumps({'status':'PASS','model':model,'compatibility_id':candidate['contract']['compatibility_id'],'provenance':prov,'checks':checks},indent=2)+'\n')


if __name__=='__main__':main()
