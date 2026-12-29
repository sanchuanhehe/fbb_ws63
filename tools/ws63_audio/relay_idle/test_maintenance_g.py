"""Memory fixtures and fresh temporary evidence only. No loader, SDK, port or probe."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import maintenance_g as g
import receipt_window
import test_maintenance_site as site_tests

m,s,q,G,T=g.m,g.s,g.q,g.G,g.T


class Window(unittest.TestCase):
    def test_each_import_keeps_old_backup_but_reads_new_solo(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            a=Path(tmp).resolve()
            old=a/'relay-idle-window-20261228'
            new=a/'relay-idle-window-20261229'
            driver=SimpleNamespace(q=SimpleNamespace(A=a,PREVIOUS=old,R=new,S=new/'board',
                                                      solo=SimpleNamespace(WINDOW=old.name)))
            with self.assertRaises(ValueError):receipt_window.bind(driver)
            (new/'board').mkdir(parents=True)
            driver.q.S=old/'board'
            with self.assertRaises(ValueError):receipt_window.bind(driver)
            driver.q.S=new/'board'
            current=receipt_window.bind(driver).q
            self.assertEqual(current.PREVIOUS,old)
            self.assertEqual(a/current.solo.WINDOW/'board',current.S)
            with self.assertRaises(ValueError):receipt_window.bind(driver)


class Operator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=q.plan()

    def setUp(self):
        for k,obj in (('q',q),('m',m),('s',s)):
            ctx=patch.object(site_tests,k,obj)
            ctx.start()
            self.addCleanup(ctx.stop)
        site_tests.Records.setUp(self)
        self.begin(patch.object(g,'_formal'))
        self.begin(patch.object(g.signal,'pthread_sigmask',return_value=set()))
        self.begin(patch.object(g.time,'sleep'))
        self.begin(patch.object(g.os,'link',lambda a,b:self.put(b,q.read(a))))
        self.restores()
        self.select(G)

    def select(self,sn):
        self.sn=sn
        self.expect=g._plan(self.plan,sn)
        self.waited=False
        self.error=''
        self.payload=site_tests.test.fixtures.transcript(sn)
        self.actions=[]

    tick=site_tests.Records.tick
    process=site_tests.Records.process
    put=site_tests.Records.put
    mutate=site_tests.Records.mutate
    ap1=site_tests.Records.ap1
    review=site_tests.Records.review
    consume=site_tests.Records.consume
    restores=site_tests.Records.restores
    state=site_tests.Records.state
    run_site=site_tests.Records.run_site

    def device(self,path,baud,*,timeout,exclusive):
        self.assertEqual((path,baud,timeout,exclusive),(self.expect['uart'],115200,.25,True))
        self.actions.append('solo')
        owner=self
        class Port:
            i=0
            def __enter__(self):return self
            def __exit__(self,*details):pass
            def read(self,n):
                owner.assertEqual(n,4096)
                owner.clock+=250000000
                self.i+=1
                if self.i==245:return owner.payload
                if self.i==330 and owner.error=='late':return b'[AUDIOCTRL] CONNECTION late\r\n'
                return b''
        return Port()

    def tty(self,pid):
        sn=self.sn
        z=self.state(sn)
        z['live']['owners'][self.expect['uart']]=[pid]
        if self.error=='occupied':raise ValueError('occupied')
        return z

    def process_g(self,cmd,**kwargs):
        sn=self.sn
        if cmd==self.expect['argv']:
            self.actions.append('loader')
            f=g._flash(sn)
            meta=q.decode(q.due(f'flash/{sn}/metadata.json'))
            meta.update(image_sha256=q.solo.SIGNED[sn],flash=self.expect['flash'],
                        package_sha256=self.expect['candidate']['files']['ws63-audio-app.fwpkg'])
            self.put(f/'devices.json',q.due(f'flash/{sn}/devices.json'))
            self.put(f/'metadata.json',dict(meta,phase='waiting_flash_terminal',terminal=False))
            self.put(f/'reset.log',q.due(f'flash/{sn}/reset.log'))
            self.put(f/'flash.log',b'Flashing completed successfully!\n')
            def finish():
                self.waited=True
                self.clock+=95*10**9
                self.put(f/'metadata.json',meta)
                return int(self.error=='failed')
            return SimpleNamespace(pid=6013,poll=lambda:None,wait=finish)
        self.assertEqual(cmd,self.expect['readback'])
        self.actions.append('post')
        out=g._out(sn)/'read'
        kwargs['stdout'].write(q.due(f'new/{sn}/read/openocd.log'))
        kwargs['stdout'].flush()
        def done():
            pin=self.expect['candidate']
            data=q.read(q.A/pin['build']/'ws63-audio-sign.bin').ljust(q.SIZE,b'\xff')
            if self.error=='tail':data=data[:-1]+bytes(1)
            self.put(out/'application.bin',data)
            self.put(out/'history.bin',bytes([27,0,0,0]))
            self.clock+=105*10**9
            return 0
        return SimpleNamespace(pid=q.load(g.w.outdir(sn)/'after.json')['pid'],poll=lambda:None,wait=done)

    def do(self):
        self.sp.side_effect=self.process_g
        return g._install(q.digest(g.preflight()),q.SITE,self.state,self.tty,SimpleNamespace(Serial=self.device))

    def test_no_site_or_unsigned_scope(self):
        with self.assertRaises(ValueError):g.preflight()
        self.run_site()
        for review,site in (('0'*64,q.SITE),(q.digest(g.preflight()),'unknown')):
            with self.assertRaises(ValueError):g._install(review,site,self.state,self.tty,None)
        self.assertEqual(self.actions,[])
        self.assertFalse((q.M/(G+'.json')).exists())

    def test_busy_transfer_finishes_once(self):
        self.run_site()
        self.error='occupied'
        with self.assertRaisesRegex(ValueError,'occupied'):self.do()
        self.assertTrue(self.waited)
        self.assertEqual(self.actions,['loader'])
        with self.assertRaises(ValueError):g.preflight()

    def test_nonzero_exit_no_retry(self):
        self.run_site()
        self.error='failed'
        with self.assertRaisesRegex(ValueError,'failed'):self.do()
        self.assertEqual(self.actions,['loader'])
        with self.assertRaises(ValueError):g.preflight()

    def test_late_input_blocks_readback(self):
        self.run_site()
        self.error='late'
        with self.assertRaisesRegex(ValueError,'unexpected activity'):self.do()
        self.assertEqual(self.actions,['loader','solo'])
        self.assertGreaterEqual(q.load(g._out()/'solo-window.json')['reads'][-1][1],84*10**9)
        self.assertFalse((g._out()/'read').exists())

    def test_wrong_tail_retained(self):
        self.run_site()
        self.error='tail'
        with self.assertRaises(ValueError):self.do()
        v=q.load(g._out()/'verify.json')
        self.assertFalse(v['all_bytes'] or v['tail'])
        self.assertTrue(v['signed'])
        self.assertNotIn('ready',self.actions)

    def test_full_synthetic_path_no_automatic_ready(self):
        self.run_site()
        result=self.do()
        self.assertEqual(result,g.review())
        self.assertEqual(self.calls,[T,G])
        self.assertEqual(self.actions,['loader','solo','post'])
        self.assertGreater(result['solo']['tail_reads'],0)
        self.assertFalse(result['install_authorized'] or result['due_safe'])
        self.assertTrue(result['resources_separate'])
        with self.assertRaises(ValueError):g.preflight()
        with self.assertRaises(ValueError):q.preflight(T)
        self.assertFalse((q.S/'ready').exists())
        self.assertFalse((q.S/'flash'/T).exists())
        for key in ('flash-owner','uart-owner'):
            p=g._out()/(key+'.json')
            x=q.load(p)
            z=x.get('state',x)['live']
            z['owners'][z['nodes'][T]['uart']]=[789]
            self.mutate(p,x,g.review)
        p=g._flash()/'metadata.json'
        self.mutate(p,dict(q.load(p),serial=T),g.review)
        self.mutate(g._out()/'history.bin',bytes(4),g.review)


class Guard(unittest.TestCase):
    def test_old_session_fragment_rejected_on_either_role(self):
        for sn in (G,T):
            for tag in g.PAIRED_ONLY:
                raw=tag+b'unassigned\r\n'+site_tests.test.fixtures.transcript(sn)
                window=q.solo.record(sn,raw,{},1,[[0,62000000000,len(raw)],[62000000000,84000000000,0]])
                self.assertTrue(q.solo.verify(sn,raw,{},window)['deadline_failure'])
                with self.assertRaisesRegex(ValueError,'residue'):g._isolated(sn,raw,{},window)

    def test_production_path_required(self):
        with patch.object(g,'SELF',Path('/tmp/unreviewed-g.py')),patch.object(s,'_formal'):
            with self.assertRaisesRegex(ValueError,'reviewed G operator only'):g._formal()


if __name__=='__main__':
    unittest.main()
