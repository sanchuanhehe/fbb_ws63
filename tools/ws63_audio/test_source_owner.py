import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from relay_source_evidence import owner_observation


def row(tag,**values):
    return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\n').encode()


def fixture():
    windows=[dict(index=i,parent=7,generation=i+2) for i in range(2)]
    data=row('SOURCE_OWNER_POLICY',version=1,mode='serialized-relay',scratch='existing-endpoint',
        public_copy=1,lease='monotonic',native_retirement='separate',irq=0)
    for i in range(2):
        data+=row('SOURCE_OWNER_CYCLE',version=1,index=i,parent=7,generation=i+2,result=0,lease=i+1,
            active=0,busy=0,next=301,attempts=300,generated=300,accepted=299,rejected=1,skipped=1,
            scope='source-owner-not-native-retirement',irq=0)
        data+=row('CYCLE',index=i,generation=i+2,submitted=299*(i+1),rejected=i+1,skipped=i+1,irq=0)
        data+=row('CYCLE_SOURCE',index=i,generation=i+2,generated=300,last_index=300,irq=0)
    return data,windows


class SourceOwner(unittest.TestCase):
    def test_capture_projection_preserves_owner_and_slot_together(self):
        from pcm_profile import coordinator_revisions,periodic_body_capture_profile
        from test_normal_stop import selected
        builds={str(n):dict(selected(n),pcm_source_owner_version=1,
            pcm_source_slot_version=1,pcm_source_accounting_version=1,pcm_body_psk4m_version=1,
            pcm_psk4m_experiment=True) for n in (1,2)}
        projected=[]
        for b in builds.values():
            # Actual capture CLI copies these typed fields through this helper.
            base={k:v for k,v in b.items() if k not in
                ('pcm_source_owner_version','pcm_source_slot_version','pcm_source_accounting_version')}
            p=dict(base,**coordinator_revisions(b))
            self.assertEqual(p['pcm_source_owner_version'],1)
            self.assertEqual(p['pcm_source_slot_version'],1)
            self.assertEqual(p['pcm_source_accounting_version'],1)
            projected.append(p)
        periodic_body_capture_profile(dict(zip(('23121301','23121305'),projected)))
        for field in ('pcm_source_owner_version','pcm_source_slot_version','pcm_source_accounting_version'):
            for value in (True,None,2,'1'):
                bad=dict(projected[1],**{field:value})
                with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                    periodic_body_capture_profile({'23121301':projected[0],'23121305':bad})

    def test_public_link_audit_requires_explicit_typed_source_slot(self):
        from build_audio import audit_pcm_session_link
        for selection,owner in ((True,False),(1,True),('1',True),(None,True)):
            with self.subTest(selection=selection),self.assertRaises(ValueError):
                audit_pcm_session_link('',source_owner=owner,source_slot=selection)

    def test_source_slot_readback_keeps_serial_separate_from_live_borrow(self):
        from periodic_native_snapshot import source_slot_observation
        data=dict(source_owner_id=1,source_slot_serial=1,source_slot_borrows=0)
        self.assertTrue(source_slot_observation(data)['quiet'])
        for change in (dict(source_slot_borrows=1),dict(source_slot_borrows=True),
                       dict(source_slot_serial=0),dict(source_owner_id=2,source_slot_serial=2)):
            self.assertFalse(source_slot_observation(dict(data,**change))['quiet'])
        self.assertFalse(source_slot_observation({})['quiet'])
        self.assertTrue(source_slot_observation({k:0 for k in data})['quiet'])

    def test_source_relay_readback_requires_gate_and_both_custody_edges_quiet(self):
        from periodic_native_snapshot import source_relay_observation
        empty=dict(source_relay_lease=0,source_relay_running=0,source_relay_accounted=0)
        self.assertTrue(source_relay_observation(empty)['quiet'])
        for key in empty:
            self.assertFalse(source_relay_observation(dict(empty,**{key:1}))['quiet'])
            self.assertFalse(source_relay_observation(dict(empty,**{key:False}))['quiet'])
            self.assertFalse(source_relay_observation({k:v for k,v in empty.items() if k!=key})['quiet'])

    def test_source_constructor_is_single_and_explicit(self):
        from relay_source_evidence import source_copy_target
        def call(name,at=0x100):return (at,'jal',f'ra,200 <{name}>')
        for name in ('audio_submit_before','audio_submit_source_before'):
            self.assertEqual(source_copy_target([call(name)]),name)
        self.assertIsNone(source_copy_target([]))
        self.assertIsNone(source_copy_target([call('audio_submit_before'),call('audio_submit_source_before',0x104)]))
        self.assertIsNone(source_copy_target([call('audio_submit_source_before'),call('audio_submit_source_before',0x104)]))
        self.assertIsNone(source_copy_target([call('ws63_native_tx_submit')]))

    def test_actual_build_admission_before_artifact_creation(self):
        import build_audio
        args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        flags=['--control-node','1',*[v for v in args if v!='--pcm-stop-cancel'],
            '--pcm-normal-stop','--pcm-source-owner']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as d,patch.object(build_audio,'ROOT',Path(d)),patch.object(
                build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate',*flags]):
            with self.assertRaises(Reached):build_audio.main()
        for bad in ([v for v in flags if v!='--pcm-normal-stop'],flags+['--pcm-gpio-trace'],
                flags+['--pcm-relay-ready-priority'],flags+['--pcm-idle-timeout']):
            with tempfile.TemporaryDirectory() as d,patch.object(build_audio,'ROOT',Path(d)),patch.object(
                    sys,'argv',['build','rejected',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
                self.assertFalse((Path(d)/'artifacts').exists())

    def test_exact_runtime_policy_and_pair(self):
        from relay_source_evidence import owner_policy
        from test_normal_stop import selected
        from pcm_profile import periodic_body_capture_profile
        a=dict(selected(1),pcm_source_owner_version=1,pcm_body_psk4m_version=1)
        self.assertEqual(owner_policy(a),1);self.assertEqual(owner_policy(selected()),0)
        self.assertEqual(owner_policy(dict(a,pcm_source_slot_version=1)),1)
        for value in (True,2,None):
            with self.assertRaises(ValueError):owner_policy(dict(a,pcm_source_slot_version=value))
        with self.assertRaises(ValueError):owner_policy(dict(selected(),pcm_source_slot_version=1))
        for field,value in (('pcm_source_owner_version',True),('pcm_source_owner_version',2),
                ('pcm_body_psk4m_version',True),('pcm_normal_stop_version',0),('pcm_relay_ready_priority_version',1),
                ('pcm_idle_timeout_version',1),('pcm_publish_atomic_version',1)):
            with self.subTest(field=field),self.assertRaises(ValueError):owner_policy(dict(a,**{field:value}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':selected(2)})
        peer=dict(selected(2),pcm_source_owner_version=1,pcm_body_psk4m_version=1)
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,pcm_source_slot_version=1),'23121305':peer})

    def test_elevated_relay_requires_typed_scratch_preparation(self):
        from pcm_profile import coordinator_revisions
        from relay_source_evidence import owner_policy
        from test_normal_stop import selected
        build=dict(selected(1),pcm_source_owner_version=1,pcm_source_slot_version=1,
            pcm_source_accounting_version=1,pcm_body_psk4m_version=1,
            pcm_source_timer_version=3,pcm_source_prepare_version=1,pcm_relay_ready_priority_version=1)
        self.assertEqual(owner_policy(build),1)
        self.assertEqual(coordinator_revisions(build)['pcm_source_prepare_version'],1)
        for field,value in (('pcm_source_prepare_version',0),('pcm_source_prepare_version',True),
                ('pcm_source_timer_version',1),('pcm_source_accounting_version',0),
                ('pcm_source_owner_version',0),('pcm_host_continuation_version',1)):
            with self.subTest(field=field),self.assertRaises(ValueError):
                owner_policy(dict(build,**{field:value}))

    def test_host_claim_preserves_actual_host_entry_and_prepare_end(self):
        from relay_source_evidence import producer_clocks,source_service_us
        job=dict(due_us=100,generated_us=160,host_enter_us=125,host_exit_us=300)
        relay=dict(producer_enter_us=135,producer_exit_us=160,host_claim_us=200)
        recorded=producer_clocks(job,relay)
        self.assertEqual(recorded['host_enter_us'],125)
        self.assertEqual(recorded['producer_exit_us'],160)
        self.assertEqual(source_service_us(recorded),200)
        for invalid in (dict(relay,host_claim_us=124),dict(relay,host_claim_us=301),
                        dict(relay,producer_exit_us=161),dict(relay,host_claim_us=True),
                        dict(relay,host_claim_us=0)):
            with self.assertRaises(ValueError):producer_clocks(job,invalid)

    def test_typed_complete_accounting_not_delivery(self):
        data,windows=fixture();result=owner_observation(data,windows,1)
        self.assertTrue(result['observation_pass']);self.assertFalse(result['full_acceptance'])
        self.assertFalse(owner_observation(data,windows,0)['observation_pass'])
        self.assertTrue(owner_observation(b'',[],0)['observation_pass'])
        for version in (True,False,2,'1',None):
            with self.subTest(version=version),self.assertRaises(ValueError):owner_observation(data,windows,version)

    def test_Host_accounting_is_typed_declared_and_not_silent_legacy(self):
        from relay_source_evidence import owner_policy
        from pcm_profile import periodic_body_capture_profile
        from test_normal_stop import selected
        a=dict(selected(1),pcm_source_owner_version=1,pcm_source_slot_version=1,
            pcm_source_accounting_version=1,pcm_body_psk4m_version=1)
        self.assertEqual(owner_policy(a),1)
        for value in (True,None,2,'1'):
            with self.subTest(value=value),self.assertRaises(ValueError):
                owner_policy(dict(a,pcm_source_accounting_version=value))
        with self.assertRaises(ValueError):owner_policy(dict(a,pcm_source_slot_version=0))
        peer=dict(a,node=2,pcm_source_accounting_version=0)
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':peer})
        data,windows=fixture()
        marker=row('SOURCE_ACCOUNT_POLICY',version=1,mode='owning-host',note='existing-work',
            snapshots='host-after-source-return',irq=0)
        self.assertTrue(owner_observation(data+marker,windows,1,1)['observation_pass'])
        self.assertFalse(owner_observation(data,windows,1,1)['observation_pass'])
        self.assertFalse(owner_observation(data+marker,windows,1,0)['observation_pass'])
        self.assertFalse(owner_observation(data+marker+marker,windows,1,1)['observation_pass'])
        self.assertFalse(owner_observation(data+marker.replace(b'owning-host',b'producer'),windows,1,1)['observation_pass'])
        with self.assertRaises(ValueError):owner_observation(data,windows,0,1)

    def test_pending_source_note_prevents_quiet(self):
        from periodic_native_snapshot import source_account_observation
        v=dict(source_account_pending=0,source_account_owner=1,source_account_parent=7,source_account_generation=2)
        self.assertTrue(source_account_observation(v)['quiet'])
        self.assertFalse(source_account_observation(dict(v,source_account_pending=1))['quiet'])
        for key in v:
            for value in (True,-1,None,2**32):
                with self.subTest(key=key,value=value):
                    self.assertFalse(source_account_observation(dict(v,**{key:value}))['quiet'])
        self.assertFalse(source_account_observation({})['quiet'])

    def test_Host_account_link_audit_selects_its_actual_functions(self):
        from relay_source_evidence import linked
        def call(name,at=0x100):return (at,'jal','ra,200 <'+name+'>')
        code={
            'audio_task':[call('ws63_native_work_set_producer')],
            'ws63_native_work_kick':[(0x100,'jalr','a5'),call('fsm_event_func_external',0x104)],
            'audio_pcm_endpoint_produce':[call('ws63_native_work_producer_owned'),
                call('ws63_native_work_producer_reasons'),call('audio_pcm_source_poll_observed')],
            'audio_pcm_endpoint_poll_priority':[call('ws63_native_work_source_external')],
            'ws63_native_work_source_external':[],
            'execute':[call('source_host_enter'),(0x102,'jalr','a5'),call('source_host_leave',0x104)],
            'source_host_leave':[call('source_flush_finish')],
            'source_flush_finish':[],
            'source_job_report':[call('ws63_native_work_source_partial_read')],
            'audio_pcm_source_poll_observed':[call('audio_submit_source_before')],
            'source_owner_account':[],
            'owner_context':[call('source_owner_account')],
            'source_run_closed':[call('source_owner_account')],
        }
        def select(layout,assembly,names):
            return {n:dict(name=n,address=0x100,size=32,instructions=code[n]) for n in names}
        with patch('kernel_context_evidence.image_layout',return_value={}),patch('kernel_context_evidence.selected_functions',side_effect=select):
            self.assertTrue(all(linked('',Path('/unused'),True)['checks'].values()))
            code['source_owner_account']=[call('audio_pcm_source_poll_observed')]
            with self.assertRaises(ValueError):linked('',Path('/unused'),True)

    def test_no_reset_active_or_incomplete_owner(self):
        data,windows=fixture()
        for old,new in ((b'lease=2',b'lease=1'),(b'busy=0',b'busy=1'),(b'active=0',b'active=1'),
                (b'accepted=299',b'accepted=300'),(b'next=301',b'next=300'),
                (b'parent=7',b'parent=8'),(b'generated=300',b'generated=299'),
                (b'native_retirement=separate',b'native_retirement=success'),
                (b'mode=serialized-relay',b'mode=concurrent')):
            with self.subTest(old=old):self.assertFalse(owner_observation(data.replace(old,new,1),windows,1)['observation_pass'])
        self.assertFalse(owner_observation(data,windows[:1],1)['observation_pass'])
        self.assertFalse(owner_observation(data+row('SOURCE_OWNER_POLICY',version=1),windows,1)['observation_pass'])
        self.assertFalse(owner_observation(data.replace(b'lease=2',b'lease=no'),windows,1)['observation_pass'])


if __name__=='__main__':unittest.main()
