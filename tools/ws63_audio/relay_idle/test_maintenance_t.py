"""Rehearse the peer guard in synthetic evidence. Never call physical entry points."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import maintenance_t as t
import test_maintenance_ready as prior

r,g,q,G,T=t.r,t.g,t.q,t.G,t.T


class Pair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=q.plan()

    def setUp(self):
        for k,obj in (('r',r),('g',g),('q',q)):
            ctx=patch.object(prior,k,obj)
            ctx.start()
            self.addCleanup(ctx.stop)
        prior.Ready.setUp(self)
        self.begin(patch.object(t,'_formal'))
        self.begin(patch.object(r,'_formal'))

    select=prior.Ready.select
    tick=prior.Ready.tick
    process=prior.Ready.process
    put=prior.Ready.put
    mutate=prior.Ready.mutate
    ap1=prior.Ready.ap1
    review=prior.Ready.review
    consume=prior.Ready.consume
    restores=prior.Ready.restores
    state=prior.Ready.state
    run_site=prior.Ready.run_site
    device=prior.Ready.device
    tty=prior.Ready.tty
    process_g=prior.Ready.process_g
    do=prior.Ready.do
    simulate=prior.Ready.simulate
    prepare_g=prior.Ready.prepare_g
    run_ready=prior.Ready.run_ready

    def admit(self):
        self.prepare_g()
        self.peer=self.run_ready()
        self.select(T)
        self.request=t.preflight()
        self.assertEqual(self.request['g_ready'],q.digest(self.peer))
        self.assertEqual(self.request['plan'],t.plan())
        self.assertEqual(self.request['after'],self.peer['end_ns'])
        self.sp.side_effect=self.process_g

    def start_t(self):
        return t._install(q.digest(self.request),q.SITE,self.state,self.tty,SimpleNamespace(Serial=self.device))

    def test_no_implicit_peer(self):
        with self.assertRaises(ValueError):t.preflight()
        self.prepare_g()
        with self.assertRaises(ValueError):t.preflight()
        self.snapshot.assert_not_called()
        self.assertFalse((q.M/(T+'.json')).exists())
        self.assertFalse((q.S/'new'/T).exists())

    def test_checks_before_approval(self):
        self.admit()
        for review,site in ((self.reviewed,q.SITE),(q.digest(self.request),'unknown')):
            with self.assertRaises(ValueError):t._install(review,site,self.state,self.tty,None)
        with self.assertRaises(ValueError):g.preflight()
        with self.assertRaises(ValueError):t.ready_preflight()
        with self.assertRaises(ValueError):g._single(self.request,q.SITE,self.state,self.tty,None)
        for p in (g._out()/'solo.uart.bin',g._out()/'application.bin',r._folder()/'snapshot.tcl'):
            if p not in self.mem:self.put(p,q.read(p))  # UART sink is a regular temporary file.
            self.mutate(p,q.read(p)+b'!',t.preflight)
        self.assertEqual(self.actions,[])
        self.assertFalse((q.M/(T+'.json')).exists())

    def test_peer_drift_at_handoff(self):
        self.admit()
        p=r._mark(G,'return')
        original=t._retain
        def change(request,state,edge):
            self.assertEqual(edge,'before')
            z=q.load(p)
            z['stamp']+=1
            self.put(p,z)
            original(request,state,edge)
        with patch.object(t,'_retain',side_effect=change):
            with self.assertRaisesRegex(ValueError,'G evidence changed'):self.start_t()
        self.assertEqual(self.actions,[])
        self.assertTrue((q.M/(T+'.json')).exists())
        with self.assertRaises(ValueError):t.preflight()

    def test_announcement_removal_missing(self):
        self.admit()
        self.payload=b''.join(line for line in self.payload.splitlines(True) if b'phase=6 ' not in line)
        with self.assertRaisesRegex(ValueError,'cleanup'):self.start_t()
        self.assertEqual(self.actions,['loader','solo'])
        self.assertFalse((g._out(T)/'read').exists())
        self.assertFalse(t._marker('after').exists())
        self.snapshot.assert_called_once()

    def test_peer_activity_in_new_t_generation(self):
        self.admit()
        self.error='late'
        with self.assertRaisesRegex(ValueError,'unexpected activity'):self.start_t()
        self.assertEqual(self.actions,['loader','solo'])
        self.assertFalse(r._folder(T).exists())
        self.assertFalse(t._marker('after').exists())

    def test_block_changed_g_after_t(self):
        self.admit()
        original=t._retain
        def change(request,state,edge):
            if edge=='after':
                path=r._folder()/'snapshot.json'
                self.put(path,q.read(path)+b' ')
            original(request,state,edge)
        with patch.object(t,'_retain',side_effect=change):
            with self.assertRaises(ValueError):self.start_t()
        self.assertFalse(t._marker('after').exists())
        self.assertFalse(r._folder(T).exists())
        with self.assertRaises(ValueError):t.ready_preflight()

    def test_independent_t_and_ready_then_combined_replay(self):
        self.admit()
        result=self.start_t()
        self.assertEqual(self.actions,['loader','solo','post'])
        self.assertEqual(result['g_ready'],q.digest(self.peer))
        self.assertEqual(result['transfer']['solo']['phases'],[4,6,12])
        self.assertEqual(result['transfer']['solo']['serial'],T)
        self.snapshot.assert_called_once()
        self.assertFalse(r._folder(T).exists())
        with self.assertRaises(ValueError):t.preflight()
        self.sp.side_effect=AssertionError('no process after transfer')
        for digest in (self.reviewed,q.digest(self.request)):
            with self.assertRaises(ValueError):t._capture_ready(digest,q.SITE,self.state)
        self.assertFalse(r._intent(T).exists())
        for edge in ('before','after'):
            p=t._marker(edge)
            marker=q.load(p)
            owner=marker['owner']['live']
            owner['owners'][owner['nodes'][G]['uart']]=[343]
            self.mutate(p,marker,t.ready_preflight)
            self.mutate(p,dict(q.load(p),peer='0'*64),t.ready_preflight)
        request=t.ready_preflight()
        self.assertEqual(request['boot'],q.digest(result))
        final=t._capture_ready(q.digest(request),q.SITE,self.state)
        self.assertEqual(final,t.review_ready())
        self.assertEqual(self.snapshot.call_count,2)
        self.assertEqual([x.args[0] for x in self.snapshot.call_args_list],[G,T])
        self.assertTrue(final['t_ready']['new_t_resources_quiet'])
        self.assertEqual(q.digest(q.installed()['receipts']),final['isolated_receipts'])
        self.assertEqual(final['g_ready'],q.digest(self.peer))
        for k in ('install_authorized','media_authorized','reset_authorized','due_safe','due_watch_retired'):
            self.assertFalse(final[k])
        with self.assertRaises(ValueError):t.ready_preflight()
        with self.assertRaises(ValueError):r.preflight()
        for sn in (G,T):
            p=r._folder(sn)/'openocd.log'
            self.mutate(p,q.read(p).replace(b'SNAPSHOT_RESUMED=running',b''),t.review_ready)


class PathOnly(unittest.TestCase):
    def test_only_protected_path(self):
        with patch.object(t,'SELF',Path('/tmp/unreviewed-t.py')),patch.object(r,'_formal'):
            with self.assertRaisesRegex(ValueError,'production T only'):t._formal()
        with self.assertRaises(ValueError):g._role('23121309')


if __name__=='__main__':
    unittest.main()
