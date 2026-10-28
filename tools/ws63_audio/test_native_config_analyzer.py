#!/usr/bin/env python3
"""Reject self-reported success with wrong generation/syncword/incomplete start."""
import unittest
import tempfile
import json
from pathlib import Path
from unittest.mock import patch
from analyze_native_config import constructor_check, local_phase, timing_check
from syncword_reference import encode


class EvidenceTest(unittest.TestCase):
    def test_phase_wrap_and_invalid_timestamps(self):
        generation=0x3ffffff0
        raw=(f'[ISO] APP_RX generation={generation} length=16 sequence=1 valid=1 irq=0 coarse=6 fine=120\n').encode()
        result=local_phase(raw,generation,80)
        self.assertEqual(result['median_us'],2870)
        for old,new in ((b'valid=1',b'valid=0'),(b'irq=0',b'irq=1'),(b'fine=120',b'fine=125')):
            self.assertIsNone(local_phase(raw.replace(old,new),generation,80))
        self.assertIsNone(local_phase(raw,generation+1,80))
        self.assertIsNone(local_phase(b'',generation,80))

    def test_differential_timing_rejects_wrong_profile_and_clock(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);base=root/'artifacts/ws63-iso/base';current=root/'artifacts/ws63-iso/current'
            base.mkdir(parents=True);current.mkdir()
            config=(f'[NATIVE] CONFIG status=0 native=0 id=0 generation=1000 installed=1 scheduler=1 retained=0 '
                    f'syncword={encode(0x123456,0):08x} diagnostic=1 normal_negotiation=0\n').encode()
            baseline=config+b'[ISO] APP_RX generation=1000 length=16 sequence=1 valid=1 irq=0 coarse=1019 fine=120\n'
            profile=b'[NATIVE] TIMING group_ticks=80 event_ticks=46 first_offset_ticks=23 reservation_ticks=46\n'
            observation=profile+b'[ISO] APP_RX generation=1000 length=16 sequence=1 valid=1 irq=0 coarse=1022 fine=120\n'
            meta={'master':'23121301','master_anchor':1000,'expected_firmware':'r44config','preparation':{'23121301':{'fine':0}}}
            (base/'result.json').write_text(json.dumps(meta));(base/'23121301.candidate.txt').write_bytes(baseline)
            for sn in ('23121301','23121305'): (current/f'{sn}.candidate.txt').write_bytes(observation)
            with patch('analyze_native_config.ROOT',root):
                self.assertTrue(timing_check(current,meta,'base')['pass'])
                self.assertFalse(timing_check(current,meta,None)['pass'])
                for changed in (observation.replace(b'fine=120',b'fine=123'),
                                observation.replace(b'first_offset_ticks=23',b'first_offset_ticks=20'),
                                observation+profile):
                    (current/'23121301.candidate.txt').write_bytes(changed)
                    self.assertFalse(timing_check(current,meta,'base')['pass'])
                (current/'23121301.candidate.txt').write_bytes(observation)
                meta['preparation']['23121301']['fine']=1
                self.assertFalse(timing_check(current,meta,'base')['pass'])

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
