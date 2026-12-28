"""Synthetic receipts and frozen files only. Never invoke an actual observer, port or pack writer."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import maintenance as m
import test_quarantine as fixtures

q=m.q
G,T=q.solo.PAIR


class Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=q.plan()

    def setUp(self):
        def begin(manager):
            obj=manager.start()
            self.addCleanup(manager.stop)
            return obj
        self.begin=begin
        begin(patch.object(fixtures,'q',q))
        fixtures.Archive.setUp(self)
        self.ctx=begin(patch.object(m,'_context'))
        self.begin(patch.object(m,'read',q.read))
        self.begin(patch.object(m,'_write',self.put))
        # Even if a test accidentally calls the real stage, no system operation is permitted.
        bomb=AssertionError('hardware entry')
        self.sp=begin(patch.object(m.subprocess,'Popen',side_effect=bomb))
        self.begin(patch.object(m,'_state',side_effect=bomb))
        self.begin(patch.object(m,'_drivers',side_effect=bomb))
        self.begin(patch.object(m,'_backups',side_effect=bomb))
        self.begin(patch.object(m,'_lock',side_effect=bomb))
        self.p=m.plan()
        self.put(q.R/'maintenance.json',self.p)
        self.calls=[]

    put=fixtures.Archive.put
    ap1=fixtures.Archive.ap1
    mutate=fixtures.Archive.mutate

    def state(self,sn,pid=None):
        self.assertIsNone(pid)
        r=q.load(q.w.outdir(sn)/'before.json')['state']
        r['stamp']=self.clock
        self.clock+=10**9
        return r

    def fake(self,sn,d,ranges,after,expected,state):
        self.assertEqual(list(ranges.items()),list(q.PRE.items()))
        self.assertEqual(d,q.S/expected['phase']/sn)
        self.assertGreater(self.clock,after)
        self.calls.append((expected['phase'],sn))
        self.ap1(sn,expected['phase'])
        self.assertEqual(q.sha(q.read(d/'readback.cfg')),expected['config'])

    def pre(self):
        with patch.object(m,'_observe',side_effect=self.fake):
            out=m._capture(self.p,m.preflight()['check'],q.SITE,self.state)
        self.assertEqual(out,q.preimages())
        self.assertEqual(self.calls,list(m.PHASES))

    def test_real_archived_packages_and_read_templates(self):
        self.assertEqual(m.PROFILE,q.digest(self.plan))
        for sn in (G,T):
            base=q.A/'relay-pairs-post-guard-ap1-20261228'/sn
            self.assertEqual(q._batch(sn,base,q.PRE)[1],q.read(base/'readback.cfg'))
            p=q.w.z.a.DUE/'board'
            build=q.A/self.plan['installations'][sn]['build']
            row=m._pack(p/'restore'/sn/'restore.fwpkg',build/'loaderboot.bin',p/'old'/sn/'application.bin')
            self.assertEqual(row,q.decode(q.due('recovery.json'))[sn])
        with self.assertRaises(ValueError):
            m._partition(bytes(256))

    def test_review_rejects_changes_and_wrong_site(self):
        before=m.preflight()['check']
        for data,site in ((before,'unknown'),(dict(before,action=G),q.SITE),
                          (dict(before,preceding='0'*64),q.SITE)):
            with self.assertRaises(ValueError):m._capture(self.p,data,site,self.state)
        self.assertFalse((q.M/'preimages.json').exists())
        self.mutate(q.R/'maintenance.json',dict(self.p,device_writes=1),m.preflight)
        self.sp.assert_not_called()

    def test_interrupted_is_consumed_and_not_restored(self):
        def stop(*args):
            if self.calls: raise ValueError('simulated observer failure')
            self.fake(*args)
        with patch.object(m,'_observe',side_effect=stop):
            with self.assertRaisesRegex(ValueError,'simulated'):
                m._capture(self.p,m.preflight()['check'],q.SITE,self.state)
        self.assertEqual(self.calls,[('old',G)])
        self.assertTrue((q.M/'preimages.json').is_file())
        with self.assertRaises(ValueError):m.preflight()
        with self.assertRaises((ValueError,FileNotFoundError)):m.before_package()
        self.assertFalse((q.S/'restore').exists())

    def test_first_mismatch_stops_before_next_board(self):
        def changed(sn,d,*args):
            self.fake(sn,d,*args)
            self.put(d/'tail.bin',bytes(4096))
        with patch.object(m,'_observe',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'AP1 tail'):
                m._capture(self.p,m.preflight()['check'],q.SITE,self.state)
        self.assertEqual(self.calls,[('old',G)])
        self.sp.assert_not_called()

    def test_complete_in_memory_rollback_matches_validator(self):
        self.pre()
        decision=m.before_package()
        self.assertEqual(decision['preimages'],q.digest(q.preimages()))
        oldread=Path.read_bytes
        def view(p):
            return self.mem[p] if p in self.mem else oldread(p)
        # The original package parser uses stat(). Payload placeholders are sparse zero files.
        # Only the in-memory mapping can supply any real candidate or recovery bytes.
        for sn in (G,T):
            with (q.S/'old'/sn/'application.bin').open('r+b') as f:f.truncate(q.SIZE)
        (q.S/'restore').mkdir()
        with patch.object(Path,'read_bytes',view):
            rows={sn:m._restore(sn,self.plan['installations'][sn]) for sn in (G,T)}
        self.put(q.S/'recovery.json',rows)
        self.assertEqual(m.review()['recovery'],q.digest(q.recovery()))
        self.assertFalse(q.preflight(G)['install_authorized'])
        with self.assertRaises(ValueError):q.preflight(T)
        with self.assertRaises(ValueError):m.before_package()
        self.assertEqual([x['payload_sha'] for x in rows.values()],
            [self.plan['prior']['boards'][sn]['full'] for sn in (G,T)])
        for sn in (G,T):
            path=q.S/'restore'/sn/'restore.fwpkg'
            self.assertEqual(path.stat().st_size,0)
            raw=q.read(path)
            self.mutate(path,raw[:-1]+b'!',m.review)
        self.sp.assert_not_called()

    def test_bad_stage_and_foreign_observer(self):
        p=m.preflight()['check']
        altered=dict(self.p,batches=[dict(row,serial=T) for row in self.p['batches']])
        with self.assertRaisesRegex(ValueError,'role'):
            m._capture(altered,p,q.SITE,self.state)
        self.sp.assert_not_called()

    def test_running_only_pid_and_chronology(self):
        d=q.S/'old'/G
        d.parent.mkdir()
        sn=G
        real=q.w.outdir(sn)
        pid=q.load(real/'after.json')['pid']
        def observed(serial, who=None):
            self.assertEqual(serial,sn)
            self.clock+=10
            if who is None:return dict(q.load(real/'before.json')['state'],stamp=self.clock)
            self.assertEqual(who,pid)
            return dict(q.load(real/'during.json'),stamp=self.clock)
        def mono():
            self.clock+=10
            return self.clock
        def process(cmd,**options):
            self.assertEqual(cmd,self.p['batches'][0]['argv'])
            self.assertEqual(options['cwd'],q.w.d.HS)
            log=options['stdout']
            log.write(q.history(G,'openocd.log'));log.flush()
            class Fixture:
                def poll(self):return None
                def wait(self):return 0
            x=Fixture()
            x.pid=pid
            return x
        self.sp.side_effect=process
        previous=self.clock
        with patch.object(m,'_drivers'),patch.object(m.time,'monotonic_ns',mono):
            m._observe(sn,d,q.PRE,previous,self.p['batches'][0],observed)
        for key in q.PRE:self.put(d/(key+'.bin'),q.history(sn,key+'.bin'))
        self.assertEqual(q._ap1(sn,d,previous)['end_ns'],self.clock)
        self.assertEqual(self.sp.call_count,1)

    def test_no_new_ranges(self):
        for d,rs in ((q.S/'old'/T,q.PRE),(q.S/'old'/G,q.POST),(q.S/'old'/G,dict(q.PRE,other=(0,4)))):
            with patch.object(m,'_drivers'):
                with self.assertRaisesRegex(ValueError,'outside preimage scope'):
                    m._observe(G,d,rs,0,self.p['batches'][0],self.state)
        self.sp.assert_not_called()

    def test_temp_physical_path_unavailable(self):
        # Independent source instance, with the true path check and all subprocess calls prohibited.
        import importlib.util
        spec=importlib.util.spec_from_file_location('review_module',m.SELF)
        fresh=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fresh)
        with patch.object(fresh,'SELF',Path('/tmp/unreviewed.py')):
            with self.assertRaisesRegex(ValueError,'reviewed repository'):fresh._context()


if __name__=='__main__':
    unittest.main()
