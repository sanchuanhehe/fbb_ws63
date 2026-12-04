"""Periodic capture admission/provenance glue; no serial/reset/RF execution."""
import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pcm_profile import periodic_body_capture_profile,campaign_profile,_campaign_profile_common,rx_entry_policy
from body_transport_evidence import capture_profile
from control_journal_evidence import required_link_edges
from service_timing_evidence import periodic_body_capture
from test_periodic_body_evidence import build as timing_build
from test_body_transport_evidence import build as fifo_build,_pattern

SERIALS=('23121301','23121305')


def build(node):
    return dict(fifo_build(node),**timing_build(True,node),node=node,
        pcm_body_periodic_journal_version=1,pcm_wake_budget_audit=True,
        pcm_radio_task_clock_audit=True,pcm_rx_identity_audit=True,
        pcm_delivery_semantics_version=1,pcm_playout_tracking_experiment=False,
        pcm_sdu_receipt_version=1,pcm_tx_storage_version=1,pcm_tx_storage_alignment=4,
        pcm_playout_wake_version=1,service_channel_live_map_version=1,
        service_channel_map_binding_version=1,pcm_rx_identity_version=1,
        pcm_source_lead_us=0,pcm_source_5ms_lead_experiment=False)


def frozen(root):
    paths=[];expected={}
    for serial,node in zip(SERIALS,(1,2)):
        p=root/str(node);p.mkdir();image=b'EXPLICIT MODEL ONLY';(p/'ws63-audio-sign.bin').write_bytes(image)
        checks={a+'->'+b:True for a,b in required_link_edges(body_periodic=True)}
        audit=json.dumps(dict(scope='SYNTHETIC LINK WITNESSES; not real firmware',checks=checks)).encode()
        (p/'body-periodic-control-journal-link-audit.json').write_bytes(audit)
        files={n:dict(sha256=hashlib.sha256(data).hexdigest()) for n,data in
            [('ws63-audio-sign.bin',image),('body-periodic-control-journal-link-audit.json',audit)]}
        meta=dict(build(node),files=files);raw=json.dumps(meta).encode();(p/'manifest.json').write_bytes(raw)
        expected[serial]=dict(meta,build=str(p),image_sha256=files['ws63-audio-sign.bin']['sha256'],
            build_manifest_sha256=hashlib.sha256(raw).hexdigest())
        paths.append(str(p))
    return paths,expected


class PeriodicCapture(unittest.TestCase):
    def test_preclaim_revision_pair_admits_origin_receipt_and_handoff_observers(self):
        from test_cancel_source import source_build
        metadata=dict(native_rx_drain_version=1,pcm_fault_source_version=1,pcm_fault_stream_version=1,
            pcm_core_fault_diag_version=1,native_event_anomaly_version=1,native_event_source_version=1,
            native_period_cost_version=2,pcm_irq_queue_version=1,pcm_relay_ready_priority_version=1,
            pcm_stop_cancel_version=0,pcm_normal_stop_version=1,pcm_fault_live_version=1,
            pcm_source_owner_version=1,pcm_source_accounting_version=1,pcm_source_slot_version=1,
            pcm_tx_reject_cost_version=1,pcm_service_duration_version=3,pcm_duration_ms=3000,
            pcm_source_distribution_version=1,pcm_core_dispatch_version=1,pcm_preclaim_trace_version=1,
            pcm_source_timer_version=3,pcm_source_prepare_version=1,pcm_source_core_entry_version=1)
        def pair(left,right):
            return {serial:dict(source_build(node),**metadata,pcm_preclaim_irq_version=version)
                    for serial,node,version in zip(SERIALS,(1,2),(left,right),strict=True)}
        for version in (1,2,3):
            self.assertEqual(periodic_body_capture_profile(pair(version,version)),(10000,320,False))
        for left,right in ((1,2),(2,0),(2,3),(4,4),(True,True),('2','2')):
            with self.subTest(left=left,right=right),self.assertRaises(ValueError):
                periodic_body_capture_profile(pair(left,right))

    def test_native_frontier_requires_exact_pre_TX_pair_and_keeps_default_off(self):
        from pcm_profile import periodic_body_profile,service_timing_policy
        pair={s:dict(build(n),pcm_body_timing_policy_version=2,pcm_body_host_budget_us=2000,
            pcm_service_timing_policy=service_timing_policy(True,body_periodic=True,body_host_us=2000),
            pcm_body_task_service_version=1,pcm_post_phase_version=1,pcm_r1_failures_audit=True,
            pcm_rx_entry_version=2,pcm_rx_task_dispatch_version=1,pcm_tx_flush_version=1,
            pcm_rx_admission_trace_version=1,pcm_source_flush_version=1,pcm_pre_tx_ingress_version=1,
            pcm_tx_native_frontier_version=1) for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False))
        self.assertEqual(periodic_body_profile(build(1))['native_frontier_version'],0)
        priority={s:dict(b,pcm_source_priority_version=1) for s,b in pair.items()}
        self.assertEqual(periodic_body_capture_profile(priority),(10000,320,False))
        control={s:dict(b,pcm_body_control_service_version=1) for s,b in priority.items()}
        self.assertEqual(periodic_body_capture_profile(control),(10000,320,False))
        readiness={s:dict(b,pcm_body_control_service_version=2) for s,b in priority.items()}
        self.assertEqual(periodic_body_capture_profile(readiness),(10000,320,False))
        bad=copy.deepcopy(readiness);bad[SERIALS[0]]['pcm_body_control_service_version']=3
        with self.assertRaises(ValueError):periodic_body_capture_profile(bad)
        for key,value in (('pcm_body_control_service_version',True),('pcm_body_control_service_version',0),
            ('pcm_body_control_service_version',2),('pcm_source_priority_version',0)):
            bad=copy.deepcopy(control);bad[SERIALS[0]][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_capture_profile(bad)
        for key,value in (('pcm_source_priority_version',True),('pcm_source_priority_version',0),
            ('pcm_source_priority_version',2),('pcm_tx_native_frontier_version',0)):
            bad=copy.deepcopy(priority);bad[SERIALS[0]][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_capture_profile(bad)
        for key,value in (('pcm_tx_native_frontier_version',True),('pcm_tx_native_frontier_version','1'),
            ('pcm_tx_native_frontier_version',2),('pcm_tx_native_frontier_version',0),
            ('pcm_pre_tx_ingress_version',0),('pcm_source_flush_version',0),('pcm_tx_block_start_version',1)):
            bad=copy.deepcopy(pair);bad[SERIALS[0]][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_capture_profile(bad)

    def test_body_admission_trace_is_typed_paired_and_requires_existing_service(self):
        from pcm_profile import rx_admission_policy,periodic_body_profile
        b=build(1);b.update(pcm_body_task_service_version=1,pcm_post_phase_version=1,pcm_r1_failures_audit=True,
            pcm_rx_entry_version=2,pcm_rx_task_dispatch_version=1,pcm_tx_flush_version=1,
            pcm_rx_admission_trace_version=1)
        self.assertEqual(periodic_body_profile(b)['rx_admission_trace_version'],1)
        pair={SERIALS[0]:dict(b,node=1,control_node=1),SERIALS[1]:dict(b,node=2,control_node=2)}
        periodic_body_capture_profile(pair)
        for key,value in [('pcm_rx_admission_trace_version',True),('pcm_body_task_service_version',0),
            ('pcm_post_phase_version',0),('pcm_secure_experiment',False),('pcm_sdu_bytes',640)]:
            with self.assertRaises(ValueError):periodic_body_profile(dict(b,**{key:value}))
        pair[SERIALS[1]]['pcm_rx_admission_trace_version']=0
        with self.assertRaises(ValueError):periodic_body_capture_profile(pair)

    def test_block_start_requires_exact_secure_B_envelope_profile_and_paired_selection(self):
        from pcm_profile import tx_block_start_policy
        pair={s:dict(build(n),pcm_tx_block_start_version=1,pcm_body_task_service_version=1,pcm_post_phase_version=1,
            pcm_r1_failures_audit=True,pcm_rx_entry_version=2,pcm_rx_task_dispatch_version=1,pcm_tx_flush_version=1)
            for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False));self.assertEqual(tx_block_start_policy({}),0)
        for key,value in (('pcm_tx_block_start_version',True),('pcm_tx_block_start_version',0),('pcm_tx_block_start_version',2),
                          ('pcm_body_task_service_version',0),('pcm_tx_envelope_version',0),('pcm_secure_experiment',False),
                          ('pcm_tx_unaligned_probe',True),('pcm_tx_storage_alignment',1)):
            bad=copy.deepcopy(pair);bad[SERIALS[0]][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_capture_profile(bad)
        with self.assertRaises(ValueError):campaign_profile(pair)

    def test_body_report4_requires_exact_pair_and_explicit_periodic_journal(self):
        pair={s:dict(build(n),pcm_retired_report_version=4) for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False))
        with self.assertRaises(ValueError):campaign_profile(pair)
        for key,value in (('pcm_retired_report_version',True),('pcm_retired_report_version',2),
            ('pcm_retired_report_version',3),('pcm_retired_report_version',5),('pcm_body_periodic_journal_version',0)):
            bad=copy.deepcopy(pair);bad[SERIALS[0]][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_capture_profile(bad)

    def test_task_service_is_exact_paired_secure_body_and_not_ordinary_acceptance(self):
        pair={s:dict(build(n),pcm_body_task_service_version=1,pcm_post_phase_version=1,
            pcm_r1_failures_audit=True,pcm_rx_entry_version=2,pcm_rx_task_dispatch_version=1,
            pcm_tx_flush_version=1) for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False))
        for key,value in (('pcm_body_task_service_version',True),('pcm_body_task_service_version',2),
            ('pcm_body_task_service_version',0),('pcm_rx_entry_version',0),('pcm_rx_task_dispatch_version',0),
            ('pcm_tx_flush_version',0),('pcm_post_phase_version',0),('pcm_secure_experiment',False)):
            bad=copy.deepcopy(pair);bad[SERIALS[0]][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_capture_profile(bad)
        with self.assertRaises(ValueError):campaign_profile(pair)

    def test_existing_identity_cache_is_secure_typed_and_pair_frozen(self):
        pair={s:dict(build(n),pcm_crypto_identity_cache_version=1) for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False))
        for field,value in [('pcm_crypto_identity_cache_version',True),('pcm_crypto_identity_cache_version',2),
                            ('pcm_crypto_identity_cache_version',0),('pcm_secure_experiment',False)]:
            bad=copy.deepcopy(pair);bad[SERIALS[0]][field]=value
            with self.assertRaises(ValueError):periodic_body_capture_profile(bad)
    def test_crypto_publication_version_is_frozen_and_pair_specific(self):
        pair={s:dict(build(n),native_crypto_publication_version=1) for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False))
        for value in (True,None,2,0):
            bad=copy.deepcopy(pair);bad[SERIALS[0]]['native_crypto_publication_version']=value
            with self.assertRaises(ValueError):periodic_body_capture_profile(bad)
    def test_post_phase_pair_reuses_source_failure_owners(self):
        pair={s:dict(build(n),pcm_post_phase_version=1,pcm_r1_failures_audit=True) for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False))
        for key,value in (('pcm_post_phase_version',True),('pcm_post_phase_version',2),('pcm_post_phase_version',0),('pcm_r1_failures_audit',False)):
            bad=copy.deepcopy(pair);bad[SERIALS[0]][key]=value
            with self.assertRaises(ValueError):periodic_body_capture_profile(bad)
    def test_explicit_body_entry_uses_same_pair_without_trace_or_restart(self):
        pair={s:dict(build(n),pcm_rx_entry_version=2) for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False))
        for b in pair.values():self.assertEqual(rx_entry_policy(b),2)
        bads=[('pcm_rx_entry_version',True),('pcm_rx_entry_version',1),('pcm_body_periodic_version',0),
              ('pcm_recovery_experiment',True),('pcm_receive_cache_ms',40),('pcm_duration_ms',3000)]
        for key,value in bads:
            other=copy.deepcopy(pair);other[SERIALS[0]][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_capture_profile(other)
        other=copy.deepcopy(pair);other[SERIALS[0]]['pcm_rx_entry_version']=0
        with self.assertRaises(ValueError):periodic_body_capture_profile(other)

    def test_explicit_pair_reuses_common_checks_without_relaxing_old_modes(self):
        b={s:build(n) for s,n in zip(SERIALS,(1,2))}
        self.assertEqual(periodic_body_capture_profile(b),(10000,320,False))
        for old in (campaign_profile,capture_profile,_campaign_profile_common):
            with self.assertRaises(ValueError):old(b)
        bads=[('node',True),('node',1),('pcm_body_periodic_journal_version',0),
            ('pcm_secure_experiment',False),('pcm_rx_identity_version',0),
            ('pcm_tx_storage_alignment',2),('pcm_tx_storage_alignment',True),
            ('service_channel_map_binding_version',0),('pcm_sdu_receipt_version',0),
            ('pcm_layout_capture_experiment',False),('pcm_body_transport_version',1),
            ('pcm_service_duration_version',1),('pcm_duration_ms',3000),
            ('pcm_receive_cache_ms',20),('pcm_rx_task_window_audit',False),
            ('pcm_radio_task_clock_audit',False),('pcm_playout_wake_version',0),
            ('pcm_wake_budget_audit',False),('pcm_recovery_experiment',True),
            ('pcm_service_timing_policy',dict(version=3))]
        for key,value in bads:
            other=copy.deepcopy(b);other[SERIALS[1]][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_capture_profile(other)
        for values in ({},dict(a=build(1),b=build(2)),{SERIALS[0]:build(1)}):
            with self.assertRaises(ValueError):periodic_body_capture_profile(values)

    def test_shared_static_journal_contract_has_exact_parent_retirement_gate(self):
        a=set(required_link_edges());b=set(required_link_edges(body_periodic=True))
        self.assertEqual(len(a),14);self.assertEqual(len(b),14)
        self.assertEqual(a-b,{('ws63_control_journal_flush','audio_service_session_report_ready')})
        self.assertEqual(b-a,{('ws63_control_journal_flush','audio_service_session_reports_ready')})
        for value in (None,1,'1'):
            with self.assertRaises(ValueError):required_link_edges(body_periodic=value)

    def invoke(self,root,paths,extra=()):
        import control_campaign as c
        args=['control_campaign','model-only','--node1-build',paths[0],'--node2-build',paths[1],
            '--periodic-body-capture',*extra]
        with patch.object(sys,'argv',args),patch.object(c,'ROOT',root),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            return c.main()

    def test_mode_conflicts_and_capture_duration_rejected_before_any_io(self):
        import control_campaign as c
        for extra in (['--body-transport-capture'],['--tx-pressure-capture'],
            ['--reset-server-after-stream-ms','100'],['--seconds','15']):
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp);paths,_=frozen(root)
                with patch.object(c,'Session') as device,self.assertRaises(SystemExit):self.invoke(root,paths,extra)
                device.assert_not_called();self.assertFalse((root/'artifacts').exists())

    def test_wrong_audit_identity_or_hash_blocks_device_entry(self):
        import control_campaign as c
        for invalid in ('wrong-key-set','one-false','bad-hash'):
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp);paths,_=frozen(root);p=Path(paths[1]);audit=p/'body-periodic-control-journal-link-audit.json'
                q=json.loads(audit.read_bytes())
                if invalid=='wrong-key-set':q['checks']={str(n):True for n in range(14)}
                else:q['checks'][next(iter(q['checks']))]=False
                audit.write_text(json.dumps(q));meta=json.loads((p/'manifest.json').read_bytes())
                if invalid!='bad-hash':meta['files'][audit.name]['sha256']=hashlib.sha256(audit.read_bytes()).hexdigest()
                (p/'manifest.json').write_text(json.dumps(meta))
                with patch.object(c,'Session') as device,self.assertRaises(SystemExit):self.invoke(root,paths)
                device.assert_not_called();self.assertFalse((root/'artifacts').exists())

    def test_actual_metadata_copy_and_tool_freeze_stop_at_mock_io_boundary(self):
        import control_campaign as c
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);paths,_=frozen(root)
            with patch.object(c,'Session',side_effect=RuntimeError('MODEL stops before any device')) as device,patch.object(c,'analyze',return_value={'pass':False}):
                self.assertEqual(self.invoke(root,paths),1)
            device.assert_called_once();out=root/'artifacts/ws63-audio/model-only';q=json.loads((out/'campaign.json').read_bytes())
            self.assertEqual(q['periodic_body_capture_version'],1);self.assertEqual(q['body_transport_capture_version'],0)
            self.assertEqual(periodic_body_capture_profile(q['expected_boards']),(10000,320,False))
            self.assertEqual(q['termination_reason'],'exception');self.assertFalse(q['reset_commands'])
            self.assertGreater(len(q['periodic_observer_tools']),30)
            for n,sha in q['periodic_observer_tools'].items():self.assertEqual(hashlib.sha256((out/n).read_bytes()).hexdigest(),sha)

    def test_pair_scope_is_not_inferred_and_bad_builds_never_turn_green(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);_,expected=frozen(root);q=dict(expected_boards=expected,reset_boundary_version=1)
            for version in (None,0,True,'1',2):
                q['periodic_body_capture_version']=version;(root/'campaign.json').write_text(json.dumps(q))
                with self.assertRaises(ValueError):periodic_body_capture(root)
            q['periodic_body_capture_version']=1;q['expected_boards'][SERIALS[0]]['build_manifest_sha256']='0'*64
            (root/'campaign.json').write_text(json.dumps(q));r=periodic_body_capture(root)
            self.assertFalse(r['periodic_chain_observed']);self.assertFalse(r['pass']);self.assertFalse(r['full_acceptance'])
            self.assertIn('frozen build',r['boards'][SERIALS[0]]['error'])

    def test_new_dispatch_never_uses_fifo_or_ordinary_acceptance(self):
        import analyze_control as c
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'campaign.json').write_text(json.dumps(dict(periodic_body_capture_version=1)))
            result=dict(periodic_chain_observed=True,full_acceptance=False,**{'pass':False})
            with patch('service_timing_evidence.periodic_body_capture',return_value=result) as observer:
                self.assertEqual(c.analyze(root,write_result=False),result)
            observer.assert_called_once_with(root);self.assertFalse((root/'control-result.json').exists())


    def paired_fixture(self,root):
        _,expected=frozen(root)
        q=dict(periodic_body_capture_version=1,reset_boundary_version=1,expected_boards=expected,
            reset_offsets={},reset_boundaries={},reset_events=[])
        for serial,node in zip(SERIALS,(1,2)):
            q['reset_offsets'][serial]=0;q['reset_boundaries'][serial]=dict(version=1,offset=0,
                uart_offsets={serial:0},held_observed_s=0.5,quiet_observed_s=0.2)
            q['reset_events'].append(dict(serial=serial,exit=0))
            (root/(serial+'.reset.log')).write_bytes(b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n')
            # Deliberately opposite application-node/native-role mapping.
            raw=(f'[AUDIOPCM] BOOT model-only node={node}\n[AUDIOCTRL] BOOT ws63-audio-control-node-{node} model-only=1\n'
                f'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=1 epoch=1 role={2-node} handle=3 associated=3 tx=1 rx=1 observed_generation=1 status=32768 irq=0 wire={"ab"*56} map={"ff"*10}\n').encode()
            (root/(serial+'.uart.bin')).write_bytes(raw)
        (root/'campaign.json').write_text(json.dumps(q));return q

    def component_boundaries(self,stack,*,bad_map=False,bad_head=False,bad_owner=False,duplicate=False,bad_epoch=False):
        from contextlib import ExitStack
        self.assertIsInstance(stack,ExitStack)
        def layout(data,node):
            rows=[dict(kind=k,generation=1,epoch=7 if k else 1,handle=3,length=323,raw=327,counter=5,bytes_hex=(b'\0\x0a\0'+_pattern(node if k==0 else 3-node,0)).hex()) for k in (0,1)]
            if bad_head:rows[0]['bytes_hex']='02'+rows[0]['bytes_hex'][2:]
            if duplicate:rows.append(dict(rows[0]))
            return dict(complete=True,records=rows)
        def envelope(data,node,g):
            return dict(observation_pass=True,owner=dict(generation=1,source_generation=2 if bad_owner else 1,
                epoch=8 if bad_epoch else 7,counter=5,role=2-node,handle=3,length=323))
        # Only the pair glue is modeled here. Real timing/map/envelope parsers
        # keep their own existing suites; this never claims an integrated RF log.
        stack.enter_context(patch('service_timing_evidence.periodic_body_observation',side_effect=lambda data,b,p,g,e,r:
            dict(observation_pass=True,wire=data.split(b'wire=')[1].split()[0].decode(),node=b['control_node'],role=r)))
        stack.enter_context(patch('body_transport_evidence.formal_observation',return_value=dict(observation_pass=True)))
        stack.enter_context(patch('channel_map_evidence.board',return_value=dict(observation_complete=True)))
        stack.enter_context(patch('channel_map_evidence.pair',return_value=dict(observation_pass=not bad_map,initial_plan_map_match=not bad_map)))
        stack.enter_context(patch('pcm_session_evidence.native_layout_observation',side_effect=layout))
        stack.enter_context(patch('pcm_session_evidence.native_tx_envelope_observation',side_effect=envelope))
        stack.enter_context(patch('pcm_session_evidence.native_rx_envelope_observation',side_effect=envelope))
        stack.enter_context(patch('secure_pcm_evidence.child_install_observation',return_value=dict(observation_pass=True)))

    def test_pair_glue_keeps_real_reset_build_decode_and_independent_node_role_scopes(self):
        from contextlib import ExitStack
        with tempfile.TemporaryDirectory() as temp,ExitStack() as stack:
            root=Path(temp);self.paired_fixture(root);self.component_boundaries(stack)
            r=periodic_body_capture(root);self.assertTrue(r['periodic_chain_observed'],r)
            self.assertEqual([b['role'] for b in r['boards'].values()],[1,0])
            self.assertTrue(all(d['same_first_packet_witness'] for d in r['directions']))
            for key in ('pass','full_acceptance','header_owner_proven','standard_RF_proven','installed_image_proven',
                'per_frame_consumption_correlated','calibrated_E2E_proven'):self.assertFalse(r[key])

    def test_pair_glue_preserves_missing_boot_original_failure_map_body_owner_and_duplicate_failures(self):
        from contextlib import ExitStack
        for bad in ('bad_map','bad_head','bad_owner','bad_epoch','duplicate','boot','failure','source-change'):
            with self.subTest(bad=bad),tempfile.TemporaryDirectory() as temp,ExitStack() as stack:
                root=Path(temp);self.paired_fixture(root)
                self.component_boundaries(stack,**{bad:True} if bad in ('bad_map','bad_head','bad_owner','duplicate','bad_epoch') else {})
                uart=root/(SERIALS[0]+'.uart.bin')
                if bad=='boot':uart.write_bytes(uart.read_bytes()*2)
                if bad=='failure':uart.write_bytes(uart.read_bytes()+b'[AUDIOCTRL] FAIL original kept\n')
                if bad=='source-change':(root/'1/ws63-audio-sign.bin').write_bytes(b'changed after freezing')
                r=periodic_body_capture(root);self.assertFalse(r['periodic_chain_observed']);self.assertFalse(r['pass'])

    def test_prehost_failure_keeps_original_reset_selection_and_uart_sha(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);self.paired_fixture(root)
            for serial in SERIALS:
                uart=root/(serial+'.uart.bin');lines=uart.read_bytes().splitlines(keepends=True)
                uart.write_bytes(b''.join(line for line in lines if b'SERVICE_CHANNEL_READY' not in line)+b'[AUDIOCTRL] FAIL prehost original kept\n')
            r=periodic_body_capture(root);self.assertFalse(r['periodic_chain_observed'])
            for serial,b in r['boards'].items():
                self.assertIn('READY',b['error']);self.assertTrue(b['selection']['has_failure_or_exception'])
                self.assertEqual(b['selection']['uart_sha256'],hashlib.sha256((root/(serial+'.uart.bin')).read_bytes()).hexdigest())

    def test_original_READY_predicate_keeps_wire_map_and_zero_map_checks(self):
        from contextlib import ExitStack
        for changed in ('wire','map','zero'):
            with self.subTest(changed=changed),tempfile.TemporaryDirectory() as temp,ExitStack() as stack:
                root=Path(temp);self.paired_fixture(root);self.component_boundaries(stack)
                if changed=='zero':
                    for serial in SERIALS:
                        f=root/(serial+'.uart.bin');f.write_bytes(f.read_bytes().replace(b'map='+b'ff'*10,b'map='+b'00'*10))
                else:
                    f=root/(SERIALS[0]+'.uart.bin');token=b'wire='+b'ab'*56 if changed=='wire' else b'map='+b'ff'*10
                    f.write_bytes(f.read_bytes().replace(token,b'wire='+b'ac'*56 if changed=='wire' else b'map='+b'fe'*10))
                r=periodic_body_capture(root);self.assertFalse(r['configured_channel_pair_matches']);self.assertFalse(r['pass'])
                if changed=='wire':self.assertFalse(r['periodic_chain_observed'])


if __name__=='__main__':unittest.main()
