#!/usr/bin/env python3
"""Verify common sources and compare executable bodies at matching RAM addresses."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from build_distribution import prepare_profile,source_identity
from build_profiles import PROFILES,context_environment

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--imsai-root',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
    profile=PROFILES['cpmsim-imsai-compare'];identity=source_identity(profile)
    root=prepare_profile(out/'comparison','z80pack',identity,profile)
    env=context_environment(root/'build/profile/context.json',root/'src/system/layout.inc')
    collection=a.imsai_root/'build/imsai/release/collection.json'
    state=json.loads(collection.read_text())['identity_state'] if collection.exists() else 'development'
    assert state in ('assigned','development'),'unknown identity state'
    env['BETTERCPM_IDENTITY_STATE']=state
    with (out/'build.log').open('w') as log:
        for name in ('bdos','ccp','rcp_cpx','fileloader'):
            subprocess.run([sys.executable,'-B',str(root/'tools'/f'build_{name}.py')],cwd=root,env=env,
                           stdout=log,stderr=subprocess.STDOUT,check=True)
    results=[]
    for relative in ('build/bdos/bdos.bin','build/ccp/ccp.bin','build/cpx/rcp.bin','build/system/fileloader.bin'):
        left=(root/relative).read_bytes();right=(a.imsai_root/relative).read_bytes()
        if relative!='build/ccp/ccp.bin':assert left==right,'shared executable body differs at matched addresses: '+relative
        results.append({'artifact':relative,'comparison_bytes':len(left),'imsai_bytes':len(right),'comparison_sha256':hashlib.sha256(left).hexdigest(),'imsai_sha256':hashlib.sha256(right).hexdigest(),'status':'IDENTICAL' if left==right else 'PLATFORM_FOREIGN_HOOK_REBINDING'})
    baseline='55612e001027bce02978d1cd010ee56e63549402'
    sources={}
    for folder in ('src/bdos','src/ccp','src/cpx'):
        for path in sorted((ROOT/folder).rglob('*')):
            if not path.is_file():continue
            relative=str(path.relative_to(ROOT))
            expected=(a.imsai_root/relative).read_bytes()
            assert expected==path.read_bytes()==(root/relative).read_bytes(),'shared source differs: '+relative
            sources[relative]=hashlib.sha256(expected).hexdigest()
    report={'status':'PASS','identity_state':state,'mainline_base':baseline,'artifacts':results,'shared_core_sources':sources,'comparison_profile':identity['profile'],
            'reuse_boundary':'BDOS, RCP and file loader build identically for the common cpmsim sources linked at matching addresses. CCP shares exactly the same source, with the IMSAI foreign-hook rebinding conditional enabled. Compatibility fixes change shared sources: historical executable equivalence is not claimed. All required cards and platform gates must be rerun on the new media.'}
    (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: common sources verified; BDOS, RCP and file loader identical at matched addresses; CCP platform hook conditional recorded')


if __name__=='__main__':main()
