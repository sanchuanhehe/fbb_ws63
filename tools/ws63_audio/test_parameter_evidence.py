import copy
import unittest

from parameter_evidence import decode_parameters, open_exchange_observation
from pcm_profile import expected_wire


def set_bits(raw, offset, width, value):
    n = int.from_bytes(raw, 'little')
    mask = ((1 << width)-1) << offset
    return ((n & ~mask) | (value << offset)).to_bytes(len(raw), 'little')


def packets(tag=3):
    establish = expected_wire(123)
    req = establish[:2]+establish[6:]
    req = set_bits(req, 136, 5, tag)
    req = set_bits(set_bits(req, 384, 8, 0), 392, 8, 0)
    rsp = set_bits(req, 141, 1, 0)
    for at, width in ((294, 9), (303, 9), (312, 4), (316, 4)):
        actual = (int.from_bytes(req, 'little') >> at) & ((1 << width)-1)
        rsp = set_bits(rsp, at, width, actual-1)
    return req, rsp


def trace(role, req, rsp, *, generation=None, epoch=None):
    g = generation or (91 if role == 0 else 72)
    e = epoch or (4 if role == 0 else 9)
    lines = []
    for op, data in ((35, req), (36, rsp)):
        side = 'tx' if (op == 35) == (role == 0) else 'rx'
        lines.append(f'[AUDIOCTRL] IOB_PARAMETER_PACKET generation={g} epoch={e} side={side} opcode={op} length=52 irq=0 bytes={data.hex()}')
    lines.append(f'[AUDIOCTRL] IOB_PARAMETERS_SCOPE version=2 generation={g} epoch={e} role={role} sequence=1 tag=3 result=0 accepted=1 requests=1 responses=1 acks=1 cancelled=0 timeouts=0 parent_close=0 origin=1 iso_update=0 irq=0')
    return ('\r\n'.join(lines)+'\r\n').encode()


class Parameters(unittest.TestCase):
    def test_actual_counts_direction_and_exact_bytes(self):
        req, rsp = packets()
        a, b = decode_parameters(35, req.hex()), decode_parameters(36, rsp.hex())
        self.assertEqual(a, b)
        self.assertEqual([a[k] for k in ('tag', 'receiver_order', 'first_sdu', 'first_period_us', 'first_max_time', 'first_new_packets', 'first_flush')],
                         [3, 1, 320, 10000, 23, 1, 1])
        self.assertTrue(open_exchange_observation(trace(0, req, rsp), trace(1, req, rsp))['observation_pass'])

    def test_max_response_counts_and_reserved_fields(self):
        req, rsp = packets()
        for offset, width, maximum, key in ((294, 9, 511, 'first_max_time'),
                (312, 4, 15, 'first_new_packets'), (384, 8, 255, 'first_flush')):
            changed = set_bits(rsp, offset, width, maximum)
            self.assertEqual(decode_parameters(36, changed.hex())[key], maximum+1)
        for changed in (set_bits(req, 140, 1, 1), set_bits(req, 411, 5, 1),
                        set_bits(req, 294, 9, 0), set_bits(req, 192, 4, 14)):
            with self.assertRaises(ValueError):decode_parameters(35, changed.hex())
        for op, value in ((True, req.hex()), (34, req.hex()), (35, req[:-1].hex()), (35, ' '*104)):
            with self.assertRaises(ValueError):decode_parameters(op, value)

    def test_reports_cannot_replace_missing_or_changed_wire(self):
        req, rsp = packets()
        g, t = trace(0, req, rsp), trace(1, req, rsp)
        for bad in (t.replace(b'opcode=35', b'opcode=34'),
                    t.replace(req.hex().encode(), set_bits(req, 294, 9, 24).hex().encode()),
                    t.replace(b'acks=1', b'acks=0'), t.replace(b'accepted=1', b'accepted=0'),
                    t.replace(b'irq=0', b'irq=1'), t.replace(b'origin=1', b'origin=3'),
                    t.replace(b'iso_update=0', b'iso_update=1'), t.replace(b'version=2', b'version=1'),
                    t+t, t.replace(b'epoch=9 side=', b'epoch=8 side=')):
            self.assertFalse(open_exchange_observation(g, bad)['observation_pass'])

    def test_sequence_scope_and_packet_order(self):
        req, rsp = packets();g, t = trace(0, req, rsp), trace(1, req, rsp)
        # Exact field bytes alone do not prove completion after the packets.
        lines = t.splitlines()
        self.assertFalse(open_exchange_observation(g, b'\n'.join([lines[2], *lines[:2]])+b'\n')['observation_pass'])
        self.assertFalse(open_exchange_observation(g, t.replace(b'requests=1', b'requests=0'))['observation_pass'])
        result = open_exchange_observation(g, t)
        other = copy.deepcopy(result);other['procedures'][0]['canonical']['first_sdu'] = 1
        self.assertEqual(result['procedures'][0]['canonical']['first_sdu'], 320)
        self.assertFalse(result['full_acceptance'])


if __name__ == '__main__':
    unittest.main()
