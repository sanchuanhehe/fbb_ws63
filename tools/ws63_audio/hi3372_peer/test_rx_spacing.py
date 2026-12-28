"""Local timing inventory and pair boundaries. No captures or device access."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import rx_spacing as s


def fixture(events, hits):
    codes = ''.join('b' if i in hits else '1' for i in range(events))
    t = dict(first=0,codes=codes,legend={'1':dict(kind='clean_zero'),
                                       'b':dict(kind='error',signature=0x8001)})
    predictions = [dict(event=i,code=c,t_2mhz_rf=2*(i%7),revision=1) for i,c in enumerate(codes)]
    return t,predictions


class Spacing(unittest.TestCase):
    def test_ordinal_does_not_imply_signature(self):
        track,p = fixture(83,{0,41,82})
        self.assertEqual(s.pairs(track)['0x8001'][41],
                         dict(pairs=2,preceding=2,following=2,opportunities=42))
        self.assertEqual(s.pairs(track)['0x8008'][41]['pairs'],0)
        self.assertEqual(s.projected(track,p),dict(pairs=2,predicted_centres=3,same_centre=0))
        p[41]['t_2mhz_rf']=p[0]['t_2mhz_rf']
        self.assertEqual(s.projected(track,p)['same_centre'],1)
        self.assertRaises(ValueError,s.projected,track,p[::-1])

    def test_no_pair_across_windows_and_no_tail_padding(self):
        items = []
        for n,hits in [(42,{41}),(83,{0,41,82}),(48,{0,41,42})]:
            t,p = fixture(n,hits)
            items.append(dict(event_count=n,histogram=s.pairs(t),projection=s.projected(t,p)))
        g = s.group(items)
        self.assertEqual((g['windows'],g['events']),(3,173))
        z = g['0x8001']
        self.assertEqual(z['counts'][41]['opportunities'],50)
        self.assertEqual(z['counts'][41]['pairs'],3)
        self.assertEqual(z['counts'][82]['opportunities'],1)
        self.assertEqual((z['at_peak_including_ties'],z['sole_peak']),(2,1))
        self.assertEqual(g['0x8008']['at_peak_including_ties'],0)

    def test_exact_manifest(self):
        with TemporaryDirectory() as d:
            p = Path(d)
            (p/'public').write_bytes(b'abc')
            rows = [[sha256(b'abc').hexdigest(),'./public']]
            self.assertEqual(s.checked(p,'public',rows),b'abc')
            self.assertRaises(ValueError,s.checked,p,'public',rows*2)
            (p/'public').write_bytes(b'abd')
            self.assertRaises(ValueError,s.checked,p,'public',rows)

    def test_invalid_inventories(self):
        for v in (None,[],{},['hi3372-../outside'],['hi3372-temp']*2):
            self.assertRaises(ValueError,s.review,v)

    def test_first_block_alone_selects_phases(self):
        t,p=fixture(84,{0,41,42,83})
        for row in p:
            row['t_2mhz_rf']=4 if row['event'] in (41,42) else 6
        x=s.phase_review(t,p)
        self.assertEqual(x['first_block_hits'],[0])
        self.assertEqual(x['later'],dict(marked_n=2,marked_hits=1,other_n=41,other_hits=2))
        self.assertEqual(x['matched'][4],dict(marked_n=1,marked_hits=1,other_n=1,other_hits=1))
        self.assertEqual(x['matched'][6]['other_hits'],1)
        self.assertRaises(ValueError,s.phase_review,t,p[:-1])
        self.assertRaises(ValueError,s.phase_review,*fixture(41,set()))
        t['first']=1
        self.assertRaises(ValueError,s.phase_review,t,p)

    def test_same_centre_different_windows_never_matched(self):
        items=[]
        for hits in ({0,41},set()):
            t,p=fixture(42,hits)
            items.append({'phase':s.phase_review(t,p)})
        totals=s.phase_totals(items)
        self.assertEqual((totals['comparable_windows'],totals['matched_window_centres']),(0,0))
        self.assertEqual(totals['later'],dict(other_n=1,other_hits=0,marked_n=1,marked_hits=1))

    def test_tail_excludes_two_events_after_final_clean_frame(self):
        t,p=fixture(50,set(range(50)))
        self.assertEqual(s.phase_review(t,p)['after_last_clean'],{})
        t['legend']['2']=dict(kind='clean_nonzero')
        t['codes']='1bbb2'+t['codes'][5:]
        p[0]['code']='1'
        p[4]['code']='2'
        x=s.phase_review(t,p)
        self.assertEqual(x['last_clean'],4)
        self.assertEqual(x['after_last_clean'][41],dict(eligible=2,pairs=2))
        self.assertEqual(x['after_last_clean'][42],dict(eligible=1,pairs=1))
        p[-1]['revision']=2
        x=s.phase_review(t,p)
        self.assertEqual(x['same_revision_tail'][41],dict(eligible=1,pairs=1))
        self.assertEqual(x['same_revision_tail'][42],dict(eligible=0,pairs=0))
        p[5]['revision']=3
        self.assertRaises(ValueError,s.phase_review,t,p)


if __name__ == '__main__':
    unittest.main()
