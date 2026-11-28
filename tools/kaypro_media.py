"""Kaypro II/IV native 512-byte-sector media, cylinder-major, no filesystem skew."""
import struct


def parameters(sides):
    if sides not in (1,2): raise ValueError('Kaypro media requires one or two sides')
    reserved = 5 if sides==1 else 3
    block = 1024 if sides==1 else 2048
    return {'sides':sides,'spt':40*sides,'off':reserved,'block':block,
            'blocks':(40-reserved)*sides*5120//block,'directory_entries':64}


def binding(sides, unit=0):
    p=parameters(sides)
    b=bytearray(64)
    if unit not in (0,1): raise ValueError("Invalid Kaypro unit")
    b[0]=unit
    struct.pack_into('<H',b,1,p['spt'])
    b[3:6]=bytes((3,7,0) if sides==1 else (4,15,1))
    struct.pack_into('<HH',b,6,p['blocks']-1,63)
    b[10]=0xc0 if sides==1 else 0x80
    struct.pack_into('<HH',b,12,16,p['off'])
    b[16:20]=bytes((40,10,2,0x80 if sides==1 else 0xA8))
    b[20:30]=bytes(range(10))
    # Legacy ABI-5 flags: MFM 80h; DS cylinder-track 20h, continuous side-one IDs 08h.
    return bytes(b)


def image(sides,payload,files):
    p=parameters(sides)
    if len(payload)!=160*128: raise ValueError('Expected common 160-record carrier surface')
    data=bytearray(b'\xe5'*(40*sides*5120))
    data[:len(payload)]=payload
    directory=p['off']*p['spt']*128
    block=p['block']
    next_block=2048//block
    entry_index=0
    seen=set()
    for filename,contents in files:
        name,ext=filename.upper().split('.')
        if not 1<=len(name)<=8 or not 1<=len(ext)<=3 or filename.upper() in seen:
            raise ValueError('Invalid/duplicate 8.3 name: '+filename)
        seen.add(filename.upper())
        records=(len(contents)+127)//128
        padded=contents.ljust(records*128,b'\x1a')
        # One directory entry covers 16 blocks: 16K SS, 32K DS (EXM=1).
        extent_capacity=16*block//128
        for part in range(max(1,(records+extent_capacity-1)//extent_capacity)):
            if entry_index>=64: raise ValueError('Directory full')
            count=min(extent_capacity,max(0,records-part*extent_capacity))
            entry=bytearray(32)
            entry[1:12]=(name.ljust(8)+ext.ljust(3)).encode('ascii')
            logical_extent=part*(extent_capacity//128)+(max(count,1)-1)//128
            entry[12],entry[14]=logical_extent&31,logical_extent>>5
            entry[15]=((count-1)%128)+1 if count else 0
            for slot in range((count*128+block-1)//block):
                if next_block>=p['blocks']: raise ValueError('Filesystem full')
                entry[16+slot]=next_block
                chunk=padded[part*extent_capacity*128+slot*block:part*extent_capacity*128+(slot+1)*block]
                at=directory+next_block*block
                data[at:at+len(chunk)]=chunk
                next_block+=1
            at=directory+entry_index*32
            data[at:at+32]=entry
            entry_index+=1
    footer=f'5m512z10p{sides}s40t1d2i1l0h\n'.encode().ljust(128,b'\0')
    return bytes(data)+footer


def diskdefs(sides):
    p=parameters(sides)
    return f'''diskdef bettercpm-kaypro
 seclen 512
 tracks 40
 sectrk {10*sides}
 blocksize {p['block']}
 maxdir 64
 skew 0
 boottrk {p['off']}
 os 2.2
end
'''
