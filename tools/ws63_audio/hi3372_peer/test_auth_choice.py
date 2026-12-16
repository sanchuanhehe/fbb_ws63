import struct
import unittest

import auth_choice


class ProtectedSuite(unittest.TestCase):
    def test_require_current_negotiation(self):
        before = b'[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=1 query=1c07 status=0 masks=01010302 readback=1 irq=0'
        selected = (b'[AUDIOCTRL] QUERY_SUITE_SELECTED version=1 generation=1 conn=0 acb=0 '
                    b'cipher=1 kdf=1 integrity=0 protection=3840 irq=0')
        arm, confirmed = retained()[0].splitlines()[:2]
        raw = b'\r\n'.join((before, arm, selected, confirmed))
        for good in (raw, raw.replace(b'auth=1', b'auth=0')):
            self.assertTrue(auth_choice.require_ac1_selected(good)['both_enabled'])
        for old, new in ((b'kdf=1', b'kdf=2'), (b'cipher=1', b'cipher=2'), (b'integrity=0', b'integrity=1'),
                         (b'status=0', b'status=1'), (b'readback=1', b'readback=0'), (b'auth_seen=1', b'auth_seen=0'),
                         (b'conn=0', b'conn=1'), (b'protection=3840', b'protection=768'),
                         (b'generation=1', b'generation=2'), (before,b''), (selected,b'')):
            with self.assertRaises(ValueError):
                auth_choice.require_ac1_selected(raw.replace(old,new,1))
        for bad in (raw+b'\n'+selected, raw+b'\n'+raw, b'\n'.join((arm,before,selected,confirmed))):
            with self.assertRaises(ValueError):
                auth_choice.require_ac1_selected(bad)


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


class MemberAuth(unittest.TestCase):
    def test_unsealed_media_rejected_before_plan_read(self):
        from unittest.mock import patch
        from observe_309 import MEMBER_AUTH_TRIAL
        import media_evidence as media
        with patch.object(media, 'MEMBER_AUTH_SEAL', None), patch('pathlib.Path.read_text') as read:
            with self.assertRaisesRegex(ValueError, 'unsealed'):
                media.review(MEMBER_AUTH_TRIAL)
            read.assert_not_called()

    def setUp(self):
        self.service = dict(generation=3, conn=1, authenticated=1, auth_status=0, auth_info_present=1)
        self.binding = dict(g_generation=3, g_connection=1)
        self.point = dict(point=2, valid=True, reason=0, event=50, accepted=1, begin_us=200, end_us=250)
        self.sample = dict(point=2, event=50, bound=True, statistics_valid=True)
        self.queue = dict(generation=3, host_prefix=True)

    def decode(self, generation=3, algorithm=2, integrity=0, state=0x11, reads=0x99):
        return auth_choice.member_auth(struct.pack('<I4B',generation,algorithm,integrity,state,reads),
            self.service, self.binding, dict(points=[{}, {}, self.point]), dict(points=[{}, {}, self.sample]),
            self.queue, dict(observed_us=180))

    def test_extent_and_version(self):
        for size, version in ((7792,1),(7801,1),(7800,0),(7800,True),(7800,2)):
            with self.assertRaises(ValueError):
                auth_choice.split_history(bytes(size), version)
        self.assertEqual(auth_choice.split_history(bytes(7800),1),(bytes(7792),bytes(8)))
        self.assertEqual(auth_choice.split_history(bytes(7792),0),(bytes(7792),None))

    def test_cm_owner_and_public_status(self):
        self.assertTrue(self.decode()['indication']['both_enabled'])
        for state in (0, 0x12):
            self.assertIsNone(self.decode(0,0,0,state)['indication'])
        for change in (dict(generation=2), dict(state=0x12), dict(state=0x10), dict(algorithm=0),
                       dict(reads=0x9c), dict(reads=9), dict(integrity=4)):
            with self.assertRaises(ValueError):
                self.decode(**change)
        for k in list(self.service):
            self.service[k] ^= 1
            with self.assertRaises(ValueError):
                self.decode()
            self.service[k] ^= 1

    def test_first_accepted_bounded_but_not_atomic(self):
        for num in range(4):
            result = self.decode(reads=(8+num)*17)
            self.assertIsNone(result['queue_issue'])
            self.assertEqual(result['first_accepted_queue'], dict(nonempty_heads=num>>1,
                             depth=num&1,begin_us=200,end_us=250))
        for code in (0,0x44,0xa9,0x49,0xb4):
            self.assertIsNone(self.decode(reads=code)['first_accepted_queue'])
        for obj,key in [(self.point,k) for k in self.point]+[(self.sample,k) for k in self.sample]+[
                (self.queue,'host_prefix')]:
            old = obj[key]
            obj[key] = 260 if key == 'begin_us' else (0 if key == 'end_us' else old ^ 1)
            result = self.decode()
            self.assertIsNone(result['first_accepted_queue'],key)
            self.assertIsNotNone(result['indication'])
            obj[key] = old


class RetiredAuth(unittest.TestCase):
    def test_one_media_binding_distinct_local_owners(self):
        raw, edge, s = retained()
        report = dict(window='W', manifest='M', rx_edge=dict(generation=1),
                      member_auth=dict(generation=2, conn=1, state=17,
                                       indication=auth_choice.choice(2, 0)),
                      binding=dict(g_generation=2, g_connection=1, g_handle=162, external_set=8,
                                   member_slot=0, t_acb=0))
        identity = dict(generation=2, conn=1, member=162, set=8, slot=0)
        done = dict(window='W', manifest='M', snapshot_verified=True, same_boot_reuse=False,
                    member=dict(identity=identity))

        def compare(public=s):
            return auth_choice.compare_public(report, done, raw, edge, edge, public, public)

        self.assertTrue(compare()['algorithm_match'] and compare()['integrity_match'])
        mismatch = compare(s[:33] + bytes([1, 0, 2]) + s[36:])
        self.assertFalse(mismatch['algorithm_match'] or mismatch['integrity_match'])
        for obj in (identity, report['binding'], report['rx_edge'], report['member_auth']):
            for k in obj:
                old = obj[k]
                obj[k] = old ^ 1 if type(old) is int else None
                with self.assertRaises(ValueError, msg=k):
                    compare()
                obj[k] = old
        for k in ('window', 'manifest', 'snapshot_verified', 'same_boot_reuse'):
            old = done[k]
            done[k] = not old
            with self.assertRaises(ValueError, msg=k):
                compare()
            done[k] = old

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
