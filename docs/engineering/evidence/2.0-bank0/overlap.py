from watch import instrument, ranges
import check_banked_modules as guest
from check_banked_calls import assemble, check, digest
from pathlib import Path
import json,sys,shutil,tempfile
from types import SimpleNamespace
test=guest.test

class Session:
    def __init__(self,ansi):
        self.ansi=ansi

    def exercise(self,x):
        row=test.commands.ROW if self.ansi else bytes
        prompt=row(b'B31> _ ')+row(b'B31> ') if self.ansi else test.commands.prompt()
        x(b'',test.recovery.HINT)
        x(b'\r',prompt)
        answer=x(b'SPANS\r',prompt)
        check(row(b'165 reads passed') in answer,answer[-350:])
        x(b'exit\r',b'System halted',b'System halted')

results={}
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    cpu=instrument(root,Path(sys.argv[1]))
    args=SimpleNamespace(assembler=shutil.which('z80asm'),profile=Path(sys.argv[2]),simulator=cpu)
    code,_=assemble(root,args.assembler,'spans',Path(__file__).with_name('overlap.mac').read_text(),256)
    for key in sorted(guest.expected_profiles()):
        row=results[key]={}
        for kind,path in zip(['baseline','relocated'],sys.argv[3:]):
            image=Path(path)/key
            info=json.loads((image/'map.json').read_text())
            run=root/kind/key
            shutil.copytree(image,run/'disks')
            guest.add(run,args,info,{'SPANS.COM':code,'SAMPLE.DAT':bytes(range(128))})
            _,trace,_,_=test.console.run_console(run,args,info['split'],'two',scenario=Session(key.startswith('ansi')))
            addresses={int(x,16) for x in (run/'private.trace').read_text().splitlines()}
            buf=info['symbols']['bdos']['FCB']
            check(set(range(buf,buf+199))<=addresses,'untouched workspace')
            check((addresses & set(range(0x4a00,0x4b00))) == (set(range(0x4a00,0x4ac7)) if kind=='relocated' else set()),'unexpected page access')
            row[kind]=dict(trace=trace,spans=ranges(addresses & set(range(0x4900,0x4c00))))
        check(row['baseline']['trace']==row['relocated']['trace'],'trace mismatch')
print(json.dumps(results,indent=2))
