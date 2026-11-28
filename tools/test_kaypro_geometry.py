#!/usr/bin/env python3
"""The public fixed binding must describe the same cylinders/sides as native I/O."""
import unittest
from kaypro_media import binding,parameters


class Geometry(unittest.TestCase):
    def test_legacy_descriptor_matches_native_record_map(self):
        for sides in (1,2):
            p=parameters(sides)
            for unit in (0,1):
                b=binding(sides,unit)
                self.assertEqual(b[0],unit)
                self.assertEqual(int.from_bytes(b[1:3],'little'),40*sides)
                self.assertEqual(tuple(b[16:19]),(40,10,2))
                for track in (0,1,19,39):
                    for record in range(40*sides):
                        # Legacy ABI 5 bit 6 means surface tracks, bit 5 cylinder tracks.
                        cylinder=track//2 if b[19]&0x40 and not b[19]&0x20 else track
                        sector,quarter=divmod(record,4)
                        side,slot=divmod(sector,10)
                        sector_id=b[20+slot]+(10*side if b[19]&8 else 0)
                        self.assertEqual((cylinder,side,sector_id,quarter),
                                         (track,record//40,record//4,record%4))
                self.assertEqual(p['blocks']*p['block'],(40-p['off'])*40*sides*128)


if __name__=='__main__':unittest.main()
