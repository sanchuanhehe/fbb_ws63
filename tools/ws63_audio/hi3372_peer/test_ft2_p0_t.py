"""Pure host and temporary-file tests. No live stages, probe calls or serial access."""
from pathlib import Path
import json
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ft2_p0_t as t

def uart():
    # Historical absent-parent UART alone must fail. Added rows model only
    # the new owner report, in memory and never written to an evidence tree.
    ref=t.read(t.turn.TRIAL/'boot309/23121309.uart.bin')
    lines=[
        'PREBIND_RETIRED generation=1 queued=0 delivered=0 discarded=0 scope=lifetime irq=0',
        'TM_RETIRED generation=1 queued=0 delivered=0 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0',
        'TM_HANDOFF_RETIRED version=2 generation=1 performed=0 rejected=0 high_per_binding=0 indication_full=0 tm_full=0 core_full=0 scope=same-slot-two-stage-not-media irq=0']
    for tag,scope in [('CONNECTION','connection-state-only'),('SERVICE_NOTIFICATIONS','ssap-callbacks'),
                      ('SECURITY_NOTIFICATIONS','auth-encryption-callbacks'),('PARAMETER_NOTIFICATIONS','parameter-callbacks')]:
        n=2 if tag=='SERVICE_NOTIFICATIONS' else 0
        lines.append(f'{tag}_RETIRED submitted={n} completed={n} rejected=0 pending=0 high={n} faults=0 producer=15 consumer=9 scope={scope} irq=0')
    lines+=['HCI_QUEUE_RETIRED generation=1 acb=65535 queued=1 executed=1 discarded=0 cancelled=0 rejected=0 pending=0 invalid=0 context_errors=0 producer=6 consumer=15 scope=global-queues irq=0',
        'HCI_FRAGMENT_RETIRED removes=0 nonempty=0 cleared=0 faults=0 tid=0 scope=single-link-removal irq=0',
        'PARAMETER_QUEUE_RETIRED queued=0 executed=0 discarded=0 cancelled=0 rejected=0 pending=0 high=0 invalid=0 context_errors=0 scope=host-request-only irq=0',
        'HCI_COMMANDS_RETIRED submitted=0 retired=0 removed=0 cleared=0 pending=0 high=0 faults=0 owner=0 scope=selected-command-nodes-v3 irq=0',
        'HCI_TIMERS_RETIRED created=0 create_failed=0 queued=0 executed=0 cancelled=0 deleted=0 stale=0 failures=0 pending=0 high=0 owner=0 scope=selected-command-timers irq=0',
        'SECURITY_HCI_RETIRED version=2 generation=1 classes=4 command_pending=0 timer_pending=0 command_faults=0 timer_faults=0 scope=boot-security-classes-not-controller-fence irq=0',
        *(f'SECURITY_HCI_CLASS version=2 generation=1 class={i} raw={x} opcode={x&0x7fff} submitted=0 retired=0 '
          'started=0 create_failed=0 finished=0 timeout=0 irq=0' for i,x in enumerate((1154051,7173,7174,7175))),
        'QUERY_OPEN_RX_SCOPE version=1 generation=1 acb=65535 count=0 overflow=0 scope=controller-llcp-entry irq=0',
        'QUERY_VENDOR_OPEN_RX_SCOPE version=2 generation=1 acb=65535 count=0 ignored=0 overflow=0 scope=protected-parent-controller-entry irq=0',
        'QUERY_FEATURE_RX_SCOPE version=1 generation=1 acb=65535 count=0 overflow=0 irq=0',
        'PARENT_ENTRY_SCOPE version=1 generation=1 capacity=8 used=0 omitted=0 invalid=0 zero_clock=0 scope=first-retired-prefix irq=0',
        'PARTIAL_CONTROL_RETIRED generation=1 conn=65535 acquired=0 pcm_attached=0 irq=0']
    body=''.join('[AUDIOCTRL] '+line+'\r\n' for line in lines).encode()
    body+=(b'[AUDIODISC] SCOPE version=3 generation=1 mode=1 phase=5 fault=0 starts=1 enabled=1 '
           b'stops=1 disabled=1 terminated=0 removes=1 removed=1 reports=0 partial=0 invalid=0 capacity=0 '
           b'stale=0 updates=0 saturated=0 queued=0 report_drops=0 control_drops=0 ingress_invalid=0 '
           b'irq_callbacks=0 connections=0 last_api=0 configure_api=0 native_status=0 no_connect=0 irq=0\r\n'
           b'[AUDIODISC] TIME begin=10 active=12 stop=90 stopped=92 removed=94 done=94 callback_first=11 callback_last=93 '
           b'scope=local-processing-and-ingress-not-RF irq=0\r\n'
           b'[AUDIODISC] LOCAL type=0 address=026300000309 announce=00 response=00 irq=0\r\n'
           b'[AUDIODISC] END eligible=0 scope=radio-discovery-only-not-PCM-capability-or-connection irq=0\r\n')
    pos=ref.index(b'[AUDIOCTRL] QUERY_MTU_END ')
    return ref,ref[:pos]+body+ref[pos:]

def model(length):
    before,facts=t.projection(length)
    n=facts['application_scope'][1]-t.BASE
    after=b'\x12'*length+b'\xff'*(n-length)+before[n:]
    facts.update(length=length,application=t.sha(after[:n]),expected_readback=t.sha(after),
                 source='f'*40,trial=t.TRIAL.name,same_boot_reuse=False)
    return SimpleNamespace(TRIAL=t.TRIAL,BUILD=t.BUILD,plan=facts,before=before,after=after,span=n,exclude={'f'*32})

class Isolated(unittest.TestCase):
    def test_real_archive(self):
        result=t.predecessor()
        self.assertEqual(result['original_unresolved'],['Host publication/retirement'])
        self.assertFalse(result['prior_watch_retired'] or result['prior_normal_release'])
        self.assertTrue(result['prior_g_no_peer'] and result['prior_failed'])

    def test_previous_g_snapshots_are_read_only(self):
        with patch.object(t.g,'capture',side_effect=AssertionError),patch.object(t.g,'probe',side_effect=AssertionError):
            t._g_history()
            with patch.object(t.g,'snapshot_script',return_value=b'wrong branch'):
                self.assertRaises(ValueError,t._g_history)
            reader=t.read
            for name in ('services.bin','acb-offset.bin'):
                def stale(path,*args):
                    if path==t.g.IDLE/name:return b'active'
                    return reader(path,*args)
                with patch.object(t,'read',side_effect=stale):self.assertRaises(ValueError,t._g_history)

    def test_release_lock(self):
        with patch.object(t,'RELEASE',None):
            for action in ('plan','before_reads','before_install','recovery','check'):
                self.assertRaises(ValueError,t.execute,action)
        self.assertRaises(ValueError,t._context)
        self.assertRaises(ValueError,t.execute,'flash-anywhere')

    def test_specific_delta(self):
        m=json.loads(t.read(t.turn.BUILD/'manifest.json'))
        driver=dict(m['driver_command']);a=driver['argv']
        driver['argv']=a[:2]+[t.BUILD.name]+a[3:]+['--pcm-retired-output-pacing','--vendor-ft2-p0']
        row=dict(m,driver_command=driver,**t.DELTA)
        audit=json.loads(t.read(t.turn.BUILD/'query-responder-link-audit.json'))
        rx=json.loads(t.read(t.turn.BUILD/'rx-event-link-audit.json'))
        t._config(row,driver,audit,rx)
        for wrong in (m,dict(row,vendor_ft2_p0=1),dict(row,pcm_retired_output_pacing_version=True),
                      dict(row,pcm_period_us=5000),dict(row,extra=True),dict(row,pcm_tx_mcs_version=0),
                      dict(row,radio_review_catalog_version=2),
                      *(dict(row,vendor_ft2_profile=dict(t.P0,**delta)) for delta in
                        (dict(pilot=2),dict(frame=0),dict(slots=[10,10]),dict(residual_us=224),
                         dict(mcs=10),dict(mic=0),dict(bn=True),dict(pdu=324),dict(bandwidth=2)))):
            self.assertRaises(ValueError,t._config,wrong,driver,audit,rx)
        for delta in (dict(edges=[]),dict(dispatch_table=rx['dispatch_table']+2),
                      dict(clock_returns={}),dict(registration=[]),dict(dispatch_targets=[0]*6)):
            self.assertRaises(ValueError,t._config,row,driver,audit,dict(rx,**delta))

    def test_span(self):
        for length in (False,0,0x1a8000,0x1a8001):self.assertRaises(ValueError,t.projection,length)
        for length,span,total in ((0x198fff,0x199000,0x19b000),(0x199001,0x19a000,0x19b000),
                                  (0x19a000,0x19a000,0x19b000),(0x19a001,0x19b000,0x19c000)):
            p=model(length)
            self.assertEqual((p.span,len(p.before)),(span,total))
            self.assertEqual(p.before[span:],p.after[span:])
            self.assertEqual(t.sha(p.before[:t.turn.TOTAL]),t.q.FLASH)
            with patch.object(t,'RELEASE',p.plan),patch.object(t,'EXPANSION',None):
                if span>t.turn.SPAN:
                    self.assertRaises(ValueError,t._bound,p.plan)
                    with patch.object(t,'EXPANSION',p.plan['expansion']):t._bound(p.plan)
                else:t._bound(p.plan)

    def test_boot_reject_old_99(self):
        ref,sample=uart()
        self.assertTrue(t.d.boot_status(ref)['confirmed'])
        self.assertRaisesRegex(ValueError,'PREBIND',t.boot_guard,ref)
        ans=t.boot_guard(sample)
        self.assertTrue(ans['prebind_retired'] and ans['timeout_preserved'])
        self.assertFalse(ans['normal_release'] or ans['same_boot_reuse'])
        self.assertEqual(ans['stage'],99)

    def test_boot_reject_unsafe(self):
        _,u=uart()
        for k,v in ((b'conn=65535 acquired=0',b'conn=0 acquired=0'),(b'used=0 omitted=0',b'used=1 omitted=0'),
                    (b'queued=1 executed=1',b'queued=1 executed=0'),(b'completed=2 rejected=0',b'completed=1 rejected=0'),
                    (b'started=0 create_failed',b'started=1 create_failed'),
                    (b'stops=1 disabled=1 terminated=0',b'stops=0 disabled=0 terminated=1'),
                    (b'ignored=0 overflow=0',b'ignored=1 overflow=0'),(b'removed=94 done=94',b'removed=95 done=94'),
                    (b'command_pending=0',b'command_pending=1'),(b'event:5 status:0',b'event:5 status:1'),
                    (b'PREBIND_WATCH generation=1',b'PREBIND_WATCH generation=2'),
                    (b'ACore] sle adv cbk in, event:3',b'ACore] sle adv cbk in, event:2')):
            self.assertIn(k,u);self.assertRaises(ValueError,t.boot_guard,u.replace(k,v))
        for tag in (b'[AUDIOCTRL] PREBIND_WATCH generation=1 irq=0',b'[AUDIOCTRL] CONNECTION id=0',
                    b'APP|exception:1234',b'[AUDIOCTRL] RX_TURN '):
            self.assertRaises(ValueError,t.boot_guard,u+b'\r\n'+tag+b'\r\n')

class Receipts(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory(dir='/tmp');self.addCleanup(td.cleanup)
        root=Path(td.name)
        scoped=patch.multiple(t,TRIAL=root/'install',MEDIA=root/'no-media',BUILD=root/'fake')
        scoped.start();self.addCleanup(scoped.stop)
        t.TRIAL.mkdir()
        self.p=model(0x19a001)
        t.BUILD.mkdir()
        image=self.p.after[:self.p.plan['length']]
        package=b'\x00'*31940+image+b'\x00'*16  # deliberately NOT a valid candidate package
        (t.BUILD/t.d.APP).write_bytes(image);(t.BUILD/t.d.PKG).write_bytes(package)
        self.p.plan.update(signed=t.sha(image),package=t.sha(package))
        t.once(t.TRIAL/'t-plan.json',self.p.plan)
        self.bound=t.binding(self.p)

    def stage(self,i,nonce=None):
        p,b=self.p,self.bound
        nonce=nonce or str(i+1)*32
        tag,cmd,cfg=t._batch(p,i,b,nonce)
        out=t.TRIAL/t.STEPS[i]
        out.mkdir()
        actual=t.d.t.ap1_read_command(t.SERIAL,{'application':(t.BASE,len(p.before))},out,read_commands=('echo '+tag,))
        self.assertEqual(actual,cmd);self.assertEqual((out/'readback.cfg').read_bytes(),cfg)
        t.once(out/'command.json',cmd)
        (out/'application.bin').write_bytes(p.after if i==2 else p.before)
        log=(f'CODE_BEGIN=running\ndumped {len(p.before)} bytes in 111s (15 KiB/s)\nDump image success!\n'
             f'{tag}\nCODE_END=running\nshutdown command invoked\n')
        (out/'openocd.log').write_text(log)
        r=t._proof(p,i,b,nonce,0)
        t.once(out/'result.json',r)
        return r

    def test_rollback(self):
        p,b=self.p,self.bound
        self.assertEqual(t._preflight(p,b,'preimage'),b)
        self.assertRaises(ValueError,t._review,p,b,'preimage',b,'')
        t.once(t.TRIAL/'preimage-review.json',t._review(p,b,'preimage',b,t.SITE))
        self.assertRaises(ValueError,t._preflight,p,b,'preimage')
        self.stage(0);self.stage(1)
        r=t._rollback(p,b,save=True)
        digest=t._preflight(p,b,'install')
        self.assertEqual(digest,t.sha(t.canonical(r)));self.assertNotEqual(digest,b)
        self.assertRaises(ValueError,t._review,p,b,'install',b,t.SITE)
        t.once(t.TRIAL/'install-review.json',t._review(p,b,'install',digest,t.SITE))
        self.assertRaises(ValueError,t._preflight,p,b,'install')
        self.stage(2)
        self.assertEqual(t._receipt(p,2,b)['guard_page'],r['guard_sha256'])
        path=t.TRIAL/'rollback309/guard.bin';path.write_bytes(b'changed')
        self.assertRaises(ValueError,t._rollback,p,b)

    def test_repeated_or_old_nonce(self):
        self.assertRaises(ValueError,t._batch,self.p,0,self.bound,'f'*32)
        self.stage(0);self.stage(1,'1'*32)
        self.assertRaises(ValueError,t._rollback,self.p,self.bound,save=True)
        self.assertFalse((t.TRIAL/'rollback309').exists())

    def test_combined_receipts(self):
        p,b=self.p,self.bound
        t.once(t.TRIAL/'preimage-review.json',t._review(p,b,'preimage',b,t.SITE))
        self.stage(0);self.stage(1)
        t._rollback(p,b,save=True)
        rv=t._preflight(p,b,'install')
        t.once(t.TRIAL/'install-review.json',t._review(p,b,'install',rv,t.SITE))
        port=json.loads(t.read(t.turn.TRIAL/'flash309/metadata.json'))['flash'][2]
        meta=t.transfer(p,b,port)
        self.assertRaises(ValueError,t.transfer,p,b,'unknown')
        flash=t.TRIAL/'flash309';flash.mkdir()
        t.once(flash/'metadata.json',dict(meta,phase='finished',terminal=True,reset_exit=0,flash_exit=0))
        t.once(flash/'devices.json',t.d.rf.mapping())
        (flash/'reset.log').write_bytes(b'RESET_ASSERTED\nRESET_RELEASED\n')
        (flash/'flash.log').write_text('CRC verification passed\nFound 2 partition(s)\n'
            'loaderboot.bin @ 0x00000000 (31808 bytes) (LoaderBoot)\n'
            f'ws63-audio-sign.bin @ 0x00230000 ({p.plan["length"]} bytes)\nFlashing completed successfully!\n')
        boot=t.TRIAL/'boot309';boot.mkdir()
        _,raw=uart()
        (boot/'23121309.uart.bin').write_bytes(raw)
        t.once(boot/'devices.json',{t.SERIAL:t.d.rf.mapping()[t.SERIAL]})
        t.once(boot/'timeline.json',[])
        t.once(boot/'result.json',dict(t.d.boot_status(raw),plan_sha256=b))
        self.stage(2)
        t.once(t.TRIAL/'installed.json',t.verified(p,b))
        with patch.object(t,'profile',return_value=p):
            result=t.verified_install()
            self.assertFalse(result['normal_release'] or result['same_boot_reuse'])
            self.assertTrue(result['complete_readback'] and result['partial_control_retired'])
            self.assertTrue(result['prebind_retired'] and result['timeout_preserved'])
            self.assertEqual(result['t_flash_sha256'],t.sha(p.after))
            self.assertEqual(result['rollback_sha256'],rv)
            self.assertEqual(len(t.evidence_files()),sum(map(len,t.FILES.values()))+4)
            (flash/'reset.log').write_bytes(b'RESET_ASSERTED\nRESET_RELEASED\n'*2)
            self.assertRaises(ValueError,t.verified_install)

    def test_foreign_or_bad_bytes(self):
        self.stage(0)
        out=t.TRIAL/t.STEPS[0]
        raw=(out/'application.bin').read_bytes()
        for pos in (0,self.p.span,len(raw)-1):
            (out/'application.bin').write_bytes(raw[:pos]+bytes([raw[pos]^1])+raw[pos+1:])
            self.assertRaises(ValueError,t._receipt,self.p,0,self.bound)
        (out/'application.bin').write_bytes(raw)
        log=out/'openocd.log'
        log.write_bytes(log.read_bytes()+b'Error: simulated failure\n')
        self.assertRaises(ValueError,t._receipt,self.p,0,self.bound)

if __name__=='__main__':unittest.main()
