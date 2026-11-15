"""Synthetic counterexamples for the physical fixture observer; no devices."""
import unittest
from prehost_failure_campaign import rpc_script,rpc_result
from prehost_failure_evidence import observe,trigger_proof,pc_value


def uart():
    lines=['CONNECTION id=65535 state=2 reason=0 irq=0',
        'FAIL where=prehost_parent_down code=0xfffffffd stage=4',
        'PREBIND_RETIRED generation=1 queued=0 delivered=0 discarded=0 scope=lifetime irq=0',
        'TM_RETIRED generation=1 queued=0 delivered=0 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0']
    for tag,scope in (('CONNECTION','connection-state-only'),('SERVICE_NOTIFICATIONS','ssap-callbacks'),
            ('SECURITY_NOTIFICATIONS','auth-encryption-callbacks'),('PARAMETER_NOTIFICATIONS','parameter-callbacks')):
        lines.append(f'{tag}_RETIRED submitted=1 completed=1 rejected=0 pending=0 high=1 faults=0 producer=15 consumer=9 scope={scope} irq=0')
    lines+=['HCI_QUEUE_RETIRED generation=1 acb=65535 queued=0 executed=0 discarded=0 cancelled=0 rejected=0 pending=0 invalid=0 context_errors=0 producer=0 consumer=0 scope=global-queues irq=0',
        'HCI_COMMANDS_RETIRED submitted=1 retired=1 removed=1 cleared=0 pending=0 high=1 faults=0 owner=15 scope=selected-command-nodes-v3 irq=0',
        'HCI_TIMERS_RETIRED created=1 create_failed=0 queued=0 executed=0 cancelled=0 deleted=1 stale=0 failures=0 pending=0 high=1 owner=15 scope=selected-command-timers irq=0',
        'PARTIAL_CONTROL_RETIRED generation=1 conn=65535 acquired=0 pcm_attached=0 irq=0']
    return b''.join(b'[AUDIOCTRL] '+s.encode()+b'\r\n' for s in lines)


def tape(client='23121301'):
    peer='23121305' if client=='23121301' else '23121301';address=0x37124c
    cmds=[(client,f'bp {address:#x} 2 hw',''),(client,'resume',''),
        (client,'reg pc','pc (/32): 0x0037124c'),
        (peer,'adapter assert srst; echo NEG_PEER_FAULT_ASSERTED','NEG_PEER_FAULT_ASSERTED'),
        (client,'reg pc','pc (/32): 0x0037124c'),(client,f'rbp {address:#x}',''),(client,'resume',''),
        (peer,'adapter deassert srst; echo NEG_FINAL_RELEASED','NEG_FINAL_RELEASED')]
    return dict(version=1,client=client,peer=peer,breakpoint_address=address,
        operations=[dict(serial=s,command=c,response=v,host_s=i if i<7 else 51) for i,(s,c,v) in enumerate(cmds)],
        terminal=True,trigger=dict(observed=True,pc=address,resumed_after_peer_assertion=True),
        observation_seconds_after_resume=45,cleanup=['released_reset:'+peer],servers={client:[dict(exit=0)],peer:[dict(exit=0)]})


class Prehost(unittest.TestCase):
    def test_complete_local_failure_is_neither_pcm_nor_automatic_recovery(self):
        q=observe(uart());self.assertTrue(q['local_cleanup_observation_pass']);self.assertFalse(q['full_acceptance'])

    def test_missing_partial_unknown_stays_failed(self):
        data=uart().split(b'[AUDIOCTRL] PARTIAL_CONTROL_RETIRED')[0]
        self.assertFalse(observe(data)['local_cleanup_observation_pass'])

    def test_connected_bound_or_pending_debt_cannot_be_called_never_connected(self):
        for old,new in ((b'id=65535 state=2',b'id=0 state=1'),(b'acquired=0',b'acquired=1'),
                        (b'pcm_attached=0',b'pcm_attached=1'),(b'pending=0 high=1',b'pending=1 high=1'),
                        (b'faults=0 producer',b'faults=1 producer'),(b'consumer=9',b'consumer=0'),
                        (b'scope=ssap-callbacks',b'scope=unknown')):
            with self.subTest(old=old):self.assertFalse(observe(uart().replace(old,new))['local_cleanup_observation_pass'])

    def test_duplicate_malformed_or_missing_notification_fails(self):
        lines=uart().splitlines(keepends=True)
        with self.assertRaises(ValueError):observe(uart().replace(b'pending=0 high=1',b'pending=0 pending=0 high=1'))
        self.assertFalse(observe(uart()+lines[4])['local_cleanup_observation_pass'])
        self.assertFalse(observe(b''.join(lines[:4]+lines[5:]))['local_cleanup_observation_pass'])

    def test_real_failure_must_precede_retirement_and_auth_pcm_is_absent(self):
        for extra in (b'[AUDIOCTRL] PARENT_AUTH_INITIAL state=1\n',b'[AUDIOPCM] SOURCE_RUN version=1\n',
                      b'[AUDIOCTRL] PCM_READY role=0\n',b'APP|exception: example\n'):
            self.assertFalse(observe(uart()+extra)['local_cleanup_observation_pass'])
        lines=uart().splitlines(keepends=True)
        self.assertFalse(observe(lines[-1]+b''.join(lines[:-1]))['local_cleanup_observation_pass'])

    def test_explicit_hardware_order_in_both_physical_roles(self):
        for client in ('23121301','23121305'):self.assertTrue(trigger_proof(tape(client)))

    def test_reset_before_halt_or_pc_mismatch_is_not_valid_trigger(self):
        for transform in ('pc','order','peer_release','g_reset','duration','cleanup','live_server','rpc_error','empty_servers','bad_time'):
            q=tape()
            if transform=='pc':q['operations'][4]['response']='pc (/32): 0x00370000'
            elif transform=='order':q['operations'][2],q['operations'][3]=q['operations'][3],q['operations'][2]
            elif transform=='peer_release':q['operations'][4]['serial']=q['peer'];q['operations'][4]['command']='adapter deassert srst'
            elif transform=='g_reset':q['operations'][4]['command']='adapter assert srst'
            elif transform=='duration':q['operations'][-1]['host_s']=50
            elif transform=='cleanup':q['cleanup'].append('unknown_reset')
            elif transform=='live_server':q['servers'][q['client']][0].pop('exit')
            elif transform=='rpc_error':q['operations'][0]['reply_ok']=False
            elif transform=='empty_servers':q['servers']={}
            elif transform=='bad_time':q['operations'][0]['host_s']=float('nan')
            with self.subTest(transform=transform):
                try:self.assertFalse(trigger_proof(q))
                except KeyError:pass # missing terminal state also fails closed

    def test_echo_capture_status_and_restricted_internal_commands(self):
        self.assertIn('capture {adapter assert srst; echo HELD}',rpc_script('adapter assert srst; echo HELD'))
        self.assertEqual(rpc_result('OK:HELD\n'),'HELD\n')
        self.assertEqual(rpc_result('OK:'),'')
        for bad in ('ERROR:halt timed out','','HELD\n'):
            with self.assertRaises(RuntimeError):rpc_result(bad)
        for bad in ('','x\x1ay','echo {x}','echo x\nshutdown'):
            with self.assertRaises(ValueError):rpc_script(bad)

    def test_unambiguous_real_pc_response(self):
        self.assertEqual(pc_value('pc (/32): 0x0037124c\n'),0x37124c)
        for bad in ('','pc (/32): 0x00000000','pc (/32): 0x100000000','pc (/32): 0x123\npc (/32): 0x234'):
            with self.assertRaises(ValueError):pc_value(bad)


if __name__=='__main__':unittest.main()
