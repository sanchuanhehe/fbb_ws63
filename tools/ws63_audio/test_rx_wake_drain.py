"""Offline RX wake ledger/admission tests, never accesses a device."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from rx_wake_drain_evidence import (after_llcp_observation,after_llcp_policy,observation,policy,
                                    channel_tail_observation,channel_tail_policy,
                                    source_after_llcp_observation,source_after_llcp_policy)
from pcm_profile import coordinator_revisions,periodic_body_profile,periodic_body_capture_profile

ROW=b'[AUDIOPCM] WORK_RX_DRAIN version=1 parent=9 read=0 checks=7 cleared=3 preserved=2 empty_wakes=1 rejected=0 mask=8 saturated=0 scope=boot-native-FIFO-empty-not-SDU-count irq=0\r\n'


def build(node=1):
    from test_idle_timeout import IdleTimeoutEvidence
    b=IdleTimeoutEvidence.cancel_build(node)
    b.update(pcm_idle_timeout_version=0,pcm_idle_cancel_observation_version=0,pcm_rx_wake_drain_version=1)
    return b


class RXWakeDrain(unittest.TestCase):
    def test_channel_tail_preserves_build_selection_and_counts_attempts(self):
        selected=dict(build(),pcm_rx_after_llcp_version=1,pcm_source_timer_version=3,
                      pcm_host_source_early_version=1,pcm_source_after_llcp_version=1,
                      pcm_channel_tail_rx_version=1)
        # control_campaign carries this field explicitly before the revisions.
        projected=coordinator_revisions(selected)|{'pcm_rx_wake_drain_version':1}
        self.assertEqual(channel_tail_policy(projected),1)
        self.assertEqual(periodic_body_profile(selected)['channel_tail_rx_version'],1)
        for key,value in (('pcm_host_source_early_version',0),('pcm_channel_tail_rx_version',True)):
            with self.assertRaises(ValueError):channel_tail_policy(selected|{key:value})
        row=(b'[AUDIOCTRL] CHANNEL_TAIL_RX version=1 parent=9 checks=30 attempts=7 saturated=0 '
             b'scope=held-receive irq=0\n')
        result=channel_tail_observation(row,9,1)
        self.assertTrue(result['observation_pass'] and result['exercised'])
        self.assertFalse(result['full_acceptance'])
        self.assertFalse(channel_tail_observation(row.replace(b'attempts=7',b'attempts=0'),9,1)['exercised'])
        for wrong in (b'',row+row,row.replace(b'attempts=7',b'attempts=31'),
                      row.replace(b'parent=9',b'parent=8'),row.replace(b'irq=0',b'irq=1')):
            self.assertFalse(channel_tail_observation(wrong,9,1)['observation_pass'])
        self.assertFalse(channel_tail_observation(row,9,0)['observation_pass'])

    def test_after_llcp_source_is_an_explicit_host_checkpoint(self):
        selected=dict(build(),pcm_rx_after_llcp_version=1,pcm_source_timer_version=3,
                      pcm_host_source_early_version=1,pcm_source_after_llcp_version=1)
        self.assertEqual(source_after_llcp_policy(selected),1)
        self.assertEqual(periodic_body_profile(selected)['source_after_llcp_version'],1)
        # The real campaign projects build metadata before profile selection.
        projected=coordinator_revisions(selected)|{'pcm_rx_wake_drain_version':1}
        self.assertEqual(source_after_llcp_policy(projected),1)
        for key,value in (('pcm_host_source_early_version',0),('pcm_rx_after_llcp_version',0),
                          ('pcm_source_after_llcp_version',True)):
            with self.assertRaises(ValueError):source_after_llcp_policy(selected|{key:value})
        row=(b'[AUDIOCTRL] SOURCE_AFTER_LLCP version=1 parent=9 checks=30 runs=7 saturated=0 '
             b'scope=guarded-host-poll irq=0\n')
        result=source_after_llcp_observation(row,9,1)
        self.assertTrue(result['observation_pass'] and result['exercised'])
        self.assertFalse(result['full_acceptance'])
        for wrong in (b'',row+row,row.replace(b'runs=7',b'runs=31'),row.replace(b'parent=9',b'parent=8'),
                      row.replace(b'irq=0',b'irq=1'),row.replace(b'saturated=0',b'saturated=1')):
            self.assertFalse(source_after_llcp_observation(wrong,9,1)['observation_pass'])
        self.assertFalse(source_after_llcp_observation(row,9,0)['observation_pass'])

    def test_after_llcp_is_owned_ingress_and_requires_the_existing_wake(self):
        selected=dict(build(),pcm_rx_after_llcp_version=1,pcm_source_timer_version=3)
        self.assertEqual(after_llcp_policy(selected),1)
        for changed in (dict(pcm_source_timer_version=0),dict(pcm_source_timer_version=True),
                        dict(pcm_rx_wake_drain_version=0),dict(pcm_rx_after_llcp_version=True)):
            with self.assertRaises(ValueError):after_llcp_policy(selected|changed)
        tag=(b'[AUDIOPCM] RX_AFTER_LLCP version=1 parent=9 generation=2 epoch=6 checks=20 ready=6 runs=4 '
             b'accepted=3 errors=0 saturated=0 budget=1 scope=timed-ingress-not-delivery irq=0\n')
        r=after_llcp_observation(tag,9,2,6,1)
        self.assertTrue(r['observation_pass'] and r['exercised'])
        self.assertFalse(r['full_acceptance'])
        for wrong in (b'',tag+tag,tag.replace(b'epoch=6',b'epoch=7'),tag.replace(b'accepted=3',b'accepted=5'),
                      tag.replace(b'budget=1',b'budget=2'),tag.replace(b'irq=0',b'irq=1')):
            self.assertFalse(after_llcp_observation(wrong,9,2,6,1)['observation_pass'])
        self.assertFalse(after_llcp_observation(tag,9,2,6,0)['observation_pass'])

    def test_link_witness_keeps_exact_wrapped_IRQ_and_retired_report(self):
        from rx_wake_drain_evidence import linked
        names=('ws63_native_iob_poll_budget','ws63_native_work_receive_drained',
            'ws63_native_work_kick_notified','audio_task','tx_ledger_report','osal_irq_lock','osal_irq_restore')
        def call(target):return (1,'jal','ra,100 <'+target+'>')
        bodies=dict(zip(names,(
            [call(names[1])],[call('__wrap_osal_irq_lock'),call('osal_get_current_tid'),call('__wrap_osal_irq_restore')],
            [call('ws63_native_work_kick')],[call(t) for t in ('ws63_native_work_wait','ws63_native_work_kick','ws63_native_work_kick_notified')],
            [call('ws63_native_work_receive_stats')],[call('ArchIntLock')],[call('ArchIntRestore')])) )
        symbols='80 T __wrap_osal_irq_lock\n90 T __wrap_osal_irq_restore\n'
        stub=[(0x80,'j16','6000 <osal_irq_lock>'),(0x90,'j16','7000 <osal_irq_restore>')]
        def check(changes=None,stubs=None):
            data={n:dict(name=n,address=(i+1)*4096,size=32,instructions=(changes or {}).get(n,bodies[n])) for i,n in enumerate(names)}
            with patch('kernel_context_evidence.image_layout',return_value={}),\
                 patch('kernel_context_evidence.selected_functions',return_value=data),\
                 patch('stack_audit.instructions',return_value=stub if stubs is None else stubs),patch.object(Path,'read_text',return_value=symbols):
                return linked('',Path('/tmp/no-device-ELF-fixture'))
        self.assertTrue(all(check()['checks'].values()))
        for bad in ({names[1]:[call('osal_irq_lock'),call('osal_get_current_tid'),call('__wrap_osal_irq_restore')]},
                    {names[4]:[call('other_getter')]},{names[1]:bodies[names[1]]+[call('osal_printk')]},
                    {names[5]:[call('wrong_lock')]}):
            with self.assertRaises(ValueError):check(bad)
        with self.assertRaises(ValueError):check(stubs=[(0x80,'j16','100 <wrong_lock>'),stub[1]])

    def test_ledger_is_not_SDU_or_performance_success(self):
        r=observation(ROW,9,1)
        self.assertTrue(r['observation_pass'] and r['exercised'] and r['stale_wake_skipped']);self.assertFalse(r['full_acceptance'])
        for tag in (b'',ROW+ROW,ROW.replace(b'parent=9',b'parent=8'),ROW.replace(b'checks=7',b'checks=2'),
                ROW.replace(b'preserved=2',b'preserved=8'),ROW.replace(b'rejected=0',b'rejected=1'),
                ROW.replace(b'mask=8',b'mask=16'),ROW.replace(b'saturated=0',b'saturated=1'),
                ROW.replace(b'irq=0',b'irq=1'),ROW.replace(b'checks=7',b'checks=True'),ROW.replace(b'read=0',b'read=-1')):
            self.assertFalse(observation(tag,9,1)['observation_pass'])
        self.assertFalse(observation(ROW,9,0)['observation_pass']);self.assertTrue(observation(b'',9,0)['observation_pass'])
        r=observation(ROW.replace(b'cleared=3',b'cleared=0').replace(b'empty_wakes=1',b'empty_wakes=0'),9,1)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['exercised'] or r['stale_wake_skipped'])

    def test_paired_explicit_owner_and_policy_guards(self):
        a,b=build(1),build(2);self.assertEqual(policy(a),1)
        self.assertEqual(periodic_body_profile(a)['rx_wake_drain_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_rx_wake_drain_version=0)})
        for k in ('pcm_body_periodic_version','pcm_relay_source_version','pcm_body_task_service_version','pcm_normal_stop_version',
                  'native_cancel_source_version','native_event_source_version'):
            for v in (0,True):
                with self.assertRaises(ValueError):policy(dict(a,**{k:v}))
        for k in ('pcm_idle_timeout_version','pcm_submit_drain_version','pcm_defer_source_arm_version',
                  'pcm_publish_atomic_version','pcm_tx_controller_first_version','pcm_internal_handoff_version','pcm_host_continuation_version'):
            with self.assertRaises(ValueError):policy(dict(a,**{k:1}))
        for v in (True,5,-1):
            with self.assertRaises(ValueError):policy(dict(a,pcm_rx_wake_drain_version=v))
        self.assertNotIn('rx_wake_drain_version',periodic_body_profile(dict(a,pcm_rx_wake_drain_version=0)))

    def test_deferred_RX_writes_require_matching_version_and_boot_total(self):
        a,b=(dict(build(n),pcm_rx_wake_drain_version=2) for n in (1,2))
        self.assertEqual(policy(a),2)
        self.assertEqual(periodic_body_profile(a)['rx_wake_drain_version'],2)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        with self.assertRaises(ValueError):
            periodic_body_capture_profile({'23121301':a,'23121305':build(2)})
        row=ROW.replace(b'version=1',b'version=2').replace(b'rejected=',b'deferred=5 rejected=')
        signals=b'[AUDIOPCM] RX_WAKE signals=10 irq=0\r\n'
        result=observation(row+signals,9,2)
        self.assertTrue(result['observation_pass'])
        self.assertEqual(result['record']['deferred'],5)
        self.assertFalse(result['full_acceptance'])
        for invalid in (row,row+signals+signals,row+signals.replace(b'signals=10',b'signals=4'),
                        row.replace(b'deferred=5 ',b'')+signals,ROW+signals):
            self.assertFalse(observation(invalid,9,2)['observation_pass'])
        self.assertFalse(observation(row+signals,9,1)['observation_pass'])

    def test_held_relay_writes_separate_RX_subset_and_boot_total(self):
        a,b=(dict(build(n),pcm_rx_wake_drain_version=3) for n in (1,2))
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        with self.assertRaises(ValueError):
            periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_rx_wake_drain_version=2)})
        row=ROW.replace(b'version=1',b'version=3').replace(b'rejected=',b'deferred=5 relay_deferred=9 rejected=')
        rx=b'[AUDIOPCM] RX_WAKE signals=10 irq=0\r\n'
        wake=b'[AUDIOPCM] TX_WAKE signals=19 wakes=8 irq=0\r\n'
        self.assertTrue(observation(row+rx+wake,9,3)['observation_pass'])
        for invalid in (row+rx, row+rx+wake+wake, row+rx+wake.replace(b'signals=19',b'signals=18')):
            self.assertFalse(observation(invalid,9,3)['observation_pass'])

    def test_actual_CLI_and_component_guards(self):
        import build_audio
        args=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        argv=['--control-node','1',*[x for x in args if x!='--pcm-stop-cancel'],'--pcm-normal-stop',
              '--pcm-source-slack','--native-cancel-source','--pcm-fault-live','--native-event-source','--pcm-rx-wake-drain']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),\
             patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate',*argv]):
            with self.assertRaises(Reached):build_audio.main()
        with patch.object(sys,'argv',['build','bad',*argv,'--pcm-rx-queued-wake-defer']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):build_audio.main()
        for missing in ('--pcm-normal-stop','--native-event-source','--native-cancel-source','--pcm-relay-source'):
            with patch.object(sys,'argv',['build','bad',*[x for x in argv if x!=missing]]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
        text=(Path(__file__).resolve().parents[2]/'src/application/ws63/ws63_audio/component.cmake').read_text()
        code=text[text.index('# Isolated RX wake acknowledgement'):text.index('# Isolated RAM-only cancel source diagnostic')]
        required=('WS63_AUDIO_PCM_RX_WAKE_DRAIN','WS63_AUDIO_PCM_BODY_PERIODIC','WS63_AUDIO_PCM_RELAY_SOURCE','WS63_AUDIO_PCM_BODY_TASK_SERVICE',
                  'WS63_AUDIO_PCM_NORMAL_STOP','WS63_AUDIO_NATIVE_CANCEL_SOURCE','WS63_AUDIO_NATIVE_EVENT_SOURCE')
        clean={k:v for k,v in os.environ.items() if not k.startswith('WS63_AUDIO_')}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'guard.cmake';p.write_text('set(SOURCES "")\n'+code)
            for missing in (None,*required[1:]):
                env=dict(clean,**dict.fromkeys(required,'1'))
                if missing:env[missing]='0'
                x=subprocess.run(['cmake','-P',str(p)],env=env,capture_output=True)
                self.assertEqual(x.returncode==0,missing is None,(missing,x.stderr))
            env=dict(clean,**dict.fromkeys(required,'1'),WS63_AUDIO_PCM_IDLE_TIMEOUT='1')
            self.assertNotEqual(subprocess.run(['cmake','-P',str(p)],env=env,capture_output=True).returncode,0)
            env=dict(clean,**dict.fromkeys(required,'1'),WS63_AUDIO_PCM_RX_QUEUED_WAKE_DEFER='1')
            self.assertNotEqual(subprocess.run(['cmake','-P',str(p)],env=env,capture_output=True).returncode,0)
            env['WS63_AUDIO_PCM_SOURCE_PREPARE']='1'
            self.assertEqual(subprocess.run(['cmake','-P',str(p)],env=env,capture_output=True).returncode,0)
            env['WS63_AUDIO_PCM_CLAIM_BEFORE_ROOT_RX']='1'
            self.assertNotEqual(subprocess.run(['cmake','-P',str(p)],env=env,capture_output=True).returncode,0)

    def test_queued_reasons_are_separate_from_active_callback_reasons(self):
        a,b=(dict(build(n),pcm_rx_wake_drain_version=4,pcm_body_psk4m_version=1,
                  pcm_source_prepare_version=1,pcm_source_timer_version=3,pcm_source_owner_version=1,
                  pcm_source_slot_version=1,pcm_source_accounting_version=1) for n in (1,2))
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        with self.assertRaises(ValueError):
            periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_rx_wake_drain_version=3)})
        for item in (dict(a,pcm_source_prepare_version=0),dict(a,pcm_claim_before_root_rx_version=1)):
            with self.assertRaises(ValueError):
                policy(item)
        row=ROW.replace(b'version=1',b'version=4 queued_deferred=4').replace(b'rejected=',b'deferred=5 relay_deferred=9 rejected=')
        rest=b'[AUDIOPCM] RX_WAKE signals=10 irq=0\r\n[AUDIOPCM] TX_WAKE signals=19 wakes=8 irq=0\r\n'
        result=observation(row+rest,9,4)
        self.assertTrue(result['observation_pass'])
        self.assertEqual(result['record']['queued_deferred'],4)
        self.assertFalse(result['full_acceptance'])
        for bad in (row.replace(b'queued_deferred=4',b'queued_deferred=6'),row.replace(b'queued_deferred=4 ',b'')):
            self.assertFalse(observation(bad+rest,9,4)['observation_pass'])

    def test_real_capture_metadata_reaches_no_device_fixture(self):
        import control_campaign as c
        from test_periodic_body_capture import frozen
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);paths,_=frozen(root)
            for n,p in enumerate(paths,1):
                f=Path(p)/'manifest.json';m=json.loads(f.read_text());m.update(build(n),control_node=n);f.write_text(json.dumps(m))
            argv=['capture','model-only','--node1-build',paths[0],'--node2-build',paths[1],'--periodic-body-capture','--seconds','40']
            with patch.object(c,'ROOT',root),patch.object(sys,'argv',argv),\
                 patch.object(c,'Session',side_effect=RuntimeError('no device IO')) as session,\
                 patch.object(c,'analyze',return_value={'pass':False}),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                try:c.main()
                except RuntimeError as e:self.assertIn('no device IO',str(e))
                self.assertTrue(session.called)
            m=json.loads((root/'artifacts/ws63-audio/model-only/campaign.json').read_text())
            self.assertEqual({b['pcm_rx_wake_drain_version'] for b in m['expected_boards'].values()},{1})


if __name__=='__main__':unittest.main()
