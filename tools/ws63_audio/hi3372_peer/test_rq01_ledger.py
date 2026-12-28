"""Offline replay of the pinned failed RQ01 capture. No operator entry."""
from hashlib import sha256
import copy
import json
import unittest

import rq01_window as w
from rq01_g_terminal import review_g, fields, need, g, cp, services
from rq01_retirement import reverse_ledger
from rq01_ledger import summarize
from restart_queue import decode_restart_queue


def archived():
    # Use the already captured input to extract. The owning window separately
    # verifies the deployment, reset and G observation using rq01_fault.check.
    proof = w.W.parent/'hi3372-restart-queue-result-20261228'/'t-parked.json'
    need(w.sha(proof)=='5cb850503f5298d05b997fb0df69fa8314f12696e28ee249128974e0e8ada0d2', 'RQ01 proof')
    info = json.loads(proof.read_bytes())
    need(w.sha(w.W/'observed-3372/result.json')=='7a41b78020ad5dc947a24603615c54e2086b19856ed186b804744c6fdb6e6518',
         'RQ01 snapshot')
    row, data = w.r.extract(w.W, 'retired', info)
    fields(row, confirmed=False, failed_window=True, snapshot_verified=True, snapshot_exit=0, g_parent_down=True)
    raw = (w.W/'observe/23121309.uart.bin').read_bytes()[27:]
    need(sha256(raw).hexdigest()==info['t_parked']['uart_slice_sha256'], 'RQ01 reset slice')
    return w.result.compare(data.__getitem__, raw), raw, data


class Terminal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.joint, cls.raw, cls.data = archived()

    def test_same_transaction_fault_is_not_normal_teardown(self):
        out=summarize(self.joint,self.raw,self.data.__getitem__)
        self.assertFalse(out['reusable'] or out['normal_release'] or out['media_pass'])
        self.assertEqual(out['projection']['original_relation'],'unknown')
        a,b=out['projection']['windows']
        self.assertEqual([a['next_index0_projection'],b['next_index0_projection']],[51,410])
        self.assertEqual([b['original_issue'],b['delta_starts'],b['delta_ends'],b['edge_delta']],
                         ['event accounting gap',8,7,1])
        self.assertTrue(b['target9_past_by_first_read'])
        self.assertEqual([b['first_event_minus_ninth_target'],out['projection']['source_psn_delta']],[51,300])
        self.assertEqual([w['g_to_t']['valid'] for w in out['windows']],[188,0])
        self.assertEqual([w['t_to_g']['valid'] for w in out['windows']],[209,67])
        bad=copy.deepcopy(self.joint)
        bad['windows'][1]['g_to_t']['source']['returned_a4_indices'].pop()
        with self.assertRaises(ValueError):
            summarize(bad,self.raw,self.data.__getitem__)

    def test_late_return_without_release(self):
        r = review_g(self.joint, self.raw, self.data.__getitem__)
        fields(r, failed_window=True, normal_release=False, reusable=False, media_pass=False, parent_down=True,
               member_host_clear=False, paths_retired=False, ap_retired=False)
        fields(r['removal'], phase=8, command='a10428010008', ingress='0428010008', completed='0428010008')
        fields(r['owners'], group_counts=[0,0], list_empty=True, both_cancelled=True)
        c = r['credit']
        fields(c, accepted=389, raw_total=389, returns=389, applied=388, paired=388, conflicts=1,
               global_credit_restored=None, all_references_released=None, balanced=False)
        self.assertEqual([(x['order'],x['credit'],x['pending']) for x in c['samples']],
                         [(777,15,1),(778,15,1),(779,16,0)])
        fields(c['late'], reconciled=True, checked=1, returned=1, first_bad=0)

    def test_changed_raw_evidence(self):
        # v5 retirement, framed TX, DLI ingress, local owners, conflict and tail.
        for key,offset in (('native-controller',212), ('native-controller',301), ('native-controller',388),
                           ('native-member',64), ('owner-list',0), ('owner-groups',0), ('owner-paths',52),
                           ('owner-stop',0), ('owner-invalid',0), ('media-completions',56),
                           ('media-credit-tail',132), ('media-loss-tail',4), ('media-loss-tail',8)):
            with self.subTest(key=key,offset=offset), self.assertRaises(ValueError):
                data = self.data.copy()
                value = bytearray(data[key]);value[offset] ^= 1
                data[key] = bytes(value)
                review_g(self.joint, self.raw, data.__getitem__)

    def test_bad_transport_even_with_matching_recomputed_summary(self):
        # Remove the stale-summary defense: require the v5 three-way receipt itself.
        a = self.joint['association']
        link = services.forward(services.decode_services(self.data['services']),services.decode(self.data['connection']),
                                expected_address=services.FANGGE_ADDRESS_ISOLATED_309)
        for offsets in ((301,), (212,388), (212,301,388)):
            with self.subTest(offsets=offsets):
                data = self.data.copy()
                value = bytearray(data['native-controller'])
                for off in offsets:
                    value[off] ^= 1
                data['native-controller'] = bytes(value)
                ctl = cp.inspect_controller(link,a['g_group'],g.native_controller_record(data['native-controller']),bandwidth=1)
                alternate = dict(self.joint, association=dict(a,g_controller=ctl))
                with self.assertRaises(ValueError):
                    review_g(alternate, self.raw, data.__getitem__)

    def test_crossed_binding_or_phase(self):
        a = self.joint['association']
        for patch in (dict(g_group_removed=True),dict(binding=dict(a['binding'],g_handle=0x00a3))):
            with self.subTest(patch=tuple(patch)), self.assertRaises(ValueError):
                review_g(dict(self.joint,association=a|patch), self.raw, self.data.__getitem__)
        data = self.data.copy()
        raw = bytearray(data['native-group']);raw[20]=7;data['native-group']=bytes(raw)
        other = dict(self.joint, association=dict(a,g_group=g.native_group_record(data['native-group'])))
        with self.assertRaises(ValueError):
            review_g(other, self.raw, data.__getitem__)


class ReverseLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.j,cls.raw,cls.data=archived()
        cls.out=reverse_ledger(cls.j,cls.raw)

    def test_balances(self):
        j,raw,fetch=self.j,self.raw,self.data.__getitem__
        before=copy.deepcopy(j)
        self.assertEqual(self.out,reverse_ledger(j,raw))
        self.assertEqual(j,before)
        json.dumps(self.out,allow_nan=False)
        self.assertEqual(decode_restart_queue(fetch('restart-queue'),j),j['restart_queue'])
        self.assertFalse(j['rq01_supplement']['t_silence']['normal_release'])
        for w,counts,other in zip(self.out['windows'],[(161,159,51,50,88),(56,55,13,12,29)],[[115,199,213],[429,455]]):
            z=w['bins']
            self.assertEqual((z['raw00']['tickets'],z['raw00']['g_callbacks'],z['raw80']['tickets'],
                              z['raw80']['g_callbacks'],z['raw88']['tickets']),counts)
            self.assertEqual(z['raw88']['retire_delta'],{'1':counts[-1]})
            self.assertEqual(z['raw88']['g_callbacks'],0)
            self.assertEqual(w['g_absent_except_raw88_events'],other)
            self.assertTrue(all(r['g_dli'] is None or r['event']==r['g_dli'] for r in w['tickets']))
        x,y=self.out['windows']
        self.assertEqual((x['g_callbacks'],x['g_consumed'],x['g_callback_not_consumed']),(209,208,[181]))
        self.assertEqual((y['g_callbacks'],y['g_consumed'],y['g_callback_not_consumed']),(67,67,[]))
        self.assertEqual((x['g_first_eligible_us'],y['g_first_eligible_us']),(6942554,10522076))
        self.assertFalse(y['g_icb_accounted'] or y['g_stop_recorded'])

    def test_unobserved_prefix_stays_unknown(self):
        x,y=self.out['windows']
        self.assertEqual((x['first_event'],x['last_event'],y['first_event'],y['last_event']),(13,312,372,469))
        self.assertEqual(self.out['coverage']['tail'],{'clean_zero':77,'0x8001/0':33})
        self.assertEqual(y['t_rx']['counts_min_max']['clean_zero'],[62,82])
        self.assertEqual(y['t_rx']['counts_min_max']['0x8001/0'],[15,35])
        self.assertEqual(y['t_rx']['retained'],12)
        self.assertTrue(all(r['t_rx_prefix'] is None for r in y['tickets'][12:]))
        self.assertEqual([r['g_dli'] for r in y['tickets'][38:46]],list(range(410,418)))
        self.assertEqual(self.out['no_new_t_load']['prefix_counts'],{
            'clean_nonzero':29,'0x8001/0':9,'0x8008/324':4,'clean_zero':17})

    def test_crossed_or_missing_inputs(self):
        j,raw=self.j,self.raw
        for kw in ('dli_duplicate','wrong_event','stale_owner','sink','tx_split','unverified'):
            z=copy.deepcopy(j); f=z['g']['windows'][1]['fangge']
            if kw=='dli_duplicate': f['rx_dli_by_ramp'][0][1]=f['rx_dli_by_ramp'][1][1]
            if kw=='wrong_event': f['rx_dli_by_ramp'][0][1]=13
            if kw=='stale_owner': f['member']+=1
            if kw=='sink': f['sink_indices'][0]=5
            if kw=='tx_split': z['rq01_supplement']['t_silence']['t_sources'][1]['submitted']-=1
            if kw=='unverified': z['association']['t_install']=False
            with self.subTest(kw=kw),self.assertRaises(ValueError):reverse_ledger(z,raw)

    def test_missing_track_and_contradictory_radio(self):
        j,raw=self.j,self.raw
        for old,new in [(b'first_count=300 ',b'first_count=299 '),(b'last_event=490 ',b'last_event=380 '),
                        (b'kept=384 ',b'kept=382 '),(b'discontinuities=0 overflow=110',b'discontinuities=1 overflow=110'),
                        (b'raw00=217 ',b'raw00=218 ')]:
            self.assertIn(old,raw)
            with self.subTest(field=old),self.assertRaises(ValueError):
                reverse_ledger(j,raw.replace(old,new,1))
