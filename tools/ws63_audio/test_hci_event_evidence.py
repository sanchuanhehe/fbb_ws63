"""Synthetic custody evidence and exact compiled boundaries, never RF acceptance."""
import unittest
from hci_event_evidence import observe,linked,compiled_valid,CHECKS
from pcm_profile import campaign_profile
from test_security_hci_evidence import line


def capture(**changes):
    q=dict(version=1,generation=7,submitted=4,executed=4,cancelled=0,rejected=0,pending=0,
        high=2,failures=0,stale=0,producer=15,consumer=15,capacity=20,
        scope='boot-internal-event-custody-not-producer-fence',irq=0);q.update(changes)
    return (line('SECURITY_COMMAND_QUEUE_RETIRED',generation=7,submitted=3,executed=3,cancelled=0,
        rejected=0,pending=0,high=2,failures=0,stale=0,producer=15,consumer=15,scope='selected-external-SM-not-timers',irq=0)+
        line('SECURITY_HCI_EVENT_RETIRED',**q)+line('PARENT_AUTH_RETIRED',generation=7,fault=-9,
        notification_error=0,scope='adapter-not-full-SM',irq=0))


def assembly():
    names=['gle_hci_tl_recv_data_buff','__wrap_fsm_event_func_internal','fsm_event_func_internal','security_claim',
        'ws63_native_security_queue_post','hci_event_execute','hci_event_cancel','security_finish',
        'hci_event_dispose','hci_tl_gle_recv_event_proc','parent_auth_queues',
        'ws63_native_security_queue_quiescent','parent_auth_retired','ws63_native_hci_event_get_stats','btos_free']
    addr={n:0x100+i*0x100 for i,n in enumerate(names)}
    call=lambda n:f'jal ra,{addr[n]:x} <{n}>'
    bodies={n:['ret'] for n in names}
    bodies.update(gle_hci_tl_recv_data_buff=[call('__wrap_fsm_event_func_internal')],
        __wrap_fsm_event_func_internal=[call('fsm_event_func_internal'),call('security_claim'),call('hci_event_dispose'),
            f'l.li a1,0x{addr["hci_event_execute"]:x}',f'l.li a2,0x{addr["hci_event_cancel"]:x}'],
        ws63_native_security_queue_post=[call('security_claim')],hci_event_execute=[call('security_finish')],
        hci_event_cancel=[call('security_finish')],security_finish=[call('hci_event_dispose')],
        hci_event_dispose=['li a0,0',call('hci_tl_gle_recv_event_proc')],
        hci_tl_gle_recv_event_proc=[call('btos_free')],parent_auth_queues=[call('ws63_native_security_queue_quiescent')],
        parent_auth_retired=[call('ws63_native_hci_event_get_stats')])
    asm='';nm=''
    for name,body in bodies.items():
        a=addr[name];nm+=f'{a:08x} 00000080 T {name}\n';asm+=f'\n{a:08x} <{name}>:\n'
        for i,insn in enumerate(body):asm+=f' {a+4*i:x}: 12345678 {insn}\n'
    return asm,nm


class HciEvent(unittest.TestCase):
    def test_nonvacuous_custody_preserves_fault_and_denies_future_fence(self):
        q=observe(capture());self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['parent']['fault'],-9);self.assertFalse(q['cancel_exercised'])
        self.assertFalse(q['per_event_parent_identity_proved']);self.assertFalse(q['controller_producer_fence_proved'])
        self.assertFalse(q['secure_recovery_proved']);self.assertFalse(q['full_acceptance'])

    def test_zero_and_cancel_only_are_not_run_coverage(self):
        q=observe(capture(submitted=0,executed=0,high=0,producer=0,consumer=0));self.assertTrue(q['retirement_snapshot_pass'],q)
        self.assertFalse(q['observation_pass']);self.assertEqual(q['status'],'NOT_EXERCISED')
        q=observe(capture(executed=0,cancelled=4,consumer=0));self.assertTrue(q['retirement_snapshot_pass'],q)
        self.assertTrue(q['cancel_exercised']);self.assertFalse(q['run_exercised']);self.assertFalse(q['observation_pass'])

    def test_unbalanced_or_wrong_identity_context_capacity_fail(self):
        for k,v in [('version',2),('generation',8),('submitted',5),('executed',5),('cancelled',1),
            ('rejected',1),('pending',1),('failures',1),('stale',1),('high',21),('high',0),('capacity',21),
            ('producer',0),('producer',-2),('consumer',0),('consumer',-1),('irq',1),('submitted',2**32)]:
            self.assertFalse(observe(capture(**{k:v}))['observation_pass'],(k,v))
        self.assertTrue(observe(capture(producer=-1))['observation_pass'])

    def test_missing_duplicate_wrong_order_and_shared_fault_fail(self):
        raw=capture();lines=raw.splitlines(keepends=True)
        self.assertFalse(observe(b'')['observation_pass']);self.assertFalse(observe(raw+lines[1])['observation_pass'])
        self.assertFalse(observe(lines[0]+lines[2]+lines[1])['observation_pass'])
        self.assertFalse(observe(raw.replace(b'pending=0',b'pending=1',1))['observation_pass'])
        with self.assertRaises(ValueError):observe(raw.replace(b'capacity=20',b'capacity=20 extra=0'))
        with self.assertRaises(ValueError):observe(raw.replace(b'capacity=20',b'capacity=20 capacity=20'))

    def test_exact_function_edges_and_pointers(self):
        a,n=assembly();q=linked(a,n);self.assertTrue(compiled_valid(q))
        for name in ('security_claim','security_finish','hci_event_dispose','fsm_event_func_internal',
            'hci_tl_gle_recv_event_proc','ws63_native_hci_event_get_stats'):
            with self.assertRaises(ValueError):linked(a.replace('<'+name+'>','<unowned>',1),n)
        with self.assertRaises(ValueError):linked(a.replace('li a0,0','li a0,1'),n)
        with self.assertRaises(ValueError):linked(a.replace('l.li a2,0x700','l.li a3,0x700'),n)
        with self.assertRaises(ValueError):linked(a,n.replace(' T ',' B '))
        with self.assertRaises(ValueError):linked(a,n.replace('00000080','00000002'))

    def test_audit_cannot_be_vacuous_or_truthy_values(self):
        self.assertFalse(compiled_valid(dict(version=1,checks={})))
        for v in (True,'1',0,2):self.assertFalse(compiled_valid(dict(version=v,checks=dict.fromkeys(CHECKS,True))))
        self.assertFalse(compiled_valid(dict(version=1,checks=dict.fromkeys(CHECKS,1))))
        self.assertFalse(compiled_valid(dict(version=1,checks=dict.fromkeys(CHECKS+['unknown'],True))))

    def test_shared_consumer_identity_is_required(self):
        self.assertFalse(observe(capture(consumer=16))['observation_pass'])

    def test_typed_pair_requires_actual_auth_four_class_contract(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,security_hci_event_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,security_hci_event_version=v)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(p,security_hci_owner_version=1),'b':dict(p,security_hci_owner_version=1)})


if __name__=='__main__':unittest.main()
