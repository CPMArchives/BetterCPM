#!/usr/bin/env python3
"""Package exact qualified IMSAI 1.3 media with matching source and offline host tools."""
import argparse,hashlib,json,subprocess
from pathlib import Path
from package_cromemco import archive,encoded
from release_source import source_files,forbidden_digests,verify_members
from toolchain_distribution import companions
from imsai_media import image
ROOT=Path(__file__).resolve().parents[1]
sha=lambda b:hashlib.sha256(b).hexdigest()

def main():
 p=argparse.ArgumentParser(description=__doc__)
 for n in ['build-root','acceptance','required','emulator-root','output']:p.add_argument('--'+n,type=Path,required=True)
 a=p.parse_args();root=a.build_root.resolve();out=a.output.resolve();accept=a.acceptance.resolve();required=a.required.resolve();emu=a.emulator_root.resolve()
 commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
 if subprocess.check_output(['git','status','--porcelain','--untracked-files=no'],cwd=ROOT):p.error('commit source changes before packaging')
 state=json.loads((root/'profile-state.json').read_text())['source']
 if state['revision']!=commit:p.error('build differs from source HEAD')
 for n,h in state['inputs'].items():
  if sha((ROOT/n).read_bytes())!=h:p.error('changed build input: '+n)
 src=root/'build/imsai';release=src/'release';collection=json.loads((release/'collection.json').read_text());proof=json.loads((accept/'result.json').read_text());cards=json.loads((required/'result.json').read_text());system=next(v['sha256'] for v in collection['volumes'] if v['volume']=='System')
 if {v['volume'] for v in collection['volumes']}!={'System','Utilities-1','Utilities-2','Utilities-3'}:p.error('incomplete media collection')
 for v in collection['volumes']:
  if sha((release/v['image']).read_bytes())!=v['sha256']:p.error('accepted image bytes differ: '+v['image'])
 if collection.get('identity_state')!='assigned':p.error('release requires assigned identities')
 if proof['status']!='PASS' or len(proof['gates'])!=14 or any(g['exit_code'] for g in proof['gates'].values()) or proof['system_sha256']!=system:p.error('platform acceptance differs')
 if not cards['full_conformance'] or cards['tested_system_sha256']!=system or cards['combined_required_counts']!={'PASS':430,'FAIL':0,'BLOCKED':0}:p.error('required-card acceptance differs')
 ref=json.loads((required/'reference-abort/result.json').read_text())
 if ref['differences'] or not ref['cases']['imsai']['public_state']['abort_entered_public_wboot']:p.error('exact DRI abort contract is not qualified')
 candidate=json.loads((src/'candidate.json').read_text());maximum=(candidate['layout']['TPA']-256)//128*128
 if maximum!=57344:p.error('56 KiB COM capacity changed')
 for gate in ['runtime-formats','format-integrity','native-install']:
  if json.loads((accept/gate/'result.json').read_text())['status']!='PASS':p.error('failed '+gate)
 native=(emu/'imsaisim/imsaisim').read_bytes()
 if sha(native)!=proof['simulator_sha256'] or sha(native)!=cards['simulator_sha256']:p.error('emulator differs from acceptance')
 out.mkdir(parents=True,exist_ok=False)
 files=source_files(ROOT)
 files={n:d for n,d in files.items() if not n.startswith('docs/') or not n.startswith(('docs/engineering/evidence/','docs/releases/evidence/')) and Path(n).suffix.lower() in ['.md','.txt','.json','.tsv','.py','.mac','.inc','.fdf','.html','.css']}
 verify_members(files,forbidden_digests(ROOT))
 manifest={n:sha(d) for n,d in sorted(files.items())};identity={'source_commit':commit,'target':'imsai','version':'1.3','status':'qualified additive platform packages; publication separate','selected_sources_sha256':sha(encoded(manifest))}
 files['SOURCE-FILES.json']=encoded(manifest);files['SOURCE-IDENTITY.json']=encoded(identity)
 for path in (root/'build/utilities').iterdir():
  if path.suffix.lower() in ['.json','.mac']:files['native/utilities/'+path.name]=path.read_bytes()
 for path in (root/'build/ccp').glob('*.mac'):files['native/ccp/'+path.name]=path.read_bytes()
 # Exact recorded host assembler is optional for running, and supplied for
 # byte-identical macOS-arm64 OS rebuilds; original upstream MIT notices follow.
 files['Host/prebuilt/macos-arm64/z80asm']=(Path.home()/'bin/z80asm').read_bytes()
 files['Host/ASSEMBLER.json']=encoded({'sha256':sha(files['Host/prebuilt/macos-arm64/z80asm']),'version':'2.1','binary_source_revision':'unknown; compatible pinned upstream source supplied separately','upstream_revision':'91fd28eb04e675c2127df88ed3f40675e15282e2'})
 source_record=archive(out/'BetterCPM-1.3-IMSAI-Source.zip',{'BetterCPM-source/'+n:d for n,d in files.items()})
 media={}
 for v in collection['volumes']:
  data=(release/v['image']).read_bytes();assert sha(data)==v['sha256'];media['Media/'+v['image']]=data
 media['Media/BetterCPM-1.3-IMSAI-Work.dsk']=image(bytes(20480),[])
 for n in ['diskdefs','system.conf','collection.json']:media['Media/'+n]=(release/n).read_bytes()
 media['Run-IMSAI.py']=(ROOT/'tools/imsai/run.py').read_bytes();media['Run-IMSAI.command']=(ROOT/'tools/imsai/Run-IMSAI.command').read_bytes();media['Host/prebuilt/macos-arm64/imsaisim']=native
 for n in ['mpu-a-rom.hex','mpu-b-rom.hex']:media['Host/roms/'+n]=(emu/'imsaisim/roms'/n).read_bytes()
 media['Host/EMULATOR-BUILD.json']=(emu/'build-receipt.json').read_bytes()
 for n in ['tools/imsai/prepare.py','tools/imsai/absent-video.c','third_party/z80pack/imsai-offline.tar.gz','third_party/z80pack/imsai-offline.json','third_party/z80pack/LICENSE']:media['Host/'+n]=(ROOT/n).read_bytes()
 for n,d in companions(ROOT).items():media['Source-Notices/'+n]=d
 for path in list(ROOT.glob('LICENSE*'))+[ROOT/'COPYING',ROOT/'NOTICE']:
  if path.is_file():media['Source-Notices/'+path.name]=path.read_bytes()
 for path in (ROOT/'LICENSES').iterdir():
  if path.is_file():media['Source-Notices/LICENSES/'+path.name]=path.read_bytes()
 media['IMSAI-INSTALLATION.md']=(ROOT/'docs/platform/IMSAI-INSTALLATION.md').read_bytes();media['README.txt']=(ROOT/'packaging/1.3/README-IMSAI.txt').read_bytes();media['SOURCE-IDENTITY.json']=encoded(identity)
 media['SOURCE-OFFER.txt']=b'Complete matching maintained OS/utilities source, prepared native inputs, original imported sources and notices accompany this archive as BetterCPM-1.3-IMSAI-Source.zip. Download both archives. Offline pinned emulator/assembler sources are also under Host/third_party/z80pack. ZSM4 corresponding source and LINK permission accompany this media archive. See SOURCE-IDENTITY.json for the exact frozen commit.\n'
 for prefix,folder in [('Platform',accept),('Required',required)]:
  for path in sorted(folder.rglob('*')):
   if path.is_file() and (path.name in ['result.json','transcript.txt','required-results.tsv'] or path.parent==folder and path.suffix=='.log') and not {'comparison','history'} & set(path.relative_to(folder).parts):media['Evidence/'+prefix+'/'+str(path.relative_to(folder))]=path.read_bytes()
 verify_members(media,forbidden_digests(ROOT))
 media_record=archive(out/'BetterCPM-1.3-IMSAI.zip',{'BetterCPM-1.3-IMSAI/'+n:d for n,d in media.items()})
 ledger={'status':'PASS; prepared for review, not published','version':'1.3','source':identity,'maximum_default_com_bytes':maximum,'runtime_formats':'bounded ABI-5 preserved; native format and integrity gates PASS','collection':collection,'acceptance':proof,'required':{k:v for k,v in cards.items() if k!='cards'},'assets':[media_record,source_record],'existing_1_3_assets':'unchanged; additive IMSAI platform assets only'}
 (out/'IMSAI-RELEASE.json').write_bytes(encoded(ledger));(out/'SHA256SUMS-IMSAI-1.3.txt').write_text(''.join(v['sha256']+'  '+v['name']+'\n' for v in [media_record,source_record])+sha((out/'IMSAI-RELEASE.json').read_bytes())+'  IMSAI-RELEASE.json\n');print(out)
if __name__=='__main__':main()
