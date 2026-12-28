"""Only historical DUE bytes and synthetic records in temporary folders."""
import contextlib
import functools
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import campaign as c
import test_maintenance_t as prev

q,g,r,t,G,T=c.q,c.g,c.r,c.t,c.G,c.T
DUE=q.A/'control-relay-due-g305-20261217-r1'


class Checks(unittest.TestCase):
    def test_identity(self):
        p=c.plan()
        self.assertEqual(p['reset_order'],[T,G])
        self.assertEqual(p['command'][7:],['--client-serial',G,'--periodic-body-capture','--seconds','60','--full-window'])
        self.assertFalse(p['media_authorized'])
        self.assertEqual(len(p['delta']),16)
        self.assertEqual(sum(a is None for a,b in p['delta'].values()),7)
        self.assertNotIn('control_campaign.py',p['delta'])
        with patch.object(c,'LIVE','0'*64),self.assertRaises(ValueError):c.plan()
        with patch.object(c,'SELF',Path('/tmp/unreviewed.py')),patch.object(t,'_formal'):
            with self.assertRaisesRegex(ValueError,'production campaign only'):c._formal()
        for tick in (1,2,100):
            with self.assertRaises(ValueError):c._live(100,2,tick)

    def test_legacy_terminal_does_not_waive_fault(self):
        old=q.load(DUE/'campaign.json')
        # Production never substitutes the archive's identities.
        with self.assertRaises(ValueError):c._terminal(DUE)
        with tempfile.TemporaryDirectory(dir='/tmp') as temp,patch.multiple(c,
                EXPECTED=c._compact(old['expected_boards']),LIVE=c._compact(old['periodic_observer_tools'])):
            folder=Path(temp)
            for name in ('devices.json','campaign.json','timeline.json',G+'.reset.log',T+'.reset.log',
                         G+'.uart.bin',T+'.uart.bin'):
                shutil.copyfile(DUE/name,folder/name)
            self.assertEqual(set(c._terminal(folder)),{G,T})
            self.assertFalse(q.load(DUE/'control-result.json')['pass'])
            for sn in (G,T):
                p=folder/(sn+'.uart.bin')
                raw=q.read(p)
                for bad in (raw[:-1],raw+b'[AUDIOCTRL] FAIL anywhere\n',raw+b'[AUDIOPCM] EVENT late\n',
                            raw.replace(b'LLCP_END close=0',b'LLCP_END close=1'),
                            raw.replace(b'SERVICE_CHANNEL_RETIRED ',b'X '),raw.replace(b'PREBIND_RETIRED ',b'X '),
                            raw.replace(b'native_disconnect=1',b'native_disconnect=0'),
                            raw+b'[AUDIOPCM] BOOT repeated\n'):
                    p.write_bytes(bad)
                    with self.assertRaises(ValueError):c._terminal(folder)
                p.write_bytes(raw)
            for key,value in [('reset_events',old['reset_events'][::-1]),('observed_seconds_after_resets',59.99),
                              ('reset_commands',[]),('termination_reason','exception'),('fault_injection',{})]:
                (folder/'campaign.json').write_bytes(q.js(dict(old,**{key:value})))
                with self.assertRaises(ValueError):c._terminal(folder)

    def test_due_format_replays_without_writing(self):
        old=q.load(DUE/'campaign.json')
        boards={sn:Path(row['build']) for sn,row in old['expected_boards'].items()}
        with patch.multiple(q,TRIAL=DUE,S=q.A/'relay-due-window-20261217/board'),patch.object(c,'N',boards):
            self.assertEqual(q.js(c._projection()),q.js(q.decode(q.due('review.json'))))

    def test_old_ap1_log_and_wall_only_in_temporary_directory(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp,patch.object(c.m,'_drivers'):
            root=Path(tmp)
            (root/'paired-intent.json').touch()
            with patch.multiple(q,HERE=root,S=root,R=root),patch.object(c,'SELF',root/'campaign.py'):
                for stage in ('admit-history','post'):
                    (root/stage).mkdir()
                    for sn in (G,T):
                        def old_run(args,**kw):
                            d=Path(args[-1]).parent
                            self.assertEqual(d,root/stage/sn)
                            old=f'{stage}/{sn}/'
                            kw['stdout'].write(q.due(old+'openocd.log'))
                            for file in (('history',) if stage=='admit-history' else ('history','first','repeat')):
                                (d/(file+'.bin')).write_bytes(q.due(old+file+'.bin'))
                            return SimpleNamespace(returncode=0)
                        with patch.object(c.subprocess,'run',side_effect=old_run) as fake:
                            raw=c._short(sn,stage,lambda sn:dict(stamp=5))
                            if stage=='post':
                                self.assertEqual(c._wall().decode(raw['first'],raw['repeat']),
                                    q.decode(q.due(f'post/{sn}/result.json'))['observation'])
                            with self.assertRaises(FileExistsError):c._short(sn,stage,lambda sn:None)
                            fake.assert_called_once()


class Gate(unittest.TestCase):
    """Build the predecessor with the exact locked fixtures, without current window access."""
    def setUp(self):
        f=self.f=prev.Pair()
        f.plan=q.plan()
        swap=patch.multiple(prev,t=t,r=r,g=g,q=q)
        swap.start()
        self.addCleanup(swap.stop)
        self.addCleanup(f.doCleanups)
        cache=patch.object(q,"due",functools.cache(q.due))
        cache.start()
        self.addCleanup(cache.stop)
        f.setUp()
        self.begin=f.begin
        f.begin(patch.object(c,'read',q.read))
        f.begin(patch.object(c,'_formal'))
        f.begin(patch.object(c.m,'_lock',return_value=contextlib.nullcontext(13)))
        f.begin(patch.object(c.m,'_state',return_value=f.state))
        f.begin(patch.object(q.snap,'capture_pair_resources',side_effect=AssertionError('live snapshot')))
        self.assertTrue(q.R.is_relative_to(Path('/tmp')))
        self.actions=[]
        f.admit()
        f.start_t()
        f.sp.side_effect=AssertionError('unexpected subprocess')
        with self.assertRaises(ValueError):c.preflight()
        self.before=t.ready_preflight()
        self.pair=t._capture_ready(q.digest(self.before),q.SITE,f.state)
        self.request=c.preflight()
        f.begin(patch.object(c,'plan',return_value=self.request['plan']))
        self.assertEqual(self.request['ready'],self.pair)
        self.reviewed=c.digest(self.request)
        self.assertNotEqual(self.reviewed,q.digest(self.before))
        f.snapshot.side_effect=self.snapshot
        f.sp.side_effect=self.campaign
        self.begin(patch.object(c,'_short',side_effect=self.short))
        self.terminal=self.begin(patch.object(c,'_terminal',return_value={
            sn:{'uart_sha256':q.sha(q.read(DUE/(sn+'.uart.bin')))} for sn in (G,T)}))
        self.fail=None

    def snapshot(self,serial,**kw):
        self.actions.append('admit'+serial)
        self.assertTrue((q.S/'paired-intent.json').is_file())
        self.clone(serial,'admit')

    def clone(self,sn,stage):
        dst=q.S/stage/sn
        for p in (q.S/'ready'/sn).iterdir():
            if p.name=='quiet.json':continue
            if p.name=='snapshot.json':
                v=q.load(p)
                v['command'][-1]=str(dst/'snapshot.tcl')
                self.f.put(dst/p.name,json.dumps(v).encode())
            else:self.f.put(dst/p.name,q.read(p))

    def short(self,sn,stage,state):
        self.actions.append(stage+sn)
        data={'history':q.read(g._out(sn)/'history.bin')}
        if stage=='post':
            for name in ('first','repeat'):data[name]=q.due(f'post/{sn}/{name}.bin')
        if self.fail=='history':data['history']=b'1234'
        for name,raw in data.items():self.f.put(q.S/stage/sn/(name+'.bin'),raw)
        return data

    def campaign(self,argv,**kw):
        self.assertTrue((q.S/'used').is_file())
        self.assertEqual(argv,c._argv())
        self.actions.append('campaign')
        if self.fail=='interrupted':raise RuntimeError('simulated interruption')
        q.TRIAL.mkdir()
        self.f.put(q.TRIAL/'control-result.json',dict(test=True,**{'pass':False}))
        return SimpleNamespace(pid=123,wait=lambda:1)

    def test_expiry_and_foreign_approval(self):
        for h,s in [(c.digest(self.before),c.SITE),(self.reviewed,q.SITE)]:
            with self.assertRaises(ValueError):c.run(h,s)
        self.f.clock=self.request['origin']+c.TTL
        with self.assertRaises(ValueError):c.run(self.reviewed,c.SITE)
        self.assertFalse(self.actions)
        self.assertFalse((q.S/'paired-intent.json').exists())

    def test_changed_history_consumes_without_reset(self):
        self.fail='history'
        with self.assertRaisesRegex(ValueError,'reset history'):c.run(self.reviewed,c.SITE)
        self.assertEqual(self.actions,['admit'+G,'admit-history'+G])
        self.assertFalse((q.S/'used').exists())
        with self.assertRaises(ValueError):c.preflight()

    def test_interrupted_and_no_retry(self):
        self.fail='interrupted'
        with self.assertRaisesRegex(RuntimeError,'simulated interruption'):c.run(self.reviewed,c.SITE)
        self.assertTrue((q.S/'used').exists())
        with self.assertRaises(ValueError):c.preflight()
        self.assertFalse((q.S/'exit').exists())

    def test_missing_terminal_blocks_post(self):
        self.terminal.side_effect=ValueError('incomplete boot')
        with self.assertRaisesRegex(ValueError,'incomplete boot'):c.run(self.reviewed,c.SITE)
        q.snap.capture_pair_resources.assert_not_called()
        self.assertFalse((q.S/'final.json').exists())
        self.assertTrue((q.S/'campaign-process.json').exists())

    def test_normal_exit_retains_performance_failure(self):
        def both(req,dst,**opts):
            self.assertEqual([p['serial'] for p in req],[G,T])
            self.assertEqual(opts,r.FLAGS)
            self.actions.append('retire')
            for sn in c.PAIR:self.clone(sn,'exit')
            return dict(completed=True,CPU_resumed=True,resources_quiet=True)
        q.snap.capture_pair_resources.side_effect=both
        final=c.run(self.reviewed,c.SITE)
        self.assertEqual(self.actions,['admit'+G,'admit-history'+G,'admit'+T,'admit-history'+T,
            'campaign','retire','post'+G,'post'+T])
        self.assertTrue(final['quiet'])
        self.assertFalse(final['full_acceptance'])
        self.assertEqual(final['exit'],1)
        self.assertFalse(q.load(q.TRIAL/'control-result.json')['pass'])
        for sn in (G,T):
            post=q.load(q.S/'post'/sn/'result.json')
            self.assertTrue(post['workers_balanced'] and post['source_quiet'])
            self.assertEqual(post['credits'],0)
        with self.assertRaises(ValueError):c.preflight()


if __name__=='__main__':
    unittest.main()
