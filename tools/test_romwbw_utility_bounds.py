#!/usr/bin/env python3
"""Check low-TPA refusal without any stack writes into resident ownership."""
import argparse,hashlib,json
from pathlib import Path
from test_bios import Z80
from build_z80pack_image import symbols


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();image=a.image_dir.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    checks=[]
    class Finished(Exception):pass
    for name in ('format-com','sysgen-com'):
        binary=(image/(name+'.bin')).read_bytes();sy=symbols(image/(name+'.lst'))
        c=Z80(b'');c.mem[0x100:0x100+len(binary)]=binary
        top=(0x100+len(binary)+127)&~127;c.sp=top
        c.mem[top:]=b'\xa5'*(65536-top);c.setword(6,top)
        # Isolate the owned-memory check from descriptor discovery.
        c.mem[sy['U_CHECK']]=0xc9;c.mem[5:8]=bytes((0xdb,254,0xc9));c.setword(6,top)
        # BDOS hook resides at 5, so its RET operand overlaps the public vector.
        # Use a private hook and jump vector while retaining the low TPA word.
        c.mem[5]=0xc3;c.setword(6,top);c.mem[top:top+3]=bytes((0xdb,254,0xc9))
        protected=bytes(c.mem[top:]);calls=[]
        def read(port):
            assert port&255==254;calls.append(c.c)
            if c.c==9:
                msg=bytes(c.mem[c.de:]).split(b'$',1)[0]
                assert b'failed' in msg,msg
                raise Finished
            assert c.c in (13,32),c.c
            return 0
        c.port_read=read
        try:c.run(0x100,limit=20000)
        except Finished:pass
        else:raise AssertionError('no guarded refusal: '+name)
        assert bytes(c.mem[top:])==protected,name+' touched resident ownership'
        checks.append({'utility':name,'owned_tpa_top':top,'calls':calls,'protected_bytes_unchanged':True})
    (out/'result.json').write_text(json.dumps({'status':'PASS','checks':checks,
        'system_sha256':hashlib.sha256((image/'system.img').read_bytes()).hexdigest()},indent=2)+'\n')
    print('PASS: both utility stacks and low-TPA refusal paths')


if __name__=='__main__':main()
