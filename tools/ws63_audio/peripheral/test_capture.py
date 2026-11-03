import tempfile
import copy
import unittest
from pathlib import Path
import numpy as np
from inspect_capture import inspect, gpio08_mapping


class CrossDataTest(unittest.TestCase):
    def test_gpio08_mapping_requires_signature_restoration_and_overlap(self):
        for serial, channel in (('23121305', 24), ('23121301', 25)):
            result = {'sample_rate': 1_000_000, 'samples': 20_000_000, 'raw_bytes': 80_000_000,
                      'channels': [{'channel': i, 'initial': 0, 'edge_count': 0,
                                    'high_samples': 0, 'first_edge_samples': []} for i in range(32)]}
            result['channels'][channel].update(edge_count=6, high_samples=330_000,
                first_edge_samples=[100_000, 210_000, 280_000, 390_000, 460_000, 570_000])
            metadata = dict(serial=serial, operation='gpio', pins='gpio08', dut_rc=0, capture_rc=0,
                            dut_start_monotonic=1.1, dut_end_monotonic=2.0)
            dut = 'GPIO_BEGIN pin=8 direction=0xff input=0x0\n' + (
                'GPIO_HIGH pin=8 sample=0x1 0xfe\nGPIO_LOW pin=8 sample=0x0 0xfe\n')*3 + (
                'GPIO_END pin=8 restored_direction=0xff\n')
            log = ('event=103 monotonic_us=1000000\nevent=102 monotonic_us=21000000\n'
                   'read_config=30000 value=uint64 1000000\nread_config=30008 value=false\n'
                   'bytes=80000000 ended=1 failed=0\n')
            observe = lambda c=result,m=metadata,d=dut,l=log: gpio08_mapping(c,m,d,l)
            self.assertTrue(observe()['gpio_mapping_verified'])
            self.assertFalse(observe()['full_acceptance'])
            for m in (dict(metadata,serial='23121300'),dict(metadata,pins='spare'),
                      dict(metadata,dut_rc=1),dict(metadata,dut_start_monotonic=0.9),
                      dict(metadata,dut_end_monotonic=22)):
                self.assertFalse(observe(m=m)['gpio_mapping_verified'])
            for d in ('',dut.replace('restored_direction=0xff','restored_direction=0xfe'),
                      dut.replace('GPIO_HIGH','GPIO_MISSING',1)):
                self.assertFalse(observe(d=d)['gpio_mapping_verified'])
            for l in (log.replace('failed=0','failed=1'),log.replace('value=false','value=true'),
                      log.replace('uint64 1000000','uint64 2000000')):
                self.assertFalse(observe(l=l)['gpio_mapping_verified'])
            for key,value in (('edge_count',8),('initial',1),('high_samples',1),
                              ('first_edge_samples',[1,2,3,4,5,6])):
                bad=copy.deepcopy(result);bad['channels'][channel][key]=value
                self.assertFalse(observe(c=bad)['gpio_mapping_verified'])
            bad=copy.deepcopy(result);bad['channels'][49-channel]['edge_count']=6
            self.assertFalse(observe(c=bad)['gpio_mapping_verified'])

    def test_channel_and_bit_order_across_word_boundary(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'raw'
            raw = np.zeros((2, 32, 8), dtype=np.uint8)
            raw[0, 3, 7] = 128
            raw[1, 3, 0] = 1  # bit63 and bit64: one pulse across two words
            raw[1, 31, 0] = 4  # channel31, sample66
            raw.tofile(p)
            r = inspect(p)
            self.assertEqual(r['channels'][3]['first_edge_samples'], [63, 65])
            self.assertEqual(r['channels'][31]['first_edge_samples'], [66, 67])
            self.assertEqual(r['channels'][2]['edge_count'], 0)
            self.assertFalse(r['gpio_mapping_verified'])

    def test_partial_and_empty_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'raw'
            for data in (b'', bytes(255), bytes(257)):
                p.write_bytes(data)
                with self.assertRaises(ValueError):
                    inspect(p)


if __name__ == '__main__':
    unittest.main()
