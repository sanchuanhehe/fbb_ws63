"""Old receipts and synthetic host-only evidence. No SDK, GDB, serial or J-Link."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import maintenance_ready as r
import test_maintenance_g as prev

g,q,G,T=r.g,r.q,r.G,r.g.T


class Ready(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=q.plan()

    select=prev.Operator.select
    tick=prev.Operator.tick
    process=prev.Operator.process
    put=prev.Operator.put
    mutate=prev.Operator.mutate
    ap1=prev.Operator.ap1
    review=prev.Operator.review
    consume=prev.Operator.consume
    restores=prev.Operator.restores
    state=prev.Operator.state
    run_site=prev.Operator.run_site
    device=prev.Operator.device
    tty=prev.Operator.tty
    process_g=prev.Operator.process_g
    do=prev.Operator.do

    def setUp(self):
        for name,obj in (('g',g),('m',g.m),('s',g.s),('q',q)):
            master=patch.object(prev,name,obj)
            master.start()
            self.addCleanup(master.stop)
        prev.Operator.setUp(self)
        self.begin(patch.object(r,'_formal'))
        self.snapshot=self.begin(patch.object(q.snap,'capture',side_effect=self.simulate))

    def simulate(self,sn,build,folder,receipt,periodic,**flags):
        self.assertEqual((sn,folder,receipt,periodic),(self.sn,r._folder(sn),g._flash(sn)/'metadata.json',False))
        self.assertEqual(flags,dict(body_restart=True,fault_public=True,crypto_worker=True))
        self.assertTrue(r._intent(sn).exists())
        def old(name):
            return q.due('ready/'+sn+'/'+name)
        pin=q._candidate(self.plan,sn)
        self.assertEqual(build,q.A/pin['build'])
        snap=q.decode(old('snapshot.json'))
        snap.update(build=str(build),flash_record=str(receipt),ELF_sha256=pin['files']['ws63-audio.elf'])
        snap['command'][-1]=str(folder/'snapshot.tcl')
        # Fixture only. Keep the *historical* field layout. Production derives it from the current ELF.
        app=q.read(build/'ws63-audio-sign.bin')
        log=old('openocd.log').decode('ascii')
        script=old('snapshot.tcl').decode('ascii')
        for proof in snap['image_witness']['records']:
            offset=proof['address']-q.BASE
            before=bytes.fromhex(proof['actual'])
            after=app[offset:offset+32]
            log=log.replace(' '.join(map(hex,before)),' '.join(map(hex,after)))
            script=script.replace(' '.join(map(str,before)),' '.join(map(str,after)))
        snap['image_witness']=q.snap.image_witness_result(log,q.snap.image_witnesses(app))
        if self.error=='worker':snap['values']['worker_pending']=1
        elif self.error=='not_resumed':snap['resumed']=False
        elif self.error=='interrupted':raise RuntimeError('simulated interruption')
        self.put(folder/'driver.py',old('driver.py'))
        self.put(folder/'gdb-layout.txt',old('gdb-layout.txt'))
        self.put(folder/'snapshot.json',(json.dumps(snap,indent=2)+'\n').encode())
        self.put(folder/'snapshot.tcl',script.encode())
        self.put(folder/'openocd.log',log.encode())
        return snap

    def prepare_g(self):
        self.run_site()
        self.do()
        self.sp.side_effect=AssertionError('unexpected process')
        self.reviewed=q.digest(r.preflight())

    def run_ready(self):
        return r._capture(self.reviewed,q.SITE,self.state)

    def test_no_read_before_transfer(self):
        with self.assertRaises(ValueError):r.preflight()
        self.snapshot.assert_not_called()

    def test_no_incidental_site_authority(self):
        self.prepare_g()
        for digest,site in ((self.reviewed,''),('0'*64,q.SITE)):
            with self.assertRaises(ValueError):r._capture(digest,site,self.state)
        self.snapshot.assert_not_called()
        self.assertFalse(r._intent().exists())

    def test_interrupted_attempt_consumed(self):
        self.prepare_g()
        self.error='interrupted'
        with self.assertRaisesRegex(RuntimeError,'simulated'):self.run_ready()
        with self.assertRaises(ValueError):r.preflight()
        self.snapshot.assert_called_once()
        self.assertTrue((q.R/'g-ready-return.json').exists())

    def test_busy_does_not_emit_quiet(self):
        self.prepare_g()
        self.error='worker'
        with self.assertRaisesRegex(ValueError,'retirement'):self.run_ready()
        self.assertFalse((r._folder()/'quiet.json').exists())
        self.snapshot.assert_called_once()

    def test_missing_resume_stays_blocked(self):
        self.prepare_g()
        self.error='not_resumed'
        with self.assertRaisesRegex(ValueError,'retirement'):self.run_ready()
        self.assertFalse((r._folder()/'quiet.json').exists())
        with self.assertRaises(ValueError):r.preflight()
        self.snapshot.assert_called_once()

    def test_one_ready_then_no_retry(self):
        self.prepare_g()
        result=self.run_ready()
        self.assertEqual(r.review(),result)
        self.assertTrue(result['new_g_resources_quiet'])
        self.assertFalse(result['due_safe'] or result['install_authorized'])
        self.snapshot.assert_called_once()
        self.assertFalse((q.S/'ready'/T).exists())
        with self.assertRaises(ValueError):r.preflight()
        # Replay the old quarantine gate with a complete synthetic G but no T action.
        self.assertFalse(q.preflight(T)['install_authorized'])
        root=r._folder()
        self.mutate(root/'snapshot.tcl',q.read(root/'snapshot.tcl')+b'\n',r.review)
        self.mutate(root/'openocd.log',q.read(root/'openocd.log').replace(b'SNAPSHOT_RESUMED=running',b''),r.review)
        self.mutate(root/'gdb-layout.txt',q.read(root/'gdb-layout.txt')+b'$123 = 0\n',r.review)
        self.mutate(root/'quiet.json',dict(q.load(root/'quiet.json'),serial=T),r.review)


class NoLive(unittest.TestCase):
    def test_scope(self):
        with patch.object(r,'SELF',Path('/tmp/unreviewed-ready.py')),patch.object(g,'_formal'):
            with self.assertRaisesRegex(ValueError,'production ready only'):r._formal()
        with self.assertRaises(ValueError):r._script(q.decode(q.due('ready/'+G+'/snapshot.json')))


if __name__=='__main__':
    unittest.main()
