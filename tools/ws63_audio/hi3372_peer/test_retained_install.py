import struct
import tempfile
import unittest
from pathlib import Path

from retained_install import decode, retained, RANGES, projection


class RetainedTest(unittest.TestCase):
    def test_projection_boundaries(self):
        self.assertEqual(projection(50760,50800)['signed_ticks'],-40)
        self.assertEqual(projection(1,0x3fffffff)['forward_ticks'],2)
        for d in (0, -1, 1, 8000, 8001):
            self.assertEqual(projection(100+d,100)['within_project_range'],d in (1,8000))
        with self.assertRaises(ValueError):
            projection(0x40000000,0)

    def test_dwarf_layout(self):
        data = {k:bytearray(size) for k,(_,size) in RANGES.items()}
        data['phy'][72+30]=2
        struct.pack_into('<I',data['phy'],72+36,0x123456)
        struct.pack_into('<HH',data['phy'],72+58,26,32781)
        # Both radio timestamps have two bytes of trailing padding.
        struct.pack_into('<H',data['config'],56+46,0xffcc)
        struct.pack_into('<HB',data['config'],56+48,7,1)
        data['config'][107:117] = bytes(range(10))
        row = decode(data)
        self.assertEqual((row['first']['acb'],row['first']['valid'],row['first']['sed']),
                         (7,1,'00010203040506070809'))
        self.assertEqual((row['phy']['crc'],row['phy']['sed156']),(0x123456,32781))
        data['phy'][0] = 1
        with self.assertRaises(ValueError):
            decode(data)

    def test_geometry_and_running_cpu(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            lines = ['adapter serial 23121309','set WS63_FLASH 0']
            for name,(addr,num) in RANGES.items():
                path=d/(name+'.bin')
                path.write_bytes(bytes(num))
                lines.append(f'ws63_ap1_dump {{{path}}} {addr:#x} {num:#x}')
            cfg=d/'readback.cfg'
            log=d/'openocd.log'
            log.write_text('CODE_BEGIN=running\nCODE_END=running\n')
            cfg.write_text('\n'.join(lines))
            self.assertEqual(sum(map(len,retained(d).values())),428)
            for original,bad in [('23121309','23121305'),('0xa25910','0xa25914'),('0x90','0x91')]:
                cfg.write_text('\n'.join(lines).replace(original,bad))
                with self.assertRaises(ValueError):
                    retained(d)
            cfg.write_text('\n'.join(lines))
            log.write_text('CODE_BEGIN=running\nCODE_END=halted\n')
            with self.assertRaises(ValueError):
                retained(d)
