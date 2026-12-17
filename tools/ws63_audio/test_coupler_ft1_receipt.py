"""Offline, synthetic and sealed public metadata. Do not print candidate digests."""
from contextlib import redirect_stdout
from copy import deepcopy
from dataclasses import replace
import hashlib
import io
import json
import sys
import unittest
from unittest.mock import patch

import numpy as np

import coupler_ft1_receipt as receipt


def old_input():
    root = receipt.media.stage.GUARD
    iq = root/receipt.ADC
    return receipt.Input(root, receipt.media.GUARD_SEAL, receipt.media.GUARD_PLAN,
        root.parent/'hi3372-guard-edge-review-20261217'/'scan.json',
        '1c40b027880e96dc5ad64d3f44f893c5a9ca94b40ad47442ba060bd93fa0e010',
        iq/'transition.rx1.iq16', iq/'transition.rx2.iq16', iq/'transition.iq16')


class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = old_input()
        cls.a = receipt.Sealed(cls.spec)
        cls.p = receipt.plan_gate(cls.a)
        assert receipt.ft.sha(cls.spec.scan) == cls.spec.scan_sha256
        cls.scan = json.loads(cls.spec.scan.read_bytes())
        cls.groups = cls.scan['primary']['groups']

    def test_earliest_unordered(self):
        item, n = receipt.choose(self.groups[::-1])
        self.assertEqual((item['scans'], item['bin_mhz'], n), ([11999052], 2444, 5))

    def test_reject_duplicate_same_scan(self):
        with self.assertRaises(ValueError):
            receipt.choose(self.groups + [deepcopy(self.groups[0])])

    def test_not_a_strict_pair(self):
        for group in (self.groups[4], self.groups[6], self.scan['combined']['groups'][0]):
            with self.assertRaises(ValueError):
                receipt.choose([group])
        for key, value in [('length',320),('frame_scans',21663),('status','bad_data'),
                           ('channel',1),('start',11999053),('centre_mhz',2434),
                           ('crc24',dict(installed=False)),('sync_errors',1),('rail_words',1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                row = deepcopy(self.groups[0])
                row['views'][1][key] = value
                receipt.choose([row])

    def test_packing_synthetic(self):
        # Public deterministic octets. One continuous A3 whitening stream.
        ft = receipt.ft
        data = np.arange(324, dtype='u1')
        bits = np.zeros(ft.CONTROL+data.size*8+ft.CRC_WIDTH, dtype='u1')
        bits[:ft.CONTROL] = 1
        bits[ft.CONTROL:-ft.CRC_WIDTH] = np.unpackbits(data, bitorder='little')
        seed = 95
        word = np.r_[np.ones(ft.PREFIX,dtype='u1'), bits ^ ft.stream(seed)[:len(bits)]]
        x, y = receipt._hashes(word, seed)
        self.assertTrue(x == hashlib.sha256(data[:320]).digest())
        self.assertTrue(y == hashlib.sha256(data).digest())
        word[-ft.CRC_WIDTH-1] ^= 1
        u, v = receipt._hashes(word, seed)
        self.assertTrue(u == x and v != y)
        word[-1] ^= 1
        self.assertTrue((u, v) == receipt._hashes(word, seed))
        with self.assertRaises(ValueError):
            receipt._hashes(word[:-1], seed)

    def test_seal_and_plan(self):
        for issue in (dict(plan_sha256='0'*64), dict(seal_sha256='0'*64),
                      dict(trial=self.spec.trial.parent/'unapproved')):
            with self.assertRaises(ValueError):
                receipt.Sealed(replace(self.spec, **issue))

    def test_crossed_rx_and_joint(self):
        with patch.object(receipt.media,'receiver') as load:
            for issue in (dict(rx1=self.spec.rx2),dict(rx2=self.spec.rx1),dict(joint=self.spec.rx1)):
                with self.assertRaises(ValueError):
                    receipt.receiver(self.a, self.p, replace(self.spec, **issue))
            load.assert_not_called()

    def test_wrong_survey(self):
        for issue in (dict(scan_sha256='0'*64),dict(scan=None),dict(scan_sha256=None)):
            with self.assertRaises(ValueError):
                receipt.bound_scan(replace(self.spec, **issue),self.a,self.scan['table'])
        other = replace(self.spec,scan=None,scan_sha256=None)
        self.assertIsNone(receipt.bound_scan(other,self.a,[]))

    def test_external_omissions(self):
        prior = receipt.bound_scan(self.spec,self.a,self.scan['table'])
        views = [v for r in prior['groups'] for v in r['views']] + prior['other_views']
        receipt.compare_scan(prior,views,self.groups)
        with self.assertRaises(ValueError):
            receipt.compare_scan(prior,views[1:],self.groups)
        with self.assertRaises(ValueError):
            receipt.compare_scan(prior,views,self.groups[1:])

    def test_missing_stage_guards(self):
        for k, v in [('vendor_ac2_version',0),('vendor_ac1_version',1),('vendor_parent_iv_version',1),
                     ('stock_bandwidth',2),('pcm_bytes',323),('receive_first_us',0)]:
            with patch.object(self.a,'row',return_value=dict(self.p,**{k:v})), self.assertRaises(ValueError):
                receipt.plan_gate(self.a)

    def test_bound_retirement_independent_of_pcm(self):
        seen = []
        original = receipt.stage_gate
        def record(pair,owner):
            seen.append((pair, owner))
            return original(pair,owner)
        with patch.object(receipt,'stage_gate',side_effect=record):
            _,_,_,n = receipt.member(self.a,self.p)
            self.assertEqual(n,4)
        (pair,owner), = seen
        self.assertFalse(pair['normal_release'])
        self.assertFalse(pair['fangge_checks']['callbacks'])
        for field,value in [(('group_install','points',1,'header'),2),
                            (('member_auth','indication','integr_chk_ind'),1),
                            (('fangge_checks','suite_both_ac2'),False),
                            (('fault_owners','list_empty'),False),
                            (('fault_owners','both_cancelled'),False),
                            (('ws63_pools','credits'),1), (('ws63_pools','inflight'),1),
                            (('suite','checks','G','mismatched_slots'),[2])]:
            changed = deepcopy(pair)
            obj = changed
            for k in field[:-1]:
                obj = obj[k]
            obj[field[-1]] = value
            with self.assertRaises(ValueError):
                receipt.stage_gate(changed,owner)

    def test_no_candidate_no_fallback(self):
        with self.assertRaises(receipt.NoCandidate):
            receipt.choose([])
        with patch.object(receipt, 'member',return_value=({},[],{},4)), \
             patch.object(receipt, 'bound_scan',return_value=None), \
             patch.object(receipt, 'receiver',return_value={}), \
             patch.object(receipt.ft,'dual_scan',return_value=[]), \
             patch.object(receipt, 'direction',side_effect=ValueError('different model')) as direction, \
             patch.object(receipt, '_hashes') as hashes:
            with self.assertRaises(receipt.NoCandidate):
                receipt.candidate_hashes(self.spec)
            direction.assert_not_called()
            with patch.object(receipt,'selected_rows',return_value=self.groups),self.assertRaises(ValueError):
                receipt.candidate_hashes(self.spec)
            self.assertEqual(direction.call_count,1)
            hashes.assert_not_called()

    def test_no_cli_disclosure(self):
        args = ['review','--trial','t','--seal-sha256','s','--plan-sha256','p','--rx1','1','--rx2','2']
        for error,reason in ((receipt.NoCandidate('sensitive'),'no_strict_pair'),
                             (ValueError('sensitive'),'verification_failed')):
            out=io.StringIO()
            with patch.object(sys,'argv',args),patch.object(receipt,'review',side_effect=error),redirect_stdout(out):
                self.assertEqual(receipt.main(),1)
            self.assertEqual(json.loads(out.getvalue()),dict(available=False,selected_positions=0,reason=reason))

    def test_direction_uses_global_controls(self):
        empty = [v for v in self.scan['primary']['other_views'] if v['channel']==1]
        e,g,m = receipt.direction(self.groups,empty,self.scan['table'],11999052)
        self.assertEqual((e,g), (20,11973150))
        self.assertEqual([q['paired_control_omitted_paths'] for q in m],[20,58,20,58])
        with self.assertRaises(ValueError):
            receipt.direction(self.groups,[],self.scan['table'],11999052)


if __name__ == '__main__':
    unittest.main()
