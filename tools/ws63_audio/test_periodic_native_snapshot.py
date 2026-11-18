"""Offline parser/address guards only; never attach to a target."""
import unittest
from periodic_native_snapshot import QUIET,fields,locations,observations,quiet,frozen_report_available


class SnapshotTests(unittest.TestCase):
    def test_exact_layout(self):
        self.assertEqual(locations('$1 = 0xa00000\n$2 = 8\n',{'counter':'x'}),{'counter':{'address':0xa00000,'size':8}})

    def test_incomplete_and_unbounded_layout(self):
        for text in ('$1 = 0xa00000\n','$1 = 0x49010000\n$2 = 8\n',
                     '$1 = 0xa7ffff\n$2 = 4\n','$1 = 0xa00000\n$2 = 8192\n'):
            with self.assertRaises(ValueError):locations(text,{'x':'x'})

    def test_signed_enum_and_64bit(self):
        v,a=observations('SNAPSHOT_endpoint_fault=0xf8\nSNAPSHOT_time=1 2 3 4 5 6 7 8\nSNAPSHOT_RESUMED=running\n',
            {'endpoint_fault':{'size':1},'time':{'size':8}})
        self.assertEqual(v,{'endpoint_fault':-8,'time':0x0807060504030201});self.assertEqual(a,{})

    def test_exact_array(self):
        blob=bytes(range(28));v,a=observations('SNAPSHOT_pd='+' '.join(map(str,blob))+'\n',{'pd':{'size':28}})
        self.assertEqual(v,{});self.assertEqual(a,{'pd':blob.hex()})

    def test_bad_or_missing_field(self):
        for text in ('','SNAPSHOT_x=0\n','SNAPSHOT_a=0\n','SNAPSHOT_a=0 1\nSNAPSHOT_a=0 1\n',
                     'SNAPSHOT_a=0 256\n','SNAPSHOT_a=-1 0\n'):
            with self.assertRaises(ValueError):observations(text,{'a':{'size':2}})

    def test_quiet_requires_every_zero(self):
        v=dict.fromkeys(QUIET,0);self.assertTrue(quiet(v));v.pop('rx_borrowed');self.assertFalse(quiet(v))
        v=dict.fromkeys(QUIET,0);v['tx_reserved_pd']=1;self.assertFalse(quiet(v))

    def test_profile_bounded(self):
        self.assertEqual(fields(False),QUIET)
        p=fields(True);self.assertLess(len(p),160)
        self.assertIn('body1_data',p);self.assertIn('callback3_crc',p)
        self.assertTrue(all('retired_reports.slots[0]' in x for k,x in p.items() if k.startswith('endpoint_')))

    def test_emitted_or_overflowed_report_is_not_zero_pcm(self):
        self.assertTrue(frozen_report_available({'retired_used':1,'retired_dropped':0}))
        for row in ({},{'retired_used':0,'retired_dropped':0},{'retired_used':1,'retired_dropped':1},{'retired_used':2,'retired_dropped':0}):
            self.assertFalse(frozen_report_available(row))

    def test_optional_entry_counters_use_only_the_selected_layout(self):
        base=fields(True);early=fields(True,True)
        self.assertEqual(set(early)-set(base),{'rx_entry_'+k for k in ('checks','runs','gated','errors','saturated')})
        self.assertLess(len(early),160)
        self.assertEqual(fields(False,True),QUIET)


if __name__=='__main__':unittest.main()
