import hashlib
import struct
import subprocess
import unittest

from audit_radio_reference import HI3372_TOOLS
from observe_309 import HOST_DISPATCH_ELF
from observe_3372 import ARTIFACTS
from media_evidence import media_completions
from tx_handoff import decode_dispatch, decode_first_order, decode_handoff, source_tail
from sdu.check_link import checked_owner_route, dispatch_registration, return_path


BASELINE = ARTIFACTS/'hi3372-icb-lifecycle-20261213/sdk/application.elf'


class AuthorizationRoute(unittest.TestCase):
    def test_direct_or_exact_tail_only(self):
        owner = 'hi3372_control_authorized_locked'
        symbols = {owner:0x70060394}
        direct = f'7005ed70: aa bb jal zero, 0x70060394 <{owner}>'
        entry = f'7005ed70: 55 bd jal zero, 0x7005ec24 <__RISCV_TRANSFERThunk_{owner}>'
        stub = f'7005ec24: 6f 10 00 77 jal zero, 0x70060394 <{owner}>'
        def check(text,code):
            def read(*args):
                if args[-1]=='--disassemble-symbols=parent_locked':
                    return text
                self.assertEqual(args[-2:],('--start-address=1879436324','--stop-address=1879436328'))
                return code
            return checked_owner_route(read,symbols)
        self.assertNotIn('thunk',check(direct,''))
        self.assertEqual(check(entry,stub)['thunk'],0x7005ec24)
        for call,body in ((direct.replace('394','392'),''),(entry+chr(10)+direct,stub),
                          (entry,stub.replace('ec24','e050')),(entry,stub.replace('394','392')),
                          (entry,stub.replace('zero','ra')),(entry,'')):
            with self.subTest(body=body), self.assertRaises(ValueError):
                check(call,body)


@unittest.skipUnless(BASELINE.is_file() and (HI3372_TOOLS/'llvm-objdump').is_file(),
                     'pinned FangGe Host or disassembler unavailable')
class HostReturnPath(unittest.TestCase):
    def test_terminal_release_is_bound_to_the_real_call_site(self):
        self.assertEqual(hashlib.sha256(BASELINE.read_bytes()).hexdigest(),HOST_DISPATCH_ELF)
        texts = {}
        def read(tool,*args):
            key = (tool,*args)
            if key not in texts:
                texts[key] = subprocess.check_output([HI3372_TOOLS/tool,*args,BASELINE],text=True)
            return texts[key]
        symbols = {p[2]:int(p[0],16) for line in read('llvm-nm','--defined-only').splitlines()
                   if len(p:=line.split()) == 3}
        result = return_path(read,symbols)
        self.assertEqual(result['message']['target'],'0x700de670')
        self.assertEqual(result['heap']['target'],'0x21370')
        self.assertEqual(result['member_state_gate'],'0x7012059a')
        for before,after in (
                ('7012059a: 0b 94 05 06','7012059a: 0b 94 05 05'),
                ('701205ba: 4a 85','701205ba: 4e 85'),
                ('70120666: 23 83 a9 00','70120666: 23 83 a9 01'),
                ('0x700de670 <btos_free>','0x700de672 <btos_free>'),
                ('0x7005b2f4 <__wrap_hci_data_send>','0x7005b2f6 <__wrap_hci_data_send>'),
                ('zero, t3, -840','zero, t3, -838')):
            self.assertTrue(any(before in s for s in texts.values()))
            with self.subTest(before=before), self.assertRaises(ValueError):
                return_path(lambda *args:read(*args).replace(before,after),symbols)


def ledger(entered=(0, 32, 299), ok=None, error=(), late=()):
    ok = set(entered) - set(error) if ok is None else ok
    raw = bytearray(240)
    struct.pack_into('<20I', raw, 0, 0x544c4350, 1, 240, 7, 1, 8, 0, 162, 0,
                     len(entered), 0, 0, 0, 0, 0, 0, len(entered), len(ok)+len(error),
                     0x80006001 if error else 0, len(late))
    for base, values in zip((80, 120, 160, 200), (entered, ok, error, late)):
        for i in values:
            raw[base+i//8] |= 1 << (i % 8)
    return raw


class LocalSourceExit(unittest.TestCase):
    def setUp(self):
        owner = dict(generation=7, conn=1, member=162)
        identity = dict(owner, set=8, slot=0)
        self.fg = dict(owner, linked=1, accepted=2, generated=3, expired=1, no_credit=0,
                       sdk_reject=1, last_sdk=0xfffffff6, fault=1, tx_indices=[0, 1],
                       source_begin=100, first_generated=110, last_generated=30100, source_end=30200)
        self.exit = dict(owner, observed_us=30230, authorized=0)
        self.trace = dict(identity=identity, complete=True, samples=dict(duplex_exit=self.exit))
        self.clock = dict(consistent=True, generation=7)
        paths = dict(initialized=True, ready=True, conflicts=0, generation=7, connection=1,
                     set=8, label=0, handle=162, group_handle=0)
        self.handoff = decode_handoff(ledger((0, 1)), paths, self.fg)

    def test_local_rejection_does_not_need_or_manufacture_a_member_return(self):
        result = source_tail(self.fg, self.handoff, self.trace, self.clock)
        self.assertEqual(result['skipped_before_generation'], [2])
        self.assertEqual(result['source_index'], 3)
        self.assertFalse(result['reached_sdk'])
        self.assertIsNone(self.handoff['ok_minus_event9'])
        self.assertFalse(self.handoff['complete'])

    def test_do_not_infer_an_index_across_ambiguous_counters_or_clocks(self):
        for change in (dict(last_generated=30099), dict(generated=4), dict(no_credit=1),
                       dict(sdk_reject=2), dict(last_sdk=0x80006003), dict(expired=300),
                       dict(tx_indices=[0, 3]), dict(generation=8)):
            with self.subTest(change=change):
                self.assertIsNone(source_tail(self.fg | change, self.handoff, self.trace, self.clock))

    def test_require_clean_local_evidence_from_one_member(self):
        for record, key, value in ((self.exit, 'authorized', 1), (self.exit, 'observed_us', 29999),
                                   (self.handoff, 'slot', 1), (self.handoff['checks'], 'clean', False),
                                   (self.clock, 'consistent', False), (self.trace, 'complete', False)):
            old = record[key]
            record[key] = value
            with self.subTest(key=key):
                self.assertIsNone(source_tail(self.fg, self.handoff, self.trace, self.clock))
            record[key] = old


class TransportHandoff(unittest.TestCase):
    def setUp(self):
        self.paths = dict(initialized=True, ready=True, conflicts=0, generation=7, connection=1,
                          set=8, label=0, handle=162, group_handle=0)
        self.fg = dict(generation=7, conn=1, member=162, accepted=3, linked=1, retired=0,
                       tx_indices=[0, 32, 299])

    def credits(self, count=3):
        # One batched member event. Decoded by the existing event-9 reader.
        raw = bytearray(160)
        struct.pack_into('<10I', raw, 0, 0x39434350, 1, 160, 7, 1, 8, 0, 162, 0, 1)
        struct.pack_into('<4I', raw, 64, 1, count, 1, count)
        struct.pack_into('<3HB', raw, 96, 9, 3, 162, count)
        for off in (104, 128):
            struct.pack_into('<6I', raw, off, 7, count, 16-count, 0, 16, count)
        struct.pack_into('<2I', raw, 152, count, 1)
        return media_completions(raw, self.paths, self.fg)

    def assess(self, raw, count=3):
        return decode_handoff(raw, self.paths, self.fg, self.credits(count))

    def first_samples(self):
        h = self.assess(ledger())
        raw = bytearray(216)
        struct.pack_into('<11I', raw, 0, 0x44584350,1,216,7,1,8,0,162,0,3,3)
        for i in (96,136,176):
            raw[i:i+40] = ledger()[80:120]
        d = decode_dispatch(raw,h)
        order = struct.pack('<9I10H5I', 0x314f3441,1,76,7,1,8,0,162,0,
                            32,1,2,0,3,4,7,3,3,0,32,7,6,0,16)
        return order, h, d, self.credits()

    def test_first_return_after_three_calls_has_no_psn(self):
        raw, h, d, c = self.first_samples()
        v = decode_first_order(raw,h,d,c)
        self.assertEqual([p['psn'] for p in v['calls']], [32,0])
        self.assertEqual((v['second_call_phase'],v['member_pending']), ('after',3))
        self.assertFalse(v['exceeds_upper'])
        self.assertIsNone(v['completion_psn'])
        self.assertIsNone(v['actual_txpd'])
        self.assertIsNone(v['mic'])
        self.assertIsNone(decode_first_order(bytes(76),h,d,c))

    def test_no_assumption_that_first_event_follows_the_first_a4(self):
        raw, h, d, c = self.first_samples()
        early = bytearray(raw)
        struct.pack_into('<10H',early,36,32,2,3,0,4,5,1,0,0,0)
        v = decode_first_order(early,h,d,c)
        self.assertEqual(v['second_call_phase'], 'before')
        self.assertIsNone(v['sole_writer_pending_upper'])
        self.assertIsNone(v['exceeds_upper'])

    def test_crossed_and_invalid_a4_order(self):
        raw, h, d, c = self.first_samples()
        for offset in (*range(0,36,4), *range(36,56,2),56,60,64,69,73):
            bad = bytearray(raw)
            bad[offset] ^= 1
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                decode_first_order(bad,h,d,c)
        for args in ((raw[:-1],h,d,c), (raw,h,None,c), (raw,h,d,c | dict(generation=8)),
                     (raw,h,d | dict(member=163),c), (raw,h,d | dict(comparable=False),c),
                     (raw,h,d | dict(hci_without_return=[299]),c),
                     (raw,h,d,c | dict(checks=c['checks'] | dict(deltas=False)))):
            with self.assertRaises(ValueError):
                decode_first_order(*args)
        dup = bytearray(raw)
        struct.pack_into('<H',dup,42,32)
        with self.assertRaises(ValueError):
            decode_first_order(dup,h,d,c)

    def test_separate_callback_domains_and_ambiguous_samples(self):
        a4 = self.assess(ledger((0,)),1)
        raw = bytearray(216)
        struct.pack_into('<11I',raw,0,0x44584350,1,216,7,1,8,0,162,0,2,1)
        for offset in (96,100,136,176):
            raw[offset]=1
        result=decode_dispatch(raw,a4)
        self.assertEqual(result['sdk_before_host'],[299])
        self.assertEqual(result['host_before_hci'],[32])
        self.assertEqual(result['hci_without_return'],[])
        self.assertEqual(result['returned_without_a4'],[])
        self.assertIsNone(result['first_observation'])
        self.assertIsNone(decode_dispatch(bytes(216),a4))
        with self.assertRaises(ValueError):
            decode_dispatch(raw,None)
        for i in (0,4,8,12,16,20,24,28,32,36,40,68,72,96,135,140,175,180,215):
            bad=bytearray(raw)
            bad[i]^=128
            with self.subTest(i=i),self.assertRaises(ValueError):
                decode_dispatch(bad,a4)
        for i in range(44,68,4):
            bad=bytearray(raw)
            bad[i]=1
            self.assertIsNone(decode_dispatch(bad,a4)['sdk_before_host'])
        raw[40]=2
        raw[140]=1
        self.assertEqual(decode_dispatch(raw,a4)['hci_without_return'],[32])
        raw[180]=1
        struct.pack_into('<7I',raw,68,1,32,8,0xffffffff,0xffffffff,16,1)
        slot=decode_dispatch(raw,a4)['first_observation']
        self.assertEqual(slot['psn'],32)
        self.assertIsNone(slot['state'])
        self.assertTrue(slot['down_on_entry'])
        for i,v in [(68,2),(72,0),(76,10),(80,4),(84,0),(88,256),(92,0)]:
            bad=bytearray(raw)
            struct.pack_into('<I',bad,i,v)
            with self.subTest(i=i),self.assertRaises(ValueError):
                decode_dispatch(bad,a4)

    def test_callback_registration_and_forwarding_are_distinct(self):
        producer='lui a1, 2\naddi a0, a1, -12 <__wrap_fn>'
        wrapper='jal ra, 0x123 <dispatch_enter>\njal zero, 0x456 <fn>'
        syms=dict(dispatch_enter=0x123,fn=0x456,__wrap_fn=8180)
        self.assertEqual(dispatch_registration(producer,wrapper,'fn',syms,'__wrap_fn')['address'],'0x1ff4')
        for reg,call in ((producer.replace('-12','12'),wrapper),(producer,wrapper+wrapper),
                         (producer,wrapper.replace('0x456','0x457')),(producer,wrapper.splitlines()[0])):
            with self.assertRaises(ValueError):
                dispatch_registration(reg,call,'fn',syms,'__wrap_fn')

    def test_sparse_ramp_and_batch(self):
        v = self.assess(ledger())
        self.assertTrue(v['complete'])
        self.assertEqual(v['entered'], [0, 32, 299])
        self.assertEqual(v['returned_ok'], v['entered'])
        self.assertEqual(v['ok_minus_event9'], 0)
        self.assertEqual(v['sdk_missing'], [])

    def test_source_ingress_and_return_are_distinct(self):
        v = self.assess(ledger(entered=(0, 299)), 2)
        self.assertEqual((v['sdk_missing'], v['ok_minus_event9']), ([32], 0))
        self.assertFalse(v['complete'])
        v = self.assess(ledger(entered=(0, 1, 299)))
        self.assertEqual((v['sdk_missing'], v['sdk_unexpected']), ([32], [1]))
        self.assertIsNone(v['ok_minus_event9'])
        v = self.assess(ledger(error=(0,)))
        self.assertEqual((v['sdk_nonzero'], v['first_error_rc']), ([0], 0x80006001))
        self.assertIsNone(v['ok_minus_event9'])
        v = self.assess(ledger(ok=(32, 299)))
        self.assertEqual(v['not_returned'], [0])
        self.assertIsNone(v['ok_minus_event9'])

    def test_no_psn_from_event_count(self):
        v = self.assess(ledger(), 2)
        self.assertFalse(v['complete'])
        self.assertEqual((v['ok_minus_event9'], v['sdk_missing'], v['not_returned']), (1, [], []))
        c = self.credits()
        c['checks']['clean'] = False
        v = decode_handoff(ledger(), self.paths, self.fg, c)
        self.assertIsNone(v['ok_minus_event9'])
        self.assertFalse(v['complete'])

    def test_ambiguous_trace_preserves_only_raw_psns(self):
        for off in (40, 44, 48, 52, 56, 60, None):
            raw = ledger(late=(299,) if off is None else ())
            if off is not None:
                raw[off] = 1
                if off <= 48:
                    raw[36] += 1
            v = self.assess(raw)
            self.assertFalse(v['complete'], off)
            self.assertEqual(v['entered'], self.fg['tx_indices'])
            for k in ('sdk_missing', 'sdk_unexpected', 'sdk_nonzero', 'ok_minus_event9'):
                self.assertIsNone(v[k], off)

    def test_decode_only_and_no_media(self):
        self.assertIsNone(decode_handoff(bytes(240)))
        for v in (decode_handoff(ledger()), decode_handoff(ledger(), self.paths, self.fg),
                  decode_handoff(ledger(), self.paths, None, self.credits())):
            self.assertFalse(v['complete'])
            self.assertIsNone(v['ok_minus_event9'])
        self.fg.update(accepted=0, tx_indices=[])
        self.assertFalse(self.assess(ledger(entered=()))['complete'])

    def test_wrong_identity_and_wire_format(self):
        for off in (*range(0, 40, 4), 64, 68, 72, 76, 119, 159, 199, 239):
            raw = ledger()
            raw[off] ^= 1
            with self.assertRaises(ValueError, msg=off):
                self.assess(raw)
        for raw in (bytes(239), bytes(241), ledger(entered=(300,)), ledger(late=(2,)),
                    ledger(ok=(0, 32), error=(32,)), ledger(ok=(0, 1))):
            with self.assertRaises(ValueError):
                decode_handoff(raw)
        for fg in (dict(self.fg, member=161), dict(self.fg, accepted=2),
                   dict(self.fg, tx_indices=[0, 32, 32])):
            with self.assertRaises(ValueError):
                decode_handoff(ledger(), self.paths, fg)
        with self.assertRaises(ValueError):
            decode_handoff(ledger(), self.paths, self.fg, dict(self.credits(), slot=1))


if __name__ == '__main__':
    unittest.main()
