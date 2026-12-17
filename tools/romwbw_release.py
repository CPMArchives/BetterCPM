"""Independent filesystem readback and inventory for the RomWBW release image."""
from platform_release import VERSION
import hashlib, json, subprocess

REQUIRED={'ED.COM','TED.COM','SEARCH.COM','SQ.COM','USQ.COM','CR.COM','UNCR.COM',
          'LZH.COM','UNLZH.COM','ZSM4.COM','LINK.COM','FORMAT.COM','SYSTEM.SYS',
          'ZSM4COPY.TXT','LINKCOPY.TXT','NOAH.OVL','HELP.LBR'}
PRIVATE={'AFILE.COM','ATPA.COM','AIOTEST.COM','AFAILIO.COM'}


def audit_image(out,files):
    from romwbw_media import DISKDEFS
    names=[n for n,_ in files]
    if len(names)!=len(set(names)):raise ValueError('duplicate release filename')
    if not REQUIRED<=set(names):raise ValueError('missing release files: '+repr(REQUIRED-set(names)))
    if PRIVATE&set(names):raise ValueError('private probe in release image')
    (out/'diskdefs').write_text(DISKDEFS)
    subprocess.run(['fsck.cpm','-T','raw','-f','bettercpm-romwbw','-n',str(out/'system.img')],cwd=out,check=True)
    records=[]
    for name,data in files:
        path=out/'readback.bin'
        subprocess.run(['cpmcp','-T','raw','-f','bettercpm-romwbw',str(out/'system.img'),'0:'+name,str(path)],cwd=out,check=True)
        actual=path.read_bytes();expected=data.ljust((len(data)+127)//128*128,b'\x1a')
        if actual!=expected:raise ValueError('release readback differs: '+name)
        records.append({'name':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),
                        'cpm_sha256':hashlib.sha256(actual).hexdigest()});path.unlink()
    (out/'release.json').write_text(json.dumps({'status':'CANDIDATE; runtime qualification pending',
        'version':VERSION,'target':'romwbw','system_sha256':hashlib.sha256((out/'system.img').read_bytes()).hexdigest(),
        'included':records,'private_diagnostics':False,
        'excluded_platform_tools':['FDB','DUP','SYSBUILD','floppy format catalogs']},indent=2)+'\n')
