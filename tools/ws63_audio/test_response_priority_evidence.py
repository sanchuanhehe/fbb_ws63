"""Creation-time scheduling candidate; synthetic evidence is never RTOS timing."""
from pathlib import Path
import unittest
import ast
import argparse
import json
import hashlib
import tempfile
import subprocess
import sys
from unittest.mock import patch
from kernel_context_evidence import _constant_call_argument,linked_response_priority,response_priority_observation
from relay_source_evidence import ready_priority_observation
from pcm_profile import campaign_profile,service_timing_policy
from test_service_timing_evidence import selected_build
from test_wake_budget_evidence import line


def profile():
    return dict(selected_build(),pcm_wake_budget_audit=True,pcm_source_budget_experiment=True,
        pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True,
        pcm_r1_failures_audit=True,pcm_relay_budget_audit=True,pcm_rx_notification_audit=True,
        pcm_due_service_experiment=True,pcm_due_service_stage='entry',pcm_host_stage_version=2,
        pcm_due_priority_version=1,pcm_control_due_version=1,pcm_kernel_context_version=1,
        pcm_schedule_trace_version=1,pcm_response_priority_version=1)


def raw():
    return (line('RESPONSE_PRIORITY',version=1,host=2,relay=3,scope='creation-candidate',irq=0).replace('[AUDIOPCM]','[AUDIOCTRL]')+
        line('RELAY_SCOPE',result=0,version=1,relay_tid=14,host_tid=15,relay_initial_priority=3,
            host_initial_priority=2,relay_priority=3,host_priority=2,irq=0)).encode()


class ResponsePriority(unittest.TestCase):
    def test_actual_campaign_projection_retains_policy_before_any_device_use(self):
        # Execute the actual main up to admission with synthetic build files.
        # No import/construction of Session and no device-capable globals.
        from pcm_profile import source_lead,coordinator_revisions
        tree=ast.parse(Path(__file__).with_name('control_campaign.py').read_text())
        entry=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        class AdmissionReached(Exception):pass
        with tempfile.TemporaryDirectory() as folder:
            builds=[Path(folder)/str(n) for n in (1,2)]
            for version in (None,0,1):
                for n,b in enumerate(builds,1):
                    b.mkdir(exist_ok=True);image=b'candidate'+bytes([n]);(b/'ws63-audio-sign.bin').write_bytes(image)
                    m=dict(profile(),control_node=n,files={'ws63-audio-sign.bin':{'sha256':hashlib.sha256(image).hexdigest()}})
                    if version is None:m.pop('pcm_response_priority_version')
                    else:m['pcm_response_priority_version']=version
                    if version is not None:m['native_tx_drain_version']=version
                    m['pcm_relay_ready_priority_version']=version or 0
                    (b/'manifest.json').write_text(json.dumps(m))
                def observe(expected,**kwargs):
                    self.assertEqual([b.get('pcm_response_priority_version') for b in expected.values()],[version or 0]*2)
                    self.assertEqual([b.get('native_tx_drain_version') for b in expected.values()],[version or 0]*2)
                    self.assertEqual([b.get('pcm_relay_ready_priority_version') for b in expected.values()],[version or 0]*2)
                    raise AdmissionReached()
                ns=dict(argparse=argparse,Path=Path,json=json,hashlib=hashlib,source_lead=source_lead,
                    fault_reset_request=lambda *args:(None,None),campaign_profile=observe,coordinator_revisions=coordinator_revisions)
                exec(compile(ast.Module(body=[entry],type_ignores=[]),'<actual-control-campaign-main>','exec'),ns)
                argv=['campaign','fixture','--node1-build',str(builds[0]),'--node2-build',str(builds[1])]
                with patch.object(sys,'argv',argv),self.assertRaises(AdmissionReached):ns['main']()

    def test_cli_refuses_incomplete_scope_before_build(self):
        tool=Path(__file__).with_name('build_audio.py')
        r=subprocess.run([sys.executable,str(tool),'unused-response-policy-test','--pcm-response-priority'],capture_output=True,text=True)
        self.assertEqual(r.returncode,2)
        self.assertIn('--pcm-response-priority requires control checkpoints and scheduler trace',r.stderr)

    def test_typed_paired_scope_requires_real_existing_observers(self):
        b=profile();self.assertEqual(campaign_profile({'g':b,'t':dict(b)}),(10000,1440,False))
        for value in (0,True,False,2,-1,None,'1'):
            with self.assertRaises(ValueError):campaign_profile({'g':b,'t':dict(b,pcm_response_priority_version=value)})
        for change in ({'pcm_schedule_trace_version':0},{'pcm_control_due_version':0,'pcm_host_stage_version':1}):
            bad=dict(b,**change)
            with self.assertRaises(ValueError):campaign_profile({'g':bad,'t':dict(bad)})
        old=dict(b);old.pop('pcm_response_priority_version');self.assertEqual(campaign_profile({'g':old,'t':dict(old)}),(10000,1440,False))

    def test_applied_priorities_not_just_policy_marker(self):
        r=response_priority_observation(raw(),1);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        for a,b in ((b'host=2',b'host=11'),(b'relay_priority=3',b'relay_priority=25'),
            (b'host_initial_priority=2',b'host_initial_priority=11'),(b'host_tid=15',b'host_tid=14'),
            (b'irq=0',b'irq=1'),(b'version=1 host=',b'version=2 host=')):
            self.assertFalse(response_priority_observation(raw().replace(a,b),1)['observation_pass'])
        self.assertFalse(response_priority_observation(raw()+raw(),1)['observation_pass'])
        self.assertFalse(response_priority_observation(b'',1)['observation_pass'])
        self.assertTrue(response_priority_observation(b'',0)['observation_pass'])
        self.assertFalse(response_priority_observation(raw(),0)['observation_pass'])
        for v in (True,False,2,None,'1'):
            with self.assertRaises(ValueError):response_priority_observation(raw(),v)

    def test_policy_belongs_to_selected_unique_pcm_boot(self):
        from pcm_session_evidence import pcm_boot_epoch
        boot=b'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT fixture\n'
        data,_=pcm_boot_epoch(b'old-prefix\n'+boot+raw())
        self.assertTrue(response_priority_observation(data,1)['observation_pass'])
        data,_=pcm_boot_epoch(raw()+boot)
        self.assertFalse(response_priority_observation(data,1)['observation_pass'])

    def test_argument_witness_requires_dominating_live_load_without_clobber(self):
        c=[(10,'li','a1,3'),(12,'mv','a0,s0'),(14,'jal','ra,100 <set>'),(18,'ret','')]
        self.assertTrue(_constant_call_argument(c,'set','a1',3))
        bad=[[(8,'ret','')]+c,[(8,'bnez','a0,e <set>')]+c,
            [c[0],(11,'li','a1,25'),*c[1:]], [c[0],(11,'jal','ra,200 <unknown>'),*c[1:]],
            c+[(20,'jal','ra,100 <set>')]]
        for x in bad:self.assertFalse(_constant_call_argument(x,'set','a1',3),x)

    def test_actual_func_selection_and_negative_call_witnesses(self):
        for enabled,ready in ((False,False),(True,False),(False,True)):
            h,r=(11,10) if ready else (2,3) if enabled else (11,25)
            funcs={'audio_entry':[(10,'li',f'a1,{r}'),(12,'jal','ra,100 <osal_kthread_set_priority>'),(16,'ret','')],
                '__wrap_create_thread':[(20,'beq','a0,a5,1e <branch>'),(24,'j','200 <create_thread>'),
                    (30,'li',f'a4,{h}'),(32,'j','300 <sys_bt_thread_new>')],
                'ws63_native_work_configure':[],'execute':[]}
            if enabled or ready:
                for n in ('ws63_native_work_configure','execute'):
                    funcs[n]=[(40,'jal','ra,400 <LOS_TaskPriGet>'),(44,'beqi',f'a0,{r if n=="ws63_native_work_configure" else h},50 <accepted>')] if ready else [(40,'jal','ra,400 <LOS_TaskPriGet>'),(44,'jal','ra,400 <LOS_TaskPriGet>')]
            def audit(c):
                with patch('kernel_context_evidence.image_layout',return_value={}),patch('kernel_context_evidence.selected_functions',
                    return_value={n:dict(instructions=v) for n,v in c.items()}):return linked_response_priority('',Path('/unused'),enabled,relay_ready=ready)
            self.assertTrue(all(audit(funcs)['checks'].values()))
            bad={n:list(v) for n,v in funcs.items()};bad['audio_entry'][0]=(10,'li','a1,31')
            with self.assertRaises(ValueError):audit(bad)
            bad={n:list(v) for n,v in funcs.items()};bad['execute'].append((50,'jal','ra,500 <LOS_TaskPriSet>'))
            with self.assertRaises(ValueError):audit(bad)
            if enabled or ready:
                bad={n:list(v) for n,v in funcs.items()};bad['execute'].pop()
                with self.assertRaises(ValueError):audit(bad)
            if ready:
                bad={n:list(v) for n,v in funcs.items()};bad['ws63_native_work_configure'][1]=(44,'beqi','a0,25,50 <accepted>')
                with self.assertRaises(ValueError):audit(bad)


    def test_ready_scope_and_pair_are_typed_and_not_old_response_policy(self):
        from test_normal_stop import selected
        from pcm_profile import periodic_body_profile,periodic_body_capture_profile
        def candidate(n):return dict(selected(n),pcm_body_psk4m_version=1,pcm_psk4m_experiment=True,
            pcm_tx_reject_cost_version=1,pcm_irq_queue_version=1,pcm_relay_ready_priority_version=1)
        a,b=candidate(1),candidate(2)
        self.assertEqual(periodic_body_profile(a)['relay_ready_priority_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for key,value in (('pcm_relay_ready_priority_version',True),('pcm_relay_ready_priority_version',2),
                ('pcm_relay_ready_priority_version','1'),('pcm_irq_queue_version',0),
                ('pcm_relay_source_version',0),('pcm_response_priority_version',1),
                ('pcm_response_priority_version',False),('pcm_response_priority_version',None)):
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{key:value}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_relay_ready_priority_version=0)})
        old=dict(a);old.pop('pcm_relay_ready_priority_version')
        self.assertNotIn('relay_ready_priority_version',periodic_body_profile(old))

    def test_ready_marker_actual_getter_single_cold_boot_not_response_guarantee(self):
        good=b'[AUDIOCTRL] RELAY_READY_PRIORITY version=1 tid=14 relay=10 host=11 native=unchanged scope=creation-not-response-bound irq=0\r\n'
        self.assertTrue(ready_priority_observation(good,1)['observation_pass'])
        self.assertFalse(ready_priority_observation(good,1)['full_acceptance'])
        for x,y in ((b'version=1',b'version=2'),(b'tid=14',b'tid=0'),(b'tid=14',b'tid=128'),
                (b'relay=10',b'relay=25'),(b'host=11',b'host=2'),(b'irq=0',b'irq=1'),
                (b'unchanged',b'unknown'),(b'creation-not-response-bound',b'guarantee'),
                (b'tid=14',b'tid=14 tid=14'),(b'irq=0',b'irq=False')):
            self.assertFalse(ready_priority_observation(good.replace(x,y),1)['observation_pass'])
        for bad in (b'',good+good,good[:-3],good.replace(b'[AUDIOCTRL]',b'[AUDIOPCM]')):
            self.assertFalse(ready_priority_observation(bad,1)['observation_pass'])
        self.assertTrue(ready_priority_observation(b'',0)['observation_pass'])
        self.assertFalse(ready_priority_observation(good,0)['observation_pass'])
        for v in (True,False,2,None,'1'):
            with self.assertRaises(ValueError):ready_priority_observation(good,v)
        with self.assertRaises(ValueError):linked_response_priority('',Path('/unused'),True,relay_ready=True)

    def test_ready_CLI_default_off_and_mutual_scope_before_build(self):
        import build_audio,contextlib,io
        flags=json.loads((Path(__file__).parent/'configs/pcm-body-media-update.json').read_text())['arguments']
        flags=[x for x in flags if x!='--pcm-stop-cancel']+['--pcm-normal-stop','--pcm-body-psk4m','--pcm-tx-reject-cost','--pcm-irq-queue']
        class Reached(Exception):pass
        for added in ([],['--pcm-relay-ready-priority']):
            with tempfile.TemporaryDirectory() as d,patch.object(build_audio,'ROOT',Path(d)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node','1',*flags,*added]):
                with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-relay-ready-priority'],[x for x in flags if x!='--pcm-irq-queue']+['--pcm-relay-ready-priority'],flags+['--pcm-relay-ready-priority','--pcm-response-priority']):
            with tempfile.TemporaryDirectory() as d,patch.object(build_audio,'ROOT',Path(d)),patch.object(sys,'argv',['build','rejected',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()
                self.assertFalse((Path(d)/'artifacts').exists())


if __name__=='__main__':unittest.main()
