#!/usr/bin/env python3
"""Cold boot a native Kaypro II/IV hardware probe and verify both sides independently."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import shutil
import struct
import subprocess
import time

from kaypro_control import KayproSession, compile_harness, sha

ROOT = Path(__file__).resolve().parents[1]
PLATFORM = ROOT/'src/platform/kaypro'
MODELS = {'II':(1,'81-149c.rom','kpii-149.logdisk'),
          'IV':(2,'81-232.rom','kpivdsdd.logdisk')}


def offset(sides, cylinder, side, sector):
    # VirtualKaypro dsa=2: cylinder-major sides; IDs 0..9 / 10..19.
    return ((cylinder*sides+side)*10+sector)*512


def image(sides, payload=b''):
    if len(payload)>24*128:
        raise ValueError('ROM boot payload exceeds its reserved load region')
    data = bytearray(b'\xe5'*(40*sides*10*512))
    # ROM reads its parameter record to FA00, loads records 1..24 at E400,
    # then returns to E400. E400 code relocates the probe to 8000 before entry.
    data[:128] = bytes(128)
    data[:8] = struct.pack('<2B3H',0x18,0xfe,0xe400,0xe400,24)
    data[128:128+24*128] = payload.ljust(24*128,b'\0')
    footer = f'5m512z10p{sides}s40t1d2i1l0h\n'.encode()
    return data+footer.ljust(128,b'\0')


def assemble(assembler, sides, output):
    text = f'KP_SIDES EQU {sides}\n'+(PLATFORM/'probe.mac').read_text()
    for name in ('hardware','fdc'):
        text = text.replace(f'        INCLUDE {name}.inc',(PLATFORM/f'{name}.inc').read_text())
    asm = output/'probe.asm'
    asm.write_text(text)
    binary = output/'probe.bin'
    subprocess.run([str(assembler),'-fb',f'-o{binary}',f'-l{output/"probe.lst"}',str(asm)],check=True)
    data = binary.read_bytes()
    if data[:0x8000] == bytes(0x8000): data = data[0x8000:]
    binary.write_bytes(data)
    # 14-byte Z80 relocation stub at E400, assembled probe expects 8000.
    source = 0xe400+14
    stub = b'\x21'+struct.pack('<H',source)+b'\x11\x00\x80\x01'+struct.pack('<H',len(data))+b'\xed\xb0\xc3\x00\x80'
    assert len(stub)==14
    return stub+data


def config(home, output, model, disks):
    sides, rom, _ = MODELS[model]
    lines = [f'kaypro_model = {model}',f'monitor_rom = {home/"roms"/rom}',
             'kbd_att = KayproKeyboard','kaypro_beep =','kaypro_paste_rate = 20']
    for i,path in enumerate(disks,1):
        lines += [f'floppy_drive{i} = FDD_5_25_{"SS" if sides==1 else "DS"}_ST {chr(64+i)}',
                  f'floppy_disk{i} = {path.name} rw']
    path = output/'kaypro.properties'
    path.write_text('\n'.join(lines)+'\n')
    return path


def run_model(home, jar, classes, assembler, output, model):
    sides, rom, original = MODELS[model]
    out = output/model.lower()
    out.mkdir()
    stock = out/'stock'
    stock.mkdir()
    disk = stock/'boot.logdisk'
    source = home/'disks'/original
    original_hash = sha(source)
    shutil.copyfile(source,disk)
    # Independent original CP/M control check: prompt, sent DIR, observed output.
    with KayproSession(jar,classes,config(home,stock,model,[disk]),stock) as session:
        before = session.wait_screen('A>')
        session.paste('DIR\r')
        after = session.wait_screen('A>DIR')
        deadline = time.monotonic()+10
        while (not any(line.startswith('A: ') for line in after.splitlines()) or
               not re.search(r'(?m)^A>[ _]*$',after)) and time.monotonic()<deadline:
            time.sleep(.1)
            after = session.screen()
        if (not any(line.startswith('A: ') and 'COM' in line for line in after.splitlines()) or
            not re.search(r'(?m)^A>[ _]*$',after)):
            raise RuntimeError('Stock DIR did not produce a directory')
        (stock/'screen-before.txt').write_text(before)
        (stock/'screen-after.txt').write_text(after)
    probe = out/'probe'
    probe.mkdir()
    boot = assemble(assembler,sides,probe)
    paths, initial = [], []
    for unit in range(2):
        raw = image(sides,boot if unit==0 else b'')
        for side in range(sides):
            for cylinder,sector,value in ((2,0,0x40+unit+side),(39,9,0x80+unit+side)):
                at = offset(sides,cylinder,side,sector)
                raw[at:at+512] = bytes([value])*512
        path = probe/f'drive{chr(97+unit)}.logdisk'
        initial.append(bytes(raw))
        path.write_bytes(raw)
        paths.append(path)
    with KayproSession(jar,classes,config(home,probe,model,paths),probe) as session:
        screen = session.wait_screen('BETTERCP/M KAYPRO HARDWARE PROBE - SEND a')
        (probe/'screen.txt').write_text(screen)
        session.paste('a')
        deadline = time.monotonic()+45
        status = 0
        while time.monotonic()<deadline:
            status = session.memory(0x7f00,1)[0]
            if status in (0xa5,0xff): break
            time.sleep(.1)
        debug = session.request('DEBUG','DEBUG')
        (probe/'cpu.txt').write_text(debug)
        if status != 0xa5:
            from build_z80pack_image import symbols
            fields = symbols(probe/'probe.lst')
            state = {name:session.memory(at,2).hex() for name,at in fields.items()
                     if name in ('KP_HEAD','KP_HALF','KP_NMIB','KP_NMIW','KP_UNIT','KP_SIDE')}
            raise RuntimeError(f'{model}: hardware probe failed/status={status:02x}; {state}; {debug}')
    checks = []
    for unit,path in enumerate(paths):
        after = path.read_bytes()
        expected = bytearray(initial[unit])
        for side in range(sides):
            at = offset(sides,3,side,1)
            expected[at:at+512] = bytes([0xc0+unit+side])*512
        if after != expected:
            raise RuntimeError(f'{model} unit {unit}: unexpected disk writes or lost write')
        checks.append({'unit':unit,'sides':sides,'before_sha256':hashlib.sha256(initial[unit]).hexdigest(),
                       'after_sha256':sha(path),'exact_expected_mutation':True})
    if sha(source) != original_hash:
        raise RuntimeError('Original disk was modified')
    result = {'model':model,'status':'PASS','rom_sha256':sha(home/'roms'/rom),
              'original_disk_sha256':original_hash,'original_unchanged':True,
              'stock_boot_and_dir':True,'probe_boot_via_stock_rom':True,
              'upper_16k_and_low_overlay_ram':True,'video_and_keyboard':True,
              'invalid_unit_cylinder_sector_side':True,'disk_checks':checks}
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'PASS: Kaypro {model}: stock boot/DIR, native probe, RAM, keyboard/video, two-drive {sides}-side I/O',flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emulator-home',type=Path,default=Path.home()/'CPM/VirtualKaypro')
    parser.add_argument('--assembler',type=Path,default=Path.home()/'bin/z80asm')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--model',choices=MODELS,action='append')
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    home = args.emulator_home.resolve()
    jar = home/'VirtualKaypro.jar'
    provenance = compile_harness(jar,out/'classes')
    provenance['assembler_sha256'] = sha(args.assembler)
    provenance['source_base'] = subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True,check=True).stdout.strip()
    (out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    try:
        results = [run_model(home,jar,out/'classes',args.assembler.resolve(),out,model)
                   for model in (args.model or list(MODELS))]
        (out/'result.json').write_text(json.dumps({'status':'PASS','results':results},indent=2)+'\n')
    except Exception as error:
        (out/'result.json').write_text(json.dumps({'status':'FAIL','error':str(error)},indent=2)+'\n')
        raise


if __name__ == '__main__': main()
