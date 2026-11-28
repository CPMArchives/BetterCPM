"""Build the common portable utilities and fit them to native Kaypro data disks."""
import hashlib,json,subprocess,sys
from pathlib import Path
from build_utilities import BUILDERS
from kaypro_media import image
ROOT=Path(__file__).resolve().parents[1]


def build(assembler,out,sides,payload):
    util=ROOT/'build/utilities'
    data_surface=bytes(160*128)
    for builder in BUILDERS:
        if builder in ('fdb','disk_utilities','rsx_utilities','stat'):continue
        subprocess.run([sys.executable,'-B',str(ROOT/'tools'/f'build_{builder}.py'),
                        '--assembler',str(assembler)],cwd=ROOT,check=True)
    from component_registry import utility_identities
    files={name+'.COM':(util/(name+'.COM')).read_bytes() for name in utility_identities()
           if (util/(name+'.COM')).is_file() and name not in ('CONFIG','SYSGEN','DUP','SYSBUILD','FDB')}
    files.update({p.name:p.read_bytes() for p in util.iterdir() if p.suffix.upper() in ('.OVL','.HLB','.HLP','.HIX')
                  and p.name not in ('FDBVIEW.OVL','PDSCONF.OVL')})
    files.update({n:(ROOT/'build/help'/n).read_bytes() for n in ('HELP.COM','HELP.LBR')})
    # Keep runtime companions on the same disk as their owning utility.
    groups=[]
    for owner,companions in [('HELP.COM',['HELP.LBR']),('NOAH.COM',['NOAH.OVL'])]:
        names=[n for n in [owner]+companions if n in files]
        groups.append([(n,files.pop(n)) for n in names])
    groups += [[(n,d)] for n,d in sorted(files.items())]
    disks=[];current=[]
    for group in groups:
        try:image(sides,data_surface,current+group)
        except ValueError as error:
            if not current:raise ValueError('Utility group cannot fit native media: '+str(error))
            disks.append(current);current=[]
            image(sides,data_surface,group)
        current+=group
    if current:disks.append(current)
    manifest=[]
    for i,entries in enumerate(disks,1):
        name=f'utilities-{i:02}.logdisk'
        data=image(sides,data_surface,entries)
        (out/'disks'/name).write_bytes(data)
        manifest.append({'disk':name,'bootable':False,'sha256':hashlib.sha256(data).hexdigest(),
            'files':{n:{'bytes':len(d),'cpm_sha256':hashlib.sha256(d.ljust((len(d)+127)//128*128,b'\x1a')).hexdigest()} for n,d in entries}})
    (out/'utilities-manifest.json').write_text(json.dumps({'scope':'engineering utility media; qualification results separate','disks':manifest},indent=2)+'\n')
