#!/usr/bin/env python3
"""Execute shared selector components in relocated production RCP payloads."""
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path
from test_bios import Z80
from test_disk_utilities import ROOT


def check_empty_selection(cpu, addr, base, verb):
    """ERA and TYPE finish once. Only DIR continues to the next directory."""
    command = verb + ' [B3,C5]:MISSING.TXT'
    c = cpu(base, command)
    c.de = 0x2000
    c.mem[5:8] = b'\xdb\xfe\xc9'
    current = [0, 2]
    searches, messages = [], []

    def bdos(port):
        assert port & 255 == 254
        if c.c == 25:
            return current[0]
        if c.c == 32:
            if c.e != 255:
                current[1] = c.e
            return current[1]
        if c.c == 14:
            current[0] = c.e
            return 0
        if c.c == 26:
            # Empty searches never write the selected DMA buffer.
            return 0
        if c.c == 31:
            c.hl = 0x3000
            return 0
        if c.c == 17:
            searches.append(tuple(current))
            return 255
        if c.c == 9:
            messages.append(bytes(c.mem[c.de:c.de + len(b'NO FILE\r\n$')]))
            return 0
        raise AssertionError((command, 'unexpected BDOS call', c.c))

    c.port_read = bdos
    c.run(addr('BC_COMMAND'), limit=1000000)
    assert c.carry and current == [0, 2], (command, current)
    assert searches == [(1, 3), (2, 5)], (command, searches)
    assert messages == [b'NO FILE\r\n$'] * (2 if verb == 'DIR' else 1), (command, messages)
    if verb != 'DIR':
        assert c.word(addr('RD_INDEX')) == 0, command


def main():
    p=argparse.ArgumentParser();p.add_argument('--report',type=Path,required=True);args=p.parse_args()
    report=args.report.resolve();report.mkdir(parents=True,exist_ok=False)
    carrier=(ROOT/'build/cpx/RCP.CPX').read_bytes()
    listing=(ROOT/'build/cpx/rcp.lst').read_text()
    linked,size=struct.unpack_from('<HH',carrier,10)
    count,header,payload,table=struct.unpack_from('<4H',carrier,22)
    original=carrier[payload:payload+size]
    def address(name,base):
        value=int(re.search(r'^([0-9a-f]{4})\s+.*?\b'+name+':',listing,re.M|re.I)[1],16)
        return value-linked+base
    def cpu(base,text):
        image=bytearray(original)
        for n in range(count):
            offset=struct.unpack_from('<H',carrier,table+n*2)[0]
            word=struct.unpack_from('<H',image,offset)[0]
            struct.pack_into('<H',image,offset,(word+base-linked)&65535)
        c=Z80(b'');c.mem[base:base+len(image)]=image
        c.mem[0x2000:0x2000+len(text)]=text.encode();c.hl=0x2000;c.b=len(text);c.d=1;c.e=2
        return c
    results=[]
    for base in (0x4000,0x8101,0xA000):
        a=lambda name:address(name,base)
        for verb in ('DIR', 'ERA', 'TYPE'):
            check_empty_selection(cpu, a, base, verb)
        # Pure shared lexer: independent oracle for the frozen bounded grammar.
        def field_ok(field,width,mode):
            if not field:return False
            if any(ord(ch)<33 or ord(ch)>=127 or ch in '.:=' for ch in field):return False
            if not mode and any(ch in '*?' for ch in field):return False
            if '*' in field:
                prefix,stars=field.split('*',1)
                return len(prefix)<width and all(ch=='*' for ch in stars)
            return len(field)<=width
        names=['','F','FOO','ABCDEFGH','ABCDEFGHI','?','F?*','F***','F*A','F**?','ABCDEFGH*']
        extensions=['','COM','ABCD','?','**','D**','D*A']
        for mode in (0,1):
            for name in names:
                for ext in extensions:
                    text=name+'.'+ext
                    expected=field_ok(name,8,mode) and (not ext or field_ok(ext,3,mode))
                    c=cpu(base,text);before=bytes(c.mem[base:base+size]);c.a=mode
                    c.run(a('FP_VALIDATE'),limit=10000)
                    assert (not c.carry)==expected,(mode,text)
                    assert c.a==(int(any(ch in text for ch in '*?')) if expected else 0),(mode,text)
                    assert bytes(c.mem[base:base+size])==before,(mode,text)
                    assert bytes(c.mem[0x2000:0x2000+len(text)]).decode()==text
                    assert 0x2000<=c.hl<=0x2000+len(text)
        for text,position in [('F*A.DAT',2),('F**?.DAT',3),('ABCDEFGHI.COM',8),('F..COM',2)]:
            c=cpu(base,text);c.a=1;c.run(a('FP_VALIDATE'),limit=10000)
            assert c.carry and c.hl==0x2000+position,text
        for text,pairs,tail in [
            ('*.COM',[(1,2)],'*.COM'),('P31:FOO.DAT',[(15,31)],'FOO.DAT'),
            ('B[-]:',[(1,u) for u in range(32)],''),
            ('[A0,C[3,5,7-11],5]:F?*.DAT',[(0,0),(1,5)]+[(2,u) for u in (3,5,7,8,9,10,11)],'F?*.DAT')]:
            c=cpu(base,text);c.run(a('DU_PARSE'),limit=100000)
            expected=bytearray(64)
            for d,u in pairs:expected[d*4+u//8]|=1<<(u%8)
            assert not c.carry and bytes(c.mem[a('DU_MAP'):a('DU_MAP')+64])==expected,text
            assert bytes(c.mem[c.hl:c.hl+c.b]).decode()==tail
            assert bytes(c.mem[0x2000:0x2000+len(text)]).decode()==text
            c.bc=0;found=[]
            while True:
                c.run(a('DU_NEXT'),limit=100000)
                if c.carry:break
                found.append((c.d,c.e))
            assert found==sorted(set(pairs)) and c.bc==512
        for text in ('B32:','B[*]:','[A0,B[3,32]]:','B[1,]:','B[3'):
            c=cpu(base,text);c.mem[a('DU_MAP'):a('DU_MAP')+64]=bytes([255])*64
            c.run(a('DU_PARSE'),limit=100000)
            assert c.carry and bytes(c.mem[a('DU_MAP'):a('DU_MAP')+64])==bytes(64)
            assert 0<=c.hl-0x2000<=len(text)
        c=cpu(base,'');c.mem[a('DU_MAP'):a('DU_MAP')+64]=bytes([255])*64;c.bc=0
        for n in range(512):
            c.run(a('DU_NEXT'),limit=10000)
            assert not c.carry and (c.d,c.e)==divmod(n,32) and c.bc==n+1
        c.run(a('DU_NEXT'),limit=10000);assert c.carry and c.bc==512
        for text,body,expr,mask in [('F?*.DAT[$ARC+!$SYS]','F?*.DAT','$ARC+!$SYS',0x30),
                                     ('FOO.COM','FOO.COM','',255),
                                     ('*.COM[$RO,$SYS]','*.COM','$RO,$SYS',0xEE)]:
            c=cpu(base,text);c.run(a('OQ_SPLIT'),limit=10000)
            assert not c.carry and bytes(c.mem[c.hl:c.hl+c.b]).decode()==body
            assert c.word(a('OQ_ERRPTR'))==0
            ptr=c.word(a('OQ_PTR'));length=c.mem[a('OQ_LEN')]
            assert bytes(c.mem[ptr:ptr+length]).decode()==expr
            if expr:
                c.hl,c.b=ptr,length;c.run(a('AT_PARSE'),limit=10000)
                assert not c.carry and c.a==mask
        for text in ('F[]','F[$RO','F[$RO]X','F[[$RO]]','F[$RO ]'):
            c=cpu(base,text);c.run(a('OQ_SPLIT'),limit=10000)
            assert c.carry and c.word(a('OQ_PTR'))==0 and c.mem[a('OQ_LEN')]==0
            assert 0x2000<=c.word(a('OQ_ERRPTR'))<=0x2000+len(text)
        for text,position in [('F[]',2),('F]',1),('F[[$RO]]',2),
                              ('F[$RO]X',6),('F[$RO ]',5),('F[$RO',5)]:
            c=cpu(base,text);c.run(a('OQ_SPLIT'),limit=10000)
            assert c.carry and c.hl==0x2000
            assert c.word(a('OQ_ERRPTR'))==0x2000+position,text
            c.hl,c.b=0x2000,1;c.run(a('OQ_SPLIT'),limit=10000)
            assert not c.carry and c.word(a('OQ_ERRPTR'))==0
        for text in ('$WHL','$ARC++$RO','$SYS,','!'):
            c=cpu(base,text);c.run(a('AT_PARSE'),limit=10000)
            assert c.carry and c.a==0 and c.mem[a('AT_RESULT')]==0
            assert 0<=c.hl-0x2000<=len(text)
        for text,valid in [('F?*.DAT',True),('F***.DAT',True),('F*A.DAT',False),('F**?.DAT',False),('TOOLONGNM.COM',False)]:
            c=cpu(base,text);c.a=1;c.run(a('FP_VALIDATE'),limit=10000)
            assert (not c.carry)==valid,text
        results.append({'base':base,'result':'PASS','iterator_positions':512,'empty_selection':True})
        for text,accepted in [('',True),('B3:F?*.DAT',True),('F***.DAT',True),
                              ('B:*.BAK',True),('F*A.DAT',False),('F**?.DAT',False),
                              ('TOOLONGNM.COM',False),('F.COM[$RO]',True),
                              ('B[3]:*.DAT',True),('[A0,B3]:*.DAT',True)]:
            c=cpu(base,text)
            # Query-only BDOS fixture: caller drive/user 1, output ignored.
            c.mem[5:8]=b'\x3e\x01\xc9'
            c.run(a('RE_VALIDATE'),limit=100000)
            assert c.carry==(not accepted),text
            assert (c.hl,c.b)==(0x2000,len(text)),text
            assert c.mem[a('BC_DSAVE')]==1 and c.mem[a('BC_USAVE')]==1
        # Domain validation rejects the whole selection, including a later
        # unsupported drive, before an operation can iterate a valid first DU.
        for drive in range(16):
            c=cpu(base,'')
            c.mem[a('DU_MAP'):a('DU_MAP')+64]=bytes(64)
            c.mem[a('DU_MAP')+drive*4]=1
            c.run(a('RE_DVALID'),limit=1000)
            assert c.carry==(drive>=4),drive
        for mask in (0,255,0x30,0xEE,0xAA):
            for state in range(8):
                c=cpu(base,'')
                c.setword(a('BC_DIREP'),0x2100)
                for bit in range(3):c.mem[0x2109+bit]=128 if state&(1<<bit) else 0
                c.mem[a('FS_MASK')]=mask
                c.hl=0x1234
                c.run(a('RD_FILTER'),limit=10000)
                assert c.hl==0x1234,(base,mask,state)
                assert c.carry==bool(mask&(1<<state)),(base,mask,state)
        # Exercise the production search/filter/extent path. Allocation-map bytes
        # must never be mistaken for EX when the attribute predicate returns.
        for slot in range(4):
            for allocation in (0,1,2,127,255):
                c=cpu(base,'')
                c.mem[5:8]=bytes((0x3E,slot,0xC9))
                c.mem[a('BC_DSKIP'):a('BC_DSKIP')+3]=b'\x3e\x00\xc9'
                c.mem[a('BC_DNAME'):a('BC_DNAME')+3]=b'\x3e\x01\xc9'
                entry=0x80+slot*32
                c.mem[entry:entry+32]=bytes(32)
                c.mem[entry+24]=allocation
                c.mem[a('FS_MASK')]=0x55  # RW, independent of SYS/ARC
                c.mem[a('BC_EXMASK')]=0xFE
                c.mem[a('BC_DCOL')]=1
                c.run(a('BC_DNEXT'),limit=10000)
                assert c.a==1,(base,slot,allocation)
        for text,pairs,filename,mask in [
            ('',[(1,2)],'???????????',255),
            ('F?*.DAT[$ARC+!$SYS]',[(1,2)],'F???????DAT',0x30),
            ('B[-]:*.COM[$RO,$SYS]',[(1,u) for u in range(32)],'????????COM',0xEE),
            ('[A0,C[3,5,7-11],5]:F***.DAT',[(0,0),(1,5)]+[(2,u) for u in (3,5,7,8,9,10,11)],'F???????DAT',255)]:
            c=cpu(base,text)
            c.setword(a('BC_COFCP'),0x1234)
            c.mem[a('BC_MVFLAG')]=7;c.mem[a('BC_CWILD')]=9
            c.run(a('FS_PARSE'),limit=100000)
            expected=bytearray(64)
            for d,u in pairs:expected[d*4+u//8]|=1<<(u%8)
            assert not c.carry,text
            assert bytes(c.mem[a('DU_MAP'):a('DU_MAP')+64])==expected,text
            assert bytes(c.mem[a('FS_FCB')+1:a('FS_FCB')+12]).decode()==filename,text
            assert c.mem[a('FS_MASK')]==mask and c.mem[a('FS_ERROR')]==0,text
            assert c.word(a('BC_COFCP'))==0x1234
            assert c.mem[a('BC_MVFLAG')]==7 and c.mem[a('BC_CWILD')]==9
            assert bytes(c.mem[0x2000:0x2000+len(text)]).decode()==text
        for text,stage in [('B32:*.COM',1),('F[]',2),('F[$RO]X',2),
                           ('F[$WHL]',3),('F*A.DAT',4),('TOOLONGNM.COM',4),
                           ('B[3',2),('[A0,B[32]]:F',1)]:
            c=cpu(base,text)
            c.mem[a('DU_MAP'):a('DU_MAP')+64]=bytes([255])*64
            c.mem[a('FS_FCB'):a('FS_FCB')+37]=bytes([255])*37
            c.run(a('FS_PARSE'),limit=100000)
            assert c.carry and c.mem[a('FS_ERROR')]==stage,(text,c.hl,stage)
            assert bytes(c.mem[a('DU_MAP'):a('DU_MAP')+64])==bytes(64),text
            assert bytes(c.mem[a('FS_FCB'):a('FS_FCB')+37])==bytes(37),text
            assert 0x2000<=c.hl<=0x2000+len(text),text
            c.hl,c.b,c.d,c.e=0x2000,0,1,2
            c.run(a('FS_PARSE'),limit=100000)
            assert not c.carry and c.mem[a('FS_ERROR')]==0,text
    (report/'RCP.CPX').write_bytes(carrier)
    (report/'rcp.lst').write_text(listing)
    (report/'harness.py').write_bytes(Path(__file__).read_bytes())
    (report/'evidence.json').write_text(json.dumps({'result':'PASS','transactional_parser':True,
        'carrier_sha256':hashlib.sha256(carrier).hexdigest(),'bytes':size,'header':header,
        'relocations':count,'origins':results},indent=2)+'\n')
    print('Relocated RCP DU/qualifier/predicate components and bounded wildcard validation: PASS')


if __name__=='__main__':main()
