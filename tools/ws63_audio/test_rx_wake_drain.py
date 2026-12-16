"""Offline RX wake ledger/admission tests, never accesses a device."""
import contextlib
import io
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from rx_wake_drain_evidence import (after_llcp_observation,after_llcp_policy,observation,policy,
                                    channel_tail_observation,channel_tail_policy,
                                    source_after_llcp_observation,source_after_llcp_policy,
                                    source_after_auth_observation,source_after_auth_policy,auth_cycles)
from pcm_profile import coordinator_revisions,periodic_body_profile,periodic_body_capture_profile

ROW=b'[AUDIOPCM] WORK_RX_DRAIN version=1 parent=9 read=0 checks=7 cleared=3 preserved=2 empty_wakes=1 rejected=0 mask=8 saturated=0 scope=boot-native-FIFO-empty-not-SDU-count irq=0\r\n'


def build(node=1):
    from test_idle_timeout import IdleTimeoutEvidence
    b=IdleTimeoutEvidence.cancel_build(node)
    b.update(pcm_idle_timeout_version=0,pcm_idle_cancel_observation_version=0,pcm_rx_wake_drain_version=1)
    return b


class AuthClaim(unittest.TestCase):
    def test_streaming_auth_call_by_local_control_flow(self):
        from rx_wake_drain_evidence import _stream_auth_call
        # One cold branch into auth, and two other callers after CHANNEL.
        code=[(0,'jal','ra,44 <prev>'),(2,'bnez','a0,10 <poll+0x10>'),
              (4,'jal','ra,46 <gate>'),(6,'jal','ra,48 <channel>'),
              (8,'jal','ra,50 <auth>'),(10,'jal','ra,50 <auth>'),(12,'ret',''),
              (16,'jal','ra,50 <auth>'),(18,'j','4 <poll+0x4>')]
        def pick(seq,sites=(8,10,16)):return _stream_auth_call(seq,sites,0,4,6)
        self.assertEqual(pick(code),16)
        for wrong in ((8,10),(8,10,10),(8,10,16,24)):
            with self.assertRaises(ValueError):pick(code,wrong)
        # Bypass or enter a second auth caller before the claim.
        for target in ('6','8'):
            with self.assertRaises(ValueError):pick(code[:-1]+[(18,'j',target+' <poll>')])
        ambiguous=code[:1]+[(1,'beqz','a0,8 <poll>')]+code[1:5]+[(9,'j','4 <poll>')]+code[5:]
        with self.assertRaises(ValueError):pick(ambiguous)

    counts=(b'[AUDIOPCM] CYCLE_AUTH_CLAIM version=1 index=0 parent=9 generation=7 result=0 checks=12 '
            b'blocked=4 empty=5 ready=3 deferred=1 taken=2 calls=2 accepted=1 flushed=2 '
            b'errors=0 saturated=0 samples=2 irq=0\r\n')
    first=(b'[AUDIOPCM] CYCLE_AUTH_SAMPLE version=1 index=0 parent=9 generation=7 slot=0 post=20 '
           b'frame=0 ticket=22 due=100 generated=111 claimed=114 submitted=120 flush=144 mask=7 '
           b'result=0 status=-8 irq=0\r\n')
    second=(b'[AUDIOPCM] CYCLE_AUTH_SAMPLE version=1 index=0 parent=9 generation=7 slot=1 post=21 '
            b'frame=2 ticket=0 due=200 generated=211 claimed=214 submitted=220 flush=244 mask=7 '
            b'result=-4 status=0 irq=0\n')
    rows=counts+first+second
    idle=(b'[AUDIOPCM] CYCLE_AUTH_CLAIM version=1 index=1 parent=9 generation=8 result=0 checks=5 '
          b'blocked=2 empty=2 ready=1 deferred=1 taken=0 calls=0 accepted=0 flushed=0 '
          b'errors=0 saturated=0 samples=0 irq=0\n')

    @staticmethod
    def candidate(node=1):
        from test_rx_last_good import composed_manifest
        return dict(composed_manifest(node,2),pcm_host_source_claim_version=1,
                    pcm_relay_ready_priority_version=1,pcm_irq_queue_version=1,pcm_tx_reject_cost_version=1,
                    pcm_host_wall_version=1,pcm_tx_cutoff_trace_version=1,pcm_source_after_auth_version=1)

    def test_explicit_secure_profile_and_isolated_submit(self):
        base=self.candidate()
        self.assertEqual(source_after_auth_policy({}),0)
        self.assertEqual(source_after_auth_policy(dict(base,pcm_source_after_auth_version=0)),0)
        self.assertEqual(source_after_auth_policy(base),1)
        for field,values in [('pcm_source_after_auth_version',(True,False,1.0,'1',None,2,-1)),
                             ('pcm_source_after_llcp_version',(0,True)),
                             ('pcm_host_wall_version',(0,True)),
                             ('pcm_tx_cutoff_trace_version',(0,True)),
                             ('pcm_body_restart_version',(0,True)),
                             ('pcm_claim_before_root_rx_version',(1,True)),
                             ('pcm_channel_tail_rx_version',(1,True)),
                             ('pcm_secure_experiment',(False,1,None)),
                             ('pcm_relay_submit_defer_version',(1,True,'0'))]:
            for value in values:
                with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                    source_after_auth_policy(base|{field:value})
        del base['pcm_secure_experiment']
        with self.assertRaises(ValueError):source_after_auth_policy(base)

    def test_image_and_paired_selection(self):
        one,two=self.candidate(),self.candidate(2)
        markers=b'CYCLE_AUTH_CLAIM version=1 index=%u\0CYCLE_AUTH_SAMPLE version=1 index=%u\0'
        self.assertEqual(source_after_auth_policy(one,markers),1)
        self.assertEqual(periodic_body_profile(one)['source_after_auth_version'],1)
        self.assertEqual(coordinator_revisions(one)['pcm_source_after_auth_version'],1)
        for m,raw in (({},markers),(one,b''),(one,markers*2),(one,markers.split(b'\0')[0]),
                      (one,markers.replace(b'=1 ',b'=2 '))):
            with self.assertRaises(ValueError):source_after_auth_policy(m,raw)
        pair={'23121305':one,'23121301':two}
        self.assertEqual(periodic_body_capture_profile(pair),(10000,320,False))
        del two['pcm_source_after_auth_version']
        with self.assertRaisesRegex(ValueError,'paired post-auth'):periodic_body_capture_profile(pair)

    def test_both_retired_scopes_required(self):
        data=self.counts+self.first+self.second+self.idle
        windows=[dict(index=i,parent=9,generation=i+7,valid=1,frozen=1,bytes=320,period_us=10000,
                      start_us=100+i*200,end_us=270+i*200) for i in (0,1)]
        pair=auth_cycles(data,9,windows,1)
        self.assertTrue(pair['observation_pass'] and pair['exercised'])
        self.assertFalse(pair['full_acceptance'])
        for w in (windows[:1],windows[::-1],windows+[windows[0]]):
            self.assertFalse(auth_cycles(data,9,w,1)['observation_pass'])
        for key,value in (('generation',8),('parent',7),('index',1),('start_us',125),
                          ('end_us',212),('bytes',323),('valid',0),('frozen',0)):
            w=[windows[0]|{key:value},windows[1]]
            self.assertFalse(auth_cycles(data,9,w,1)['observation_pass'])

    def test_ordered_generations_and_return_are_not_media_success(self):
        boot=b'other UART\r\n'+self.rows+b'other record\n'+self.idle
        r=source_after_auth_observation(boot,9,7,0,1)
        self.assertTrue(r['observation_pass'] and r['exercised'])
        self.assertFalse(r['full_acceptance'])
        self.assertEqual([s['post'] for s in r['samples']],[20,21])
        self.assertEqual([s['status'] for s in r['samples']],[-8,0])
        self.assertEqual(r['record']['flushed'],2)
        self.assertEqual(r['record']['accepted'],1)
        idle=source_after_auth_observation(boot,9,8,1,1)
        self.assertTrue(idle['observation_pass'])
        self.assertFalse(idle['exercised'] or idle['full_acceptance'])
        self.assertEqual(idle['samples'],[])
        for selector in ((9,8,0),(8,7,0),(9,7,1),(9,7,False),(9,0,0)):
            self.assertFalse(source_after_auth_observation(boot,*selector,1)['observation_pass'])
        for v in (True,-1,2,1.0):
            with self.assertRaises(ValueError):source_after_auth_observation(boot,9,7,0,v)
        self.assertFalse(source_after_auth_observation(boot,9,7,0,0)['observation_pass'])
        self.assertTrue(source_after_auth_observation(b'old UART\n',9,7,0,0)['observation_pass'])

    def test_partial_masks_and_single_retained_claim(self):
        counts=self.counts.replace(b'taken=2 calls=2',b'taken=1 calls=1').replace(
            b'deferred=1',b'deferred=2').replace(b'flushed=2',b'flushed=0').replace(b'samples=2',b'samples=1')
        row=self.first.replace(b'flush=144',b'flush=0').replace(b'status=-8',b'status=0')
        for mask in (b'1',b'3'):
            data=counts+row.replace(b'mask=7',b'mask='+mask)
            self.assertTrue(source_after_auth_observation(data,9,7,0,1)['observation_pass'])
            self.assertFalse(source_after_auth_observation(data.replace(b'flush=0',b'flush=10'),9,7,0,1)['observation_pass'])
        counts=counts.replace(b'calls=1 accepted=1',b'calls=0 accepted=0')
        row=row.replace(b'ticket=22',b'ticket=0').replace(b'submitted=120',b'submitted=0').replace(
            b'mask=7 result=0',b'mask=0 result=-3')
        data=counts+row
        r=source_after_auth_observation(data,9,7,0,1)
        self.assertTrue(r['observation_pass'] and r['exercised'])
        for key,value in ((b'result=-3',b'result=0'),(b'submitted=0',b'submitted=120'),(b'status=0',b'status=-1')):
            self.assertFalse(source_after_auth_observation(data.replace(key,value),9,7,0,1)['observation_pass'])

    def test_unseen_suffix_must_still_balance(self):
        more=self.rows.replace(b'deferred=1 taken=2',b'deferred=0 taken=3')
        self.assertTrue(source_after_auth_observation(more,9,7,0,1)['observation_pass'])
        # A third claim need not submit. It cannot increase accepted or
        # flushed while calls stays at two, even if the headline totals fit.
        self.assertFalse(source_after_auth_observation(more.replace(b'accepted=1',b'accepted=2'),9,7,0,1)['observation_pass'])
        self.assertTrue(source_after_auth_observation(more.replace(b'calls=2 accepted=1',b'calls=3 accepted=2'),9,7,0,1)['observation_pass'])

    def test_reject_stale_duplicate_incomplete_and_inconsistent_rows(self):
        for bad in (b'',self.counts,self.rows[:-1],self.rows+self.first,self.rows+self.rows,
                    self.rows+self.idle[:-1],self.rows+self.idle+self.second,
                    self.rows+self.idle.replace(b'generation=8',b'generation=7'),
                    self.rows+self.idle.replace(b'index=1',b'index=0'),self.idle+self.rows,
                    self.rows+b'[AUDIOPCM] CYCLE_AUTH_S',b'garbage'+self.rows,
                    self.first+self.counts+self.second,self.counts+self.second+self.first):
            self.assertFalse(source_after_auth_observation(bad,9,7,0,1)['observation_pass'])
        for key,value in (('checks',11),('deferred',2),('errors',1),('saturated',1),('samples',1),
                          ('result',-1),('calls',1),('flushed',1),('accepted',2),('accepted',0),
                          ('version',2),('irq',1),('checks',2**32)):
            row=re.sub(b' '+key.encode()+rb'=-?\d+',f' {key}={value}'.encode(),self.counts)
            with self.subTest(key=key,value=value):
                self.assertFalse(source_after_auth_observation(row+self.first+self.second,9,7,0,1)['observation_pass'])
        for old,new in ((b'slot=1',b'slot=0'),(b'post=21',b'post=20'),(b'frame=2',b'frame=0'),
                        (b'parent=9',b'parent=8'),(b'generation=7',b'generation=8'),(b'index=0',b'index=1'),
                        (b'post=21',b'post=4294967296'),(b'irq=0',b'irq=1'),(b'irq=0',b'irq=0 irq=0'),
                        (b'mask=7',b'mask=5'),(b'ticket=0',b'ticket=51'),(b'due=200',b'due=212'),
                        (b'claimed=214',b'claimed=210'),(b'claimed=214',b'claimed=221'),
                        (b'flush=244',b'flush=219'),(b'flush=244',b'flush=18446744073709551616'),
                        (b'status=0',b'status=1'),(b'irq=0',b'irq=0 extra=1'),(b'result=-4',b'result=-2147483649')):
            with self.subTest(old=old,new=new):
                bad=self.counts+self.first+self.second.replace(old,new)
                self.assertFalse(source_after_auth_observation(bad,9,7,0,1)['observation_pass'])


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
