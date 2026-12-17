#!/usr/bin/env python3
"""Execute maintained checked utility entry gates and public CLS dispatch."""
from pathlib import Path
import argparse,json,sys
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('root',type=Path);p.add_argument('foreign',type=Path)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args();root=a.root.resolve();other=a.foreign.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=True)
sys.path.insert(0,str(root/'tools'))
from test_bios import Z80
from build_z80pack_image import symbols
from system_layout import LAYOUT as L
g=symbols(root/'build/z80pack/gateway.lst')
from checked_carriers import selected_contract
profile=selected_contract();ident=bytes.fromhex(profile['compatibility_id']);cid=L['BIOS']-16
results={}
def save(): (out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
class Memory(bytearray):
    private_reads=0
    def __getitem__(self,k):
        if isinstance(k,int) and cid<=k<cid+16:self.private_reads+=1
        return super().__getitem__(k)
for name,tail in [('CONFIG',b'/SHOW'),('SYSGEN',b'X'),('STAT',b'MEM')]:
    data=(root/f'build/utilities/{name}.COM').read_bytes();sy=symbols(root/f'build/utilities/{name.lower()}.lst')
    target=sy['P12CHECK'];call=bytes((0xcd,target&255,target>>8));offset=data.index(call)
    rows=[]
    modes=['matching','wrong-bios','wrong-opcode']+['id-'+str(i) for i in range(16)]
    if name=='STAT' and 'SM_WARM' in sy:
        modes+=['hook','hook-id']+['hook-'+str(i) for i in
            (1,2,0x50,0x52,0x54,0x56,0xd709,0xd70c,0xd72a,0xd72b,0xd72d)]
    for mode in modes:
        c=Z80(b'');c.mem=Memory(65536);c.mem[256:256+len(data)]=data
        # Stop immediately after the actual entry gate returns successfully.
        c.mem[256+offset+3:256+offset+6]=b'\xc3\xff\xff'
        c.mem[0]=0xc3;c.setword(1,L['BIOS']+3);c.mem[cid:cid+16]=ident
        if mode=='wrong-bios':c.setword(1,L['BIOS']+3-0xC00)
        if mode=='wrong-opcode':c.mem[0]=0
        if mode.startswith('id-'):c.mem[cid+int(mode[3:])]^=1
        c.mem[5:8]=bytes((0xdb,254,0xc9));c.mem[128]=len(tail);c.mem[129:129+len(tail)]=tail
        if mode.startswith('hook'):
            c.setword(1,0xd72f);c.setword(6,0xd706)
            c.setword(0x50,0xd706);c.setword(0x52,0xd72f)
            c.mem[0x54]=1;c.setword(0x56,0xe106)
            c.mem[0xd706]=c.mem[0xd72a]=0xc3
            c.mem[0xd709:0xd70d]=b'xsub'
            c.setword(0xd72b,0xe106);c.setword(0xd72d,L['BIOS']+3)
            if mode=='hook-id':c.mem[cid+15]^=1
            elif mode!='hook':c.mem[int(mode[5:])]^=1
            # Preserve the public jump while intercepting Function 9.
            c.mem[5]=0xc3;c.setword(0xd707,0xd740)
            c.mem[0xd740:0xd743]=bytes((0xdb,254,0xc9))
        # Intercept failure's JP 0 without altering the WBOOT identity under test.
        source=__import__('inspect').getsource(Z80.run)
        import textwrap
        source=textwrap.dedent(source).replace('if self.pc == SENTINEL:', 'if self.pc in (0, SENTINEL):')
        ns=dict(Z80.run.__globals__);exec(source,ns);c.run=ns['run'].__get__(c,Z80)
        calls=[];output=[];before=bytes(c.mem[cid:cid+16]);c.mem.private_reads=0
        def io(port):
            assert port&255==254
            calls.append(c.c)
            if c.c==9:
                end=c.mem.index(36,c.de);output.append(bytes(c.mem[c.de:end]));return 0
            if name=='CONFIG' and c.c==2:
                output.append(bytes((c.e,)));return 0
            assert name=='STAT' and c.c in (25,32),(name,mode,c.c)
            return 0
        c.port_read=io;c.sp=g['SYS_STKTOP'];low=[c.sp];push=c.push
        def watch(v):
            push(v)
            if c.sp>g['SYS_STACK']-256:low[0]=min(low[0],c.sp)
        c.push=watch;c.run(256,limit=200000)
        assert low[0]>=g['SYS_STACK'],(name,mode,'pre-private stack overflow',low[0])
        good=mode in ('matching','hook')
        assert bool(output)==(not good),(name,mode,output)
        if not good:assert b''.join(output)==(b'Requires matching BetterCP/M private build.\r\n' if name=='CONFIG' else b'Private utility build mismatch.\r\n')
        reads=c.mem.private_reads
        if mode in ('wrong-bios','wrong-opcode') or (mode.startswith('hook-') and mode!='hook-id'):assert reads==0
        assert bytes(c.mem[cid:cid+16])==before
        rows.append({'case':mode,'accepted':good,'private_reads':reads,'bdos_calls':calls,'entry_stack_bytes':g['SYS_STKTOP']-low[0]})
    results[name]=rows;save()
# CONFIG parses once before adopting its private stack, to distinguish /VER
# from quoted data. Exercise actual entry bytes with legal 127-byte tails.
name='CONFIG';data=(root/'build/utilities/CONFIG.COM').read_bytes();sy=symbols(root/'build/utilities/config.lst')
pre=[]
for tail in ('','/VER','/SHOW X','/STARTUP="Mixed /VER /B"','/STARTUP="'+'x'*116+'"','/STARTUP="X" /VER','/PHYSICAL=0,TRACKS=80'):
    c=Z80(b'');c.mem[256:256+len(data)]=data;c.mem[:3]=b'\xc3\xff\xff'
    c.mem[5:8]=bytes((0xdb,254,0xc9));c.mem[sy['P12CHECK']:sy['P12CHECK']+3]=b'\xc3\xff\xff'
    raw=tail.encode();c.mem[128]=len(raw);c.mem[129:129+len(raw)]=raw
    c.sp=g['SYS_STKTOP'];low=[c.sp];push=c.push
    def watch(v):
        push(v)
        if c.sp>g['SYS_STACK']-256:low[0]=min(low[0],c.sp)
    def io(port):
        assert c.c in (2,9),c.c
        return 0
    c.push=watch;c.port_read=io;c.run(256,limit=200000)
    used=g['SYS_STKTOP']-low[0];assert used<=32,(tail,used)
    pre.append({'tail':tail,'entry_stack_bytes':used})
results['CONFIG-preflight']=pre;save()
for name in ('SYSBUILD','RESPACK','RLMBUILD'):
    data=(root/f'build/utilities/{name}.COM').read_bytes();c=Z80(b'');c.mem[256:256+len(data)]=data
    c.mem[:3]=b'\xc3\xff\xff';c.mem[5:8]=bytes((0xdb,254,0xc9));calls=[];output=[]
    def io(port):
        calls.append(c.c);assert c.c==9,(name,c.c)
        end=c.mem.index(36,c.de);output.append(bytes(c.mem[c.de:end]));return 0
    c.port_read=io;c.run(256,limit=100000)
    assert output==[b'Native packaging tool unavailable in checked cpmsim build.\r\n']
    results[name]={'disabled':True,'bdos_calls':calls};save()

# Execute local and foreign CLS clear paths against this host's documented
# MONCALL vector. A stale compiled BIOS+66 jump would miss the current stub.
for label,owner in [('local',root),('foreign',other)]:
 data=(owner/'build/utilities/CLS.COM').read_bytes();sy=symbols(owner/'build/utilities/rcp-transient.lst')
 c=Z80(b'');c.mem[256:256+len(data)]=data;c.mem[0]=0xc3;c.setword(1,L['BIOS']+3)
 c.mem[L['BIOS']+66:L['BIOS']+70]=bytes((0xdb,254,0xc9,0))
 calls=[]
 def io(port):
  assert port&255==254 and c.a==4
  calls.append('clear');return 0
 c.port_read=io;c.b=0;c.run(sy['BC_CLR'],limit=10000)
 assert calls==['clear']
 results['CLS-'+label]={'dynamic_current_host_vector':True}
save()
print('PASS checked utility gates',flush=True)
