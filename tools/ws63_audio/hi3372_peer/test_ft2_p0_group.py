"""Archived FT1 controls and in-memory simulated FT2 fields. No trial, path or archive writes."""
from pathlib import Path
import struct
import unittest

import ft2_p0_group as f
import test_ft2_read as fixtures


def records(name,*,simulate=False):
    path=(Path(f.cp.__file__).resolve().parents[3]/'artifacts/ws63-audio'/
          ('hi3372-'+name+'-20261228')/'observed-3372')
    data={k:(path/(k+'.bin')).read_bytes() for k in
          ('native-controller','native-member','native-group','native-member-hci',
           'host-paths','native-open','connection','services')}
    if simulate:
        events=bytearray(fixtures.Fields().inputs(0)[0])
        struct.pack_into('<I',events,4,1)
        data['ft2-events']=events
        c=data['native-controller']
        wire=f.cp.native_controller_record(c)['set_wire']
        data['native-controller']=c.replace(bytes.fromhex(wire),f.ft2_read.profile(0))
        trace=bytearray(data['native-member-hci'])
        for i,item in enumerate(f.cp.native_member_hci_record(trace)['entries']):
            if item['stage']=='retire' and item['opcode'] in (0xa80f,0xa812):
                pos=20+40*(item['opcode']==0xa812)
                trace[46+20*i:54+20*i]=events[pos:pos+8]
        data['native-member-hci']=trace
    return data


class Lifetime(unittest.TestCase):
    def test_real_ft1_never_sufficient(self):
        for name in ('restart-slots','restart-queue','same-member'):
            verdict=f.lifetime(records(name).__getitem__)
            self.assertFalse(verdict['controller']['configured'])
            self.assertIsNone(verdict['local_release'])

    def test_modes(self):
        for name,phase in (('restart-slots',4),('restart-queue',8),('same-member',7)):
            data=records(name,simulate=True)
            verdict=f.lifetime(data.__getitem__)
            c=verdict['controller']
            self.assertEqual(verdict['phase'],phase)
            self.assertTrue(c['configured'])
            self.assertEqual(c['fault_remove_receipts'],phase==8)
            self.assertEqual(c['confirmed'],phase==4)
            self.assertEqual(c['retired'],phase==4)
            self.assertEqual(verdict['local_release'],phase==4)
            self.assertTrue(all(verdict[k] is None for k in ('normal_release','t_reception','media_pass','rf')))
        data=records('restart-slots',simulate=True)
        data['ft2-events']=bytes(96)
        v=f.lifetime(data.__getitem__)
        self.assertTrue(v['controller']['confirmed'])
        self.assertFalse(v['local_release'])

    def test_boundaries(self):
        data=records('restart-slots',simulate=True)
        g=f.cp.native_group_record(data['native-group'])
        c=f.cp.native_controller_record(data['native-controller'])
        link=f.services.forward(f.services.decode_services(data['services']),f.services.decode(data['connection']),
                                expected_address=f.services.FANGGE_ADDRESS_ISOLATED_309)
        self.assertFalse(f.cp.inspect_controller(link,g,c,bandwidth=1)['configured'])
        for key,bad in [('generation',2),('member_handle',163),('sent_wire',f.ft2_read.profile(2).hex()),
                        ('set_result',c['set_result']|dict(events=2)),('role',1),('register_rc',1)]:
            self.assertFalse(f.controller(link,g,c|{key:bad})['configured'])
        for key,bad in [('remove_result',c['remove_result']|dict(events=2)),
                        ('remove_ingress',c['remove_ingress']|dict(prefix='0428010007')),
                        ('remove_transport',c['remove_transport']|dict(wire='a10428010007')),('remove_status',1)]:
            self.assertFalse(f.controller(link,g,c|{key:bad})['confirmed'])
        for key,bad in [('connection',2),('host_gone',0),('host_member',1),('wrong',1)]:
            self.assertFalse(f.controller(link,g|{key:bad},c)['confirmed'])
        self.assertFalse(f.controller(link|dict(linked=False),g,c)['configured'])


if __name__=='__main__':
    unittest.main()
