"""Synthetic local ordering and public ADC alignment only. No device or capture required."""
from copy import deepcopy
import struct
import unittest

import coupler_ft1_labels as lab


class Labels(unittest.TestCase):
    def test_protected_window_only(self):
        p = dict(ws63_deployment=lab.NAME, media_stages_version=5, vendor_rx_label_version=1,
                 vendor_receipt_version=1, vendor_receipt_long_version=1,
                 rf_gate='Single passive dual observation. No comparison command or inferred MIC.')
        lab.check_plan(p)
        for change in (dict(media_stages_version=4),dict(ws63_deployment='other'),
                       dict(rf_selection_sha256=None),dict(vendor_rx_label_version=True)):
            with self.assertRaises(ValueError):
                lab.check_plan(p | change)
        with self.assertRaises(ValueError):
            lab.review(phy=False,edges=True)

    def test_prefix_explains_but_cannot_replace_failed_exit(self):
        ids = [1,1,8,0,162,0]
        raw = struct.pack('<9I10H5I',0x314f3441,1,76,*ids,0,1,2,1,4,5,3,1,1,0,0,7,6,0,16)
        identity = dict(zip(lab.tx_handoff.IDENTITY,ids,strict=True))
        c = dict(identity,member_handle=162,first=dict(flags=7,before_pending=1,before_credit=15,
                 after_pending=0,after_credit=16,applied=1),checks=dict(same_member=True,counts=True,
                 first_event=True,clean=False,deltas=False))
        h = dict(identity,checks=dict(all_returned_ok=True),returned_ok=[0,1],entered_count=2)
        d = dict(identity,hci=[0,1],returned=[0,1],comparable=True,hci_without_return=[])
        pair = dict(tx_handoff=h,tx_dispatch=d,media_completions=c,order_observed=False,
                    first_tx_icb=dict(psn=0),order_error='keep me')
        before = deepcopy(pair)
        result = lab.local_edges(raw,pair)
        self.assertIsNone(result['completion_psn'])
        self.assertFalse(result['strict_first_order'])
        self.assertEqual(result['strict_error'],'keep me')
        self.assertEqual(pair,before)
        with self.assertRaisesRegex(ValueError,'incomplete first two'):
            lab.tx_handoff.decode_first_order(raw,h,d,c)
        for index in (0,12,36,42,48,60,68):
            corrupt = bytearray(raw)
            corrupt[index] ^= 1
            with self.assertRaises(ValueError):
                lab.local_edges(corrupt,pair)
        c['member_handle'] += 1
        with self.assertRaises(ValueError):
            lab.local_edges(raw,pair)

    def test_ticket_gaps_are_not_missing_events(self):
        t = [dict(event=n,index=5,descriptor=dict(kind='clean_zero')) for n in range(7)]
        t[3]['descriptor'] = dict(kind='error',signature=0x8010,raw11=324)
        t[5]['descriptor'] = dict(kind='error',signature=0x8008,raw11=324)
        rows, start = [], []
        for k,e in enumerate((1,3,4,5),1):
            offset = int(e==3)
            r8, r10 = 5+int(e in (3,4))*128, offset*128
            rows.append(dict(ticket=k,event=e,retire_event=e+offset,r8=r8,r10=r10,pd=k,head=k,
                             flags=255,observed=lab.retire.old.raw_bucket(r8,r10)))
            start.append(dict(ticket=k,programmed=e,returned=e+offset,pd=k,head_match=True,length=324))
        counts = dict(submitted=4,returned=4,collected=4,programmed=4,raw00=2,raw88=1,
                      raw08=0,raw80=1,last8=5,last10=0)
        by_event = lab.match_retirements(rows,start,counts,t)
        stats = lab.local_statistics(by_event,t)
        self.assertEqual(stats['skipped_groups'],[2])
        self.assertEqual(stats['conditional_rule_shifts']['0']['delay_and_bucket'],4)
        self.assertEqual(stats['unconfirmed'],4)
        for change in (dict(event=1),dict(flags=251),dict(retire_event=7),dict(pd=9)):
            bad = deepcopy(rows)
            bad[1].update(change)
            with self.assertRaises(ValueError):
                lab.match_retirements(bad,start,counts,t)
        with self.assertRaises(ValueError):
            lab.match_retirements(rows,start,dict(counts,raw88=0),t)

    def test_all_phase_combinations_and_ambiguity(self):
        def packet(e, shift):
            return dict(start=100+e*160000+shift,seed=64+e,centre_mhz=2442,length=324)
        groups = [[packet(n,0),packet(n,1)] for n in range(6)]
        t = [dict(event=n,seed=64+n,g_rf=dict(plan=40),t_rf=42) for n in range(6)]
        stats, fit = lab.continuous(groups,[],t,folded=False)
        self.assertEqual(stats['fits'],{1:64})
        self.assertEqual([v[0][0] for v in fit[1]],list(range(6)))
        for e in t:
            e['t_rf'] = 40
        stats, fit = lab.continuous(groups,[],t,folded=False)
        self.assertEqual(stats['fits'],{2:64})
        self.assertIsNone(fit)
        with self.assertRaises(ValueError):
            list(lab.views_for_model(groups+[groups[0]],[]))
        with self.assertRaises(ValueError):
            list(lab.views_for_model(groups,[groups[0][0]]))

    def test_edge_alias_does_not_supply_direct_fit(self):
        g = [[dict(start=100,seed=79,centre_mhz=2434,length=324)]]
        t = [dict(event=0,seed=79,g_rf=dict(plan=48),t_rf=40)]
        self.assertIsNone(lab.continuous(g,[],t,folded=False)[1])
        self.assertEqual(lab.continuous(g,[],t,folded=True)[1][1][0][0],(0,'G',2450))
