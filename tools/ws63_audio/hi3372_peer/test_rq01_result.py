"""Offline only. All RQ01 objects and normal Windows here are synthetic."""
import json
import struct
import unittest

import rq01_result as q
import test_restart_queue as qfixture
import test_same_member_result as normal

r=q.rq


def history():
    """Pinned old SAME_MEMBER failure. It has no real RQ01 queue."""
    directory=r.release.ART/'hi3372-same-member-20261228'
    path=directory/'observed-3372'
    old=json.loads(r.release.read(path/'result.json','10a2a27dc3af8df94afad0150b168b7db3f61a103b1bc8d6da2379c63331e9f9'))
    data={k:r.release.read(path/(k+'.bin'),old[k+'_sha256']) for k in r.objects() if k!=r.RECORD}
    data[r.RECORD]=bytes(r.queue.SIZE)
    raw=r.release.read(directory/'observe/23121309.uart.bin','c2792bc5edbf86a5a9a8888e29364e80d7e810c7f5f333423909f4eda6eb6aa2')
    return data,raw


def fake_queue(j):
    """Synthetic RQ01 positive control projected onto the old clocks, never an observed queue."""
    b,initial=qfixture.fixture()
    for i in range(2):
        src=r.queue._source(j,i)
        orig=r.queue._source(initial,i)
        for n in range(2):
            at=r.queue.HEADER.size+(2*i+n)*r.queue.STRIDE
            p=list(r.queue.POINT.unpack_from(b,at))
            p[:3]=[t+src['origin']-orig['origin'] for t in p[:3]]
            p[3]=src['gen']
            r.queue.POINT.pack_into(b,at,*p)
            for offset in (0,60):
                pos=at+r.queue.POINT.size+offset
                event,schedule,window=struct.unpack_from('<III',b,pos)
                delta=src['instant']-orig['instant']
                struct.pack_into('<III',b,pos,event,schedule+delta,window+delta)
    return bytes(b)


class Digital(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data,cls.raw=history()
        cls.fetch=cls.data.__getitem__
        cls.base=r.combined(cls.fetch,cls.raw)

    def test_normal_local_fixture_without_radio_never_identifies_one_air_transaction(self):
        records=normal.records()
        records[r.RECORD]=bytes(r.queue.SIZE)
        raw=normal.peer.fixture(300,300,(300,300),0)
        local=q.compare(records.__getitem__,raw)
        extra=local.pop('rq01_supplement')
        self.assertEqual(local,r.combined(records.__getitem__,raw))
        self.assertTrue(local['t']['complete'] and local['binding']['control_pair'])
        self.assertIsNone(extra['normal_transaction'])
        self.assertIsNone(extra['t_silence'])
        self.assertIsNone(local['lifecycle']['g_group_removed'])
        for w in local['windows']:
            for axis in ('g_to_t','t_to_g'):
                self.assertTrue(w[axis]['receiver']['full_consumption'])
                self.assertTrue(w[axis]['comparison']['full_content_coverage'])
        ident=local['t']['identity']
        b=dict(instant=ident['instant'],peer=ident['peer'],external_set=8,label=0,member_slot=0,t_acb=0)
        p=local['g']['paths']
        b.update(g_generation=p['generation'],g_connection=p['connection'],g_local_group=p['group_handle'],g_handle=p['handle'])
        a=dict(protected=True,labels=True,t_install=True,b2_queue=True,binding=b)
        self.assertTrue(q._normal_identity(local|{'association':a}))
        for k in b:
            a['binding']=b|{k:None}
            self.assertFalse(q._normal_identity(local|{'association':a}),k)

    def test_no_double_count_or_inferred_release(self):
        before=json.dumps(self.base,sort_keys=True,allow_nan=False)
        j=q.enrich(self.base,self.raw,self.fetch)
        d=j.pop('rq01_supplement')
        json.dumps(d,allow_nan=False)
        self.assertEqual(json.dumps(j,sort_keys=True),before)
        self.assertIsNone(d['normal_transaction'])
        self.assertEqual(d['errors'],{})
        self.assertFalse(j['lifecycle']['t_normal_exit'])
        self.assertIsNone(j['windows'][1]['g_to_t']['receiver'])
        t=d['t_silence']
        self.assertEqual([x['submitted'] for x in t['t_sources']],[300,98])
        self.assertEqual((t['t_receivers'][0]['consumed'],t['t_receivers'][1]['received']),(59,0))
        self.assertFalse(t['t_receivers'][1]['stop_recorded'])
        f=d['matched_fault']
        self.assertEqual(f['g_final_credit'],16)
        self.assertFalse(f['member_credit_before_down'] or f['group_removed'] or f['normal_release'])
        self.assertEqual(j['restart_queue']['relation'],'unknown')

    def test_nonempty_synthetic_queue_preserves_failure(self):
        data=self.data|{r.RECORD:fake_queue(self.base)}
        j=q.compare(data.__getitem__,self.raw)
        self.assertEqual(j['restart_queue']['relation'],'same_projection')
        self.assertEqual(j['restart_queue']['windows'][1]['classification'],'past_before_earliest_supply')
        self.assertFalse(j['lifecycle']['g_group_removed'] or j['lifecycle']['t_normal_exit'])
        self.assertFalse(j['rq01_supplement']['matched_fault']['normal_release'])

    def test_changed_or_missing_receipts_stay_unknown(self):
        for tag,old,new in (('END','received=59','received=58'),('QUERY_TX_FINAL','submitted=98','submitted=97'),
                ('FAULT_SOURCE_RUN','generation=2','generation=1'),('RX_CUSTODY','active_bindings=0','active_bindings=1'),
                ('QUERY_WINDOW','generation=1','generation=2'),('STOP_TAIL','token=5','token=6'),
                ('REARM_RETIRED','state=parked','state=active'),('CORE_FAULT','token=6','token=5')):
            with self.subTest(tag=tag):
                at=q.maps._rows(self.raw,tag)[0][0]
                bad=self.raw[:at]+self.raw[at:].replace(old.encode(),new.encode(),1)
                self.assertNotEqual(self.raw,bad)
                result=q.compare(self.fetch,bad)['rq01_supplement']
                self.assertIsNone(result['t_silence'])
                self.assertIsNone(result['matched_fault'])
                self.assertIn('t_silence',result['errors'])
        for bad in (self.raw+self.raw,self.raw[:self.raw.index(b'[AUDIOPCM] QUERY_TX_FINAL ')]):
            self.assertIsNone(q.compare(self.fetch,bad)['rq01_supplement']['t_silence'])

    def test_g_owner_hole_does_not_erase_t_local_counts(self):
        for key in ('owner-list','services'):
            data=self.data.copy()
            del data[key]
            d=q.compare(data.__getitem__,self.raw)['rq01_supplement']
            self.assertEqual(d['t_silence']['stop_count'],1)
            self.assertIsNone(d['matched_fault'])
            self.assertIn('matched_fault',d['errors'])


if __name__=='__main__':
    unittest.main()
