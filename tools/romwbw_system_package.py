"""BCSY 3/3: checked RomWBW reserved-surface package, streamed by SYSGEN."""
import json
from checked_system_package import crc, normalize, make as envelope, validate as check_envelope
from romwbw_media import configuration
from startup_record import parse

SIZE=131072
MASKS=((128,256),(2048,512),(32896,256))


def contract(prefix, layout, identity):
    if len(prefix)!=SIZE:raise ValueError('reserved surface length')
    return {'schema':3,'platform':'romwbw','format_tag':[3,3],'payload_bytes':SIZE,
            'system_base':layout['SYSTEM'],'compatibility_id':identity,
            'a_binding_offset':32768+1024+layout['TABLES']-layout['SYSTEM']+16,
            'masks':MASKS,'normalized_crc':crc(normalize(prefix,MASKS,size=SIZE))}


def editable(prefix,c):
    primary=prefix[128:384]
    parse(primary,system_base=c['system_base'])
    if primary!=prefix[32896:33152]:raise ValueError('saved startup/PDS mirrors differ')
    saved=prefix[2048:2560]
    if saved[7]&3!=1:raise ValueError('saved console route')
    if saved!=configuration(saved[6],saved[7],c_unit=saved[10],d_unit=saved[11]):
        raise ValueError('saved block configuration')


def make(prefix,c):
    editable(prefix,c)
    return envelope(prefix,c)


def validate(package,c):
    check_envelope(package,c)
    if any(package[10:16]) or any(package[98:126]):raise ValueError('reserved header bytes')
    editable(package[128:],c)
    return True


def write(prefix,layout,identity,out):
    c=contract(prefix,layout,identity)
    data=make(prefix,c);validate(data,c)
    (out/'romwbw-package.json').write_text(json.dumps(c,indent=2)+'\n')
    (out/'SYSTEM.SYS').write_bytes(data)
    return data,c
