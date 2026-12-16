import struct
import unittest
import host_wall


def record(**fields):
    h = dict(version=1, last_stage=22, parent=17, generation=4, first_post=40,
             last_post=231, posts=192, marked=65, marked_wall=650, marked_irq=65,
             wall_us=1920, irq_us=192, first_lo=0xfffffff0, last_hi=1, last_lo=2016,
             dirty=160, host_pending=140, source_pending=80, rx_pending=95, host_only=40,
             signals=150, with_timer=130, multiple=18, peak_signals=3)
    h.update(fields)
    values = [h.get(k, 0) for k in host_wall.HEADER]
    values += [192, 192, 0, 1, 192, 1344, 192, 11] + [0]*80
    values += [245, 384, 0, 10] + [0]*8 + [1]
    return struct.pack('<127I', *values)


class HostWallTest(unittest.TestCase):
    def test_sealed_record_crosses_clock_low_word(self):
        data = record()
        result = host_wall.decode(data, data)
        self.assertEqual(result['elapsed_us'], 2032)
        self.assertEqual(result['outside_posts_us'], 112)
        self.assertEqual(result['residual_us'], 1728)
        self.assertEqual(result['stages']['periodic']['intervals'], 245)
        self.assertEqual(result['stages']['entry']['irq_us'], 192)

    def test_torn_missing_and_invalid(self):
        data = record()
        for other in (data[:-1], record(parent=1), data[:-4]+bytes(4)):
            with self.assertRaises(ValueError):
                host_wall.decode(data, other)
        for diff in (dict(version=2), dict(posts=191), dict(errors=1), dict(irq_us=191),
                     dict(first_post=41), dict(wall_us=1919), dict(generation=0),
                     dict(host_only=120), dict(host_pending=75), dict(marked_irq=193),
                     dict(last_hi=0), dict(peak_signals=5), dict(signals=145)):
            with self.subTest(diff=diff), self.assertRaises(ValueError):
                host_wall.decode(record(**diff), record(**diff))
        for word in (26, 29, 30, 114, 115, 117, 126):
            corrupted = bytearray(data)
            struct.pack_into('<I', corrupted, word*4, 0)
            with self.subTest(word=word), self.assertRaises(ValueError):
                host_wall.decode(corrupted, corrupted)


if __name__ == '__main__':
    unittest.main()
