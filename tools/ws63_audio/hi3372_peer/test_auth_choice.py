import struct
import unittest

import auth_choice


def retained():
    raw = (b'[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=0 auth=1 enc=0 protection=0 initiator=0 irq=0\r\n'
           b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=1 conn=0 acb=0 auth_seen=1 pair_seen=1 protection=3840 sealed=1 irq=0\r\n'
           b'[AUDIOPCM] RX_EVENT_BLOCK version=1\r\n'
           b'[AUDIOPCM] RX_EDGE_SCOPE version=1 generation=1 handle=1 cookie=1 descriptors=135 first_n=52 ambiguous=0 irq=0\r\n')
    edge = bytearray(struct.pack('<I', 52))
    for n in (1, 2, 49, 50, 51, 48, 52, 53, 54, 55, 56):
        word = 16 if n < 52 else 0x2890
        raw += (f'[AUDIOPCM] RX_EDGE_ROW n={n} event={n-1} index=3 status=32896 control=4 '
                f'word={word} coarse={80*n} fine_raw=56\r\n').encode()
        edge.extend(struct.pack('<II6H', n, 80*n, n-1, 3, 32896, 4, word, 56))
    raw += (b'[AUDIOPCM] RX_NATIVE version=1\r\n'
            b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 fault=-9 notification_error=0 scope=adapter-not-full-SM irq=0\r\n')
    public = bytearray(40)
    public[0] = 1
    public[25:28] = bytes([15, 247, 5])
    public[30:] = bytes([1, 1, 0, 2, 0, 0, 0, 1, 1, 1])
    return raw, bytes(edge), bytes(public)


class RetiredAuth(unittest.TestCase):
    def test_public_enums_not_indices(self):
        raw, edge, status = retained()
        for algo in (1, 2, 3, 4):
            for indication in range(4):
                s = status[:33]+bytes([algo, 2, indication, 1])+status[37:]
                v = auth_choice.retired_queue(raw, edge, edge, s, s)
                self.assertEqual(v['in_stock_ac_bitmap'], algo <= 2)
                self.assertEqual((v['crypto_algo'], v['integr_chk_ind'], v['both_enabled']),
                                 (algo, indication, not indication))
        for a, i in ((0, 0), (5, 0), (True, 0), (1, False), (1, 4), (2, 255)):
            with self.assertRaises(ValueError):
                auth_choice.choice(a, i)

    def test_reject_wrong_owner_and_partial_or_changed_reads(self):
        raw, edge, status = retained()
        for byte in set(range(40)) - {33, 34, 35, 36}:
            bad = bytearray(status)
            bad[byte] ^= 1
            with self.assertRaises(ValueError, msg=str(byte)):
                auth_choice.retired_queue(raw, edge, edge, bad, bad)
        for at in range(224):
            bad = bytearray(edge)
            bad[at] ^= 1
            with self.assertRaises(ValueError, msg=str(at)):
                auth_choice.retired_queue(raw, bad, bad, status, status)
        for args in ((raw, edge, edge[:-1], status, status), (raw, edge, edge, status, status[:-1]),
                     (raw, edge, edge, status, status[:35]+b'\1'+status[36:]),
                     (raw+raw.splitlines(True)[1], edge, edge, status, status),
                     (raw.replace(b'fault=-9', b'fault=0'), edge, edge, status, status)):
            with self.assertRaises(ValueError):
                auth_choice.retired_queue(*args)
