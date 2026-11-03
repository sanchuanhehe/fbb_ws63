import tempfile
import unittest
from pathlib import Path
import numpy as np
from inspect_capture import inspect


class CrossDataTest(unittest.TestCase):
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
