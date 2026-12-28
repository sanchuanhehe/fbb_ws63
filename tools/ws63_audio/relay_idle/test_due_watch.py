"""Only archived files, mock Tcl memory, synthetic logs and private temporary files."""
import copy
from pathlib import Path
import sys
import tempfile
import tkinter
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import due_watch as m
from due_watch import G,T,U32,z

NONCE='1f'*16
HOST=531859
PRODUCER=840271


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owner,cls.previous,_=m.d.helpers()
        cls.profiles={s:m.plan(s) for s in (G,T)}

    def simulate(self,sn,edits=None,cpu='running'):
        spec,prior=self.profiles[sn]
        op,cfg=m.operation(sn,spec,prior,NONCE)
        self.op=op
        self.spec=spec
        prior_lines=m.read(z.destination(sn)/'probe.log').decode('ascii').splitlines()
        self.records=[x for x in prior_lines if x.startswith('Info : ')]+['CODE_BEGIN='+cpu]
        self.requests=[]
        self.delays=[]
        self.stamps=[spec['prior_ns'][-1]+10_000_000_000+j for j in (0,500_000_000,2_500_000_000)]
        t=tkinter.Tcl()
        t.eval('proc WS63.cpu {name} {return '+cpu+'}')
        t.eval('proc targets {name} {if {$name ne "WS63.ap1"} {error "wrong target"}}')
        t.createcommand('echo',self.records.append)
        t.createcommand('sleep',lambda n:self.delays.append(int(n)))
        owner=self.previous.plans[sn]['reads']
        boot=spec['paired_startup_us'] if sn==T else [19105,208829,1200901,1220221]
        gate=[v for x in boot for v in (x&U32,x>>32)]+[0,m.HZ[sn],1,1,0,1,1]
        counts={}
        errors=[]
        def data(a,w,n,i,idx):
            row=(edits or {}).get(i,{})
            def val(k,default,edge=None):
                return row.get((k,edge),row.get(k,default))
            if a==0xa2b140:
                return val('gate',gate,idx)
            if a==0xa428b0:return [val('received',15,idx)]
            if a==0xa14438:return [val('entry',0xa12cfc,idx)]
            for off,count,k in m.HEADS:
                if a==off:return val(k,[0]*count,idx)
            for off,keys in m.GROUPS:
                if a==off and n==len(keys):
                    done=101+7*i
                    work=dict(host=HOST,producer=PRODUCER,enabled=1,have_tid=1,idle_feed=90+i,
                              publication=done,posted=done,executed=done,host_enter=done,host_exit=done)
                    return [val('work.'+k,work.get(k,0),idx) for k in keys]
            if a==0x4000501c:
                k='begin' if idx==0 else 'end'
                return [val(k,(spec['prior_end']+11*m.HZ[sn]+18000*i+idx*6480)&U32)]
            if a==0x400000a0:return [val('history',m.HISTORY[sn],idx)]
            for r in owner:
                if int(r['at'],16)!=a:continue
                self.assertEqual((w,n),(r['width'],r['n']))
                k=r['name']
                if r['kind']=='exact':return val(k,r['expect'])
                field=val(k,spec['anchor'][k])
                if r['kind'] in ('mask','list'):return [(field>>j)&1 for j in range(n)]
                return [field]
            for r in z.RUNS:
                if r['address']!=a:continue
                self.assertEqual((w,n),(r['width']*8,r['count']))
                vals=[]
                for k in r['names']:
                    mode=z.F[k]['check']
                    if mode in z.MASKS:
                        return val(k,[int(mode=='nonempty_pair')]*n)
                    old=spec['iso'][k]
                    if mode=='host':v=HOST
                    elif mode=='worker_or_zero':v=[0,HOST,PRODUCER][old]
                    elif mode in z.EXACT:v=z.EXACT[mode]
                    else:v=old
                    vals.append(val(k,v))
                return vals
            raise AssertionError((hex(a),w,n,i,idx))
        def read(address,width,length):
            a,w,n=int(address,16),int(width),int(length)
            i=int(t.getvar('i'))
            key=(i,a,w,n)
            idx=counts.get(key,0)
            counts[key]=idx+1
            self.requests.append((a,w,n))
            try:
                seq=data(a,w,n,i,idx)
                self.assertTrue(all(0<=x<1<<w for x in seq))
                return ' '.join(map(str,seq))
            except Exception as exc:
                errors.append(str(exc))
                return ''
        t.createcommand('read_memory',read)
        try:
            t.eval('\n'.join(cfg.decode().splitlines()[13:-8]))
        except tkinter.TclError as exc:
            self.records+=['READBACK_FAILED=1',str(exc)]
        self.assertFalse(errors)
        self.records.extend(['CODE_END='+cpu,'shutdown command invoked'])
        self.raw=('\n'.join(self.records)+'\n').encode()
        return self.raw

    def assess(self,raw=None):
        return m.decode(self.spec,self.raw if raw is None else raw,self.op['tag'],self.stamps)

    def test_real_renderer_and_fixed_envelope(self):
        for sn,(p,old) in self.profiles.items():
            op,raw=m.operation(sn,p,old,NONCE)
            with tempfile.TemporaryDirectory() as td:
                d=Path(td)
                cmd=m.ap1()(sn,{},d,read_commands=raw.decode().splitlines()[13:-8])
                self.assertEqual(cmd[:-1],op['argv'][:-1])
                self.assertEqual((d/'readback.cfg').read_bytes(),raw)
            self.assertEqual(raw.count(b'read_memory 0xa3bcc4 32 4]'),2)
            self.assertNotIn(b'read_memory 0xa3bccc ',raw)
            self.assertNotIn(b'ws63_ap1_dump',raw)
            with self.assertRaises(ValueError):
                m.check_reads(sn,old,raw.replace(b'0xa3bcc4 32 4',b'0xa3bcc4 32 5',1))
            with self.assertRaises(ValueError):m.operation(T if sn==G else G,p,old,NONCE)
            with self.assertRaises(ValueError):m.operation(sn,p,old,NONCE+'00')

    def test_two_points_no_authorization(self):
        for sn in G,T:
            self.simulate(sn)
            self.assertNotIn('READBACK_FAILED=1',self.records,str(self.records[-5:]))
            result=self.assess()
            self.assertEqual(self.requests,m.read_list(m.operation(sn,*self.profiles[sn],NONCE)[1])*2)
            self.assertEqual(self.delays,[400,317,1200])
            self.assertEqual(result['count'],2)
            self.assertTrue(result['counts']['host_counts_advanced'])
            self.assertTrue(result['strict_two_point_worker'])
            self.assertTrue(all(w['strict_group'] for p in result['samples'] for w in p['group_checks']))
            if sn==T:self.assertIn('0.retained_installation_history_changed',result['unresolved'])
            self.assertTrue(result['calibrated']['matches'])
            self.assertFalse(result['can_reset'] or result['approved'] or result['can_deploy'])
            self.assertEqual(result['samples'][0]['legacy_owner_stop'],sn==G)
            self.assertEqual(result['samples'][0]['boot']['paired_startup_matches'],sn==T)
            self.assertEqual(result['samples'][0]['iso']['iob_slots_0_installed'],0)
            self.assertEqual(result['samples'][0]['legacy_iso_failure'],False)
            self.assertNotIn(str(HOST),str(self.records))
            self.assertNotIn(str(PRODUCER),str(self.records))
            if sn==G:self.assertIn('0.post_stop_scan_cache_unresolved',result['unresolved'])

    def test_preserve_iso_failure_and_no_ticket_from_old_sample(self):
        edits={0:{'task_work_pending':1,'task_work_callback_active':1,'work.pending':1,
                  'work.callback_active':1,'work.executed':100,'work.host_exit':100,
                  'iob_slots_0_installed':1},1:{'iob_slots_0_installed':1}}
        self.simulate(T,edits)
        result=self.assess()
        self.assertEqual(result['count'],2)
        self.assertTrue(result['counts']['prior_post_covered'])
        self.assertFalse(result['counts']['old_sample_ticket_attributed'])
        for k in ('0.task_work_pending','0.task_work_callback_active','0.iob_slots_0_installed',
                  '0.work_held','0.work_ledger','1.iob_slots_0_installed','1.changed_projection'):
            self.assertIn(k,result['unresolved'])
        self.assertTrue(all(r['legacy_iso_failure'] for r in result['samples']))

    def test_strict_counter_and_moving_edges(self):
        for change,issue in [
            ({'work.publication':102},'strict_equality'),
            ({'work.executed':100,'work.cancelled':1,'work.host_enter':100,'work.host_exit':100},'strict_equality'),
            ({'work.posted':102},'work_ledger'),
            ({('work.posted',1):102},'work_edges_changed'),
            ({'work.executed':U32},'counter_wrap_or_limit'),
            ({'task_work_pending':1},'iso_work_conflict'),
            ({'work.preparing':1},'work_held')]:
            self.simulate(T,{0:change})
            self.assertIn('0.'+issue,self.assess()['unresolved'])
        self.simulate(T,{1:{'work.posted':101,'work.executed':101,'work.publication':101,
                            'work.host_enter':101,'work.host_exit':101}})
        self.assertIn('host_progress_unconfirmed',self.assess()['unresolved'])

    def test_guard_stops_extra_point(self):
        for edit in ({'cmd_mask':[0,350007]}, {'ssap_response_mask':[110003,0]},
                     {'pend_cmd_nonzero':[270005]}, {'gle_link_tail_nonzero':[410009]},
                     {'work.context_errors':1},{'work.nmi_entry':1},
                     {('work.producer',1):PRODUCER+1},{'work.host':HOST+1},
                     {'iob_slots_0_used':1},{'ssap_bindings_0_link':470093},
                     {'scan_active':1},{'app_mailbox_seek_stopped':0},{'boot_count':2}):
            self.simulate(G,{0:edit})
            result=self.assess()
            self.assertEqual(result['count'],1)
            self.assertIn('two_points_missing',result['unresolved'])
            self.assertIsNone(result['counts']['host_counts_advanced'])
            for pointer in (350007,110003,270005,410009,470093):
                self.assertNotIn(str(pointer),str(self.records))

    def test_hard_boundaries_and_wrong_image(self):
        for sn,edit in ((G,{'history':24}),(T,{('history',1):26}),(G,{'received':30}),
                        (G,{'entry':0}), (T,{'gate':[0]*15}), (G,{'image_230128':[0]*32}),
                        (T,{'lm':1}), (G,{'cached_pcm_watch':0}), (T,{'cmd_mask':[0]})):
            self.simulate(sn,{0:edit})
            with self.assertRaises(ValueError):self.assess()
        self.simulate(T,cpu='halted')
        self.assertFalse(self.requests)
        with self.assertRaises(ValueError):self.assess()

    def test_scan_bits_are_independent(self):
        self.simulate(G,{0:{'cached_event_scan':0,'cached_lm_scan':0}})
        r=self.assess()
        self.assertIn('0.changed_scan_cache',r['unresolved'])
        self.assertIn('1.changed_projection',r['unresolved'])
        self.assertIn('0.prebind_watch_held',r['unresolved'])
        self.assertEqual(r['samples'][0]['iso']['scan_active'],0)
        self.assertFalse(r['radio_quiet_proven'])

    def test_new_boot_or_counter_wrap_remains_unknown(self):
        prior=self.profiles[G][0]
        gate=[19105,0,208829,0,1200901,0,1220222,0,0,prior['hz'],1,1,0,1,1]
        self.simulate(G,{1:{'gate':gate}})
        with self.assertRaises(ValueError):self.assess()
        self.simulate(T,{0:{'begin':U32-3999,'end':1000},1:{'begin':10001,'end':15101}})
        result=self.assess()
        self.assertEqual(result['samples'][0]['elapsed'],5000)
        self.assertEqual(result['samples'][1]['gap'],9001)
        self.assertIn('calibrated_clock_unknown',result['unresolved'])
        self.simulate(G,{0:{'work.posted':U32}})
        result=self.assess()
        self.assertIsNone(result['counts']['host_counts_advanced'])
        self.assertFalse(result['strict_two_point_worker'])

    def test_clock_timing_and_incomplete_records(self):
        self.simulate(T,{0:{'begin':0,'end':8192}})
        r=self.assess()
        self.assertIn('0.rtc',r['unresolved'])
        self.assertIn('calibrated_clock_unknown',r['unresolved'])
        self.simulate(G)
        for damaged in (self.raw.replace(b'SWD DPIDR 0x5ba02477',b'SWD DPIDR 0x00000000',1),
                        self.raw.replace(b'OB-RA4M2-Full',b'OB-Wrong',1),
                        self.raw.replace(b'WK_END=',b'WK_LOST=',1),
                        self.raw.replace(b' 0 0|',b' 0 0|0|',1),
                        self.raw.replace(b'WK_WORK ',b'WK_UNKNOWN ',1),
                        self.raw.replace(b'WK_FLAGS 23121305 0|1',b'WK_FLAGS 23121305 0|0',1),
                        self.raw.replace(b'WK_BEGIN=',b'WK_BEGIN=1',1),
                        self.raw.replace(b'CODE_END=running',b'CODE_END=halted',1),self.raw[:-1]):
            with self.assertRaises(ValueError):self.assess(damaged)

    def test_prior_owner_receipts_and_changed_bridge_or_pid(self):
        for sn in G,T:
            self.simulate(sn)
            old=z.destination(sn)
            start,during,end=[m.d.load(old/n) for n in ('before.json','during.json','after.json')]
            start.update(argv=self.op['argv'],config=self.op['config'])
            start['state']['stamp'],during['stamp'],end['state']['stamp']=self.stamps
            def audit():
                return m.audit(sn,*self.profiles[sn],NONCE,start,during,end,self.raw)
            self.assertEqual(audit()['count'],2)
            changed=copy.deepcopy(during)
            during['bridge'][next(iter(during['bridge']))]=[end['pid']]
            with self.assertRaises(ValueError):audit()
            during=changed
            end['pid']+=1
            with self.assertRaises(ValueError):audit()

    def test_full_record_replay_and_tamper(self):
        for sn in G,T:
            p,old=self.profiles[sn]
            self.simulate(sn)
            with tempfile.TemporaryDirectory() as td:
                out=Path(td)
                with patch.object(m,'outdir',return_value=out), patch.object(m,'plan',return_value=(p,old)):
                    op,cfg=m.operation(sn,p,old,NONCE)
                    start,during,end=[m.d.load(z.destination(sn)/n) for n in
                                      ('before.json','during.json','after.json')]
                    start.update(argv=op['argv'],config=op['config'])
                    start['state']['stamp'],during['stamp'],end['state']['stamp']=self.stamps
                    for k,v in {'before.json':start,'during.json':during,'after.json':end,
                                'readback.cfg':cfg,'plan.json':p,'operation.json':op,
                                'probe.log':self.raw,'due_watch.py':m.read(m.SELF)}.items():
                        m.d.save(out/k,v)
                    m.d.save(out/'exit.json',{q.name:m.sha(m.read(q)) for q in out.iterdir()})
                    r=m._verify(sn,True)
                    self.assertEqual(m.check(sn),r)
                    self.assertFalse(r['all_resources_retired'] or r['media_credit_proven'])
                    (out/'probe.log').write_bytes(self.raw+b'\n')
                    with self.assertRaises(ValueError):m.check(sn)

    def test_replay_only_and_existing_attempt(self):
        with tempfile.TemporaryDirectory() as td, patch.object(m.d,'A',Path(td)):
            self.assertFalse(m.fresh(T).exists())
            m.outdir(T).mkdir()
            with self.assertRaises(ValueError):m.fresh(T)
            with self.assertRaises(ValueError):m.fresh('23121309')


if __name__=='__main__':
    unittest.main(verbosity=2)
