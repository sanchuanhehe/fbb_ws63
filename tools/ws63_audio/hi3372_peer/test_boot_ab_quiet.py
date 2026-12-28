"""No probe. Check the exact d414dda1 public snapshot and every nonempty slot."""
import hashlib
import unittest
import boot_ab_quiet as q


class TerminalOwner(unittest.TestCase):
    def test_selective_size(self):
        reads=q.scalars()
        self.assertEqual((len(reads),sum(n for _,n,_ in reads.values())),(22,68))
        raw={f'check-{k}.bin':v.to_bytes(n,'little') for k,(_,n,v) in reads.items()}
        self.assertEqual(q.verify_status(raw.__getitem__)['icb.credit'],16)
        for k,value in raw.items():
            with self.subTest(k=k),self.assertRaises(ValueError):
                q.verify_status((raw|{k:bytes([value[0]^1])+value[1:]}).__getitem__)
        for i in range(12):
            self.assertEqual(reads[f'slot{i:02}.state'],(0x60011dd8+328*i,4,0))

    def test_no_boot_or_second_halt(self):
        text=q.program()
        self.assertEqual(hashlib.sha256(text).hexdigest(),
                         '5e104d71e846f807cc498ff52780b0c427117a946068bf3abfec4913e55e28d4')
        self.assertEqual(text.count(b'check-'),22)
        self.assertEqual(text.count(b'\n        halt\n'),1)
        self.assertNotIn(b'chip_reset',text)
        self.assertNotIn(b'write_memory',text)
        self.assertEqual(text.count(b'hi3372_debug_release'),1)
        self.assertIn(q.w.fg.SIGNED.encode(),text)
