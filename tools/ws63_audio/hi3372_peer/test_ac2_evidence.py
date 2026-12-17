"""Synthetic CM and selector reports only. No SDK, instrument or session material."""
import struct
import unittest

import ac2_evidence as ac2
import auth_choice
import ccm_selector as ccm
from test_ccm_selector_follower import line, row
from test_ccm_selector_packets import packet, track


UART = (b'[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=1 query=1c07 status=0 masks=03030302 readback=1 irq=0\r\n'
        b'[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=0 auth=0 enc=0 protection=0 initiator=0 irq=0\r\n'
        b'[AUDIOCTRL] QUERY_SUITE_SELECTED version=1 generation=1 conn=0 acb=0 cipher=2 kdf=2 integrity=0 protection=3840 irq=0\r\n'
        b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=1 conn=0 acb=0 auth_seen=1 pair_seen=1 protection=3840 sealed=1 irq=0\r\n')
OWNER = (1, 1, 0, 1)


def leader(proof, missed):
    binding = dict(g_generation=1, g_connection=1, g_handle=0xa2, external_set=8, member_slot=0)
    data = bytearray(736)
    struct.pack_into('<8I', data, 0, 0x314d4343, 1, 736, 1, 1, 0xa2, 255, 16 if missed else 0)
    group = dict(points=[], complete=True)
    for i, tick in enumerate((1, 2, 3, 7, 4, 5, 6, 8)):
        accepted = (0, 0, 1, 32, 1, 1, 2, 32)[i]
        invalid = missed and i == 4
        offset = 32+88*i
        struct.pack_into('<QQIHH', data, offset, tick, tick, accepted, not invalid, 2 if invalid else 0)
        if not invalid:
            for side in (24, 56):
                struct.pack_into('<I4H', data, offset+side, tick, 0, 0, 0xf00, 0xf00)
        if i < 4:
            group['points'].append(dict(begin_us=tick, end_us=tick, accepted=accepted, event=tick,
                                        tx_base=0, rx_base=0, valid=True))
    return ccm.member_points(data, binding, proof, group)


def reports(missed=False, different=False):
    proof = dict(generation=1, conn=1, state=0x11, indication=auth_choice.choice(2, 0))
    pair = dict(owner=OWNER, member_auth=proof, suite_t=ac2.require_ac2_selected(UART),
                fangge_checks=dict(suite_binding=True, suite_both_ac1=False, suite_both_ac2=True))
    slots = [row(*r, parent=0, child=0) for r in
             ((0,0,0), (1,13,1), (2,10,1,0x8090), (1,44,32), (2,41,32,0x8000))]
    uart = line(slots, version=2, mask=31)
    for tx in (1, 0):
        rows = [packet(tx,n) for n in range(1,33)]
        for r in rows:
            r[5] &= 127
        if not tx and different:
            rows[7][5] |= 0x1400
        uart += track(tx, rows)
    return (pair, leader(proof, missed), ccm.follower_points(uart, *OWNER, version=2),
            ccm.follower_packets(uart, version=2))


class Ac2(unittest.TestCase):
    def test_selection_and_legacy_separation(self):
        for raw in (UART, UART.replace(b'auth=0', b'auth=1')):
            self.assertEqual(ac2.require_ac2_selected(raw)['key_deriv_algo'], 2)
            with self.assertRaises(ValueError):
                auth_choice.require_ac1_selected(raw)
        ac1 = UART.replace(b'03030302', b'01010302').replace(b'cipher=2 kdf=2', b'cipher=1 kdf=1')
        self.assertEqual(auth_choice.require_ac1_selected(ac1)['crypto_algo'], 1)
        with self.assertRaises(ValueError):
            ac2.require_ac2_selected(ac1)

    def test_policy_is_not_selection(self):
        rows = UART.splitlines(keepends=True)
        for raw in (rows[0], b''.join(rows[:2]+rows[3:]), UART+rows[2], b''.join(rows[::-1]),
                    UART.replace(b'03030302', b'01010302'), UART.replace(b'readback=1', b'readback=0'),
                    UART.replace(b'cipher=2', b'cipher=1'), UART.replace(b'kdf=2', b'kdf=1'),
                    UART.replace(b'integrity=0', b'integrity=1'), UART.replace(b'protection=3840', b'protection=0'),
                    UART.replace(b'acb=0', b'acb=1', 1), UART.replace(b'auth_seen=1', b'auth_seen=0')):
            with self.assertRaises(ValueError):
                ac2.require_ac2_selected(raw)

    def test_real_decoders_do_not_imply_mic_or_g_kdf(self):
        result = ac2.compare_suite(*reports())
        self.assertEqual(result['algorithm'], 'AES')
        self.assertEqual(result['key_deriv_algo'], dict(T=2, G=None))
        for group in (result['checks'], result['t_packets']):
            self.assertTrue(all(p['all_expected'] is True for p in group.values()))
        for k in ('sender_mic','receiver_mic','engine_execution','status_8010_is_mic'):
            self.assertIsNone(result[k])

    def test_unread_zero_and_later_non_aes(self):
        result = ac2.compare_suite(*reports(missed=True, different=True))
        self.assertEqual(result['checks']['G']['observed'], 7)
        self.assertIsNone(result['checks']['G']['all_expected'])
        self.assertEqual(result['t_packets']['rx']['mismatched_ordinals'], [8])
        self.assertFalse(result['t_packets']['rx']['all_expected'])

    def test_no_crossing(self):
        pair, g, t, packets = reports()
        for changed in (dict(owner=(1,2,0,1)), dict(suite_t=pair['suite_t'] | dict(key_deriv_algo=1)),
                        dict(member_auth=pair['member_auth'] | dict(indication=auth_choice.choice(1,0))),
                        dict(fangge_checks=pair['fangge_checks'] | dict(suite_both_ac1=True)),
                        dict(fangge_checks=pair['fangge_checks'] | dict(suite_both_ac2=False))):
            with self.assertRaises(ValueError):
                ac2.compare_suite(pair | changed, g, t, packets)


if __name__ == '__main__':
    unittest.main()
