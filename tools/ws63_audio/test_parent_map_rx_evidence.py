import unittest

from parent_map_rx_evidence import RECORD, RECORDS, SLOT_BYTES, decode_slot, observations, read_commands


def snapshot(count, stage=1, phase=0):
    result = bytearray(SLOT_BYTES)
    result[:4] = (count * 2).to_bytes(4, 'little')
    for ordinal in range(max(1, count - RECORDS + 1), count + 1):
        RECORD.pack_into(result, 4 + (ordinal - 1) % RECORDS * RECORD.size,
                         ordinal, 1, 247760, 2895, 0, 2901, bytes.fromhex('feffbf0f00fcffffff3f'), stage, phase)
    return result


def point(index, slot, data):
    words = ' '.join(hex(int.from_bytes(data[i:i+4], 'little')) for i in range(0, len(data), 4))
    return f'MAP_RX_POINT {index}|{slot}|{words}\n'


def watchdog(count, resets=()):
    return dict(samples=[dict(index=i) for i in range(count)], rtc_backwards=resets, history_wdt_rises=resets)


class MapRXTest(unittest.TestCase):
    def test_controller_scope(self):
        _, rows = decode_slot(snapshot(3, stage=3, phase=5))
        self.assertEqual(rows[-1], dict(ordinal=3, generation=1, instant=247760, reference=2895,
                                       acb=0, event=2901, channel_map='feffbf0f00fcffffff3f', stage=3, phase=5))
        with self.assertRaises(ValueError):
            decode_slot(snapshot(1, stage=2, phase=5))
        data = snapshot(1)
        data[0] |= 1
        with self.assertRaises(ValueError):
            decode_slot(data)

    def test_overwrite_and_reset(self):
        raw = point(0, 0, snapshot(1)) + 'MAP_RX_IDLE 0|1|0x0\n'
        raw += point(1, 0, snapshot(10)) + 'MAP_RX_GAP 1|1|map RX write in progress\n'
        raw += 'MAP_RX_IDLE 2|0|0x0\n' + point(2, 1, snapshot(1))
        decoded = observations(raw, watchdog(3, resets=(2,)))
        self.assertEqual(decoded['recorder_overwrites'], [dict(index=1, slot=0, first=2, last=2)])
        self.assertEqual([r['ordinal'] for r in decoded['records']], [1, *range(3, 11), 1])
        self.assertEqual(decoded['records'][-1]['boot_epoch'], 1)
        self.assertEqual(len(decoded['gaps']), 1)
        self.assertEqual(decoded['missing'], [])

    def test_missing_and_duplicate(self):
        raw = point(0, 0, snapshot(1)) + 'MAP_RX_IDLE 1|0|0x0\n'
        data = observations(raw, watchdog(2))
        self.assertEqual(data['missing'], [(0, 1), (1, 1)])
        self.assertEqual(len(data['gaps']), 1)
        with self.assertRaises(ValueError):
            observations(raw + 'MAP_RX_IDLE 1|0|0x0\n', watchdog(2))

    def test_read_commands_use_only_bounded_reads(self):
        script = '\n'.join(read_commands(0xa01000, 2 * SLOT_BYTES // 4))
        self.assertIn('read_memory 0xa01000 32 65', script)
        self.assertIn('read_memory 0xa01104 32 65', script)
        self.assertEqual(script.count('read_memory'), 6)
        self.assertNotIn('write_memory', script)
        self.assertNotIn('halt', script)
        with self.assertRaises(ValueError):
            read_commands(0xa01000, 1)


if __name__ == '__main__':
    unittest.main()
