"""Host-only tests. No operator is called, including on rejected input."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import turn_quarantine as q

class TestHistoricalReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=q.old.check()
        cls.layout=json.loads((q.INIT/'layout.json').read_bytes())
    def change(self,point,**updates):
        s=deepcopy(self.r)
        s['points'][point].update(updates)
        with self.assertRaises(ValueError):q.progress(s,self.layout)
    def test_original(self):
        t=q.review()
        self.assertEqual(t['original_disposition'],'needs_review')
        self.assertEqual(t['original_unresolved'],['Host publication/retirement'])
        self.assertEqual(t['linked']['count'],20)
        self.assertEqual(t['linked']['total_bytes'],7144)
        for key in ('normal_release','same_boot_reuse','watch_retired','may_restart','may_flash','radio_quiet_proven'):
            self.assertIs(t[key],False)
        p=t['progress']
        self.assertEqual((p['subsequent_publications'],p['subsequent_completions']),(126,127))
        self.assertEqual(sum(p['equalities_by_group'].values()),245)
        self.assertIs(t['prior']['after_wdt_boot_status'],False)
    def test_whole_predicate_projection(self):
        for k,v in self.r['points'][0].items():
            if v is True:
                for i in (0,1):
                    with self.subTest(name=k,index=i):self.change(i,**{k:False})
    def test_typed_boolean(self):
        self.change(1,**{q.W+'pending':1})
    def test_retained_watch_is_not_released(self):
        for k in q.old.WATCH:
            self.change(1,**{k:1-self.r['points'][1][k]})
    def test_not_last(self):
        self.change(1,**{q.W+'stats.executed':180979})
        self.change(0,**{q.W+'stats.executed':180852})
        self.change(0,**{q.W+'stats.executed':180854})
    def test_no_progress(self):
        self.change(1,**{q.W+s:180854 for s in ('publication','stats.executed','stats.posted')})
        self.change(1,**{q.D+'last_us':self.r['points'][0][q.D+'last_us']})
    def test_no_cancellation_or_unknown_post(self):
        self.change(1,**{q.W+'stats.cancelled':1})
        self.change(0,**{q.W+'publication':180853})
        self.change(1,**{q.W+s:0xffffffff for s in ('publication','stats.executed','stats.posted')})
    def test_incomplete_or_relabelled(self):
        for k,v in [('points',self.r['points'][:1]),('unresolved',[]),('may_flash',True),
                    ('normal_release',True),('watch_retired',True),('same_boot_reuse',True)]:
            with self.subTest(name=k):
                with self.assertRaises(ValueError):q.progress(dict(self.r,**{k:v}),self.layout)
    def test_no_moved_origin(self):
        self.change(1,**{q.D+'removed_us':self.r['points'][0][q.D+'removed_us']+1})
        self.change(1,**{'audio_control.deadline':0})
    def test_pins(self):
        with self.assertRaises(ValueError):q.raw(q.INIT/'result.json','0'*64)
if __name__=='__main__':
    unittest.main()
