"""Boundaries for a locked phase fit, sparse event masks and physical map identities."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import restart_slots_phase as r


class Boundary(unittest.TestCase):
    def test_seals_do_not_auto_enroll(self):
        with TemporaryDirectory() as d:
            d=Path(d)
            index=f'{sha256(b"archived").hexdigest()}  ./in'.encode()+b'\n'
            (d/'SHA256SUMS').write_bytes(index)
            dig=sha256(index).hexdigest()
            (d/'in').write_bytes(b'archived')
            self.assertEqual(r.sealed(d,dig,'in'),b'archived')
            (d/'in').write_bytes(b'other')
            with self.assertRaises(ValueError):r.sealed(d,dig,'in')
            (d/'SHA256SUMS').write_bytes(index*2)
            with self.assertRaises(ValueError):r.sealed(d,dig,'in')

    def test_offsets_no_holes_no_bridge(self):
        a={51:True,52:True,53:False,54:True}
        b={52:False,53:True,54:True}
        out=r.overlap(a,b)
        self.assertEqual(out['0'],dict(pairs=3,eligible=2,hits=1))
        self.assertEqual(out['-1'],dict(pairs=2,eligible=1,hits=1))
        self.assertEqual(out['1'],dict(pairs=3,eligible=2,hits=1))
        row=r.lag({10:True,11:True,50:True,52:True},start=11)
        self.assertEqual(row['41'],dict(pairs=1,eligible=1,hits=1,hit_rate=1))
        self.assertEqual(row['40'],dict(pairs=0,eligible=0,hits=0,hit_rate=None))

    def test_first_41_fit_and_all_ties(self):
        pre=[i in (4,6,14,18,28,29,37,40) for i in range(41)]
        a=pre+[True]*50+[None]*3
        b=pre+[False]*50+[None]*3
        fit=r.fit(a,r.boot._series(a))
        self.assertEqual(fit,r.fit(b,r.boot._series(b)))
        for k,v in fit.items():
            err,origins=r.phase.fit(pre,int(k))
            self.assertEqual((err,origins,origins[0]),(v['errors'],v['all_us'],v['first']))
        self.assertTrue(any(len(v['all_us'])>1 for v in fit.values()))
        with self.assertRaises(ValueError):r.fit([None]+a[1:],r.boot._series(a))
        with self.assertRaises(ValueError):r.fit(a,r.boot._series(b))

    def test_inclusive_edges_and_role_anchors(self):
        self.assertTrue(r.phase.inside(0,102400-3600,102400))
        self.assertFalse(r.phase.inside(0,102400-3601,102400))
        self.assertFalse(r.phase.inside(0,102400-3600,102400,1625))
        b=r.band_tables({40:True,41:True,42:False,43:True},
                        {40:2410,41:2408,42:2414,43:2416},0,0)['2408..2414']
        self.assertEqual(sum(v['n'] for k,v in b.items() if k.startswith('band1')),2)
        self.assertEqual(sum(v['missing'] for v in b.values()),2)

    def test_retirement_vs_program_and_no_repair(self):
        row=dict(event=0,retire_event=1,retire_delta=1,flags=255,r8=0x81)
        out=r.binding([row],[2406,2404])
        self.assertEqual((out['program'],out['retire']),(0,1))
        changed=r.binding([dict(row,r8=3)],[2406,2404])
        self.assertEqual((changed['program'],changed['retire']),(1,0))
        for update in (dict(r8=127),dict(flags=254),dict(retire_delta=0),
                       dict(event=True),dict(retire_event=2)):
            with self.assertRaises(ValueError):r.binding([row|update],[2406,2404])


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.joint,cls.receipt=r.load()

    def test_mask_source_and_generation(self):
        t=self.joint['t']['windows'][1]
        w=self.receipt['windows'][1]
        axis=r.callbacks(t,w)
        self.assertEqual((min(axis),max(axis),sum(axis.values())),(413,712,95))
        for key,value in [('base',52),('generation',1),('map','0'*75),('changes',1)]:
            b=deepcopy(t)
            b['map']['row'][key]=value
            with self.assertRaises(ValueError):r.callbacks(b,w)
        b=deepcopy(t)
        b['map']['t_seq_by_ramp'][0][1]+=1
        with self.assertRaises(ValueError):r.callbacks(b,w)

    def test_phy_and_map_binding(self):
        a=deepcopy(self.joint['association'])
        rf,edges=r.map_axis(self.raw,a,730)
        self.assertEqual(edges,[(0,1),(136,2),(336,3),(636,4)])
        self.assertEqual(len(rf),730)
        a['t_phy']['bw_rx']='0'
        with self.assertRaises(ValueError):r.map_axis(self.raw,a,730)
        a=self.joint['association']
        bad=self.raw.replace(b'checks=730 updates=0 overflow=0',b'checks=730 updates=1 overflow=0')
        self.assertNotEqual(self.raw,bad)
        with self.assertRaises(ValueError):r.map_axis(bad,a,730)

    def test_both_generations_and_unknown_suffix(self):
        out=r.report()
        self.assertEqual(out['native']['unknown_rx'],346)
        self.assertEqual([out['fits'][str(p)]['first'] for p in r.phase.PERIODS],[36400,35600,35500])
        for i,x in enumerate(out['windows']):
            self.assertEqual(x['r8']['retire'],300)
            self.assertEqual(x['r8']['program'],(254,258)[i])
            self.assertEqual(x['joint_cross']['0']['hits'],(40,39)[i])
            for p,v in x['projections'].items():
                self.assertEqual([y['origin_us'] for y in v],out['fits'][p]['all_us'])
                for y in v:
                    z=y['t_gap']
                    self.assertEqual(z['inside']+z['outside'],300)
                    self.assertEqual(z['inside_hits']+z['outside_hits'],x['gap_total'])
            self.assertEqual(x['projections']['102400'][0]['t_gap']['inside_hits'],(34,33)[i])
            self.assertEqual(x['lag_t_gap']['41']['hits'],(47,40)[i])
            self.assertEqual(sum(v[0][0] for v in x['per_mhz_test'].values()),x['gap_total'])
            self.assertEqual(sum(v[1][1] for v in x['per_mhz_test'].values()),(274,300)[i])


if __name__=='__main__':
    unittest.main()
