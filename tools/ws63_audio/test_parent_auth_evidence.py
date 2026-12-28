import os
import unittest
from parent_auth_evidence import observe_fresh_pair, observe_security_timers, observe_security_queue, linked_security_queue, linked_iso_install, linked_secure_pcm, linked_auth, observe_parent_auth, observe_secure_ssap, observe_native_material
from lifecycle_evidence import pcm_capability_bytes

POLICY = b'[AUDIOCTRL] SECURITY_POLICY parent_auth_after_pcm=1 scope=parent-only-not-encrypted-PCM irq=0\r\n'
CLOSE = b'[AUDIOCTRL] PCM_CONFIG_CLOSE generation=9 active=0 ap1=0 ap2=0 irq=0\r\n'
REQUEST = b'[AUDIOCTRL] PARENT_AUTH_REQUEST generation=9 conn=7 acb=3 initiator=1 accepted=1 irq=0\r\n'
DONE = b'[AUDIOCTRL] PARENT_AUTH_CONFIRMED generation=9 conn=7 acb=3 auth=1 encrypted=1 protection=768 auth_seen=1 pair_seen=1 api=0 auth_status=0 pair_status=0 elapsed_us=1000 scope=parent-only irq=0\r\n'
RETIRED = b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=9 fault=0 notification_error=0 scope=adapter-not-full-SM irq=0\r\n'
END = b'[AUDIOCTRL] END bound=1 native_disconnect=1 detach_failed=0 rx=10 tx=10 scope=pcm-control\r\n'
GOOD = POLICY+CLOSE+REQUEST+DONE+RETIRED+END


class AuthEvidence(unittest.TestCase):
    @unittest.skipUnless(os.getenv('WS63_FT2_T_BUILD'),'requires the pinned 309 FT2 T ELF')
    def test_actual_ft2_needs_stock_open_map_and_two_live_checks(self):
        from pathlib import Path
        from parent_auth_evidence import _stock_ft2_calls
        from unittest.mock import patch
        from kernel_context_evidence import selected_functions as actual
        root=Path(os.environ['WS63_FT2_T_BUILD'])
        assembly=(root/'linked.asm').read_text()
        with self.assertRaisesRegex(RuntimeError,'g_identity'):
            linked_secure_pcm(assembly,root,media_rebind=True)
        with self.assertRaises(ValueError):
            linked_secure_pcm(assembly,root,vendor_ft2_p0=True)
        audit=linked_secure_pcm(assembly,root,media_rebind=True,vendor_ft2_p0=True)
        self.assertTrue(all(audit['checks'].values()))
        self.assertFalse(any(audit['absent_standard_and_g_edges'].values()))
        self.assertFalse(audit['full_acceptance'])
        seen={}
        def select(*args):
            seen.update(actual(*args))
            return seen
        with patch('kernel_context_evidence.selected_functions',select):
            sites=_stock_ft2_calls(assembly,root)
        self.assertEqual(sites,audit['stock_t_edges'])
        with patch('kernel_context_evidence.selected_functions',return_value=seen):
            for caller,targets in sites.items():
                rows=seen[caller]['instructions']
                for target,pcs in targets.items():
                    for pc in pcs:
                        with self.subTest(caller=caller,target=target,pc=pc):
                            pos=next(i for i,r in enumerate(rows) if r[0]==pc)
                            saved=rows[pos]
                            rows[pos]=(pc,'nop','')
                            try:
                                with self.assertRaises(ValueError):_stock_ft2_calls(assembly,root)
                            finally:rows[pos]=saved

    def test_fresh_pair_cannot_be_existing_auth_or_unexercised(self):
        prefix=(b'[AUDIOCTRL] SECURITY_FRESH_PAIR enabled=1 scope=remove-only-test-peer-before-connect irq=0\n'
                b'[AUDIOCTRL] PAIR_REMOVE_REQUEST initial_record=1 accepted=1 scope=only-test-peer irq=0\n'
                b'[AUDIOCTRL] PAIR_REMOVE_CONFIRMED api=0 callback=0 seen=1 native_absent=1 queues_quiet=1 foreign=0 irq=0\n'
                b'[AUDIOCTRL] PARENT_AUTH_INITIAL generation=9 conn=7 acb=3 auth=0 encrypted=0 protection=0 irq=0\n')
        timer=b'[AUDIOCTRL] SECURITY_TIMER_RETIRED generation=9 created=2 create_failed=0 queued=0 executed=0 cancelled=0 deleted=2 stale=0 failures=0 pending=0 high=1 freed=2 owner=15 scope=owned-SM-timers-not-full-generation irq=0\n'
        good=prefix+REQUEST+DONE.replace(b'protection=768',b'protection=3840')+timer+RETIRED
        self.assertTrue(observe_fresh_pair(good)['pass']);self.assertFalse(observe_fresh_pair(good)['full_acceptance'])
        for old,new in ((b'auth=0 encrypted=0',b'auth=1 encrypted=0'),(b'auth_seen=1',b'auth_seen=0'),
                        (b'queues_quiet=1',b'queues_quiet=0'),(b'native_absent=1',b'native_absent=0'),
                        (b'callback=0 seen=1',b'callback=5 seen=1'),(b'created=2',b'created=0'),
                        (b'elapsed_us=1000',b'elapsed_us=10000000'),(b'foreign=0',b'foreign=1')):
            self.assertFalse(observe_fresh_pair(good.replace(old,new))['pass'])
        self.assertFalse(observe_fresh_pair(REQUEST+prefix+DONE+timer+RETIRED)['pass'])
        self.assertFalse(observe_fresh_pair(prefix+good)['pass'])
        self.assertFalse(observe_fresh_pair(good.replace(timer,b'').replace(REQUEST,timer+REQUEST))['pass'])

    def test_timer_retirement_requires_exercise_and_preserves_fault(self):
        row=b'[AUDIOCTRL] SECURITY_TIMER_RETIRED generation=9 created=2 create_failed=1 queued=2 executed=1 cancelled=1 deleted=3 stale=1 failures=0 pending=0 high=2 freed=2 owner=15 scope=owned-SM-timers-not-full-generation irq=0\r\n'
        report=observe_security_timers(row+RETIRED)
        self.assertTrue(report['pass']);self.assertTrue(report['native_timeout_observed']);self.assertFalse(report['full_acceptance'])
        self.assertTrue(observe_security_timers(row+RETIRED.replace(b'fault=0',b'fault=-9'))['pass'])
        for old,new in ((b'generation=9',b'generation=8'),(b'created=2',b'created=4'),
                        (b'create_failed=1',b'create_failed=-1'),(b'deleted=3',b'deleted=1'),
                        (b'executed=1',b'executed=3'),(b'pending=0',b'pending=1'),
                        (b'failures=0',b'failures=1'),(b'high=2',b'high=17'),
                        (b'owner=15',b'owner=0'),(b'freed=2',b'freed=4'),(b'irq=0',b'irq=1')):
            self.assertFalse(observe_security_timers(row.replace(old,new)+RETIRED)['pass'])
        for bad in (b'',row,RETIRED,RETIRED+row,row+row+RETIRED,row+RETIRED+RETIRED,
                    row.rstrip()+b' trailing\n'+RETIRED):
            self.assertFalse(observe_security_timers(bad)['retirement_snapshot_pass'])

    def test_zero_timers_are_unexercised_not_hardware_pass(self):
        row=b'[AUDIOCTRL] SECURITY_TIMER_RETIRED generation=9 created=0 create_failed=0 queued=0 executed=0 cancelled=0 deleted=0 stale=0 failures=0 pending=0 high=0 freed=0 owner=15 scope=owned-SM-timers-not-full-generation irq=0\r\n'
        report=observe_security_timers(row+RETIRED)
        self.assertTrue(report['retirement_snapshot_pass']);self.assertFalse(report['pass'])
        self.assertFalse(report['armed_timer_observed']);self.assertFalse(report['native_timeout_observed'])
        self.assertEqual(report['status'],'NOT_EXERCISED')

    def test_selected_security_queue_snapshot(self):
        row=b'[AUDIOCTRL] SECURITY_COMMAND_QUEUE_RETIRED generation=9 submitted=3 executed=2 cancelled=1 rejected=0 pending=0 high=2 failures=0 stale=0 producer=-1 consumer=15 scope=selected-external-SM-not-timers irq=0\r\n'
        data=row+RETIRED
        self.assertTrue(observe_security_queue(data)['pass'])
        self.assertFalse(observe_security_queue(data)['full_acceptance'])
        # Preserve the parent fault: cancellation/retirement is not success.
        self.assertTrue(observe_security_queue(data.replace(b'fault=0',b'fault=-9'))['pass'])
        for old,new in ((b'generation=9',b'generation=8'),(b'submitted=3',b'submitted=4'),
                        (b'executed=2',b'executed=0'),(b'cancelled=1',b'cancelled=-1'),
                        (b'rejected=0',b'rejected=1'),(b'pending=0',b'pending=1'),
                        (b'high=2',b'high=21'),(b'failures=0',b'failures=1'),
                        (b'stale=0',b'stale=1'),(b'producer=-1',b'producer=0'),
                        (b'consumer=15',b'consumer=0'),(b'irq=0',b'irq=1')):
            self.assertFalse(observe_security_queue(row.replace(old,new)+RETIRED)['pass'])
        for bad in (b'',row,RETIRED,RETIRED+row,row+data,data+RETIRED,
                    row.rstrip()+b' trailing\n'+RETIRED,
                    data.replace(b'notification_error=0',b'notification_error=1')):
            self.assertFalse(observe_security_queue(bad)['pass'])

    def test_selected_security_queue_edges(self):
        pairs = (
            ('pairing_start', 'pairing_start_core'),
            ('pairing_remove', 'pairing_remove_core'),
            ('pairing_remove_all', 'pairing_remove_all_core'),
            ('set_all_unpaired', 'set_all_unpaired_core'),
            ('recover_key', 'recover_key_core'),
            ('enable_encryption', 'cmd_enable_encryption'),
            ('encryption_param_req_reply', 'cmd_encrypt_param_req_reply'),
            ('encryption_param_req_negative_reply', 'cmd_encrypt_param_req_negative_reply'),
            ('read_support_crypto_algo', 'cmd_read_support_crypto_algo'),
            ('timer_link_restart', 'timer_rtx'),
        )
        symbols = {'gle_fsm_free_arg': 0x2000, 'security_execute': 0x2010, 'security_cancel': 0x2020}
        symbols.update({'gle_sm_'+consumer: 0x3000+16*n for n, (_, consumer) in enumerate(pairs)})
        nm = ''.join(f'{addr:08x} 00000010 T {name}\n' for name,addr in symbols.items())
        rows = {}
        for producer, consumer in pairs:
            rows['gle_sm_'+producer] = [
                f'l.li a1,0x{symbols["gle_sm_"+consumer]:x}',
                'l.li a2,0x2000', 'j 4000 <__wrap_fsm_event_func_external>']
        rows.update({
            '__wrap_fsm_event_func_external': ['jal 4000 <ws63_native_security_queue_post>'],
            'ws63_native_security_queue_post': ['l.li a1,0x2010', 'l.li a2,0x2020', 'jal 4000 <fsm_event_func_external>'],
            'security_execute': ['j 4000 <security_finish>'],
            'security_cancel': ['j 4000 <security_finish>'],
            'parent_auth_queues': ['jal 4000 <ws63_native_security_queue_quiescent>'],
            'parent_auth_retired': ['jal 4000 <ws63_native_security_queue_get_stats>'],
        })
        def render():
            return ''.join(f'{n*128:08x} <{name}>:\n'+''.join(f'  {n*128+i*4:x}: 000000ef {line}\n' for i,line in enumerate(lines))+'\n'
                           for n,(name,lines) in enumerate(rows.items()))
        rows['gle_sm_timer_link_restart'][0:1] = ['lui s3,0x3', 'addi a1,s3,144']
        good = render()
        self.assertEqual(len(linked_security_queue(nm, good)['checks']), 38)
        self.assertFalse(linked_security_queue(nm, good)['full_acceptance'])
        for name, lines in rows.items():
            for i, line in enumerate(lines):
                lines[i] = 'ret'
                with self.assertRaises(RuntimeError): linked_security_queue(nm, render())
                lines[i] = line
        # A label printed as data is not a direct control-flow instruction.
        with self.assertRaises(RuntimeError):
            linked_security_queue(nm, good.replace('jal 4000 <ws63_native_security_queue_post>', '.word 4000 <ws63_native_security_queue_post>'))
        with self.assertRaises(RuntimeError):
            linked_security_queue(nm, good+'00009000 <security_execute>:\n 9000: 000000ef j 4000 <security_finish>\n')

    def test_private_installation_link_contract(self):
        # Explicit independent fixture: an absent edge cannot be borrowed from
        # another function or supplied by a duplicate caller body.
        bodies = {
            'evt_task_gle_iob_init_sed': ['ws63_parent_crypto_install_iob', 'ws63_parent_crypto_iob_owned'],
            'ws63_parent_crypto_install_iob': ['encrypt_set_ccmctr_session_key', 'encrypt_set_ccmctr_initial_vector', 'encrypt_enable_ccmctr_enc'],
            'ws63_native_channel_poll': ['ws63_native_iob_reap_configured'],
            'reap_crypto': ['ws63_parent_crypto_retire_iob'],
            'crypto_live': ['ws63_parent_crypto_iob_live'],
            'evt_task_gle_iob_start_cbk': ['crypto_live'],
        }
        text = ''.join(f'{i*64:08x} <{name}>:\n'+''.join(f' {i*64+j*4:x}: 000000ef jal ra,4000 <{callee}>\n' for j,callee in enumerate(calls))+'\n'
                       for i, (name,calls) in enumerate(bodies.items()))
        result = linked_iso_install(text)
        self.assertEqual(len(result['checks']), 9)
        self.assertFalse(result['full_acceptance'])
        for caller,calls in bodies.items():
            for callee in calls:
                damaged = text.replace(f'jal ra,4000 <{callee}>\n', 'ret\n', 1)
                with self.assertRaises(RuntimeError): linked_iso_install(damaged)
                with self.assertRaises(RuntimeError):
                    linked_iso_install(damaged+f'00004000 <foreign>:\n jal <{callee}>\n')
        with self.assertRaises(RuntimeError):
            linked_iso_install(text+'00004000 <reap_crypto>:\n jal <ws63_parent_crypto_retire_iob>\n')

    def test_publication_installer_keeps_legacy_contract_and_rejects_early_or_fake_edges(self):
        bodies={
            'evt_task_gle_iob_init_sed':['native_evt_task_gle_iob_init_sed'],
            'evt_task_gle_iob_create_es_task':['ws63_parent_crypto_install_iob','ws63_parent_crypto_iob_owned','native_evt_task_gle_iob_create_es_task'],
            'ws63_parent_crypto_install_iob':['encrypt_set_ccmctr_session_key','encrypt_set_ccmctr_initial_vector','encrypt_enable_ccmctr_enc'],
            'ws63_native_channel_poll':['ws63_native_iob_reap_configured'],
            'reap_crypto':['ws63_parent_crypto_retire_iob'],
            'crypto_live':['ws63_parent_crypto_iob_live'],
            'evt_task_gle_iob_start_cbk':['crypto_live']}
        def render():
            return ''.join(f'{4096+i*64:08x} <{name}>:\n'+''.join(
                f' {4096+i*64+j*4:x}: 000000ef jal ra,4000 <{callee}>\n' for j,callee in enumerate(calls))+'\n'
                for i,(name,calls) in enumerate(bodies.items()))
        text=render();r=linked_iso_install(text,publication=True)
        self.assertEqual(r['publication_version'],1);self.assertEqual(len(r['checks']),11)
        self.assertFalse(r['indirect_guard_order_proven']);self.assertFalse(r['full_acceptance'])
        with self.assertRaises(RuntimeError):linked_iso_install(text)
        bodies['evt_task_gle_iob_init_sed'].append('ws63_parent_crypto_install_iob')
        with self.assertRaises(RuntimeError):linked_iso_install(render(),publication=True)
        bodies['evt_task_gle_iob_init_sed'].pop()
        for call in bodies['evt_task_gle_iob_create_es_task']:
            damaged=text.replace(f'jal ra,4000 <{call}>',f'.word 4000 <{call}>')
            with self.assertRaises(RuntimeError):linked_iso_install(damaged,publication=True)
        for value in (1,None,'1'):
            with self.assertRaises(ValueError):linked_iso_install(text,publication=value)

    def test_retained_secure_rebind_profile_is_typed_and_does_not_relabel_legacy(self):
        from pcm_profile import campaign_profile
        b=dict(pcm_session_audit=True,pcm_secure_experiment=True,pcm_secure_rebind_version=1)
        self.assertEqual(campaign_profile(dict(a=b,b=b)),(10000,320,False))
        for v in (0,True,2,None):
            with self.assertRaises(ValueError):campaign_profile(dict(a=b,b=dict(b,pcm_secure_rebind_version=v)))
        plain=dict(b,pcm_secure_experiment=False)
        with self.assertRaises(ValueError):campaign_profile(dict(a=plain,b=plain))
        legacy=dict(pcm_session_audit=True,pcm_secure_experiment=True)
        self.assertEqual(campaign_profile(dict(a=legacy,b=legacy)),(10000,320,False))

    def test_secure_candidate_requires_owned_path(self):
        bodies={
            'send_proposal':['ws63_parent_crypto_reserve_iob','ws63_native_iob_translate_owned'],
            'work_open':['ws63_parent_crypto_reserve_iob','audio_ws63_pcm_peer_supported','ws63_native_channel_open_secure'],
            'ws63_native_channel_open_secure':['open_owned'],
            'open_owned':['ws63_native_iob_translate_owned'],
            'ws63_native_channel_poll':['ws63_native_iob_translate_owned','ws63_native_iob_start_owned'],
            'ws63_native_iob_start_owned':['ws63_native_iob_translate_owned','ws63_native_iob_start_configured'],
            'security_ok':['ws63_native_iob_secure','encrypt_is_tx_mic_en'],
            'ws63_native_iob_secure':['crypto_live'],
            'audio_session_backend_attach':['audio_service_session_security_ready'],
            'audio_session_backend_request':['audio_service_session_security_ready'],
            'audio_session_backend_transmit_origin':['audio_service_session_security_ready'],
            'audio_session_backend_poll':['audio_service_session_security_ready'],
            'audio_service_session_security_ready':['ws63_parent_crypto_ready'],
            'audio_service_session_parent_prepare':['ws63_parent_crypto_ready'],
        }
        def render(rows):
            return ''.join(f'{i*64:08x} <{name}>:\n'+''.join(f' {i*64+j*4:x}: 000000ef jal ra,4000 <{callee}>\n' for j,callee in enumerate(calls))+'\n'
                           for i,(name,calls) in enumerate(rows.items()))
        text=render(bodies)
        self.assertTrue(all(linked_secure_pcm(text)['checks'].values()))
        self.assertFalse(linked_secure_pcm(text)['full_acceptance'])
        with self.assertRaises(RuntimeError):linked_secure_pcm(text,media_rebind=True)
        rebound={**bodies,'media':['ws63_native_tx_quiescent','ws63_native_iob_secure','audio_as_owner_media_backend']}
        self.assertEqual(linked_secure_pcm(render(rebound),media_rebind=True)['media_rebind_version'],1)
        for callee in rebound['media']:
            damaged={key:list(value) for key,value in rebound.items()};damaged['media'].remove(callee)
            damaged['foreign']=[callee]
            with self.assertRaises(RuntimeError):linked_secure_pcm(render(damaged),media_rebind=True)
        for value in (1,None,'1'):
            with self.assertRaises(ValueError):linked_secure_pcm(text,media_rebind=value)
        for caller,calls in bodies.items():
            for callee in calls:
                changed={key:list(values) for key,values in bodies.items()}
                changed[caller].remove(callee)
                with self.assertRaises(RuntimeError):linked_secure_pcm(render(changed))
                changed['foreign']=[callee]
                with self.assertRaises(RuntimeError):linked_secure_pcm(render(changed))
        with self.assertRaises(RuntimeError):
            linked_secure_pcm(text+'00008000 <security_ok>:\n jal <ws63_native_iob_secure>\n')
        workspace={key:list(values) for key,values in bodies.items()}
        del workspace['ws63_native_iob_start_owned']
        workspace['ws63_native_channel_poll']=['ws63_native_iob_start_into']
        workspace['ws63_native_iob_start_into']=['ws63_native_iob_translate_owned','ws63_native_iob_start_configured']
        self.assertTrue(linked_secure_pcm(render(workspace))['workspace_constructor'])
        for caller,callee in (('ws63_native_channel_poll','ws63_native_iob_start_into'),
                              ('ws63_native_iob_start_into','ws63_native_iob_translate_owned'),
                              ('ws63_native_iob_start_into','ws63_native_iob_start_configured')):
            changed={key:list(values) for key,values in workspace.items()};changed[caller].remove(callee);changed['foreign']=[callee]
            with self.assertRaises(RuntimeError):linked_secure_pcm(render(changed))
        with self.assertRaises(RuntimeError):linked_secure_pcm(render(workspace).replace('000000ef jal ra,4000 <ws63_native_iob_translate_owned>',
            '000000ef .word 4000 <ws63_native_iob_translate_owned>'))
        bodies['audio_service_session_parent_prepare'].append('ws63_parent_update_begin')
        with self.assertRaises(RuntimeError):linked_secure_pcm(render(bodies))

    def test_parent_only(self):
        r = observe_parent_auth(GOOD, 1)
        self.assertTrue(r['pass']); self.assertFalse(r['full_acceptance'])
        self.assertTrue(observe_parent_auth(GOOD.replace(b'initiator=1', b'initiator=0'), 2)['pass'])
        self.assertFalse(observe_parent_auth(GOOD, 2)['pass'])

    def test_all_material_fields_and_missing_rows(self):
        changes = ((b'auth=1', b'auth=0'), (b'encrypted=1', b'encrypted=0'),
                   (b'protection=768', b'protection=256'), (b'pair_seen=1', b'pair_seen=0'),
                   (b'auth_seen=1', b'auth_seen=0'), (b'api=0', b'api=5'),
                   (b'auth_status=0', b'auth_status=5'), (b'pair_status=0', b'pair_status=5'),
                   (b'elapsed_us=1000', b'elapsed_us=10000000'), (b'fault=0', b'fault=-1'),
                   (b'notification_error=0', b'notification_error=1'), (b'active=0', b'active=1'),
                   (b'accepted=1', b'accepted=0'), (b'irq=0', b'irq=1'))
        for old, new in changes:
            with self.subTest(field=old):
                self.assertFalse(observe_parent_auth(GOOD.replace(old, new), 1)['pass'])
        for row in (POLICY, CLOSE, REQUEST, DONE, RETIRED, END):
            self.assertFalse(observe_parent_auth(GOOD.replace(row, b''), 1)['pass'])
        for row in (REQUEST, DONE, RETIRED):
            self.assertFalse(observe_parent_auth(GOOD+row, 1)['pass'])

    def test_identity_order_and_late_failure(self):
        for row in (REQUEST, DONE, RETIRED, CLOSE):
            self.assertFalse(observe_parent_auth(GOOD.replace(row, row.replace(b'generation=9', b'generation=10')), 1)['pass'])
        self.assertFalse(observe_parent_auth(GOOD.replace(DONE, DONE.replace(b'acb=3', b'acb=7')), 1)['pass'])
        self.assertFalse(observe_parent_auth(POLICY+REQUEST+CLOSE+DONE+RETIRED+END, 1)['pass'])
        self.assertFalse(observe_parent_auth(GOOD+b'[AUDIOCTRL] FAIL where=parent_auth_retire code=1 stage=10\n', 1)['pass'])

    def test_no_partial_or_wrong_context_match(self):
        for old, new in ((b'scope=parent-only irq=0', b'scope=ISO irq=0'),
                         (b'scope=parent-only irq=0', b'scope=parent-only irq=1'),
                         (b'scope=adapter-not-full-SM irq=0', b'scope=adapter-not-full-SM irq=1'),
                         (b'elapsed_us=1000 ', b'elapsed_us=1000junk ')):
            self.assertFalse(observe_parent_auth(GOOD.replace(old, new), 1)['pass'])

    def test_observer_selection_preserves_the_actual_parent_auth_call(self):
        edges=[('ws63_audio_control_poll','ws63_parent_auth_arm'),('ws63_audio_control_poll','ws63_parent_auth_begin'),
            ('ws63_audio_control_poll','auth_budget_poll'),('ws63_parent_auth_begin','sle_pair_remote_device'),
            ('authenticated','ws63_parent_auth_notify'),('paired','ws63_parent_auth_pair_notify'),
            ('ws63_parent_auth_begin','audio_service_session_media_quiescent'),('parent_auth_observe','ws63_native_llcp_parent'),
            ('parent_auth_observe','gle_sm_link_is_authenticated'),('parent_auth_observe','gle_sm_link_is_encrypted'),
            ('ws63_parent_auth_retire','gle_dm_secu_link_find_by_handle'),('parent_auth_queues','ws63_native_connection_quiescent'),
            ('auth_budget_poll','ws63_parent_auth_poll'),('auth_budget_poll','ws63_parent_auth_budget_phase')]
        callers={}
        for caller,callee in edges:callers.setdefault(caller,[]).append(callee)
        def asm(changes=None):
            table={k:list(v) for k,v in callers.items()}
            if changes:table.update(changes)
            return ''.join(f'{4096+i*128:08x} <{caller}>:\n'+''.join(f'  {4096+i*128+j*4:x}: 000000ef jal ra,8000 <{callee}>\n' for j,callee in enumerate(callees))+'\n' for i,(caller,callees) in enumerate(table.items()))
        self.assertTrue(all(linked_auth(asm(),auth_budget=True)['checks'].values()))
        for code,mode in ((asm(),False),(asm({'auth_budget_poll':['ws63_parent_auth_budget_phase']}),True),
                          (asm({'auth_budget_poll':['ws63_parent_auth_poll']}),True)):
            with self.assertRaises(RuntimeError):linked_auth(code,auth_budget=mode)
        with self.assertRaises(ValueError):linked_auth(asm(),auth_budget=1)

    def test_missing_link_edges_rejected(self):
        with self.assertRaises(RuntimeError): linked_auth('00001000 <ws63_parent_auth_begin>:\n ret\n')

    def test_native_material_has_separate_evidence(self):
        ready=b'[AUDIOCTRL] PARENT_MATERIAL_READY generation=9 acb=3 algorithm=1 key_seen=1 iv_seen=1 sealed=1 scope=native-input-not-ISO irq=0\n'
        retired=b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=9 fault=0 cleared=1 scope=private-copy-only irq=0\n'
        data=GOOD.replace(DONE,ready+DONE).replace(RETIRED,retired+RETIRED)
        parent=observe_parent_auth(data,1)
        self.assertTrue(observe_native_material(data,parent)['pass'])
        self.assertFalse(observe_native_material(data,parent)['full_acceptance'])
        for before,after in ((ready,b''),(retired,b''),(ready,ready+ready),(retired,retired+retired),
                (b'key_seen=1',b'key_seen=0'),(b'iv_seen=1',b'iv_seen=0'),(b'sealed=1',b'sealed=0'),
                (b'algorithm=1',b'algorithm=2'),(b'cleared=1',b'cleared=0'),
                (ready,ready.replace(b'acb=3',b'acb=4')),(retired,retired.replace(b'generation=9',b'generation=8')),
                (b'fault=0 cleared=1',b'fault=1 cleared=1'),(ready,ready.replace(b'irq=0',b'irq=1'))):
            with self.subTest(before=before,after=after):
                self.assertFalse(observe_native_material(data.replace(before,after),parent)['pass'])
        self.assertFalse(observe_native_material(data.replace(ready,b'')+ready,parent)['pass'])
        self.assertFalse(observe_native_material(data,{})['pass'])

    def test_existing_native_auth_is_not_a_new_callback(self):
        policy=b'[AUDIOCTRL] SECURITY_ENTRY existing_authenticated_parent=1 scope=native-state-not-new-auth irq=0\r\n'
        initial=b'[AUDIOCTRL] PARENT_AUTH_INITIAL generation=9 conn=7 acb=3 auth=1 encrypted=0 protection=0 irq=0\r\n'
        data=policy+initial+GOOD.replace(b'auth_seen=1',b'auth_seen=0')
        self.assertTrue(observe_parent_auth(data,1,True)['pass'])
        self.assertFalse(observe_parent_auth(data,1)['pass']) # old contract unchanged
        for before,after in ((initial,b''),(policy,b''),(initial,initial+initial),
                (b'auth=1 encrypted=0',b'auth=0 encrypted=0'),
                (b'auth=1 encrypted=0',b'auth=1 encrypted=1'),
                (b'protection=0 irq=0',b'protection=256 irq=0'),
                (b'pair_seen=1',b'pair_seen=0'),(b'auth_status=0',b'auth_status=9'),
                (b'auth_seen=0',b'auth_seen=2'),
                (initial,initial.replace(b'conn=7',b'conn=8'))):
            self.assertFalse(observe_parent_auth(data.replace(before,after),1,True)['pass'])
        self.assertFalse(observe_parent_auth(data.replace(initial,b'')+initial,1,True)['pass'])
        fresh=policy+initial.replace(b'auth=1 encrypted=0',b'auth=0 encrypted=0')+GOOD
        self.assertTrue(observe_parent_auth(fresh,1,True)['pass'])



class SecureTrafficEvidence(unittest.TestCase):
    def setUp(self):
        self.value=pcm_capability_bytes(320).hex().encode()
        self.prop={'local':{str(0x101a):20},'peer':{str(0x101a):30}}
        self.request=b'[AUDIOCTRL] PCM_PROPERTY_RECHECK_REQUEST generation=9 conn=7 uuid=101a handle=30 accepted=1 irq=0\r\n'
        self.response=b'[AUDIOCTRL] PCM_PROPERTY_RECHECK_RESULT generation=9 conn=7 uuid=101a handle=30 length=32 value='+self.value+b' irq=0\r\n'
        self.guard=b'[AUDIOCTRL] PARENT_AUTH_TRAFFIC generation=9 conn=7 acb=3 auth=1 encrypted=1 protection=3840 requests=1 completed=1 scope=standard-SSAP-not-ISO irq=0\r\n'
        self.serve=b'[AUDIOCTRL] PCM_PROPERTY_SERVE handle=20 request=10 status=0 length=32 result=0 irq=0\r\n'
        self.data=POLICY+b'[AUDIOCTRL] SECURITY_TRAFFIC parent_auth_ssap_recheck=1 scope=standard-capability-read irq=0\r\n'+CLOSE+REQUEST+DONE+self.request+self.serve+self.response+self.guard+RETIRED+END

    def result(self,data):
        return observe_secure_ssap(data,self.prop,observe_parent_auth(data,1))

    def test_formal_read_and_response_required(self):
        self.assertTrue(self.result(self.data)['pass'])
        self.assertFalse(self.result(self.data)['full_acceptance'])
        for row in (self.request,self.response,self.guard,self.serve):
            self.assertFalse(self.result(self.data.replace(row,b''))['pass'])
            self.assertFalse(self.result(self.data+row)['pass'])

    def test_wrong_bytes_length_identity_or_cipher(self):
        for old,new in ((self.value,b'0'+self.value),(self.value,b'00'*32),
                        (b'handle=30',b'handle=31'),(b'handle=20',b'handle=21'),
                        (b'length=32',b'length=29'),(b'protection=3840',b'protection=256'),
                        (b'accepted=1',b'accepted=0'),(b'conn=7 acb=3 auth=1',b'conn=8 acb=3 auth=1')):
            self.assertFalse(self.result(self.data.replace(old,new))['pass'])

    def test_no_old_or_unconfirmed_read(self):
        data=self.data.replace(self.request,b'').replace(DONE,self.request+DONE)
        self.assertFalse(self.result(data)['pass'])
        self.assertFalse(observe_secure_ssap(self.data,self.prop,{'pass':False})['pass'])
        self.assertFalse(self.result(self.data.replace(b' scope=parent-only irq=0',b' scope=parent-only irq=1'))['pass'])


if __name__ == '__main__': unittest.main()
