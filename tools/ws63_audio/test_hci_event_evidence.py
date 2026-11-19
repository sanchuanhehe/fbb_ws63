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


from hci_event_evidence import observe_nodes,linked_nodes,node_audit_valid,NODE_CHECKS


def node_capture(**change):
    q=dict(version=1,generation=7,allocated=4,issued=4,freed=4,allocation_failed=0,pending=0,
        high=2,faults=0,capacity=20,scope='selected-native-node-free-return-not-future-fence',irq=0);q.update(change)
    raw=capture();before,after=raw.rsplit(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ',1)
    return before+line('SECURITY_HCI_NODE_RETIRED',**q)+b'[AUDIOCTRL] PARENT_AUTH_RETIRED '+after


class HciNode(unittest.TestCase):
    def test_actual_free_is_distinct_from_callback_and_future_fence(self):
        q=observe_nodes(node_capture());self.assertTrue(q['observation_pass'],q)
        self.assertFalse(q['all_native_queues_fenced']);self.assertFalse(q['controller_producer_fence_proved'])
        self.assertFalse(q['secure_recovery_proved']);self.assertFalse(q['full_acceptance'])
        for k,v in [('freed',3),('issued',3),('allocated',5),('pending',1),('faults',1),('allocation_failed',1),
            ('generation',8),('version',0),('capacity',21),('high',0),('high',3),('irq',1),('allocated',2**32)]:
            self.assertFalse(observe_nodes(node_capture(**{k:v}))['observation_pass'],(k,v))

    def test_node_missing_duplicate_or_wrong_order_fail(self):
        raw=node_capture();node=raw.splitlines(keepends=True)[2]
        self.assertIn(b'SECURITY_HCI_NODE_RETIRED ',node)
        self.assertFalse(observe_nodes(raw+node)['observation_pass']);self.assertFalse(observe_nodes(capture())['observation_pass'])
        self.assertFalse(observe_nodes(raw.replace(node,b'')+node)['observation_pass'])
        with self.assertRaises(ValueError):observe_nodes(raw.replace(b'issued=4',b'issued=4 extra=1'))

    def test_compiled_native_free_order_and_exact_edges(self):
        names=['__wrap_fsm_event_func_internal','hci_node_prepare','btos_new','fsm_event_func_internal',
            '__wrap__list_s_node_new','_list_s_node_new','schedule_loop','fsm_q_buf_cleanup','fsm_q_buf_done',
            'fsm_inst_free','__wrap_btos_free','ws63_native_security_node_free_begin','btos_free',
            'ws63_native_security_node_free_end','parent_auth_retired','ws63_native_security_node_get_stats']
        addr={n:0x100+i*0x100 for i,n in enumerate(names)}
        call=lambda n:f'jal ra,{addr[n]:x} <{n}>'
        bodies={n:['ret'] for n in names}
        bodies.update(__wrap_fsm_event_func_internal=[call('hci_node_prepare')],hci_node_prepare=['li a0,24',call('btos_new')],
            fsm_event_func_internal=['li a0,20',call('__wrap__list_s_node_new')],__wrap__list_s_node_new=[call('_list_s_node_new')],
            __wrap_btos_free=[call('ws63_native_security_node_free_begin'),call('btos_free'),call('ws63_native_security_node_free_end')],
            parent_auth_retired=[call('ws63_native_security_node_get_stats')])
        for name in ('schedule_loop','fsm_q_buf_cleanup','fsm_q_buf_done','fsm_inst_free'):bodies[name]=[call('__wrap_btos_free')]
        asm='';nm=''
        for name,body in bodies.items():
            a=addr[name];nm+=f'{a:08x} 00000080 T {name}\n';asm+=f'\n{a:08x} <{name}>:\n'
            for i,insn in enumerate(body):asm+=f' {a+4*i:x}: 12345678 {insn}\n'
        self.assertTrue(node_audit_valid(linked_nodes(asm,nm)))
        discarded_nm='\n'.join(row for row in nm.splitlines() if not row.endswith(' fsm_q_buf_cleanup'))
        proof='Discarded input sections\n .text.fsm_q_buf_cleanup\n                0x00000000 0x5c /tmp/libbg_common.a(fsm.c.obj)\nMemory Configuration\n'
        with self.assertRaises(ValueError):linked_nodes(asm,discarded_nm)
        q=linked_nodes(asm,discarded_nm,proof)
        self.assertEqual(q['optional_exits']['fsm_q_buf_cleanup'],'DISCARDED_INPUT_SECTION')
        for bad in (proof.replace('fsm.c.obj','other.obj'),proof.replace('0x00000000','0x1000'),proof.replace('0x5c','0x0'),proof.replace('Memory Configuration',' .text.fsm_q_buf_cleanup\n 0x0 0x5c /tmp/libbg_common.a(fsm.c.obj)\nMemory Configuration')):
            with self.assertRaises(ValueError):linked_nodes(asm,discarded_nm,bad)
        for old,new in [('li a0,24','li a0,20'),('li a0,20','li a1,20'),
            ('<__wrap_btos_free>','<btos_free>'),('<ws63_native_security_node_free_end>','<btos_free>')]:
            with self.assertRaises(ValueError):linked_nodes(asm.replace(old,new,1),nm)
        call1=call('btos_free');call2=call('ws63_native_security_node_free_end')
        bad=asm.replace(call1,'PLACEHOLDER').replace(call2,call1).replace('PLACEHOLDER',call2)
        with self.assertRaises(ValueError):linked_nodes(bad,nm)

    def test_node_audit_is_typed_nonvacuous(self):
        self.assertFalse(node_audit_valid(dict(version=1,checks={})))
        self.assertFalse(node_audit_valid(dict(version=True,checks=dict.fromkeys(NODE_CHECKS,True))))
        self.assertFalse(node_audit_valid(dict(version=1,checks=dict.fromkeys(NODE_CHECKS,1))))

    def test_node_contract_requires_internal_event_contract(self):
        p=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,
            security_hci_event_version=1,security_hci_node_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for v in (0,True,'1',None,2):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,security_hci_node_version=v)})
        q=dict(p,security_hci_event_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':q,'b':dict(q)})


if __name__=='__main__':unittest.main()


from hci_event_evidence import (observe_context,context_declared,context_compiled_valid,CONTEXT_CHECKS,CONTEXT_SCOPE)


def context_capture(**changes):
    q=dict(version=1,generation=7,captured=2,checked=2,cancelled=0,scope=CONTEXT_SCOPE,irq=0);q.update(changes)
    lines=capture().splitlines(keepends=True)
    return lines[0]+lines[1]+line('SECURITY_HCI_CONTEXT_RETIRED',**q)+lines[2]


class HciEncryptContext(unittest.TestCase):
    def test_unchecked_selected_event_requires_native_cancel_debt(self):
        raw=context_capture(captured=2,checked=1)
        self.assertFalse(observe_context(raw)['retirement_snapshot_pass'])
        raw=raw.replace(b'submitted=4 executed=4 cancelled=0',b'submitted=4 executed=3 cancelled=1')
        self.assertTrue(observe_context(raw)['observation_pass'])
        raw=context_capture(cancelled=1).replace(b'submitted=4 executed=4 cancelled=0',b'submitted=4 executed=3 cancelled=1')
        self.assertTrue(observe_context(raw)['stale_context_drop_observed'])

    def test_normal_not_a_future_fence(self):
        q=observe_context(context_capture());self.assertTrue(q['observation_pass'],q)
        for key in ('per_event_audio_generation_proved','controller_producer_fence_proved','secure_recovery_proved','full_acceptance'):
            self.assertFalse(q[key])
        q=observe_context(context_capture(captured=0,checked=0));self.assertTrue(q['retirement_snapshot_pass'])
        self.assertEqual(q['status'],'NOT_EXERCISED');self.assertFalse(q['observation_pass'])

    def test_missing_ambiguous_wrong_contract_or_accounting(self):
        self.assertFalse(observe_context(capture())['observation_pass'])
        for k,v in (('version',2),('generation',9),('captured',5),('captured',3),('checked',3),('cancelled',1),
            ('captured',2**32),('irq',1),('scope','all-crypto')):
            self.assertFalse(observe_context(context_capture(**{k:v}))['observation_pass'],(k,v))
        raw=context_capture();lines=raw.splitlines(keepends=True)
        self.assertFalse(observe_context(raw+lines[2])['observation_pass'])
        self.assertFalse(observe_context(lines[0]+lines[2]+lines[1]+lines[3])['observation_pass'])
        with self.assertRaises(ValueError):observe_context(raw.replace(b'checked=2',b'checked=2 extra=0'))
        with self.assertRaises(ValueError):observe_context(raw.replace(b'checked=2',b'checked=2 checked=2'))

    def test_typed_capture_manifest_and_compiled_contract(self):
        self.assertEqual(context_declared({},{}),0)
        self.assertEqual(context_declared(dict(crypto_hci_context_version=1),dict(crypto_hci_context_version=1)),1)
        for v in (True,'1',2,None):
            with self.assertRaises(ValueError):context_declared(dict(crypto_hci_context_version=v),dict(crypto_hci_context_version=v))
        with self.assertRaises(ValueError):context_declared({},dict(crypto_hci_context_version=1))
        q=dict(version=1,checks=dict.fromkeys(CONTEXT_CHECKS,True),hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)
        self.assertTrue(context_compiled_valid(q))
        for k,v in (('version',True),('checks',{}),('hardware_execution',True),('secure_recovery_proved',True),('full_acceptance',True)):
            self.assertFalse(context_compiled_valid(dict(q,**{k:v})))
        for name in CONTEXT_CHECKS:
            self.assertFalse(context_compiled_valid(dict(q,checks=dict(q['checks'],**{name:1}))))


    def test_profile_rejects_unpaired_or_unowned_context(self):
        base=dict(pcm_session_audit=True,pcm_secure_experiment=True,security_hci_owner_version=2,security_hci_event_version=1,security_hci_node_version=1,crypto_worker_custody_version=1,crypto_task_custody_version=1,crypto_aes_quiet_version=2,crypto_aes_task_custody_version=1,crypto_message_custody_version=1,crypto_parent_epoch_version=1,crypto_task_heap_custody_version=1,crypto_ecc_boundary_version=1,crypto_pair_context_version=2,crypto_hci_context_version=1)
        self.assertEqual(campaign_profile(dict(a=base,b=dict(base))),(10000,320,False))
        for v in (0,2,True,'1',None):
            with self.assertRaises(ValueError):campaign_profile(dict(a=base,b=dict(base,crypto_hci_context_version=v)))
        with self.assertRaises(ValueError):campaign_profile(dict(a=dict(base,crypto_pair_context_version=0),b=dict(base,crypto_pair_context_version=0)))
