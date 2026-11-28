#!/usr/bin/env python3
"""Run pinned interactive console recipes with independent transcript oracles."""
import argparse, hashlib, json, os, re, shutil, subprocess
from pathlib import Path
from test_romwbw_system import Terminal
from romwbw_media import image
from test_model2_constest_input import recipes
from test_model2_constest import CONFIRM
from run_validation_console_input import display
from qualify_cromemco_compatibility import REVISION


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('image-dir','simulator','rom','suite','output'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    src=a.image_dir.resolve();shutil.copy2(src/'system.img',out/'system.img')
    program=subprocess.check_output(['git','-C',str(a.suite.resolve()),'show',REVISION+':suite/build/CONSTEST.COM'])
    hashes=subprocess.check_output(['git','-C',str(a.suite.resolve()),'show',REVISION+':suite/build/SHA256SUMS.txt'],text=True)
    expected=dict((n,h) for h,n in (x.split() for x in hashes.splitlines() if x.strip()))
    assert hashlib.sha256(program).hexdigest()==expected['CONSTEST.COM']
    (out/'console.img').write_bytes(image(bytes(20480),b'\0',[('CONSTEST.COM',program)]))
    cmd=[str(a.simulator.resolve()),'--romwbw='+str(a.rom.resolve()),'--disk0='+str(out/'system.img'),
         '--disk1='+str(out/'console.img'),'--boot=2','--no-config','--escape=none','--strict-io','--max-instructions=8000000000']
    t=Terminal(a.simulator.resolve(),out,command=cmd);rows=[]
    try:
        t.prompt();t.send('CONFIG /LOGICAL=B /UNIT=3','B: binding updated.')
        for card,steps in sorted(recipes()):
            t.type_command(f'B:CONSTEST /{card:04d}')
            observed=[]
            for prompt,keys,prefix,visible in steps:
                t.expect(re.escape(prompt.decode('latin1')));start=len(t.data)
                os.write(t.master,keys);observed.append((start,prefix,visible))
            if card==117:
                t.prompt();assert b'OBSERVED: Function 10 returned' not in t.data[start:]
            else:
                t.expect(re.escape(CONFIRM.decode('latin1')))
                for start,prefix,visible in observed:
                    if prefix is None:continue
                    delta=bytes(t.data[start:])
                    if visible is None:assert delta.startswith(prefix),(card,delta[:200],prefix)
                    else:
                        echo,sep,_=delta.partition(b'\r\nOBSERVED:')
                        assert sep and delta[len(echo):].startswith(prefix),(card,delta[:200],prefix)
                        assert display(bytes(t.data[:start])+echo)==display(bytes(t.data[:start])+visible),card
                os.write(t.master,b'Y');t.expect(f'{card:04d}  P  [RX]');t.prompt()
            rows.append({'card':f'{card:04d}','status':'PASS','keys_hex':[s[1].hex() for s in steps]})
            print('Console PASS',card,flush=True)
    finally:t.close()
    (out/'result.json').write_text(json.dumps({'status':'PASS','system_sha256':hashlib.sha256((src/'system.img').read_bytes()).hexdigest(),
        'suite_revision':REVISION,'program_sha256':hashlib.sha256(program).hexdigest(),'cards':rows,
        'scope':'Exact interactive input recipes and independent rendered echo comparisons; no external-device claims.'},indent=2)+'\n')
    print('PASS:',len(rows),'interactive console cards')


if __name__=='__main__':main()
