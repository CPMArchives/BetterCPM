"""Build the fixed-profile installer from shared BCST, CRC and file-copy routines."""
import binascii,json,struct
from pathlib import Path
from system_layout import LAYOUT as L
ROOT=Path(__file__).resolve().parents[1]


def build(component,payload,files,bios_symbols,sides):
    source=(ROOT/'src/platform/kaypro/sysgen.mac').read_text()
    common=(ROOT/'src/platform/romwbw/sysgen.mac').read_text()
    copy=common[common.index('SG_FILES:\n'):common.index('SG_NONEM:\n')]
    helper=(ROOT/'src/platform/romwbw/utility.inc').read_text()
    helper=helper[:helper.index('U_IO:\n')]+helper[helper.index('U_PREFIX:\n'):]
    helper=helper.replace("DB 'BDCF',6,4,0,64","DB 'BDCF',5,2,2,64")
    helper=helper.replace('Requires matching BetterCP/M RomWBW block API.','Requires matching BetterCP/M Kaypro system.')
    source=source.replace('; @shared-file-copy@',copy).replace('; @utility-helpers@',helper)
    io_offset=8*128+bios_symbols['IO_COLD']+1-L['SYSTEM']
    normalized=bytearray(payload)
    normalized[128:384]=bytes(256);normalized[io_offset]=0
    expected=binascii.crc_hqx(normalized,0xffff)
    definitions=f'SG_IOOFF EQU {io_offset}\nSG_SURFCRC EQU {expected}\nSG_DIRBASE EQU {200 if sides==1 else 240}\n'
    definitions+=''.join(f'{name} EQU {bios_symbols[symbol]}\n' for name,symbol in
                        [('SG_BDRV','BIO_DRIVE'),('SG_BDMA','BIO_DMA'),('SG_BTRK','BIO_TRACK'),('SG_BSEC','BIO_SECTOR')])
    manifest=[(name,data) for name,data in files]+[('SYSGEN.COM',None)]
    def listing(self_records):
        text=f'SG_COUNT EQU {len(manifest)}\nSG_LIST:\n'
        report=[]
        for name,data in manifest:
            stem,ext=name.split('.')
            encoded=(stem.ljust(8)+ext.ljust(3)).encode('ascii')
            if data is None:crc,records=0xffff,self_records
            else:
                padded=data.ljust((len(data)+127)//128*128,b'\x1a')
                crc,records=binascii.crc_hqx(padded,0xffff),len(padded)//128
            row=encoded+struct.pack('<HHB',crc,records,1)
            text+='        DB '+','.join(map(str,row))+'\n'
            report.append({'name':name,'crc16':crc,'records':records})
        return text,report
    table,_=listing(0)
    first=component('sysgen-pre',definitions+source.replace('; @installer-manifest@',table),0x100,0x2c00)
    records=(len(first)+127)//128
    table,report=listing(records)
    data=component('sysgen',definitions+source.replace('; @installer-manifest@',table),0x100,0x2c00)
    if (len(data)+127)//128!=records:raise ValueError('Installer manifest moved its record count')
    padded=bytearray(data.ljust(records*128,b'\x1a'))
    prefix=binascii.crc_hqx(padded[:-2],0xffff)
    for seal in range(65536):
        tail=struct.pack('<H',seal)
        if binascii.crc_hqx(tail,prefix)==0xffff:
            padded[-2:]=tail;break
    else:raise ValueError('Cannot seal installer CRC')
    if binascii.crc_hqx(padded,0xffff)!=0xffff:raise ValueError('Installer seal mismatch')
    out=ROOT/'build/kaypro'
    (out/'SYSGEN.COM').write_bytes(padded)
    (out/'install-manifest.json').write_text(json.dumps({'normalized_surface_crc16':expected,
             'io_operand_offset':io_offset,'source_records':160,'files':report},indent=2)+'\n')
    return ('SYSGEN.COM',bytes(padded))
