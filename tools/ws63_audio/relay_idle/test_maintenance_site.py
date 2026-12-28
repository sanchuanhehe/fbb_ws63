"""Static files and synthetic Tcl reads only. No devices, SDK or writable firmware."""
from pathlib import Path
import re
import sys
import tkinter
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import maintenance_site as s
import test_maintenance as test

m,q = s.m,s.q
G,T = s.G,s.T
TAG = 'c'*64


def tcl(sn,rows,tag=TAG,overrides=None):
    """Run only the public projection body under a local Tcl interpreter with stubbed reads."""
    sandbox = tkinter.Tcl()
    outputs = []
    expected = iter(rows)
    def read(addr,bits,count):
        k,a,b,n,mode,want = next(expected)
        if (int(addr,16),int(bits),int(count))!=(a,b,n):
            raise AssertionError(k)
        if mode=='equal': vals=want
        elif mode=='mask': vals=[0xe0123440 if want & (1<<i) else 0 for i in range(n)]
        elif mode=='time': vals=[0xfffffffe if k=='begin' else 431]
        else: vals=[want]
        return tuple((overrides or {}).get(k,vals))
    sandbox.createcommand('read_memory',read)
    sandbox.createcommand('echo',lambda x:outputs.append(x))
    sandbox.eval('proc WS63.cpu {what} {return running}; proc targets {obj} {}; proc sleep {x} {}')
    argv,cfg = s._render(sn,rows,tag)
    lines=cfg.decode().splitlines()[13:-8]
    sandbox.eval('\n'.join(lines))
    if next(expected,None):raise AssertionError('not all reads')
    header=q.read(s.w.outdir(sn)/'probe.log').split(b'CODE_BEGIN=running\n')[0]
    return header+b'CODE_BEGIN=running\n'+('\n'.join(outputs)+'\n').encode()+b'CODE_END=running\nshutdown command invoked\n'


class Projection(unittest.TestCase):
    def test_two_real_layouts_and_tcl(self):
        for sn in s.ORDER:
            rows=s._reads(sn)
            ops=[(a,b,n) for k,a,b,n,mode,v in rows]
            old=s.w.read_list(q.read(s.w.outdir(sn)/'readback.cfg'))
            ranges=lambda items:{a+i*b//8+j for a,b,n in items for i in range(n) for j in range(b//8)}
            self.assertEqual(ranges(ops)-ranges(old),{0xa58380,*range(0xa58384,0xa5838c)})
            self.assertEqual(sum(n*b//8 for _,b,n in ops),523 if sn==G else 515)
            self.assertFalse(ranges(ops)&set(range(0xa57698,0xa576b4)))
            self.assertIn((0xa57674,32,9),ops)
            self.assertIn((0xa5770c,32,8),ops)
            self.assertEqual(len(ops),51 if sn==G else 49)
            raw=tcl(sn,rows)
            row=s._decode(sn,rows,TAG,raw)
            self.assertEqual(row['event_scan'],int(sn==G))
            self.assertEqual(row['pcm_watch'],int(sn==G))
            self.assertEqual(row['down'],int(sn==T))
            self.assertEqual(row['scan_active'],0)
            self.assertNotIn(str(0xe0123440).encode(),raw)

    def test_foreign_activity_and_missing_symbols(self):
        for sn in s.ORDER:
            rows=s._reads(sn)
            for name,_,b,n,mode,want in rows:
                if mode=='time':continue
                with self.subTest(sn=sn,name=name):
                    if mode=='equal':
                        with self.assertRaises(tkinter.TclError):
                            tcl(sn,rows,overrides={name:[want[0]^1]+want[1:]})
                    else:
                        changed=[0]*(n-1)+[int(not want)]
                        raw=tcl(sn,rows,overrides={name:changed})
                        with self.assertRaisesRegex(ValueError,'site changed'):
                            s._decode(sn,rows,TAG,raw)
            with self.assertRaises(tkinter.TclError):
                tcl(sn,rows,overrides={'discovery_count':[256]})
            with self.assertRaises(tkinter.TclError):
                tcl(sn,rows,overrides={'discovery_list':[0]})

    def test_trace_framing_and_time(self):
        rows=s._reads(T)
        raw=tcl(T,rows)
        for altered in (raw+raw,raw[:-1],raw.replace(b'=running',b'=halted'),
                        raw.replace(b'|adv=0',b'|adv=0|adv=0'),raw.replace(b'|adv=0',b'|adv=00'),
                        raw.replace(b'|end=431',b'|end=8191'),raw.replace(TAG.encode(),b'a'*64),
                        raw.replace(b'CODE_END=',b'READBACK_FAILED=1\nCODE_END=')):
            with self.assertRaises(ValueError):s._decode(T,rows,TAG,altered)

    def test_operator_disabled_in_temporary_tree(self):
        # Exercise only the path guard, never start a real operation from a test.
        with patch.object(s,'SELF',Path('/tmp/unreviewed-site.py')), patch.object(m,'_context'):
            with self.assertRaisesRegex(ValueError,'reviewed installation only'):
                s._formal()


class Records(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=q.plan()

    def setUp(self):
        for k,obj in (('q',q),('m',m)):
            ctx=patch.object(test,k,obj)
            ctx.start()
            self.addCleanup(ctx.stop)
        test.Offline.setUp(self)
        self.begin(patch.object(s,'_formal'))
        self.begin(patch.object(m,'_drivers'))
        self.begin(patch.object(s.time,'monotonic_ns',self.tick))
        self.sp.side_effect=self.process
        self.bad=None

    put=test.fixtures.Archive.put
    ap1=test.fixtures.Archive.ap1
    mutate=test.fixtures.Archive.mutate
    consume=test.fixtures.Archive.consume
    review=test.fixtures.Archive.review
    restores=test.fixtures.Archive.restores

    def tick(self):
        self.clock+=10**6
        return self.clock

    def state(self,sn,pid=None):
        if pid is None:z=q.load(s.w.outdir(sn)/'before.json')['state']
        else:
            self.assertEqual(pid,q.load(s.w.outdir(sn)/'after.json')['pid'])
            z=q.load(s.w.outdir(sn)/'during.json')
        return dict(z,stamp=self.tick())

    def process(self,cmd,**kwargs):
        sn=s.ORDER[len(self.calls)]
        self.calls.append(sn)
        self.assertEqual(cmd,s.template()['boards'][sn]['argv'])
        self.assertEqual(kwargs['cwd'],s.w.d.HS)
        cfg=Path(cmd[-1]).read_text()
        tag,=re.findall(r'echo SITE_BEGIN=([a-f0-9]{64})',cfg)
        raw=tcl(sn,s._reads(sn),tag,{'discovery_list':[0,55]} if sn==self.bad else {})
        kwargs['stdout'].write(raw)
        kwargs['stdout'].flush()
        class Fake:
            pid=q.load(s.w.outdir(sn)/'after.json')['pid']
            def poll(self):return None
            def wait(self):return 0
        return Fake()

    def run_site(self):
        return s._capture(s.digest(s.preflight()),q.SITE,self.state)

    def test_predecessor_and_review(self):
        with self.assertRaises((FileNotFoundError,ValueError)):s.preflight()
        self.restores()
        with self.assertRaises(ValueError):s._capture('0'*64,q.SITE,self.state)
        with self.assertRaises(ValueError):s._capture(s.digest(s.preflight()),'unknown',self.state)
        self.assertFalse(s._root().exists())
        self.sp.assert_not_called()

    def test_first_activity_stops_before_g_and_consumes(self):
        self.restores()
        self.bad=T
        with self.assertRaisesRegex(ValueError,'site changed discovery_list'):self.run_site()
        self.assertEqual(self.calls,[T])
        self.assertFalse((s._root()/G).exists())
        with self.assertRaises(ValueError):s.preflight()
        with self.assertRaises(ValueError):s.review()

    def test_expired_recovery(self):
        self.restores()
        self.clock+=3600*10**9
        with self.assertRaisesRegex(ValueError,'expired'):self.run_site()
        self.sp.assert_not_called()

    def test_replay_freshness_and_failure_retention(self):
        self.restores()
        result=self.run_site()
        self.assertEqual(self.calls,[T,G])
        self.assertEqual(s.review(),result)
        for flag in ('radio_quiet_proven','watch_released','due_safe','install_authorized','reset_authorized'):
            self.assertIs(result[flag],False)
        self.assertTrue(result['due_strict_failed'] and result['pairs_failed'])
        with self.assertRaises(ValueError):s.preflight()
        for sn in (T,G):
            path=s._root()/sn
            process=q.load(path/'process.json')
            self.mutate(path/'process.json',dict(process,pid=process['pid']+1),s.review)
            self.mutate(path/'process.json',dict(process,end_ns=1),s.review)
            during=q.load(path/'during.json')
            during['bridge'][next(iter(during['bridge']))]=[88776]
            self.mutate(path/'during.json',during,s.review)
        self.assertFalse((q.M/(G+'.json')).exists())


if __name__=='__main__':
    unittest.main()
