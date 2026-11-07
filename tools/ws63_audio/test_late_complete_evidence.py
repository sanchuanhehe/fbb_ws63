"""Synthetic policy/ledger/ELF witnesses; never hardware or timing acceptance."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pcm_profile import campaign_profile,source_lead,coordinator_revisions
from test_response_priority_evidence import profile as base_profile
from service_timing_evidence import late_complete_observation,periodic_cause_observation,receive_budget_observation,_bound_stack_callback


def profile():
    return dict(base_profile(),pcm_response_priority_version=0,pcm_receive_budget_version=1,
        pcm_delivery_semantics_version=1,pcm_delivery_distribution_version=1,pcm_playout_tracking_experiment=False,
        pcm_rx_task_dispatch_version=1,pcm_channel_due_version=1,pcm_controller_clock_capture_version=2,
        pcm_controller_clock_provider_version=1,pcm_tx_rejection_semantics_version=1,
        pcm_late_complete_version=1,pcm_late_response_us=1000,pcm_late_clock_error_us=100)


def raw():
    return (b'[AUDIOPCM] LATE_COMPLETE_POLICY version=1 response_us=1000 clock_error_us=100 physical_bound_verified=0 metadata=3 irq=0\n'
        b'[AUDIOPCM] PERIODIC_PUSH_CAUSES version=2 parent=7 stream=9 epoch=2 archived=1 attempts=9 accepted=9 late=0 full=0 invalid=0 duplicate=0 stale=0 clock=0 other=0 irq=0\n'
        b'[AUDIOPCM] PERIODIC_DISPATCH_CAUSES version=2 parent=7 stream=9 epoch=2 archived=1 dispatches=8 valid=5 invalid=0 incomplete=0 host_late=3 irq=0\n'
        b'[AUDIOPCM] PERIODIC_LATE_POLICY version=1 parent=7 stream=9 epoch=2 archived=1 checked=3 kept=2 budget=1 unavailable=0 errors=0 response_us=1000 clock_error_us=100 physical_bound_verified=0 irq=0\n'
        b'[AUDIOPCM] RX_PERIODIC fragments=1 irq=0\n'
        b'[AUDIOPCM] RX_PERIODIC_TOTAL active=0 accepted=9 delivered=7 expired=1 cancelled=1 used=0 irq=0\n'
        b'[AUDIOPCM] LATE_COMPLETE_PUBLIC version=1 accepted=2 dispatched=1 ingress_expired=0 refused_before=1 budget_before=1 scope=local-policy-not-protocol-success irq=0\n'
        b'[AUDIOPCM] RX_PUBLIC ingress=8 accepted=7 delivered=6 consumed=5 reject_state=0 reject_stale=0 reject_invalid=1 reject_late=0 reject_duplicate=0 reject_full=0 cancel_before=0 cancel_after=1 expire_before=1 expire_after=0 used=0 irq=0\n'
        b'[AUDIOPCM] END received=6 consumed=5 bad=0 duplicate=0 irq=0\n')


class LateComplete(unittest.TestCase):
    def test_paired_typed_policy_and_budget_inputs(self):
        b=profile();self.assertEqual(campaign_profile({'g':b,'t':dict(b)}),(10000,1440,False))
        for key,values in [('pcm_late_complete_version',[0,True,False,None,2,'1']),
                           ('pcm_late_response_us',[0,True,None,-1,100001,'1000',2000]),
                           ('pcm_late_clock_error_us',[True,None,-1,100001,'100',0])]:
            for value in values:
                with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                    campaign_profile({'g':b,'t':dict(b,**{key:value})})
        for changes in ({'pcm_secure_experiment':False},{'pcm_r1_failures_audit':False},
                        {'pcm_rx_task_dispatch_version':0},{'pcm_receive_budget_version':0}):
            bad=dict(b,**changes)
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':bad})
        old=dict(b);[old.pop(k) for k in ('pcm_late_complete_version','pcm_late_response_us','pcm_late_clock_error_us')]
        self.assertEqual(campaign_profile({'g':old,'t':dict(old)}),(10000,1440,False))
        modern=dict(b,pcm_late_retirement_version=1)
        self.assertEqual(campaign_profile({'g':modern,'t':dict(modern)}),(10000,1440,False))
        for value in (0,True,None,2,'1'):
            with self.assertRaises(ValueError):campaign_profile({'g':modern,'t':dict(modern,pcm_late_retirement_version=value)})
        with self.assertRaises(ValueError):campaign_profile({'g':dict(old,pcm_late_retirement_version=1),'t':dict(old,pcm_late_retirement_version=1)})

    def test_actual_campaign_forwards_policy_and_both_budgets_without_device_use(self):
        tree=ast.parse(Path(__file__).with_name('control_campaign.py').read_text())
        entry=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        class AdmissionReached(Exception):pass
        with tempfile.TemporaryDirectory() as d:
            builds=[Path(d)/str(n) for n in (1,2)]
            for enabled in (False,True):
                for node,b in enumerate(builds,1):
                    b.mkdir(exist_ok=True);image=b'candidate'+bytes([node]);(b/'ws63-audio-sign.bin').write_bytes(image)
                    m=dict(profile(),control_node=node,pcm_late_retirement_version=int(enabled),pcm_tx_flush_version=int(enabled),
                        pcm_post_phase_version=1,pcm_rx_status_version=int(enabled),pcm_host_history_version=int(enabled),files={'ws63-audio-sign.bin':{'sha256':hashlib.sha256(image).hexdigest()}})
                    if not enabled:
                        for k in ('pcm_late_complete_version','pcm_late_response_us','pcm_late_clock_error_us','pcm_late_retirement_version','pcm_tx_flush_version','pcm_rx_status_version','pcm_host_history_version'):m.pop(k)
                    (b/'manifest.json').write_text(json.dumps(m))
                def observe(expected,**kwargs):
                    self.assertEqual(campaign_profile(expected),(10000,1440,False))
                    for m in expected.values():
                        self.assertEqual([m[k] for k in ('pcm_late_complete_version','pcm_late_response_us','pcm_late_clock_error_us','pcm_late_retirement_version','pcm_tx_flush_version','pcm_rx_status_version','pcm_host_history_version')],
                            [1,1000,100,1,1,1,1] if enabled else [0,0,0,0,0,0,0])
                    raise AdmissionReached()
                ns=dict(argparse=argparse,Path=Path,json=json,hashlib=hashlib,source_lead=source_lead,
                    fault_reset_request=lambda *args:(None,None),campaign_profile=observe,coordinator_revisions=coordinator_revisions)
                exec(compile(ast.Module(body=[entry],type_ignores=[]),'<actual-campaign-main>','exec'),ns)
                with patch.object(sys,'argv',['campaign','fixture','--node1-build',str(builds[0]),'--node2-build',str(builds[1])]),self.assertRaises(AdmissionReached):ns['main']()

    def test_cli_rejects_incomplete_or_stray_policy_before_build(self):
        tool=Path(__file__).with_name('build_audio.py')
        for args,message in [(['--pcm-late-complete'],'requires secure receive-budget'),
                             (['--pcm-late-response-us','1000'],'late budgets require')]:
            r=subprocess.run([sys.executable,str(tool),'unused-late-policy-test',*args],capture_output=True,text=True)
            self.assertEqual(r.returncode,2);self.assertIn(message,r.stderr)

    def test_new_partition_never_means_all_late_content_delivered_or_on_time(self):
        r=late_complete_observation(raw(),7,9,1000,100)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        self.assertEqual(r['counters']['kept'],2);self.assertEqual(r['public']['dispatched'],1)
        self.assertEqual(r['causes']['sdus']['host_late'],3)
        self.assertFalse(periodic_cause_observation(raw(),7)['ledger_consistent'])
        self.assertTrue(periodic_cause_observation(raw(),7,True)['ledger_consistent'])
        for a,b in [(b'checked=3',b'checked=4'),(b'kept=2',b'kept=4'),
                    (b'physical_bound_verified=0',b'physical_bound_verified=1'),(b'archived=1',b'archived=0'),
                    (b'version=2 parent=',b'version=1 parent='),(b'parent=7',b'parent=8'),
                    (b'response_us=1000',b'response_us=1001'),(b'accepted=2 dispatched=1',b'accepted=1 dispatched=2'),
                    (b'budget_before=1',b'budget_before=2'),(b'active=0',b'active=1'),
                    (b'scope=local-policy-not-protocol-success',b'scope=success'),
                    (b'scope=local-policy-not-protocol-success ',b''),
                    (b'accepted=2 dispatched=1',b'accepted=-1 dispatched=1'),
                    (b'delivered=7 expired=1',b'delivered=8 expired=0')]:
            self.assertFalse(late_complete_observation(raw().replace(a,b),7,9,1000,100)['observation_pass'],(a,b))
        self.assertFalse(late_complete_observation(raw()+raw(),7,9,1000,100)['observation_pass'])
        with self.assertRaises(ValueError):late_complete_observation(raw(),7,9,True,100)
        # One additional owned SDU poisoned by a conflicting duplicate: an
        # invalid dispatch retires storage too; it is neither delivered nor
        # expired. Fragment attempts and SDUs remain different units.
        invalid=raw().replace(b'attempts=9 accepted=9',b'attempts=11 accepted=10').replace(
            b'late=0 full=0 invalid=0',b'late=0 full=0 invalid=1').replace(
            b'dispatches=8 valid=5 invalid=0',b'dispatches=9 valid=5 invalid=1').replace(
            b'active=0 accepted=9',b'active=0 accepted=10').replace(
            b'ingress=8 accepted=7',b'ingress=9 accepted=7').replace(b'reject_invalid=1',b'reject_invalid=2')
        result=late_complete_observation(invalid,7,9,1000,100)
        self.assertTrue(result['observation_pass'],result);self.assertEqual(result['private_unusable'],2)

    def test_callback_literal_store_is_dominating_live_and_stack_stable(self):
        c=[(10,'l.li','a5,0x23456'),(14,'sw','a5,4(sp)'),(18,'jal','ra,100 <init>'),(22,'ret','')]
        self.assertTrue(_bound_stack_callback(c,'init',0x23456))
        bad=[[c[0],(12,'li','a5,0'),*c[1:]], [c[0],(14,'sw','a5,8(sp)'),*c[2:]],
             [*c[:2],(16,'sw','zero,4(sp)'),*c[2:]], [*c[:2],(16,'addi','sp,sp,-16'),*c[2:]],
             [*c[:2],(16,'jal','ra,200 <unknown>'),*c[2:]],[(8,'bnez','a0,12 <bypass>'),*c],
             [(8,'ret',''),*c]]
        for x in bad:self.assertFalse(_bound_stack_callback(x,'init',0x23456),x)

    def test_copy_retirement_requires_declared_revision_and_real_callback_return(self):
        data=raw()+(
            b'[AUDIOPCM] RECEIVE_TRACE_POLICY version=1 ordinary_capacity=2 late_capacity=2 capacity=4 irq=0\n'
            b'[AUDIOPCM] LATE_COMPLETE_RETIRE version=1 selected=0 returned=0 cancel_before=0 cancel_after=1 expire_before=1 expire_after=0 scope=core-owned-copy-retirement irq=0\n')
        self.assertFalse(late_complete_observation(data,7,9,1000,100)['observation_pass'])
        r=late_complete_observation(data,7,9,1000,100,1)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['retirement']['returned'],0)
        # A selected frame with no callback is NOT a returned consumer call.
        selected=data.replace(b'LATE_COMPLETE_RETIRE version=1 selected=0 returned=0 cancel_before=0 cancel_after=1',
            b'LATE_COMPLETE_RETIRE version=1 selected=1 returned=0 cancel_before=0 cancel_after=0')
        self.assertTrue(late_complete_observation(selected,7,9,1000,100,1)['observation_pass'])
        for before,after in [(b'returned=0',b'returned=2'),(b'cancel_after=1 expire_before=1',b'cancel_after=0 expire_before=1'),
            (b'expire_before=1 expire_after=0',b'expire_before=0 expire_after=0'),(b'capacity=4',b'capacity=5'),
            (b'ordinary_capacity=2',b'ordinary_capacity=3'),(b'scope=core-owned-copy-retirement',b'scope=success')]:
            self.assertFalse(late_complete_observation(data.replace(before,after),7,9,1000,100,1)['observation_pass'])
        with self.assertRaises(ValueError):late_complete_observation(data,7,9,1000,100,True)

    def test_v3_receive_samples_need_explicit_policy_and_same_slot_window(self):
        data=raw().splitlines(keepends=True)[0]+(
            b'[AUDIOPCM] RECEIVE_BUDGET version=1 anchors=1 invalid=0 expired=0 bracket_max_us=10 dispatch_wait_max_us=10040 observations=1 ignored=1 advance_us=0 delay_us=0 physical_bound_verified=0 irq=0\n'
            b'[AUDIOPCM] RECEIVE_CACHE version=1 samples=1 min_us=60100 max_us=60100 over_target=1 consume_tardiness_max_us=100 irq=0\n'
            b'[AUDIOPCM] RX_PUBLIC consumed=1\n'
            b'[AUDIOPCM] RECEIVE_TIME version=1 slot=0 parent=7 generation=9 frame=0 seq=600 metadata=3 buffer_us=60000 complete_valid=1 complete_before_us=1000 complete_after_us=1010 target_us=9000 dispatch_us=11050 callback_us=11100 consumed=1 due_us=61000 consume_enter_us=61100 validated_us=61110 projection=1 schedule_epoch=3 mapping=8 irq=0\n'
            b'[AUDIOPCM] RECEIVE_LATE_WINDOW version=1 slot=0 parent=7 generation=9 frame=0 seq=600 play_us=61000 response_us=1000 clock_error_us=100 schedule_epoch=3 mapping=8 irq=0\n')
        self.assertFalse(receive_budget_observation(data,7,9)['observation_pass'])
        r=receive_budget_observation(data,7,9,late_complete=True)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['captured_late_callback_budget_exhausted'],[False])
        self.assertEqual(r['captured_late_consumed'],1)
        self.assertEqual(r['captured_late_target_shift_us'],[0])
        split=data+b'[AUDIOPCM] RECEIVE_TRACE_POLICY version=1 ordinary_capacity=2 late_capacity=2 capacity=4 irq=0\n'
        self.assertTrue(receive_budget_observation(split,7,9,late_complete=True)['checks']['bounded_split_trace'])
        shifted=receive_budget_observation(split.replace(b'due_us=61000',b'due_us=61010'),7,9,late_complete=True)
        self.assertTrue(shifted['observation_pass']);self.assertEqual(shifted['captured_late_target_shift_us'],[10])
        self.assertFalse(receive_budget_observation(split.replace(b'ordinary_capacity=2',b'ordinary_capacity=3'),7,9,late_complete=True)['observation_pass'])
        for a,b in [(b'RECEIVE_LATE_WINDOW version=1 slot=0',b'RECEIVE_LATE_WINDOW version=1 slot=1'),
                    (b'play_us=61000',b'play_us=12000'),(b'dispatch_us=11050',b'dispatch_us=10000'),
                    (b'LATE_COMPLETE_POLICY version=1',b'LATE_COMPLETE_POLICY version=2')]:
            self.assertFalse(receive_budget_observation(data.replace(a,b),7,9,late_complete=True)['observation_pass'])
        missing=b'\n'.join(s for s in data.splitlines() if b'RECEIVE_LATE_WINDOW ' not in s)+b'\n'
        self.assertFalse(receive_budget_observation(missing,7,9,late_complete=True)['observation_pass'])

    def test_marker_is_inside_the_existing_selected_pcm_epoch(self):
        from pcm_session_evidence import pcm_boot_epoch
        policy,records=raw().split(b'\n',1);boot=b'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT fixture\n'
        selected,_=pcm_boot_epoch(boot.replace(b'[AUDIOCTRL]',policy+b'\n[AUDIOCTRL]')+records)
        self.assertTrue(late_complete_observation(selected,7,9,1000,100)['observation_pass'])
        selected,_=pcm_boot_epoch(policy+b'\n'+boot+records)
        self.assertFalse(late_complete_observation(selected,7,9,1000,100)['observation_pass'])


if __name__=='__main__':unittest.main()
