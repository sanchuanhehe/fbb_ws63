#!/usr/bin/env python3
"""Reject self-reported success with wrong generation/syncword/incomplete start."""
import unittest
from analyze_native_config import constructor_check
from syncword_reference import encode


class EvidenceTest(unittest.TestCase):
    def test_constructor_counterexamples(self):
        good=(f'[NATIVE] CONFIG status=0 native=0 id=2 generation=123 installed=1 scheduler=1 retained=0 '
              f'syncword={encode(0x123456,0):08x} diagnostic=1 normal_negotiation=0\r\n').encode()
        self.assertTrue(constructor_check(good,123)['pass'])
        self.assertFalse(constructor_check(good,124)['pass'])
        for old,new in ((b'status=0',b'status=-1'),(b'native=0',b'native=31'),
                        (b'id=2',b'id=65535'),(b'installed=1',b'installed=0'),
                        (b'scheduler=1',b'scheduler=0'),(b'retained=0',b'retained=1'),
                        (f'{encode(0x123456,0):08x}'.encode(),b'78000014'),
                        (b'diagnostic=1',b'diagnostic=0')):
            with self.subTest(field=old): self.assertFalse(constructor_check(good.replace(old,new),123)['pass'])
        self.assertFalse(constructor_check(b'',123)['pass'])
        self.assertFalse(constructor_check(good+good,123)['pass'])
        self.assertFalse(constructor_check(good+good.replace(b'diagnostic=1',b'diagnostic=0'),123)['pass'])


if __name__=='__main__': unittest.main()
