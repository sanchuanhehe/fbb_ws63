"""Counterexamples for packed timer remap evidence, no device access."""
import struct
import unittest
from audit_timer import patch_check

class TimerPatch(unittest.TestCase):
    def test_exact_target_and_missing_or_corrupt_remap(self):
        data=bytearray(0xb00);target=0xa0ef8a;delta=target-0x10a2e4
        hi=(delta+0x800)&0xfffff000;lo=delta&0xfff
        struct.pack_into('<II',data,0x450,hi|0x317,(lo<<20)|0x30067)
        struct.pack_into('<I',data,0xa14,0x14c000);struct.pack_into('<I',data,0xa3c,0x10a2e5)
        self.assertEqual(patch_check(data,target)['target'],hex(target))
        for offset in (0x450,0x454,0xa14,0xa3c):
            bad=data[:];bad[offset]^=1
            with self.assertRaises(ValueError):patch_check(bad,target)
        with self.assertRaises(ValueError):patch_check(data,target+2)
        with self.assertRaises(ValueError):patch_check(data[:0x500],target)

if __name__=='__main__':unittest.main()
