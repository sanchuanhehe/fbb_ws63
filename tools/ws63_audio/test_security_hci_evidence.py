"""Synthetic command metadata/call boundaries only; no encrypted hardware pass."""
import unittest
import subprocess
import sys
from pathlib import Path
from security_hci_evidence import observe,linked
from pcm_profile import campaign_profile


def line(tag,**q):return ('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={v}' for k,v in q.items())+'\r\n').encode()


def capture(**change):
    q=dict(version=1,generation=7,command_submitted=1,command_retired=1,timer_started=1,
        timer_create_failed=0,timer_finished=1,timer_timeout=0,command_pending=0,timer_pending=0,
        command_faults=0,timer_faults=0,scope='encryption-command-not-controller-fence',irq=0);q.update(change)
    return (line('SECURITY_HCI_RETIRED',**q)+line('HCI_COMMANDS_RETIRED',submitted=3,retired=3,removed=3,cleared=0,
        pending=0,high=2,faults=0,owner=15,scope='selected-command-nodes-v2',irq=0)+
        line('HCI_TIMERS_RETIRED',created=2,create_failed=0,queued=0,executed=0,cancelled=0,deleted=2,
        stale=0,failures=0,pending=0,high=2,owner=15,scope='selected-command-timers',irq=0)+
        line('PARENT_AUTH_RETIRED',generation=7,fault=-9,notification_error=0,scope='adapter-not-full-SM',irq=0))


def assembly():
    bodies={'gle_sm_cmd_enable_encryption':['jal ra,800 <gle_aa_enable_encryption>'],
        'gle_aa_enable_encryption':['l.li a0,0x119c03','jal ra,800 <gle_hci_cmd_send_proc>'],
        'gle_hci_cmd_send_proc':['jal ra,800 <gle_hci_command_send>'],
        'gle_hci_command_send':['l.li a4,0x119c03','jal ra,800 <native_gle_hci_command_send>'],
        'timer_selected.part.0':['l.li a5,0x1c03']}
    asm='';nm=''
    for i,(name,body) in enumerate(bodies.items(),1):
        start=i*256;nm+=f'{start:08x} 00000080 T {name}\n';asm+=f'\n{start:08x} <{name}>:\n'
        for j,insn in enumerate(body):asm+=f' {start+4*j:x}: 12345678 {insn}\n'
    return asm,nm


class SecurityHci(unittest.TestCase):
    def test_secure_recovery_remains_rejected_before_build(self):
        root=Path(__file__).resolve().parents[2];name='invalid-secure-recovery-hci-test'
        p=subprocess.run([sys.executable,str(root/'tools/ws63_audio/build_audio.py'),name,'--control-node','1',
            '--service-db','--service-properties','--service-config','--service-channel','--pcm-session',
            '--pcm-secure','--pcm-recovery'],capture_output=True,text=True)
        self.assertEqual(p.returncode,2);self.assertIn('parent authentication requires single baseline PCM',p.stderr)
        self.assertFalse((root/'artifacts/ws63-audio'/name).exists())

    def test_nonvacuous_scope_and_preserved_parent_failure(self):
        q=observe(capture());self.assertTrue(q['observation_pass'],q);self.assertEqual(q['parent_fault'],-9)
        self.assertFalse(q['controller_producer_fence_proved']);self.assertFalse(q['secure_recovery_proved']);self.assertFalse(q['full_acceptance'])

    def test_zero_snapshot_is_not_exercised(self):
        q=observe(capture(command_submitted=0,command_retired=0,timer_started=0,timer_finished=0))
        self.assertTrue(q['retirement_snapshot_pass']);self.assertFalse(q['observation_pass']);self.assertEqual(q['status'],'NOT_EXERCISED')
        q=observe(capture(timer_started=0,timer_finished=0));self.assertFalse(q['observation_pass']);self.assertTrue(q['encryption_command_exercised'])

    def test_no_global_command_has_no_owner_but_is_still_unexercised(self):
        raw=capture(command_submitted=0,command_retired=0,timer_started=0,timer_finished=0)
        for old,new in [(b'submitted=3',b'submitted=0'),(b'retired=3',b'retired=0'),(b'removed=3',b'removed=0'),
            (b'high=2',b'high=0'),(b'owner=15',b'owner=0'),(b'created=2',b'created=0'),(b'deleted=2',b'deleted=0')]:raw=raw.replace(old,new)
        q=observe(raw);self.assertEqual(q['version'],2);self.assertTrue(q['retirement_snapshot_pass'],q)
        self.assertEqual(q['status'],'NOT_EXERCISED');self.assertFalse(q['observation_pass']);self.assertFalse(q['encryption_timeout_exercised'])
        self.assertFalse(observe(raw.replace(b'owner=0',b'owner=15',1))['retirement_snapshot_pass'])
        self.assertFalse(observe(raw.replace(b'high=0',b'high=1',1))['retirement_snapshot_pass'])

    def test_missing_duplicate_wrong_parent_and_unbalanced_fail(self):
        good=capture()
        for key,val in [('version',0),('generation',8),('command_retired',0),('command_pending',1),('timer_pending',1),
            ('timer_faults',1),('command_faults',1),('timer_finished',0),('timer_started',3),('timer_timeout',1),
            ('irq',1),('timer_create_failed',1),('command_submitted',4),('command_retired',4)]:
            self.assertFalse(observe(capture(**{key:val}))['observation_pass'],(key,val))
        self.assertFalse(observe(b'')['observation_pass'])
        self.assertFalse(observe(good+good.splitlines(keepends=True)[0])['observation_pass'])
        with self.assertRaises(ValueError):observe(good.replace(b'version=1',b'version=1 junk',1))
        with self.assertRaises(ValueError):observe(good.replace(b'version=1',b'version=1 version=1',1))

    def test_exact_func_edges_and_opcode_locations(self):
        a,n=assembly();self.assertTrue(all(linked(a,n)['checks'].values()))
        for old,new in [('a0,0x119c03','a2,0x119c03'),('a0,0x119c03','a0,0x11c03'),
            ('a4,0x119c03','a4,0x11c03'),('a5,0x1c03','a5,0x9c03'),('jal ra,800',' .word 800')]:
            with self.assertRaises(ValueError):linked(a.replace(old,new,1),n)
        with self.assertRaises(ValueError):linked(a,n+n.splitlines(keepends=True)[-1])
        with self.assertRaises(ValueError):linked(a,n.replace('00000080','00000002'))
        with self.assertRaises(ValueError):linked(a,n.replace(' T ',' B '))

    def test_rv32_negative_compare_and_clobber(self):
        a,n=assembly();old=' 500: 12345678 l.li a5,0x1c03\n'
        folded=(' 500: 12345678 lui a3,0xffffe\n 504: 12345678 addi a0,a3,1021\n'
            ' 508: 12345678 add a0,a0,a4\n 50c: 12345678 seqz a0,a0\n')
        self.assertIn(old,a);q=a.replace(old,folded);self.assertTrue(all(linked(q,n)['checks'].values()))
        for bad in (folded.replace('1021','1020'),folded.replace('seqz a0,a0','seqz a1,a0'),
            folded.replace('add a0,a0,a4','add a0,a1,a4'),
            folded.replace(' 504:', ' 502: 12345678 mv a3,a1\n 504:')):
            with self.assertRaises(ValueError):linked(a.replace(old,bad),n)

    def test_typed_paired_scope_and_recovery_guard(self):
        p=dict(security_hci_owner_version=1,pcm_session_audit=True,pcm_secure_experiment=True)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,True,'1',2,None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,security_hci_owner_version=v)})
        p=dict(p,pcm_secure_experiment=False)
        with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p)})
        p['parent_auth_after_pcm_experiment']=True
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))


if __name__=='__main__':unittest.main()
