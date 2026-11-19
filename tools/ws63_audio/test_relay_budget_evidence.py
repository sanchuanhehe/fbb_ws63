"""Exact diagnostic handoff partitions; missing causality remains unknown."""
import unittest
from relay_budget_evidence import relay_budget_observation,linked_relay_budget,_irq_clock_sites,linked_due_service,due_service_observation,linked_rx_notification,due_priority_observation,linked_channel_owned_start,due_after_source_observation
from relay_budget_evidence import linked_before_source,due_before_source_observation,linked_channel_due,channel_due_observation,linked_rx_task_dispatch,rx_task_dispatch_observation
from test_r1_failure_evidence import fixture as failures
from test_wake_budget_evidence import line
from test_service_timing_evidence import selected_build
from pcm_profile import campaign_profile,service_timing_policy,due_service_stage


def fixture(empty=False):
    raw=failures(empty)
    raw+=line('RELAY_SCOPE',result=0,version=1,relay_tid=14,host_tid=15,relay_initial_priority=25,
        host_initial_priority=11,relay_priority=25,host_priority=11,waits=100,clock_errors=0,saturated=0,irq=0).encode()
    if empty:return raw
    for i,(begin,fire) in enumerate(((99990,100010),(110200,110025),(119900,118050))):
        raw+=line('R1_RELAY_HOST',slot=i,post=11+i,relay_tid=14,relay_priority=25,host_priority=11,
            wait_sequence=i+1,wait_begin_us=begin-5000,wait_return_us=begin-10,wait_result=0,irq=0).encode()
        raw+=line('R1_RELAY_TIMER',slot=i,generation=19,token=20+i,fire_token=20+i,
            fire_tid=15,fire_priority=11,fire_irq=1,notify_begin_us=fire+5,notify_return_us=fire+10,irq=0).encode()
    return raw


class RelayBudget(unittest.TestCase):
    def test_body_service_requires_ingress_due_public_and_stop_fence(self):
        def fn(n,calls):return '100 <'+n+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{s}>\n' for i,s in enumerate(calls))+' 1f0: 8082 ret\n\n'
        functions=dict(ws63_audio_control_poll=['audio_service_session_body_task_service','ws63_native_ssap_poll',
            'ws63_native_llcp_poll','audio_service_session_channel_poll','audio_ws63_host_poll'],
            audio_ws63_host_flush_submissions=['audio_service_session_body_task_service'],
            audio_service_session_body_task_service=['ws63_service_channel_body_task_service'],
            ws63_service_channel_body_task_service=['ws63_service_channel_poll_rx_entry','ws63_service_channel_poll_due',
                'audio_backend_poll_rx','receive_admission'],
            ws63_service_channel_poll_rx_entry=['ws63_native_iob_poll_budget'],ws63_native_iob_poll_budget=[],
            ws63_service_channel_poll_due=['due_owned'],due_owned=['receive_admission','ws63_native_channel_poll_control',
                'ws63_native_iob_terminal','ws63_native_iob_secure','radio_poll','audio_periodic_poll_timed'],
            audio_backend_poll_rx=['rx_poll'],rx_poll=[],bridge_received=['audio_backend_receive'])
        raw=''.join(fn(k,v) for k,v in functions.items())
        self.assertTrue(all(linked_rx_task_dispatch(raw,body_task_service=True)['checks'].values()))
        for name,target in (('ws63_service_channel_body_task_service','receive_admission'),('due_owned','ws63_native_iob_secure'),
                            ('ws63_audio_control_poll','ws63_native_ssap_poll')):
            bad=dict(functions);bad[name]=[n for n in bad[name] if n!=target]
            with self.assertRaises(ValueError):linked_rx_task_dispatch(''.join(fn(k,v) for k,v in bad.items()),body_task_service=True)
        for name,target in (('bridge_received','session_rx_task_dispatch'),('audio_backend_poll_rx','sink_poll'),
                            ('ws63_service_channel_body_task_service','printk')):
            bad=dict(functions);bad[name]=bad[name]+[target]
            with self.assertRaises(ValueError):linked_rx_task_dispatch(''.join(fn(k,v) for k,v in bad.items()),body_task_service=True)
        bypass=raw.replace(' 100: 00000000 jal ra,800 <ws63_service_channel_poll_rx_entry>',
            ' 100: 00000000 beqz a0,108 <ws63_service_channel_body_task_service+0x8>')
        with self.assertRaises(ValueError):linked_rx_task_dispatch(bypass,body_task_service=True)
        with self.assertRaises(ValueError):linked_rx_task_dispatch(raw,body_task_service=1)
        control=dict(functions)
        control['ws63_audio_control_poll']=['audio_service_session_body_task_service','ws63_native_ssap_poll',
            'ws63_native_llcp_poll','audio_service_session_body_task_service','audio_service_properties_connections_poll',
            'ws63_parent_auth_poll','audio_service_session_body_task_service','audio_service_session_channel_poll','audio_ws63_host_poll']
        selected=''.join(fn(k,v) for k,v in control.items())
        # New checkpoints may bypass FIFO ingress, never the held-SDU guard.
        selected=selected.replace('100 <ws63_service_channel_body_task_service>:\n',
            '100 <ws63_service_channel_body_task_service>:\n fc: 00000000 bnez a0,104 <ws63_service_channel_body_task_service+0x4>\n')
        r=linked_rx_task_dispatch(selected,body_task_service=True,control_service=True)
        self.assertEqual(r['version'],2);self.assertTrue(all(r['checks'].values()))
        # Existing bounded logical-tail resolver, not a new generic CFG rule.
        outlined=selected.replace(fn('ws63_audio_control_poll',control['ws63_audio_control_poll']),
            fn('ws63_audio_control_poll',control['ws63_audio_control_poll']).replace('ra,800 <audio_service_session_body_task_service>',
                'ra,1e4 <ws63_audio_control_poll+0xe4>').replace(' 1f0: 8082 ret',
                ' 1e0: 8082 ret\n 1e4: 00000000 j 800 <audio_service_session_body_task_service>\n 1f0: 8082 ret'))
        self.assertTrue(all(linked_rx_task_dispatch(outlined,body_task_service=True,control_service=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_rx_task_dispatch(outlined.replace('1e0: 8082 ret','1e0: 0001 nop'),body_task_service=True,control_service=True)
        for before,after in (('bnez a0,104','bnez a0,108'),('<ws63_parent_auth_poll>','<missing>'),
            ('<audio_service_properties_connections_poll>','<missing>')):
            with self.subTest(before=before),self.assertRaises(ValueError):
                linked_rx_task_dispatch(selected.replace(before,after),body_task_service=True,control_service=True)
        with self.assertRaises(ValueError):linked_rx_task_dispatch(raw,body_task_service=True,control_service=True)
        with self.assertRaises(ValueError):linked_rx_task_dispatch(raw,control_service=True)
        ready=dict(control)
        ready['ws63_service_channel_body_task_service']=['ws63_service_channel_poll_rx_entry','body_control_ready',
            'ws63_service_channel_poll_due','audio_backend_poll_rx','receive_admission']
        ready['body_control_ready']=['audio_periodic_next_delivery','uapi_tcxo_get_us']
        ready_asm=''.join(fn(k,v) for k,v in ready.items())
        r=linked_rx_task_dispatch(ready_asm,body_task_service=True,control_service=True,control_revision=2)
        self.assertEqual(r['version'],3);self.assertTrue(all(r['checks'].values()))
        for before,after in (('<body_control_ready>','<missing>'),('<uapi_tcxo_get_us>','<missing>')):
            with self.assertRaises(ValueError):linked_rx_task_dispatch(ready_asm.replace(before,after,1),
                body_task_service=True,control_service=True,control_revision=2)
        wrong=dict(ready);wrong['body_control_ready']+=['audio_backend_poll_rx']
        with self.assertRaises(ValueError):linked_rx_task_dispatch(''.join(fn(k,v) for k,v in wrong.items()),
            body_task_service=True,control_service=True,control_revision=2)
        for revision in (True,0,3):
            with self.assertRaises(ValueError):linked_rx_task_dispatch(ready_asm,body_task_service=True,control_service=True,control_revision=revision)

    def test_task_rx_uses_actual_admission_session_and_core_worker(self):
        def fn(n,calls):return '100 <'+n+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{s}>\n' for i,s in enumerate(calls))+' 1f0: 8082 ret\n\n'
        raw=fn('bridge_received',['audio_backend_receive','session_rx_task_dispatch'])
        raw+=fn('session_rx_task_dispatch',['osal_in_interrupt','osal_get_current_tid','audio_get_state',
            'audio_session_backend_poll','audio_backend_poll_rx'])
        raw+=fn('audio_backend_poll_rx',['rx_poll'])+fn('rx_poll',[])+fn('audio_session_backend_poll',[])
        self.assertTrue(all(linked_rx_task_dispatch(raw)['checks'].values()))
        for old,new in (('800 <audio_backend_receive>','800 <missing>'),('800 <osal_in_interrupt>','800 <missing>'),
            ('800 <osal_get_current_tid>','800 <missing>'),('800 <audio_session_backend_poll>','800 <missing>'),
            ('800 <rx_poll>','800 <tx_poll>')):
            with self.assertRaises(ValueError):linked_rx_task_dispatch(raw.replace(old,new,1))
        for target in ('tx_poll','sink_poll','control_poll','notify_submit','printk'):
            wrong=raw.replace(fn('audio_backend_poll_rx',['rx_poll']),fn('audio_backend_poll_rx',['rx_poll',target]))
            with self.assertRaises(ValueError):linked_rx_task_dispatch(wrong)
        # Merely retaining the normal session poll elsewhere is insufficient.
        bypass=raw.replace(' 108: 00000000 jal ra,800 <audio_get_state>',
            ' 108: 00000000 beqz a0,110 <session_rx_task_dispatch+0x10>')
        with self.assertRaises(ValueError):linked_rx_task_dispatch(bypass)

    def test_task_rx_counts_are_core_lifetime_subset_not_tx_or_consume(self):
        def sample(**kw):
            d=dict(version=1,parent=7,generation=19,first_generation=18,last_generation=19,
                calls=12,runs=10,delivered=9,busy=1,state=1,stale=0,context=0,errors=0,max_us=430,
                scope='core-lifetime-task-owned-rx-only',irq=0);d.update(kw)
            return line('RX_TASK_DISPATCH',**d).encode()
        formal=line('RX_PUBLIC',delivered=11).encode();raw=sample()+formal
        r=rx_task_dispatch_observation(raw,7,19);self.assertTrue(r['observation_pass'] and r['exercised']);self.assertFalse(r['full_acceptance'])
        for change in ({'version':0},{'parent':8},{'generation':20},{'first_generation':0},{'last_generation':18},
            {'calls':11},{'delivered':12},{'context':1},{'stale':1},{'errors':1},{'irq':1},
            {'busy':-1},{'calls':2**64},{'max_us':2**64},{'scope':'air-success'}):
            self.assertFalse(rx_task_dispatch_observation(sample(**change)+formal,7,19)['observation_pass'])
        for bad in (b'',sample(),raw+sample(),raw+formal,raw.replace(b'calls=12',b'calls=12 calls=12')):
            self.assertFalse(rx_task_dispatch_observation(bad,7,19)['observation_pass'])
        empty=sample(calls=0,runs=0,delivered=0,busy=0,state=0,first_generation=0,last_generation=0,max_us=0)+formal
        r=rx_task_dispatch_observation(empty,7,19);self.assertTrue(r['observation_pass']);self.assertFalse(r['exercised'])

    def test_channel_checkpoint_edges_bracket_native_and_precede_tx(self):
        def fn(n,calls):return '100 <'+n+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{s}>\n' for i,s in enumerate(calls))+' 1f0: 8082 ret\n\n'
        calls=['receive_admission','channel_due_checkpoint','ws63_native_channel_poll','channel_due_checkpoint','tx_completions']
        helper=['due_owned','receive_admission']
        raw=fn('work',calls)+fn('channel_due_checkpoint',helper)
        self.assertTrue(all(linked_channel_due(raw)['checks'].values()))
        for wrong in (calls[:1]+calls[2:],calls[:3]+calls[4:],
            calls[:2]+[calls[4],calls[2],calls[3]],calls[:2]+calls[2:]+['channel_due_checkpoint']):
            with self.assertRaises(ValueError):linked_channel_due(fn('work',wrong)+fn('channel_due_checkpoint',helper))
        for wrong in (['due_owned'],['receive_admission'],helper+['ws63_native_tx_take'],helper+['printk']):
            with self.assertRaises(ValueError):linked_channel_due(fn('work',calls)+fn('channel_due_checkpoint',wrong))
        # A branch bypassing the first checkpoint invalidates dominance.
        branch=raw.replace(' 100: 00000000 jal ra,800 <receive_admission>',
            ' 100: 00000000 beq a0,a1,108 <work+0x8>')
        with self.assertRaises(ValueError):linked_channel_due(branch)
        # Exact GCC local register-setup/tail outline, called twice. Reuse the
        # existing strict recognizer; side effects/branches cannot masquerade
        # as two independent guarded calls.
        outlined=raw.replace('800 <channel_due_checkpoint>','180 <work+0x80>').replace(
            ' 1f0: 8082 ret\n\n',' 17c: 8082 ret\n 180: 8522 mv a0,s0\n 182: a001 j 800 <channel_due_checkpoint>\n\n',1)
        self.assertEqual(len(linked_channel_due(outlined)['local_tail_outlines']),2)
        for op in ('sw a0,0(s0)','mv sp,s0','jal ra,800 <mutate>','beqz a0,182 <work+0x82>'):
            with self.assertRaises(ValueError):linked_channel_due(outlined.replace('mv a0,s0',op,1))

    def test_channel_checkpoint_counters_are_separate_typed_and_bounded(self):
        def sample(stage,**kw):
            fields=dict(version=1,stage=stage,parent=7,generation=19,checks=10,runs=3,deferred=7,
                delivered=2,late=1,incomplete=0,errors=0,max_us=300,irq=0);fields.update(kw)
            return line('CHANNEL_DUE_SCOPE',**fields).encode()
        a,b=sample(0),sample(1)
        good=channel_due_observation(a+b,7,19)
        self.assertTrue(good['observation_pass'] and good['exercised']);self.assertFalse(good['full_acceptance'])
        for wrong in (b'',a,a+a,a+b+b,sample(2)+b,sample(0,parent=8)+b,sample(0,generation=20)+b,
            sample(0,errors=1)+b,sample(0,irq=1)+b,sample(0,runs=4)+b,sample(0,checks=2**32)+b,
            sample(0,delivered=36)+b,sample(0,max_us=-1)+b,sample(0,max_us=2**64)+b,
            sample(0,version=2)+b):
            self.assertFalse(channel_due_observation(wrong,7,19)['observation_pass'])
        for bad in (a.replace(b'checks=10',b'checks=10 checks=10')+b,a.replace(b'checks=10',b'checks=false')+b):
            with self.assertRaises(ValueError):channel_due_observation(bad,7,19)

    @staticmethod
    def common_due_links(after=True):
        def fn(n,calls):
            return '100 <'+n+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{s}>\n' for i,s in enumerate(calls))+' 1f0: 8082 ret\n\n'
        control=['audio_pcm_endpoint_service_due','ws63_native_ssap_poll','ws63_native_llcp_poll',
            'audio_service_session_channel_poll','audio_pcm_endpoint_poll','audio_ws63_host_flush_submissions']
        if after:control+=['audio_pcm_endpoint_service_after_source']
        code=fn('ws63_audio_control_poll',control)
        code+=fn('audio_pcm_endpoint_service_due',['endpoint_due_pass'])
        code+=fn('endpoint_due_pass',['audio_ws63_host_next_receive','audio_service_session_channel_poll_due','audio_ws63_host_poll'])
        code+=fn('pcm_endpoint_poll_owned',['arm_stream_deadline'])
        if after:code+=fn('audio_pcm_endpoint_service_after_source',['endpoint_due_pass','arm_stream_deadline','ws63_native_deadline_cancel'])
        code+=fn('audio_service_session_channel_poll_due',['ws63_service_channel_poll_due'])
        code+=fn('ws63_service_channel_poll_due',['due_owned'])
        code+=fn('due_owned',['ws63_native_llcp_parent_alive','ws63_native_channel_poll_control',
            'ws63_native_iob_terminal','ws63_native_iob_secure','radio_poll','ws63_native_llcp_parent_alive','audio_periodic_poll_timed'])
        code+='100 <ws63_native_channel_poll_control>:\n 100: 4501 li a0,0\n 102: 000000ef jal ra,800 <ws63_native_iob_poll_budget>\n 106: 8082 ret\n\n'
        return code+fn('ws63_native_iob_poll_budget',[])

    def test_before_source_dominates_producer_and_keeps_one_guarded_worker(self):
        def fn(n,calls):return '100 <'+n+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{s}>\n' for i,s in enumerate(calls))+' 1f0: 8082 ret\n\n'
        calls=['audio_pcm_endpoint_service_due','audio_service_session_channel_poll','audio_ws63_host_poll',
            'audio_pcm_endpoint_service_before_source','audio_pcm_endpoint_poll','audio_ws63_host_flush_submissions','audio_pcm_endpoint_service_after_source']
        raw=fn('ws63_audio_control_poll',calls)+self.common_due_links().split('\n\n',1)[1]+fn('audio_pcm_endpoint_service_before_source',['endpoint_due_pass'])
        self.assertTrue(all(linked_before_source(raw)['checks'].values()))
        for old,new in (('800 <audio_ws63_host_poll>','800 <missing>'),('800 <audio_pcm_endpoint_service_before_source>','800 <missing>')):
            with self.assertRaises(ValueError):linked_before_source(raw.replace(old,new,1))
        swapped=raw.replace('800 <audio_pcm_endpoint_service_before_source>','800 <TEMP>',1).replace(
            '800 <audio_pcm_endpoint_poll>','800 <audio_pcm_endpoint_service_before_source>',1).replace('800 <TEMP>','800 <audio_pcm_endpoint_poll>',1)
        with self.assertRaises(ValueError):linked_before_source(swapped)
        wrapper=fn('audio_pcm_endpoint_service_before_source',['endpoint_due_pass'])
        for wrong in (['endpoint_due_pass','ws63_native_deadline_at'],['other_due_pass']):
            with self.assertRaises(ValueError):linked_before_source(raw.replace(wrapper,fn('audio_pcm_endpoint_service_before_source',wrong)))

    def test_before_source_counters_are_declared_and_reconcile_with_priority(self):
        raw=line('DUE_BEFORE_SOURCE',version=1,generation=19,checks=8,runs=3,busy=2,errors=0,max_us=150,irq=0).encode()
        before=due_before_source_observation(raw,19);self.assertTrue(before['observation_pass']);self.assertTrue(before['exercised'])
        priority=line('DUE_PRIORITY_SCOPE',version=1,parent=1,generation=19,checks=14,runs=11,deferred=3,
            delivered=8,late=2,incomplete=1,errors=0,irq=0).encode()
        self.assertTrue(due_priority_observation(priority,1,19,dict(runs=10,busy=1),dict(runs=1,busy=0),before['record'])['observation_pass'])
        self.assertFalse(due_priority_observation(priority,1,19,dict(runs=10,busy=1),dict(runs=1,busy=0))['observation_pass'])
        for old,new in ((b'generation=19',b'generation=20'),(b'busy=2',b'busy=4'),(b'errors=0',b'errors=1'),(b'max_us=150',b'max_us=0')):
            self.assertFalse(due_before_source_observation(raw.replace(old,new),19)['observation_pass'])
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True,pcm_r1_failures_audit=True,
            pcm_relay_budget_audit=True,pcm_rx_notification_audit=True,pcm_due_service_experiment=True,pcm_due_service_stage='entry',pcm_due_priority_version=1,
            pcm_due_after_source_version=1,pcm_due_before_source_version=1)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for v in (True,False,-1,0,2,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_due_before_source_version=v)})
        bad=dict(b,pcm_due_after_source_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})

    def test_two_passes_must_reach_same_worker_after_source_and_flush(self):
        code=self.common_due_links()
        result=linked_due_service(code,'entry',True,after_source=True)
        self.assertEqual(result['common_worker']['name'],'endpoint_due_pass')
        self.assertTrue(all(result['after_source']['checks'].values()))
        for old,new in (('<audio_ws63_host_flush_submissions>','<missing>'),
            ('800 <audio_pcm_endpoint_poll>','800 <missing>'),('800 <arm_stream_deadline>','800 <source_pcm_frame>'),
            ('800 <endpoint_due_pass>','800 <uncalled>'),('li a0,0','li a0,1')):
            with self.assertRaises(ValueError):linked_due_service(code.replace(old,new,1),'entry',True,after_source=True)
        # Mere existence of the correct helper must not replace an actual edge.
        with self.assertRaises(ValueError):linked_due_service(code,'entry',True)
        for args in (dict(stage='tail',priority=True),dict(stage='entry',priority=False),dict(stage='entry',priority=True,after_source=1)):
            with self.assertRaises(ValueError):linked_due_service(code,**args)
        # Swap source and after locations, while keeping every symbol/call.
        bad=code.replace('800 <audio_pcm_endpoint_poll>','800 <TEMP>').replace('800 <audio_pcm_endpoint_service_after_source>',
            '800 <audio_pcm_endpoint_poll>').replace('800 <TEMP>','800 <audio_pcm_endpoint_service_after_source>')
        with self.assertRaises(ValueError):linked_due_service(bad,'entry',True,after_source=True)
        plain=self.common_due_links(False)
        self.assertTrue(all(linked_due_service(plain,'entry',True)['checks'].values()))

    def test_after_source_counters_remain_separate_and_unexercised_is_not_delivery(self):
        raw=line('DUE_AFTER_SOURCE',version=1,generation=19,calls=8,checks=5,runs=3,busy=1,errors=0,
            max_us=150,total_max_us=200,rearms=2,cancels=2,alignment_waits=1,irq=0).encode()
        r=due_after_source_observation(raw,19)
        self.assertTrue(r['observation_pass']);self.assertTrue(r['exercised']);self.assertFalse(r['full_acceptance'])
        for old,new in ((b'version=1',b'version=2'),(b'checks=5',b'checks=9'),(b'runs=3',b'runs=1'),
            (b'rearms=2',b'rearms=3'),(b'cancels=2',b'cancels=6'),(b'errors=0',b'errors=1'),
            (b'max_us=150',b'max_us=0'),(b'total_max_us=200',b'total_max_us=149'),
            (b'calls=8',b'calls=-1'),(b'generation=19',b'generation=18'),(b'irq=0',b'irq=1')):
            self.assertFalse(due_after_source_observation(raw.replace(old,new),19)['observation_pass'],old)
        self.assertFalse(due_after_source_observation(raw+raw,19)['observation_pass'])
        empty=line('DUE_AFTER_SOURCE',version=1,generation=19,calls=10,checks=8,runs=0,busy=0,errors=0,
            max_us=0,total_max_us=3,rearms=0,cancels=2,alignment_waits=0,irq=0).encode()
        r=due_after_source_observation(empty,19)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['exercised'])
        priority=line('DUE_PRIORITY_SCOPE',version=1,parent=1,generation=19,checks=13,runs=11,deferred=2,
            delivered=8,late=2,incomplete=1,errors=0,irq=0).encode()
        due=dict(runs=10,busy=1)
        self.assertTrue(due_priority_observation(priority,1,19,due,after=due_after_source_observation(raw,19)['record'])['observation_pass'])
        self.assertFalse(due_priority_observation(priority,1,19,due)['observation_pass'])
        for after in ({},{'runs':True,'busy':1},{'runs':3,'busy':0}):
            self.assertFalse(due_priority_observation(priority,1,19,due,after)['observation_pass'])
    def test_shared_lifecycle_must_really_connect_normal_poll_to_owned_start(self):
        def fn(n,calls):
            return '100 <'+n+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{s}>\n' for i,s in enumerate(calls))+'\n'
        direct=fn('ws63_native_channel_poll',['ws63_native_iob_start_owned'])
        self.assertTrue(linked_channel_owned_start(direct)['pass_'])
        raw=fn('ws63_native_channel_poll',['ws63_native_channel_work'])+fn('ws63_native_channel_work',['ws63_native_iob_start_owned'])
        self.assertTrue(linked_channel_owned_start(raw)['pass_'])
        prepared=raw.replace('ws63_native_iob_start_owned','ws63_native_iob_start_into')
        self.assertTrue(linked_channel_owned_start(prepared,workspace=True)['pass_'])
        self.assertFalse(linked_channel_owned_start(prepared)['pass_'])
        self.assertFalse(linked_channel_owned_start(raw,workspace=True)['pass_'])
        for bad in (raw.replace('800 <ws63_native_channel_work>','800 <missing>'),
                    raw.replace('800 <ws63_native_iob_start_owned>','800 <missing>')):
            self.assertFalse(linked_channel_owned_start(bad)['pass_'])
    def test_priority_requires_current_guards_zero_drain_and_later_normal_poll(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{s}>\n' for i,s in enumerate(calls))+' 1f0: 8082 ret\n\n'
        raw=fn('ws63_audio_control_poll',['audio_pcm_endpoint_service_due','ws63_native_ssap_poll',
            'ws63_native_llcp_poll','audio_service_session_channel_poll'])
        raw+=fn('audio_pcm_endpoint_service_due',['audio_ws63_host_next_receive','audio_service_session_channel_poll_due','audio_ws63_host_poll'])
        raw+=fn('pcm_endpoint_poll_owned',['arm_stream_deadline'])
        raw+=fn('audio_service_session_channel_poll_due',['ws63_service_channel_poll_due'])
        raw+=fn('ws63_service_channel_poll_due',['due_owned'])
        raw+=fn('due_owned',['ws63_native_llcp_parent_alive','ws63_native_channel_poll_control',
            'ws63_native_iob_terminal','ws63_native_iob_secure','radio_poll',
            'ws63_native_llcp_parent_alive','audio_periodic_poll_timed'])
        raw+='100 <ws63_native_channel_poll_control>:\n 100: 4501 li a0,0\n 102: 000000ef jal ra,800 <ws63_native_iob_poll_budget>\n 106: 8082 ret\n\n'
        raw+=fn('ws63_native_iob_poll_budget',[])
        self.assertTrue(all(linked_due_service(raw,'entry',True)['priority']['checks'].values()))
        for bad in (raw.replace('li a0,0','li a0,1'),raw.replace('<ws63_native_iob_secure>','<missing>'),
                    raw.replace('<audio_periodic_poll_timed>','<tx_completions>'),
                    raw.replace('<audio_service_session_channel_poll>','<missing>')):
            with self.assertRaises(ValueError):linked_due_service(bad,'entry',True)
        with self.assertRaises(ValueError):linked_due_service(raw,'tail',True)

    def test_priority_record_is_not_delivery_or_zero_error_inference(self):
        raw=line('DUE_PRIORITY_SCOPE',version=1,parent=1,generation=19,checks=10,runs=9,deferred=1,
            delivered=7,late=1,incomplete=1,errors=0,irq=0).encode()
        due=dict(runs=10,busy=1)
        observed=due_priority_observation(raw,1,19,due)
        self.assertTrue(observed['observation_pass']);self.assertFalse(observed['full_acceptance'])
        for a,b in ((b'checks=10',b'checks=11'),(b'late=1',b'late=-1'),(b'errors=0',b'errors=1'),
                    (b'parent=1',b'parent=2'),(b'irq=0',b'irq=1')):
            self.assertFalse(due_priority_observation(raw.replace(a,b),1,19,due)['observation_pass'])
        self.assertFalse(due_priority_observation(raw+raw,1,19,due)['observation_pass'])
        self.assertFalse(due_priority_observation(raw,1,19,dict(runs=10,busy=0))['observation_pass'])
    def test_entry_link_requires_precedence_normal_paths_and_regular_rearm(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000  jal ra,800 <{s}>\n' for i,s in enumerate(calls))+'\n'
        polls=['ws63_native_ssap_poll','ws63_native_llcp_poll','ws63_native_iob_poll']
        control=fn('ws63_audio_control_poll',['audio_pcm_endpoint_service_due',*polls,'audio_ws63_host_flush_submissions'])
        service=fn('audio_pcm_endpoint_service_due',['audio_ws63_host_next_receive','audio_service_session_channel_poll','audio_ws63_host_poll'])
        endpoint=fn('pcm_endpoint_poll_owned',['arm_stream_deadline'])
        raw=control+service+endpoint
        self.assertTrue(all(linked_due_service(raw,'entry')['checks'].values()))
        formal=fn('ws63_audio_control_poll',['audio_pcm_endpoint_service_due',*polls[:2]])+service+endpoint
        self.assertTrue(all(linked_due_service(formal,'entry')['checks'].values()))
        self.assertEqual(linked_due_service(formal,'entry')['controller_iob_poll_sites'],[])
        for bad in (fn('ws63_audio_control_poll',[polls[0],'audio_pcm_endpoint_service_due',*polls[1:]])+service+endpoint,
            control+service.replace('800 <audio_ws63_host_poll>','800 <audio_periodic_poll_timed>')+endpoint,
            control+fn('audio_pcm_endpoint_service_due',['audio_ws63_host_next_receive','audio_service_session_channel_poll','audio_ws63_host_poll','arm_stream_deadline'])+endpoint,
            control+service+endpoint.replace('800 <arm_stream_deadline>','800 <missing>')):
            with self.assertRaises(ValueError):linked_due_service(bad,'entry')
        with self.assertRaises(ValueError):linked_due_service(raw,'tail')

    def test_entry_record_cannot_be_inferred_from_successful_tail_counters(self):
        raw=line('DUE_SERVICE',generation=19,checks=100,runs=3,busy=0,errors=0,max_us=250,irq=0).encode()
        self.assertFalse(due_service_observation(raw,19,'entry')['observation_pass'])
        entry=raw.replace(b'irq=0',b'stage=1 irq=0')
        self.assertTrue(due_service_observation(entry,19,'entry')['observation_pass'])
        self.assertFalse(due_service_observation(entry,19,'tail')['observation_pass'])
        self.assertFalse(due_service_observation(entry.replace(b'stage=1',b'stage=0'),19,'entry')['observation_pass'])
        for bad in (True,0,-1,2**32):
            with self.assertRaises(ValueError):due_service_observation(entry,bad,'entry')

    def test_rx_publication_signal_must_follow_descriptor_release(self):
        addresses={'receive_descriptor':0x100,'ws63_native_work_notify_receive':0x200,'notify':0x300,'signal_locked':0x400}
        def fn(name,calls):
            start=addresses[name]
            return f'{start:x} <'+name+'>:\n'+''.join(f' {start+4*i:x}: 00000000  jal ra,{addresses.get(s,0x800):x} <{s}>\n' for i,s in enumerate(calls))+'\n'
        raw=fn('receive_descriptor',['memcpy_s','em_free_gle_rx_desc','ws63_native_work_notify_receive'])
        raw+=fn('ws63_native_work_notify_receive',['notify'])+fn('notify',['signal_locked'])+fn('signal_locked',['LOS_EventWrite'])
        self.assertTrue(all(linked_rx_notification(raw)['checks'].values()))
        for before,after in (('<em_free_gle_rx_desc>','<missing>'),('<LOS_EventWrite>','<fsm_event_func_external>'),('<notify>','<missing>')):
            with self.assertRaises(ValueError):linked_rx_notification(raw.replace(before,after,1))
        reversed_order=fn('receive_descriptor',['ws63_native_work_notify_receive','em_free_gle_rx_desc'])+raw[raw.index('200 <ws63_native_work_notify_receive>'):]
        with self.assertRaises(ValueError):linked_rx_notification(reversed_order)
        outlined=('100 <receive_descriptor>:\n'
            ' 100: 00000000 beqz a0,110 <receive_descriptor+0x10>\n'
            ' 104: 00000000 jal ra,120 <receive_descriptor+0x20>\n'
            ' 108: 00000000 jal ra,200 <ws63_native_work_notify_receive>\n'
            ' 10c: 00008067 ret\n'
            ' 110: 00000000 jal ra,120 <receive_descriptor+0x20>\n'
            ' 114: 00008067 ret\n'
            ' 120: 00000000 mv a0,s1\n'
            ' 124: 00000000 j 800 <em_free_gle_rx_desc>\n\n')+raw[raw.index('200 <ws63_native_work_notify_receive>'):]
        self.assertEqual(len(linked_rx_notification(outlined)['release_outlines']),1)
        with self.assertRaises(ValueError):linked_rx_notification(outlined.replace('mv a0,s1','mv a1,s1'))
        # Same-name SDK statics must not substitute for the actual target.
        self.assertTrue(all(linked_rx_notification(outlined+'900 <notify>:\n 900: 00000000 jal ra,800 <osal_printk>\n')['checks'].values()))
        helper=raw.replace('jal ra,800 <em_free_gle_rx_desc>','jal ra,900 <release_rx_descriptor>')
        helper+='900 <release_rx_descriptor>:\n 900: 00000000 push {ra,s0},-16\n 904: 00000000 jal ra,800 <em_free_gle_rx_desc>\n 908: 00000000 popret {ra,s0},16\n'
        self.assertTrue(all(linked_rx_notification(helper)['checks'].values()))
        for old,new in (('900: 00000000 push {ra,s0},-16','900: 00000000 beqz a0,908 <release_rx_descriptor+0x8>'),
                        ('904: 00000000 jal ra,800 <em_free_gle_rx_desc>','904: 00008067 ret')):
            with self.assertRaises(ValueError):linked_rx_notification(helper.replace(old,new))
        middle=('100 <receive_descriptor>:\n'
            ' 100: 00000000 jal ra,120 <receive_descriptor+0x20>\n'
            ' 104: 00000000 jal ra,200 <ws63_native_work_notify_receive>\n'
            ' 108: 00000000 j 130 <receive_descriptor+0x30>\n'
            ' 120: 00000000 mv a0,s1\n'
            ' 124: 00000000 j 900 <release_rx_descriptor>\n'
            ' 130: 00008067 ret\n\n')+helper[helper.index('200 <ws63_native_work_notify_receive>'):]
        self.assertEqual(len(linked_rx_notification(middle)['release_outlines']),1)
        with self.assertRaises(ValueError):linked_rx_notification(middle.replace('mv a0,s1','mv a1,s1'))
        with self.assertRaises(ValueError):linked_rx_notification(middle.replace('100: 00000000 jal ra,120 <receive_descriptor+0x20>','100: 00000000 nop'))

    def test_due_pass_scope_and_unexercised_counter(self):
        raw=line('DUE_SERVICE',generation=19,checks=100,runs=3,busy=0,errors=0,max_us=250,irq=0).encode()
        self.assertTrue(due_service_observation(raw,19)['exercised'])
        for before,after in ((b'generation=19',b'generation=20'),(b'checks=100',b'checks=2'),(b'errors=0',b'errors=1'),(b'max_us=250',b'max_us=0')):
            self.assertFalse(due_service_observation(raw.replace(before,after),19)['observation_pass'])
        r=due_service_observation(raw.replace(b'runs=3',b'runs=0').replace(b'max_us=250',b'max_us=0'),19)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['exercised'])

    def test_due_pass_uses_normal_paths_after_source_dispatch(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000  jal ra,800 <{s}>\n' for i,s in enumerate(calls))+'\n'
        raw=fn('ws63_audio_control_poll',['audio_ws63_host_flush_submissions','audio_pcm_endpoint_service_due'])
        raw+=fn('audio_pcm_endpoint_service_due',['audio_ws63_host_next_receive','audio_service_session_channel_poll','audio_ws63_host_poll','arm_stream_deadline'])
        self.assertTrue(all(linked_due_service(raw)['checks'].values()))
        # Format bytes after the real return may disassemble as calls. They
        # must not count, while an actual reachable print still rejects.
        data=' 110: 00008067 ret\n 114: 00000000 jal ra,800 <osal_printk>\n'
        self.assertTrue(all(linked_due_service(raw+data)['checks'].values()))
        for before,after in (('<audio_service_session_channel_poll>','<audio_periodic_poll_timed>'),('<audio_ws63_host_poll>','<audio_submit_before>'),('<arm_stream_deadline>','<missing>')):
            with self.assertRaises(ValueError):linked_due_service(raw.replace(before,after,1))

    def test_clock_trampoline_is_only_one_tail_with_three_ra_callers(self):
        code=[(0x100,'jal','ra,120 <expired+0x20>'),(0x104,'jal','ra,120 <expired+0x20>'),
            (0x108,'jal','ra,120 <expired+0x20>'),(0x110,'j','100 <expired>'),(0x120,'j16','800 <uapi_tcxo_get_us>')]
        self.assertEqual(_irq_clock_sites(code)[0],[0x100,0x104,0x108])
        for bad in (code[:2]+code[3:],code[:-2]+[(0x110,'nop','')]+code[-1:],code[:-1]+[(0x120,'jal','ra,800 <uapi_tcxo_get_us>')]):
            self.assertNotEqual(_irq_clock_sites(bad)[0],[0x100,0x104,0x108])

    def test_only_exact_due_and_ordered_wait_is_partitioned(self):
        r=relay_budget_observation(fixture(),7,19);self.assertTrue(r['observation_pass'],r)
        a,b,c=r['samples'];self.assertFalse(a['ordered_partition']);self.assertFalse(c['ordered_partition'])
        self.assertTrue(b['ordered_partition']);self.assertTrue(b['interrupted_host'])
        self.assertEqual(b['intervals_us'],dict(timer_lateness=25,fire_to_notify=5,notify_span=5,
            notify_return_to_wait_return=155,wait_return_to_enqueue=10,enqueue_to_host=800,host_to_failure=1300))
        self.assertEqual(sum(b['intervals_us'].values()),2300)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])

    def test_empty_is_unexercised_not_failure_coverage(self):
        r=relay_budget_observation(fixture(True),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['failure_exercised']);self.assertEqual(r['samples'],[])

    def test_timeout_or_old_wake_does_not_prove_timer_caused_wake(self):
        for before,after in ((b'wait_result=0',b'wait_result=-8'),(b'wait_return_us=110190',b'wait_return_us=110010')):
            r=relay_budget_observation(fixture().replace(before,after),7,19)
            self.assertTrue(r['observation_pass'],r);self.assertFalse(r['samples'][1]['ordered_partition'])

    def test_unknown_priority_is_preserved(self):
        r=relay_budget_observation(fixture().replace(b'host_priority=11',b'host_priority=65535'),7,19)
        self.assertTrue(r['observation_pass'],r);self.assertIsNone(r['samples'][1]['host_priority'])

    def test_corrupt_or_missing_rows_fail_closed(self):
        raw=fixture()
        for before,after in ((b'waits=100',b'waits=1'),(b'clock_errors=0',b'clock_errors=1'),
            (b'post=12 relay_tid',b'post=13 relay_tid'),(b'notify_begin_us=110030',b'notify_begin_us=110000'),
            (b'wait_return_us=110190',b'wait_return_us=110210'),(b'fire_irq=1',b'fire_irq=0'),
            (b'host_priority=11',b'host_priority=32')):
            self.assertIn(before,raw);self.assertFalse(relay_budget_observation(raw.replace(before,after),7,19)['observation_pass'],before)
        row=next(r for r in raw.splitlines(keepends=True) if b' R1_RELAY_HOST slot=1 ' in r)
        for bad in (raw+row,raw.replace(row,b'')):
            self.assertFalse(relay_budget_observation(bad,7,19)['observation_pass'])

    def test_paired_typed_selection(self):
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_source_jobs_audit=True,pcm_r1_failures_audit=True,pcm_relay_budget_audit=True,
            pcm_service_timing_policy=service_timing_policy(True))
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for bad in (dict(b,pcm_relay_budget_audit=1),dict(b,pcm_relay_budget_audit=False),dict(b,pcm_r1_failures_audit=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':bad})
        due=dict(b,pcm_due_service_experiment=True)
        self.assertEqual(campaign_profile({'a':due,'b':due}),(10000,1440,False))
        for bad in (dict(due,pcm_due_service_experiment=1),dict(due,pcm_due_service_experiment=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':due,'b':bad})
        rx=dict(b,pcm_rx_notification_audit=True)
        self.assertEqual(campaign_profile({'a':rx,'b':rx}),(10000,1440,False))
        for bad in (dict(rx,pcm_rx_notification_audit=1),dict(rx,pcm_rx_notification_audit=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':rx,'b':bad})
        entry=dict(rx,pcm_due_service_experiment=True,pcm_due_service_stage='entry')
        self.assertEqual(campaign_profile({'a':entry,'b':entry}),(10000,1440,False))
        priority=dict(entry,pcm_due_priority_version=1)
        self.assertEqual(campaign_profile({'a':priority,'b':priority}),(10000,1440,False))
        for bad in (dict(priority,pcm_due_priority_version=True),dict(priority,pcm_due_priority_version=0),
                    dict(priority,pcm_due_service_stage='tail')):
            with self.assertRaises(ValueError):campaign_profile({'a':priority,'b':bad})
        after=dict(priority,pcm_due_after_source_version=1)
        self.assertEqual(campaign_profile({'a':after,'b':after}),(10000,1440,False))
        for version in (True,0,2,'1'):
            with self.assertRaises(ValueError):campaign_profile({'a':after,'b':dict(after,pcm_due_after_source_version=version)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(after,pcm_due_priority_version=0),'b':dict(after,pcm_due_priority_version=0)})
        self.assertEqual(due_service_stage(due),'tail')
        self.assertIsNone(due_service_stage(b))
        for bad in (dict(entry,pcm_due_service_stage='tail'),dict(entry,pcm_due_service_stage=None),
            dict(entry,pcm_due_service_stage=1),dict(entry,pcm_due_service_experiment=False),dict(entry,pcm_rx_notification_audit=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':entry,'b':bad})
        no_rx=dict(entry,pcm_rx_notification_audit=False)
        with self.assertRaises(ValueError):campaign_profile({'a':no_rx,'b':no_rx})

    def test_link_witness_requires_getters_clocks_and_no_setter(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000  jal ra,800 <{s}>\n' for i,s in enumerate(calls))+'\n'
        raw=fn('expired',['uapi_tcxo_get_us','LOS_CurTaskIDGet','LOS_TaskPriGet','uapi_tcxo_get_us','ws63_native_work_notify_deadline','uapi_tcxo_get_us'])
        raw+=fn('ws63_native_work_wait',['relay_clock','LOS_EventRead','relay_clock'])+fn('relay_clock',['uapi_tcxo_get_us'])
        raw+=fn('ws63_native_work_snapshot',['LOS_TaskPriGet','LOS_TaskPriGet'])+fn('ws63_native_work_relay_read',['LOS_TaskPriGet','LOS_TaskPriGet'])
        raw+=fn('execute',['LOS_TaskPriGet'])+fn('ws63_native_work_configure',['LOS_TaskPriGet'])+fn('r1_failure_report',['ws63_native_work_relay_read'])
        self.assertTrue(all(linked_relay_budget(raw)['checks'].values()))
        # Use distinct sorted fake instruction addresses for the expanded IRQ.
        expired='100 <expired>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{name}>\n' for i,name in enumerate([
            'uapi_tcxo_get_us','LOS_CurTaskIDGet','LOS_TaskPriGet','uapi_tcxo_get_us','ws63_kernel_context_read',
            'uapi_tcxo_get_us','uapi_tcxo_get_us','ws63_native_work_notify_deadline','uapi_tcxo_get_us']))+'\n'
        kernel=expired+raw[raw.index('100 <ws63_native_work_wait>'):]
        self.assertTrue(all(linked_relay_budget(kernel,True)['checks'].values()))
        with self.assertRaises(ValueError):linked_relay_budget(kernel)
        for before,after in (('<LOS_CurTaskIDGet>','<osal_get_current_tid>'),('<LOS_EventRead>','<missing>'),
            ('<ws63_native_work_notify_deadline>','<LOS_TaskPriSet>'),('<relay_clock>','<missing>')):
            with self.assertRaises(ValueError):linked_relay_budget(raw.replace(before,after,1))


class SubmitDrain(unittest.TestCase):
    @staticmethod
    def raw(**values):
        v=dict(version=1,checks=800,cleared=300,preserved=17,empty_wakes=250,rejected=0,source_mask=9,saturated=0,
            scope='work-lifetime-wake-reasons-not-resources',irq=0);v.update(values)
        return line('WORK_SUBMIT_DRAIN',**v).encode()

    def test_reason_counts_are_not_resource_or_timing_acceptance(self):
        from relay_budget_evidence import submit_drain_observation
        r=submit_drain_observation(self.raw());self.assertTrue(r['observation_pass']);self.assertTrue(r['exercised']);self.assertFalse(r['full_acceptance'])
        self.assertTrue(submit_drain_observation(self.raw(checks=0,cleared=0,preserved=0,empty_wakes=0))['observation_pass'])
        self.assertFalse(submit_drain_observation(self.raw(cleared=0))['exercised'])

    def test_missing_unknown_and_bad_ledger_rejected(self):
        from relay_budget_evidence import submit_drain_observation
        raw=self.raw()
        for bad in (b'',raw+raw,raw.replace(b'cleared=300',b'cleared=300 cleared=300')):
            self.assertFalse(submit_drain_observation(bad)['observation_pass'])
        for key,value in (('version',0),('checks',-1),('checks',2**32),('checks','false'),('checks',299),
            ('preserved',801),('source_mask',32),('source_mask',-1),('saturated',1),('rejected',1),('irq',1),('scope','retired-credits')):
            self.assertFalse(submit_drain_observation(self.raw(**{key:value}))['observation_pass'],(key,value))

    def test_declaration_is_typed_paired_and_requires_before_source(self):
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_service_timing_policy=service_timing_policy(True),pcm_source_jobs_audit=True,pcm_r1_failures_audit=True,
            pcm_relay_budget_audit=True,pcm_rx_notification_audit=True,pcm_due_service_experiment=True,pcm_due_service_stage='entry',
            pcm_due_priority_version=1,pcm_due_after_source_version=1,pcm_due_before_source_version=1,pcm_submit_drain_version=1)
        campaign_profile({'a':b,'b':dict(b)})
        for v in (True,False,None,-1,0,2,'1'):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_submit_drain_version=v)})
        bad=dict(b,pcm_due_before_source_version=0)
        with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})

    def test_selected_call_edges_preserve_normal_handoff(self):
        from relay_budget_evidence import linked_submit_drain
        def fn(n,calls):return '100 <'+n+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{s}>\n' for i,s in enumerate(calls))+' 1f0: 8082 ret\n\n'
        raw=fn('audio_task',['ws63_native_work_kick','ws63_native_work_kick_notified'])
        raw+=fn('audio_ws63_host_flush_submissions',['audio_ws63_host_poll','ws63_native_work_submission_drained'])
        raw+=fn('ws63_native_work_submission_drained',['osal_irq_lock','osal_get_current_tid','osal_irq_restore'])
        raw+=fn('ws63_native_work_kick_notified',['osal_irq_lock','osal_irq_restore','ws63_native_work_kick'])
        raw+=fn('ws63_native_work_kick',['fsm_event_func_external'])
        self.assertTrue(all(linked_submit_drain(raw)['checks'].values()))
        self.assertFalse(linked_submit_drain(raw)['actual_elf_bounds'])
        wrapped=raw.replace('800 <fsm_event_func_external>','800 <__wrap_fsm_event_func_external>')
        wrapped+=fn('__wrap_fsm_event_func_external',['fsm_event_func_external'])
        self.assertTrue(linked_submit_drain(wrapped)['enqueue_via_wrapper'])
        with self.assertRaises(ValueError):linked_submit_drain(wrapped.replace('800 <fsm_event_func_external>','800 <missing>'))
        for old,new in (('800 <audio_ws63_host_poll>','800 <missing>'),('800 <ws63_native_work_submission_drained>','800 <missing>'),
            ('800 <fsm_event_func_external>','800 <missing>'),('800 <osal_get_current_tid>','800 <audio_backend_tx_done>'),
            ('800 <osal_get_current_tid>','800 <LOS_TaskPriSet>')):
            with self.assertRaises(ValueError):linked_submit_drain(raw.replace(old,new,1))


class SourcePriorityLink(unittest.TestCase):
    @staticmethod
    def fixture(post_flush=False):
        edges={'ws63_audio_control_poll':['audio_service_session_body_task_service','pcm_priority_pass',
            'ws63_native_ssap_poll','audio_pcm_endpoint_poll','audio_ws63_host_flush_submissions'],
            'pcm_priority_pass':['audio_pcm_endpoint_poll_priority','ws63_native_work_flush_begin',
                'audio_ws63_host_flush_submissions','ws63_native_work_flush_end'],
            'audio_pcm_endpoint_poll_priority':['audio_pcm_endpoint_poll'],'audio_pcm_endpoint_poll':[],
            'audio_ws63_host_flush_submissions':['audio_session_backend_poll','audio_backend_poll_tx',
                'audio_service_session_pre_tx_ingress','audio_service_session_body_task_service']}
        if post_flush:
            for name in ('pcm_priority_pass','ws63_audio_control_poll'):
                edges[name].append('audio_pcm_endpoint_rearm_after_flush')
            edges['audio_pcm_endpoint_rearm_after_flush']=['arm_stream_deadline']
            edges['arm_stream_deadline']=['audio_ws63_host_next_receive','audio_backend_next_playout','ws63_native_deadline_at']
        text=''
        for i,(name,targets) in enumerate(edges.items()):
            start=0x1000+i*0x100;text+=f'{start:08x} <{name}>:\n'
            for n,target in enumerate(targets):text+=f' {start+n*4:x}: 123456ef jal ra,9000 <{target}>\n'
            text+=f' {start+len(targets)*4:x}: 8082 ret\n\n'
        return text

    def test_existing_producer_and_flush_edges_before_bulk_are_required(self):
        from relay_budget_evidence import linked_source_priority
        raw=self.fixture();r=linked_source_priority(raw)
        self.assertTrue(all(r['checks'].values()));self.assertFalse(r['once_per_Host_dataflow_proven'])
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['hardware_execution'])
        for before,after in (('9000 <pcm_priority_pass>','9000 <missing>'),
            ('9000 <audio_pcm_endpoint_poll_priority>','9000 <missing>'),
            ('9000 <audio_session_backend_poll>','9000 <missing>'),
            ('9000 <ws63_native_work_flush_end>','9000 <missing>'),
            ('9000 <ws63_native_work_flush_end>','9000 <printk>')):
            with self.subTest(before=before),self.assertRaises(ValueError):linked_source_priority(raw.replace(before,after))
        bad=raw.replace('9000 <pcm_priority_pass>','9000 <TEMP>',1).replace(
            '9000 <ws63_native_ssap_poll>','9000 <pcm_priority_pass>',1).replace('9000 <TEMP>','9000 <ws63_native_ssap_poll>',1)
        with self.assertRaises(ValueError):linked_source_priority(bad)

    def test_post_flush_reuses_absolute_selector_after_both_existing_flushes(self):
        from relay_budget_evidence import linked_source_priority
        raw=self.fixture(True);r=linked_source_priority(raw,post_flush=True)
        self.assertTrue(all(r['checks'].values()));self.assertFalse(r['hardware_execution'])
        for name in ('audio_pcm_endpoint_rearm_after_flush','arm_stream_deadline','audio_ws63_host_next_receive',
                     'audio_backend_next_playout','ws63_native_deadline_at'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                linked_source_priority(raw.replace('9000 <'+name+'>','9000 <missing>'),post_flush=True)


if __name__=='__main__':unittest.main()
