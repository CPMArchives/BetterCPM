#!/usr/bin/env python3
"""Compare Kaypro ANSI hardware execution with the established CRT Z80 renderer."""
import argparse,ctypes as C,json,shutil,time,hashlib,subprocess
from pathlib import Path
from build_ccp import assemble
from build_integrated_display import source
from build_z80pack_image import symbols
from test_model2_screen import cpu_library
from test_usq import SHIM
from kaypro_control import KayproSession,compile_harness
from kaypro_media import image
from test_kaypro_hardware import config
from test_kaypro_system import command
ROOT=Path(__file__).resolve().parents[1]
STATE=['D_REV','D_ESC','A_WRAP','A_TOP','A_BOTTOM','A_ACC','A_P1','A_P2','A_NPAR','A_BIG','A_EXT','A_PRIV','A_COUNT','A_FINAL','A_STAGE','A_SAVED','A_SAVREV','A_SAVWR']


def cases():
    pattern=b''.join(f'\x1b[{r+1};1H'.encode()+bytes([65+r])*10 for r in range(24))
    fresh=[(6,0,0),(1,0,0)]
    tests=[]
    def add(name,stream=b'',ops=None):tests.append((name,(fresh if ops is None else ops)+[stream]))
    add('rendition',b'\x1b[7;12HPLAIN\x1b[7mREV\x1b[8mHIDDEN\x1b[28mON\x1b[27mOFF')
    for code in ['0J','1J','2J','0K','1K','2K']:
        add('erase-'+code,pattern+b'\x1b[11;6H\x1b['+code.encode())
    for margins,pos,seq in [('3;5',5,b'\x1bD'),('3;5',3,b'\x1bM'),('1;2',2,b'\x1bD\x1bD'),('1;2',1,b'\x1bM\x1bM'),('20;24',24,b'\x1bD'),('20;24',20,b'\x1bM')]:
        add(f'region-{margins}-{pos}-{seq.hex()}',pattern+f'\x1b[{margins}r\x1b[{pos};1H'.encode()+seq)
    add('delayed-wrap-save',b'\x1b[H'+b'A'*80+b'\x1b7B\x1b[4;4H\x1b8C\x1b8D')
    add('cursor-save-rendition',b'\x1b[7m\x1b[10;20H\x1b[s\x1b[0m\x1b[2;2H\x1b[uX\x1b[uY')
    add('atomic-sgr',b'\x1b[7mA\x1b[0;38;2;1;2mB\x1b[27;38;5;99mC\x1b[7;48;2;256;0;0mD\x1b[8mHIDE\x1b[28mE')
    add('bounded-and-strings',b'\x1b['+b'1'*40+b'mX\x1b]title\x07Y\x1bPdata\x1b\\Z\x1b[12\x18Q\x1b[12\x1aR')
    add('saturated-motion',b'\x1b[H\x1b[65535BX\x1b[65535CY\x1b[65535AZ\x1b[65535DW')
    add('partial-csi',b'ABC\x1b[12;')
    add('finish-partial-csi',b'20HX',[(0,0,0),(4,0,0)])
    add('direct-ops',b'NORMAL',[(6,0,0),(1,0,0),(2,23,79),(4,0,0)])
    add('invalid-direct',b'',[(2,24,0),(2,0,80),(2,255,255)])
    return tests


def oracle(out,tests):
    folder=out/'reference';folder.mkdir()
    text='M2BANK EQU 0\nCRT_POS EQU 07000H\nCRT_COL EQU 07002H\n'+source('ANSI','crt')
    binary=assemble(Path.home()/'bin/z80asm',text,folder/'native.bin',folder/'native.lst',0x8000)
    labels=symbols(folder/'native.lst')
    shim=SHIM
    cpu=Path.home()/'projects/git/z80pack'
    lib=cpu_library(folder,cpu,shim)
    inputs={str(p.relative_to(cpu)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((cpu/'z80core').glob('*')) if p.suffix in ('.c','.h')}
    (folder/'provenance.json').write_text(json.dumps({'expanded_source_sha256':hashlib.sha256(text.encode()).hexdigest(),'binary_sha256':hashlib.sha256(binary).hexdigest(),'shim_sha256':hashlib.sha256(shim.encode()).hexdigest(),'cpu_inputs':inputs},indent=2)+'\n')
    lib.test_run.argtypes=[C.c_ushort,C.c_int]
    mem=(C.c_ubyte*65536).in_dll(lib,'memory');sp=C.c_ushort.in_dll(lib,'SP')
    regs={n:C.c_ubyte.in_dll(lib,n) for n in 'ABCDEHL'}
    for i,x in enumerate(binary):mem[0x8000+i]=x
    mem[0x7000],mem[0x7001],mem[0x7002]=0,0xf8,0
    result=[]
    def invoke(op,b=0,c=0,direct=True):
        regs['A'].value,regs['B'].value,regs['C'].value=op,b,c;sp.value=0x4000
        status=lib.test_run(labels['D_TCAP' if direct else 'D_ENTRY'],2000000)
        assert status>=0 and sp.value==0x4000
        if direct:assert regs['A'].value==(3 if op==2 and (b>=24 or c>=80) else 0)
    for name,steps in tests:
        for step in steps:
            if isinstance(step,bytes):
                for byte in step:invoke(0,0,byte,False)
            else:invoke(*step)
        pos=mem[0x7000]+256*mem[0x7001]-0xf800
        state={n:bytes(mem[labels[n]:labels[n]+(2 if n=='A_SAVED' else 1)]).hex() for n in STATE}
        result.append({'name':name,'cells':bytes(mem[0xf800:0xff80]),'cursor':list(divmod(pos,80)),'state':state})
    (folder/'result.json').write_text(json.dumps([{'name':r['name'],'cursor':r['cursor'],'state':r['state'],'cells_sha256':hashlib.sha256(r['cells']).hexdigest()} for r in result],indent=2)+'\n')
    return result


def fixture(out,tests):
    text='''        ASEG
        ORG 0100H
        LD SP,02C00H
        XOR A
        LD (07000H),A
        LD HL,03000H
        LD DE,03001H
        LD BC,3071
        LD (HL),0A5H
        LDIR
        LD A,05AH
        LD (02B80H),A
        CALL T2_OPEN
        OR A
        JP NZ,FAIL
        IN A,(01CH)
        LD (07001H),A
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
'''
    data=[];streams={}
    for i,(name,steps) in enumerate(tests,1):
        for step in steps:
            if isinstance(step,bytes):
                if step:
                    label=f'S{i}'
                    text+=f'        LD HL,{label}\n        LD BC,{len(step)}\n        CALL STREAM\n'
                    streams[label]=step
                    data.append(label+':\n'+'\n'.join('        DB '+','.join(map(str,step[at:at+16])) for at in range(0,len(step),16)))
            else:
                op,b,c=step;text+=f'        LD BC,{b*256+c}\n        LD A,{op}\n        CALL T2_EMIT\n'
                want=3 if op==2 and (b>=24 or c>=80) else 0
                text+=f'        CP {want}\n        JP NZ,FAIL\n'
        text+=f'        LD A,{i}\n        CALL WAIT\n'
    text+='''        LD A,6
        CALL T2_EMIT
        LD A,1
        CALL T2_EMIT
        LD A,254
        LD (07000H),A
        JP 0
FAIL:   LD A,255
        LD (07000H),A
        JP 0
STREAM: LD E,(HL)
        PUSH HL
        PUSH BC
        LD C,2
        CALL 5
        POP BC
        POP HL
        INC HL
        DEC BC
        LD A,B
        OR C
        JR NZ,STREAM
        RET
WAIT:   LD (07000H),A
        IN A,(01CH)
        LD HL,07001H
        CP (HL)
        JP NZ,FAIL
INPUT:  LD E,0FFH
        LD C,6
        CALL 5
        OR A
        JR Z,INPUT
        RET
'''
    text+='\n'.join(data)+'\n'+(ROOT/'src/utilities/common/tcap2.inc').read_text()+'\n        END\n'
    binary=assemble(Path.home()/'bin/z80asm',text,out/'probe.bin',out/'probe.lst',0x100)
    assert len(binary)+0x100<0x2b80
    labels=symbols(out/'probe.lst')
    for name,data in streams.items():
        at=labels[name]-0x100
        assert binary[at:at+len(data)]==data,'Assembler changed fixture bytes: '+name
    return binary,labels


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    a=p.parse_args();src=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    candidate=json.loads((src/'candidate.json').read_text());model=candidate['model'];tests=cases();want=oracle(out,tests)
    probe,syms=fixture(out,tests);native=symbols(src/'display/ANSI/native.lst')
    shutil.copyfile(src/'disks/drivea.logdisk',out/'drivea.logdisk')
    shutil.copyfile(src/'diskdefs',out/'diskdefs')
    files=[('ANSIQA.COM',probe)]
    utilities=json.loads((src/'utilities-manifest.json').read_text())['disks'][0]['disk']
    for name in ['HELP.COM','HELP.LBR']:
        subprocess.run(['cpmcp','-T','raw','-f','bettercpm-kaypro',str(src/'disks'/utilities),'0:'+name,str(out/name)],cwd=out,check=True)
        files.append((name,(out/name).read_bytes()))
    (out/'driveb.logdisk').write_bytes(image(1 if model=='II' else 2,bytes(160*128),files))
    jar=a.emulator_home/'VirtualKaypro.jar';prov=compile_harness(jar,out/'classes');records=[]
    with KayproSession(jar,out/'classes',config(a.emulator_home,out,model,[out/'drivea.logdisk',out/'driveb.logdisk']),out) as s:
        s.wait_screen('A0>',45);command(s,'PATH /A B0:',timeout=180)
        command(s,'RSX LOAD ANSI',timeout=180);s.paste('B:ANSIQA\r')
        for i,expected in enumerate(want,1):
            end=time.monotonic()+120
            while time.monotonic()<end:
                status=s.memory(0x7000,1)[0]
                if status==255:raise AssertionError('Guest ABI/IFF/latch failure in '+expected['name'])
                if status==i:break
                time.sleep(.1)
            else:raise AssertionError('Phase timeout '+expected['name']+'\n'+s.screen())
            raw=s.video();cells=b''.join(raw[r*128:r*128+80] for r in range(24))
            base=int.from_bytes(s.memory(syms['T2_ENTRY'],2),'little')-(native['D_TCAP']-0x8000)
            state={n:s.memory(base+native[n]-0x8000,2 if n=='A_SAVED' else 1).hex() for n in STATE}
            if cells!=expected['cells']:
                (out/'failure.json').write_text(json.dumps({'case':expected['name'],'state':state,'expected':expected['state'],
                    'guard':s.memory(base+native['D_GUARD']-0x8000,2).hex(),'phase':s.memory(0x7000,1).hex(),
                    'debug':s.request('DEBUG','DEBUG'),'screen':s.screen()},indent=2))
                at=next(n for n,(x,y) in enumerate(zip(cells,expected['cells'])) if x!=y)
                raise AssertionError(f"{expected['name']}: cell {divmod(at,80)}, got {cells[at]:02x} expected {expected['cells'][at]:02x}")
            assert state==expected['state'],(expected['name'],state,expected['state'])
            # Fixed fields come from the exact checked BIOS that built this provider.
            bios=symbols(src/'bios.lst');xy=s.memory(bios['KP_X'],2)
            assert [xy[1],xy[0]]==expected['cursor'],(expected['name'],xy,expected['cursor'])
            assert s.memory(0x3000,3072)==bytes([0xa5])*3072
            assert s.memory(0x2b80,1)==b'\x5a'
            assert s.memory(base+native['D_GUARD']-0x8000,2)==b'\xa5\x00','Mapped stack exceeded the guarded bound'
            records.append({'name':expected['name'],'status':'PASS','cursor':expected['cursor'],'state':state,'cells_sha256':hashlib.sha256(cells).hexdigest()})
            (out/f'phase-{i:02}.txt').write_text(s.screen());s.paste('x')
            print(f'PASS: Kaypro {model}: ANSI {expected["name"]}',flush=True)
        end=time.monotonic()+120
        while s.memory(0x7000,1)[0]!=254 and time.monotonic()<end:time.sleep(.1)
        command(s,'RSX LOAD ECHO',timeout=180);command(s,'AECHO','Hello from ECHO.RSX',180)
        command(s,'RSX UNLOAD ECHO',timeout=180)
        print(f'PASS: Kaypro {model}: ANSI survives RSX reconstruction',flush=True)
        s.paste('B:HELP HELP\r')
        frame=s.wait_screen('Q Exit',180);(out/'help-index.txt').write_text(frame)
        s.paste('0');section=s.wait_screen('Q Back',180)
        if 'Reading topics' not in section.splitlines()[0]:raise AssertionError('HELP selection did not open the requested section')
        (out/'help-section.txt').write_text(section)
        s.paste('q');s.wait_screen('Q Exit',180);s.paste('q')
        command(s,'RSX UNLOAD ANSI',timeout=180)
        command(s,'STAT MEM','Maximum loadable COM: 57344 bytes',180)
    result={'status':'PASS','model':model,'compatibility_id':candidate['contract']['compatibility_id'],'provenance':prov,
        'oracle':'established ANSI CRT renderer on independent Z80 CPU core','cases':records,'mapped_stack_guard_and_spare':True,
        'underlying_ram_unchanged':True,'low_stack_guard':True,'iff_and_latch_preserved':True,'relocation_and_unload':True,'help_section_navigation':True}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
