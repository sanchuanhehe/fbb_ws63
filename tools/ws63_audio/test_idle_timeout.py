import unittest
from relay_source_evidence import idle_observation
from pcm_profile import periodic_body_profile,periodic_body_capture_profile

ROW=b'[AUDIOPCM] HOST_IDLE_TIMEOUT version=1 parent=9 read=0 checks=7 skipped=2 state=1 dirty=1 lease=2 clock=1 offers=2 invalid=0 saturated=0 hint=0 timeouts=10 scope=boot-fallback-only irq=0\r\n'
class IdleTimeoutEvidence(unittest.TestCase):
    def test_actual_component_composition_guard_keeps_every_dependency(self):
        import os,subprocess,tempfile
        from pathlib import Path
        source=Path(__file__).resolve().parents[2]/'src/application/ws63/ws63_audio/component.cmake'
        text=source.read_text();code=text[text.index('# Isolated RAM-only cancel source diagnostic'):]
        good={k:'1' for k in ('WS63_AUDIO_NATIVE_CANCEL_SOURCE','WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK',
            'WS63_AUDIO_PCM_PREPARED_TX_FIRST','WS63_AUDIO_PCM_SOURCE_SLACK',
            'WS63_AUDIO_PCM_IDLE_TIMEOUT','WS63_AUDIO_PCM_IDLE_CANCEL_OBSERVATION',
            'WS63_AUDIO_PCM_NORMAL_STOP','WS63_AUDIO_NATIVE_EVENT_SOURCE','WS63_AUDIO_PCM_TX_IRQ_COST',
            'WS63_AUDIO_PCM_RELAY_SOURCE','WS63_AUDIO_PCM_POST_PHASES')}
        clean={k:v for k,v in os.environ.items() if not k.startswith('WS63_AUDIO_')}
        with tempfile.TemporaryDirectory() as tmp:
            script=Path(tmp)/'guard.cmake';script.write_text('set(SOURCES "")\n'+code)
            for missing in (None,*[k for k in good if k!='WS63_AUDIO_NATIVE_CANCEL_SOURCE' and k!='WS63_AUDIO_PCM_IDLE_TIMEOUT']):
                env=dict(clean,**good)
                if missing:env[missing]='0'
                p=subprocess.run(['cmake','-P',str(script)],env=env,capture_output=True,text=True)
                self.assertEqual(p.returncode==0,missing is None,(missing,p.stderr))
            old=dict(clean,WS63_AUDIO_NATIVE_CANCEL_SOURCE='1',WS63_AUDIO_PCM_RX_CONTROLLER_CLOCK='1',
                WS63_AUDIO_PCM_PREPARED_TX_FIRST='1',WS63_AUDIO_PCM_SOURCE_SLACK='1')
            self.assertEqual(subprocess.run(['cmake','-P',str(script)],env=old,capture_output=True).returncode,0)

    @staticmethod
    def cancel_build(node=1):
        from test_cancel_source import source_build
        return dict(source_build(node),pcm_idle_timeout_version=1,pcm_idle_cancel_observation_version=1,
            pcm_normal_stop_version=1,pcm_stop_cancel_version=0,pcm_fault_live_version=1,
            native_event_source_version=1,native_event_anomaly_version=1,pcm_source_release_version=2,pcm_source_arm_version=1,
            pcm_fault_source_version=1,pcm_fault_stream_version=1,pcm_body_host_history_version=1,pcm_rx_admission_trace_version=1)

    def test_cancel_observation_composition_is_explicit_and_paired(self):
        from pcm_profile import idle_cancel_observation_policy
        a,b=self.cancel_build(1),self.cancel_build(2)
        self.assertEqual(idle_cancel_observation_policy(a),1)
        self.assertEqual(periodic_body_profile(a)['idle_timeout_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for change in (dict(pcm_idle_cancel_observation_version=0),dict(pcm_idle_cancel_observation_version=True),
                       dict(pcm_normal_stop_version=0),dict(native_event_source_version=0),
                       dict(pcm_source_release_version=1),dict(pcm_source_arm_version=0),
                       dict(native_cancel_trace_version=0),dict(pcm_rx_last_good_version=1)):
            with self.subTest(change=change),self.assertRaises(ValueError):periodic_body_profile(dict(a,**change))
        with self.assertRaises(ValueError):
            periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_idle_timeout_version=0,pcm_idle_cancel_observation_version=0)})
        with self.assertRaises(ValueError):idle_cancel_observation_policy(dict(a,native_cancel_source_version=0))

    def test_current_idle_cancel_CLI_reaches_unchanged_build_checks(self):
        import build_audio,sys,tempfile,json,contextlib,io
        from pathlib import Path
        from unittest.mock import patch
        args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        argv=['--control-node','1',*[a for a in args if a!='--pcm-stop-cancel'],
            '--pcm-normal-stop','--pcm-source-slack','--native-cancel-source','--pcm-fault-live',
            '--native-event-source','--pcm-idle-timeout']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate',*argv]):
            with self.assertRaises(Reached):build_audio.main()
        for removed in ('--pcm-normal-stop','--native-event-source','--pcm-tx-irq-cost'):
            with patch.object(sys,'argv',['build','bad',*[a for a in argv if a!=removed]]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()

    def test_real_capture_copies_exact_declared_composition_before_device_open(self):
        import control_campaign as c
        from test_periodic_body_capture import frozen
        import contextlib,io,json,sys,tempfile
        from pathlib import Path
        from unittest.mock import patch
        for missing in (None,'pcm_idle_cancel_observation_version','pcm_source_arm_version'):
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);paths,_=frozen(root)
                for node,path in enumerate(paths,1):
                    p=Path(path)/'manifest.json';m=json.loads(p.read_text());m.update(self.cancel_build(node),control_node=node)
                    if missing:m.pop(missing,None)
                    p.write_text(json.dumps(m))
                argv=['campaign','model-only','--node1-build',paths[0],'--node2-build',paths[1],
                      '--periodic-body-capture','--seconds','40']
                with patch.object(c,'ROOT',root),patch.object(sys,'argv',argv),\
                     patch.object(c,'Session',side_effect=RuntimeError('MODEL: no device IO')) as session,\
                     patch.object(c,'analyze',return_value={'pass':False}),\
                     contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    if missing:
                        with self.assertRaises(SystemExit):c.main()
                        session.assert_not_called()
                    else:
                        self.assertEqual(c.main(),1);session.assert_called_once()
                        m=json.loads((root/'artifacts/ws63-audio/model-only/campaign.json').read_text())
                        for v in m['expected_boards'].values():
                            self.assertEqual([v[k] for k in ('pcm_idle_cancel_observation_version','pcm_source_release_version','pcm_source_arm_version')],[1,2,1])

    def test_closed_guard_is_not_media_success(self):
        r=idle_observation(ROW,9,1);self.assertTrue(r['observation_pass']);self.assertTrue(r['exercised']);self.assertFalse(r['full_acceptance'])
    def test_unexercised_is_explicit(self):
        r=idle_observation(ROW.replace(b'skipped=2',b'skipped=0').replace(b'checks=7',b'checks=5'),9,1)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['exercised'])
    def test_missing_duplicate_owner_or_corrupt_ledger(self):
        for d in (b'',ROW+ROW,ROW.replace(b'parent=9',b'parent=8'),ROW.replace(b'checks=7',b'checks=6'),ROW.replace(b'timeouts=10',b'timeouts=6'),ROW.replace(b'saturated=0',b'saturated=1'),ROW.replace(b'hint=0',b'hint=1'),ROW.replace(b'offers=2',b'offers=0'),ROW.replace(b'invalid=0',b'invalid=1'),ROW.replace(b'irq=0',b'irq=1')):
            with self.subTest(d=d):self.assertFalse(idle_observation(d,9,1)['observation_pass'])
    def test_typed_metadata_and_legacy_absence(self):
        for v in (True,'1',3,None):
            with self.assertRaises(ValueError):idle_observation(ROW,9,v)
        self.assertTrue(idle_observation(b'',9,0)['observation_pass']);self.assertFalse(idle_observation(ROW,9,0)['observation_pass'])
        paired=ROW.replace(b'version=1',b'version=2')
        self.assertTrue(idle_observation(paired,9,2)['observation_pass'])
        self.assertFalse(idle_observation(ROW,9,2)['observation_pass'])
        self.assertFalse(idle_observation(paired,9,1)['observation_pass'])

    def test_paired_profile_requires_current_source_and_rx_owners(self):
        from test_rx_wake_drain import build
        def candidate(node):
            return dict(build(node),pcm_idle_timeout_version=2,pcm_rx_wake_drain_version=4,
                        pcm_source_timer_version=3,pcm_source_prepare_version=1,pcm_source_owner_version=1,
                        pcm_source_slot_version=1,pcm_source_accounting_version=1,
                        pcm_rx_after_llcp_version=1,pcm_host_source_early_version=1,pcm_source_after_llcp_version=1)
        first,second=candidate(1),candidate(2)
        self.assertEqual(periodic_body_profile(first)['idle_timeout_version'],2)
        periodic_body_capture_profile({'23121301':first,'23121305':second})
        for key,value in (('pcm_rx_wake_drain_version',3),('pcm_source_timer_version',1),
                          ('pcm_source_owner_version',0),('pcm_source_after_llcp_version',0)):
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_profile(first|{key:value})
        with self.assertRaises(ValueError):
            periodic_body_capture_profile({'23121301':first,'23121305':second|{'pcm_idle_timeout_version':0}})
    def test_profile_requires_explicit_paired_supported_owner(self):
        from test_rx_controller_clock import candidate
        b=dict(candidate(1),pcm_prepared_tx_first_version=1,pcm_idle_timeout_version=1)
        p=periodic_body_profile(b);self.assertEqual(p['idle_timeout_version'],1)
        periodic_body_capture_profile({'23121301':b,'23121305':dict(candidate(2),pcm_prepared_tx_first_version=1,pcm_idle_timeout_version=1)})
        for key,value in (('pcm_idle_timeout_version',True),('pcm_idle_timeout_version',2),('pcm_prepared_tx_first_version',0),('pcm_defer_source_arm_version',1)):
            bad=dict(b);bad[key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_profile(bad)
        bad=dict(b);bad['pcm_idle_timeout_version']=0
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(b,node=1),'23121305':dict(bad,node=2)})
    def test_CLI_is_explicit_and_rejects_mixed_policies(self):
        import build_audio,sys,tempfile,json,contextlib,io
        from pathlib import Path
        from unittest.mock import patch
        args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node','1',*args,'--pcm-idle-timeout']):
            with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-idle-timeout'],[v for v in args if v!='--pcm-prepared-tx-first']+['--pcm-idle-timeout'],[*args,'--pcm-idle-timeout','--pcm-defer-source-arm']):
            with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
    def test_linked_guard_rejects_missing_edges_and_active_hardware_work(self):
        from relay_source_evidence import idle_linked
        from unittest.mock import patch
        names=('audio_task','ws63_native_work_kick_timeout','ws63_native_deadline_future','audio_pcm_endpoint_rearm_after_flush','audio_service_session_pcm_idle_eligible','ws63_native_work_idle_offer','idle_timeout_report','ws63_native_work_idle_read')
        call=lambda n:[(0,'jal','ra,100 <'+n+'>')]
        code={n:[] for n in names}
        code[names[0]]=call(names[1]);code[names[1]]=call(names[2])+call('audio_ws63_relay_idle_ready')+call('ws63_native_work_kick')
        code[names[3]]=call(names[4])+call(names[5])+call('arm_stream_deadline');code[names[6]]=call(names[7])
        selected=lambda layout,asm,wanted:{n:dict(name=n,instructions=code[n]) for n in wanted}
        with patch('kernel_context_evidence.image_layout',return_value=dict(functions=[dict(name=n) for n in names])),patch('kernel_context_evidence.selected_functions',side_effect=selected):
            self.assertTrue(all(idle_linked('',None)['checks'].values()))
            for bad in ('uapi_timer_stop','osal_printk','fsm_event_func_external'):
                code[names[2]]=call(bad)
                with self.assertRaises(ValueError):idle_linked('',None)
            code[names[2]]=[];code[names[1]]=call(names[2])
            with self.assertRaises(ValueError):idle_linked('',None)
if __name__=='__main__':unittest.main()
