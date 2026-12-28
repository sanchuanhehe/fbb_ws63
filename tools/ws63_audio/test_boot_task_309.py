"""Public TaskCB projections only. All runtime records here are synthetic."""
import json
import struct
import tempfile
from pathlib import Path
import unittest

import boot_task_309 as bt


def profile(boot):
    names=sorted(bt.WORKERS)
    entries={name:0x250000+0x20*i for i,name in enumerate(names)}
    return bt.Profile(dict(boot_version=boot,base=0xa32000,task_array=0xa51000,
                    task_count=0xa51040,entries=entries),{addr:[k] for k,addr in entries.items()})


def uart(tid):
    return (f'[AUDIOCTRL] READY node=2 client=1 server=1 host_tid={tid}\r\n'
            f'[AUDIOCTRL] LLCP_BOUND acb=0 role=1 generation=1 host_tid={tid}\r\n'
            f'[AUDIOCTRL] BOUND lcid=0 generation=1 host_tid={tid}\r\n').encode()


def put(w,p,i,name,state=8,prio=11):
    w[2+3*i:5+3*i]=[state+(prio<<16),i,p.evidence['entries'][name]]


def sample(p,tid):
    hdr=[p.evidence['base'],bt.COUNT]
    w=hdr+[v for i in range(bt.COUNT) for v in (1,i,0)]+hdr
    put(w,p,tid,'schedule_loop')
    for i,name in enumerate(('bt_thread_handle','btsrv_task_body','sdk_msg_thread',
                             'audio_task','bt_acore_task_main'),1):
        put(w,p,i,name,prio=12)
    if p.evidence['boot_version']==0:
        for i,name in enumerate(sorted(bt.BACKGROUND),6):
            put(w,p,i,name,prio=23)
    return w


class BootTask309(unittest.TestCase):
    def test_ordered_sparse_projection_and_guard_reads(self):
        v=bt.layout(profile(0))
        a=v['addresses']
        self.assertEqual(len(a),88)
        self.assertEqual(a[:2],a[-2:])
        self.assertEqual(len(set(a)),86)
        self.assertEqual(a[2:5],[0xa32004,0xa32014,0xa32018])
        self.assertEqual(a[-5:-2],[0xa32000+27*108+k for k in (4,20,24)])

    def test_moving_tid_both_profiles_no_assigned_bt_id(self):
        for boot,tid in ((0,15),(2,12),(2,23),(0,27)):
            p=profile(boot)
            w=sample(p,tid)
            got=bt.review(p,uart(tid),w)
            self.assertTrue(got['snapshot_matches'])
            self.assertFalse(got['full_acceptance'])
            self.assertEqual(got['by_entry']['bt_thread_handle'],[1])
            self.assertEqual(got['by_entry']['schedule_loop'],[tid])
            self.assertEqual(got,bt.review(p,uart(tid),struct.pack('<88I',*w)))
            json.dumps(got,allow_nan=False)

    def test_wrong_or_duplicated_host_uart_never_matches(self):
        p=profile(2)
        raw=uart(23)
        for data in (b'',raw+raw,uart(15),raw.replace(b'role=1',b'role=0'),
                     raw.replace(b'node=2',b'node=1'),raw.replace(b'host_tid=23',b'host_tid=25',1),
                     raw.replace(b'BOUND lcid=0 generation=1',b'BOUND lcid=0 generation=2')):
            result=bt.review(p,data,sample(p,23))
            self.assertFalse(result['snapshot_matches'])
            self.assertEqual(result['by_entry']['schedule_loop'],[23])

    def test_missing_wrong_aliased_or_duplicated_live_entry(self):
        for change in ('missing','wrong','duplicate','priority','alias'):
            p=profile(2)
            w=sample(p,23)
            if change=='missing':w[2+3*23]=1
            if change=='wrong':w[4+3*23]+=2
            if change=='duplicate':put(w,p,24,'schedule_loop')
            if change=='priority':put(w,p,23,'schedule_loop',prio=15)
            if change=='alias':p.symbols[w[4+3*23]].append('alias')
            self.assertFalse(bt.review(p,uart(23),w)['snapshot_matches'])

    def test_missing_background_and_retained_link_roots(self):
        p=profile(0)
        w=sample(p,15)
        w[2+3*6]=1
        self.assertFalse(bt.review(p,uart(15),w)['snapshot_matches'])
        p=profile(2)
        for name in bt.BACKGROUND_ALL:
            w=sample(p,12)
            put(w,p,17,name)
            self.assertFalse(bt.review(p,uart(12),w)['snapshot_matches'])
            w[2+3*17]=1
            result=bt.review(p,uart(12),w)
            self.assertTrue(result['snapshot_matches'])
            self.assertNotIn(name,result['background_workers'])

    def test_foreign_storage_corrupt_or_incomplete_rows_rejected(self):
        p=profile(2)
        data=sample(p,17)
        for w in (data[:-2],data[:-1],data+[1],b'\0'*351,b'\0'*353,{i:v for i,v in enumerate(data)}):
            with self.assertRaises(ValueError):bt.review(p,uart(17),w)
        for i,v in ((0,0xa30000),(1,29),(-1,27),(-2,0xa34000),
                    (2,False),(2,1<<32),(2,-1),(5,0),(5,0x101),(5,9),
                    (5,8+(32<<16)),(6,4),(7,0)):
            w=data.copy()
            w[i]=v
            with self.assertRaises(ValueError):bt.review(p,uart(17),w)

    def test_pair_preserves_priorities_stack_and_static_irq_slot(self):
        a,b=profile(0),profile(2)
        for p in (a,b):
            n=p.evidence['boot_version']
            names=['common'+str(i) for i in range(7)]+([] if n else
                ['wifi_host_task','radar_driver_task','radar_feature_task'])
            p.evidence.update(irq=dict(stub=0x14d400,slot=0x183924,dispatcher=0x35a102+n),
                linked_boot=dict(tasks=[dict(name=k,symbol=k,stack=1024,priority=5,entry=10+n) for k in names],
                    checks=dict(init_dev_addr=True,cmu_xo_trim_init=True,background_link_roots=True)))
        self.assertTrue(bt.pair_table(a,b)['table_matches'])
        with self.assertRaises(ValueError):bt.pair_table(b,a)
        b.evidence['irq']['slot']-=4
        self.assertFalse(bt.pair_table(a,b)['table_matches'])
        b.evidence['irq']['slot']+=4
        b.evidence['linked_boot']['tasks'][3]['stack']=512
        self.assertFalse(bt.pair_table(a,b)['table_matches'])

    def test_wrong_boot_board_or_forged_build_input_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'manifest.json'
            m=dict(control_node=2,query_media=True,query_peer_control=True,query_native_open=True)
            for invalid in (dict(control_node=1),dict(query_media=1),dict(sle_only_boot_version=True),
                            dict(sle_only_boot_version=1),dict(sle_only_boot_version=3)):
                f.write_text(json.dumps({**m,**invalid}))
                with self.assertRaises(ValueError):bt.linked(tmp)
            f.write_text(json.dumps({**m,'files':{'ws63-audio.elf':{'size':1,'sha256':'00'*32}}}))
            (f.parent/'ws63-audio.elf').write_bytes(b'?')
            with self.assertRaises(ValueError):bt.linked(tmp)


if __name__=='__main__':
    unittest.main()
