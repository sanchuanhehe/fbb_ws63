"""Synthetic periodic BODY owner/time vectors; no UART/RF/cipher execution."""
import json
from pathlib import Path
import re
import unittest
import zlib
import contextlib
import io
import tempfile

from pcm_profile import expected_wire,periodic_body_profile,service_timing_policy,campaign_profile
from rx_identity_evidence import conditional_task_window
from service_timing_evidence import service_timing_observation,periodic_body_observation,main
from tx_acceptance_evidence import acceptance_observation
from test_rx_identity_evidence import task_fixture
from body_transport_evidence import _pattern


def build(secure=False,node=1):
    m=dict(control_node=node,pcm_body_periodic_version=1,pcm_body_transport_version=2,pcm_service_duration_version=2,
        pcm_period_us=10000,pcm_sdu_bytes=320,pcm_pool_capacity_bytes=640,pcm_receive_cache_ms=60,
        pcm_duration_ms=1000,parent_timeout_ms=5000,iob_open_lead_events=20,pcm_receive_budget_version=1,
        pcm_startup='ready-gate',pcm_secure_experiment=secure,parent_fresh_pair_experiment=secure,
        pcm_service_timing_policy=service_timing_policy(True,body_periodic=True))
    for k in ('pcm_session_audit','service_channel_audit','service_db_audit','service_properties_audit','service_config_audit',
        'pcm_service_timing_experiment','pcm_source_budget_experiment','pcm_source_jobs_audit','pcm_tx_acceptance_audit',
        'pcm_tx_origin_audit','pcm_rx_task_window_audit','pcm_duration_explicit'):m[k]=True
    return m


def fixture(role=0,secure=False,node=1,instant=10000,host_us=None):
    a,r=(7125,7125) if secure else (6875,7375)
    if host_us is not None:
        assert secure
        a=((3000+2754+host_us+250+124)//125)*125
        r=next(r for r in range(6500,10000,125) if any(250+p+3000<=r-1250 and
            250+p+3500<=((a+r)%10000 or 10000)-250 for p in range(250,2001,125)))
    bits=int.from_bytes(expected_wire(instant,logical_id=3),'little')
    if host_us is not None:
        for off,n,v in ((64,16,48),(326,9,24),(335,9,24)):
            bits=(bits&~(((1<<n)-1)<<off))|(v<<off)
    for off,n,v in ((120,24,a),(144,24,r)):bits=(bits&~(((1<<n)-1)<<off))|(v<<off)
    wire=bits.to_bytes(56,'little');rows=[]
    def row(tag,values,subsystem='PCM'):
        rows.append('[AUDIO'+subsystem+'] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items()))
    # Reuse the independent owned RX capture fixture, then recompute its
    # accepted wire target. Native bytes include the BODY, callback bytes do not.
    rx,_=task_fixture(role);rx_records={};rx_due={}
    for line in rx.decode().splitlines():
        tag=line.split()[1];f=dict(p.split('=',1) for p in line.split()[2:])
        fields={'RX_IDENTITY':('group_start','delivery'),'RX_IDENTITY_TIME':('raw','local','remote'),
            'RX_TASK_CAPTURE':('local_tick','remote'),'RX_TASK_REFERENCE':('local','remote')}.get(tag,())
        for k in fields:f[k]=str((int(f[k])+instant-10000)%2**30)
        if tag=='RX_IDENTITY_PROFILE':f['instant']=str(instant)
        if tag=='RX_IDENTITY_PROFILE':f.update(sdu_bytes='320',pdu_bytes='327',anchor_us=str(a),reference_us=str(r))
        if tag=='RX_IDENTITY':f.update(bytes='323',delivery=str((int(f['delivery'])+a//125)%2**30))
        if tag in ('RX_TASK_CAPTURE','RX_TASK_REFERENCE','RX_TASK_WINDOW'):
            f={k:int(v) if re.fullmatch(r'-?\d+',v) else v for k,v in f.items()};rx_records.setdefault(f['slot'],{})[tag]=f
            if tag=='RX_TASK_WINDOW':continue
        row(tag,f)
    for i,v in rx_records.items():
        c,ref,w=(v[n] for n in ('RX_TASK_CAPTURE','RX_TASK_REFERENCE','RX_TASK_WINDOW'))
        group=(instant+(65534+i)*80)%2**30
        p=conditional_task_window(c,ref,(group+a//125)%2**30)
        w.update(earliest_us=p['earliest_us'],latest_us=p['latest_us'],delta_us=p['delta_us']);row('RX_TASK_WINDOW',w);rx_due[i]=p['latest_us']
    origin=phase=origin_point=origin_open=origin_through=0
    for kind,i in [(1,0)]+[(0,j) for j in range(4)]:
        absolute=10000000+i*10000;counter=65534+i;group=(instant+counter*80)%2**30;offset=72 if kind else 40
        before=absolute-offset*125
        c=dict(slot=i,kind=kind,generation=7,source_generation=19,ticket=0 if kind else i+1,current=counter,counter=counter,
            observed_us=before+7,before_us=before,after_us=before+5,local=(group+(400 if role else 0)-offset)%2**30,
            remote=(group-offset)%2**30,fine=0,irq=0)
        ref=dict(slot=i,kind=kind,generation=7,owner=7,sequence=100+i,event=counter%65536,remote=group,
            local=(group+(400 if role else 0))%2**30,fine=0,interval=80,observed_us=before-500,role=role,irq=0)
        point=conditional_task_window(dict(c,local_tick=c['local'],remote_fine=c['fine']),ref,group)
        opening=point['latest_us']-r;through=min(point['earliest_us']-1000,point['earliest_us']-r+10000)
        w=dict(slot=i,kind=kind,generation=7,counter=counter,group=group,earliest_us=point['earliest_us'],latest_us=point['latest_us'],
            after_us=opening,through_us=through,irq=0)
        for tag,f in (('SERVICE_T_CAPTURE',c),('SERVICE_T_REFERENCE',ref),('SERVICE_T_WINDOW',w)):row(tag,f)
        if kind:
            delta=((a+r)%10000 or 10000)-r;coarse,fine=divmod(delta,125)
            rx_point=conditional_task_window(dict(c,local_tick=c['local'],remote_fine=c['fine']),ref,(group+coarse)%2**30,fine)
            feasible=[x for x in range(250,2001,125) if opening+x+3000<=through and opening+x+3500<=rx_point['earliest_us']]
            phase=max(feasible);origin=opening+phase;origin_point=rx_point['earliest_us'];origin_open=opening;origin_through=through
            row('SOURCE_ORIGIN',dict(generation=19,producer_us=before-100,origin_us=origin,pending=0,waiting=0,period_us=10000,lead_us=0,irq=0))
        else:
            generated=origin+i*10000+500;deadline=origin+i*10000+100000
            row('TX_COLLECT',dict(slot=i,generation=7,source_generation=19,ticket=i+1,targeted=1,valid=1,target=counter,
                after_us=opening,through_us=through,wire=counter,irq=0))
            row('SERVICE_SDU_RECEIPT',dict(version=1,kind=0,slot=i,parent=7,stream=19,ticket=i+1,before_us=before-10,
                after_us=before-9,observed_us=c['observed_us'],assigned=1,target=counter,opening_us=opening,cutoff_us=through,result=0,irq=0))
            row('TX_ACCEPT',dict(slot=i,generation=7,source_generation=19,ticket=i+1,valid=1,copy_begin_us=before+10,
                before_us=before+15,after_us=before+18,deadline_us=deadline,bytes=323,irq=0))
            row('TX_ORIGIN',dict(slot=i,generation=7,source_generation=19,ticket=i+1,valid=1,generated_us=generated,deadline_us=deadline,
                submitted_us=before+15,programmed_us=before+30,irq=0))
            row('SOURCE_SAMPLE',dict(slot=i,generation=19,ticket=i+1,index=i,generated_us=generated,before_us=generated+1,accepted_us=before+20,irq=0))
            row('SOURCE_SCHEDULE',dict(slot=i,generation=19,ticket=i+1,index=i,scheduled_us=origin+i*10000,generated_us=generated,deadline_us=deadline,irq=0))
            row('TX_STARTUP',dict(slot=i,parent=7,generation=19,ticket=i+1,raw=1,packet=counter+1,wire=counter,irq=0,submitted_us=before+15,programmed_us=before+30))
    row('SERVICE_SDU_RECEIPT_SCOPE',dict(version=1,parent=7,stream=19,attempts=4,assigned=4,entry_late=0,clock_late=0,accepted=4,rejected=0,accepted_samples=4,rejected_samples=0,omitted=0,capacity=8,boundary='controller-adapter-claim',irq=0))
    row('TX_ACCEPT_SCOPE',dict(generation=7,expired_before_copy=0,expired_after_copy=0,clock_errors=0,saturated=0,irq=0))
    row('TX_COUNTER_SCOPE',dict(generation=7,groups=4,quota_waits=0,faults=0,new_packets=1,used=1,batch_high=1,descriptor_base=65538,wire_base=65537,irq=0))
    row('TX_LEDGER',dict(generation=7,valid=1,submitted=4,programmed=4,returned=4,collected=4,cancelled=0,expired=0,security=0,free=2,queued=0,inflight=0,done=0,irq=0))
    row('SERVICE_TIMING_SCOPE',dict(generation=7,source_generation=19,version=3,anchor_us=a,reference_us=r,phase_us=phase,setup_us=1000,
        grace_us=2000,attempts=4,accepted=4,rejected=0,rx_mapped=300,clock_errors=0,origins=1,origin_valid=1,samples=4,bound_verified=0,irq=0))
    row('BODY_TRANSPORT',dict(version=2,parent=7,epoch=2,role=role,business=320,body=323,mic=4 if secure else 0,native='opaque',
        source='software-body-only',RF_unique_head='unknown',timing='conditional',policy=2 if host_us is not None else 1,anchor=a,reference=r,irq=0),'CTRL')
    row('BODY_PERIODIC_POLICY',dict(version=2 if host_us is not None else 1,parent=7,generation=19,native_epoch=2,interval_us=10000,sdu=320,body=323,mic=4 if secure else 0,
        quantum_us=125,host_us=1000 if host_us is None else host_us,clock_us=250,ready_phase_us=2625,ready_radius_us=2375,derived_at_open=1,physical_bound_verified=0,irq=0))
    if host_us is not None:
        row('BODY_BUDGET_CONTRACT',dict(version=1,parent=7,generation=19,native_epoch=2,policy=2,
            source_job_us=3000,source_job_verified=0,host_us=host_us,host_verified=0,clock_verified=0,irq=0,
            source_ready='pcm-generation-complete',submit_end='adapter-complete-SDU-entry',
            host_begin='last-new-PDU-RF-end',host_end='owned-complete-SDU',dispatch_begin='protocol-target',
            dispatch_end='formal-callback',source_job_scope='due-to-Host-return'))
    row('SOURCE_PHASE_BUDGET',dict(generation=7,source_generation=19,checks=1,failures=0,valid=1,minimum_us=250,preferred_us=2000,quantum_us=125,
        source_job_us=3000,handoff_us=500,phase_us=phase,due_us=origin,source_end_us=origin+3000,rx_ready_us=origin+3500,
        collection_slack_us=origin_through-origin-3000,receive_slack_us=origin_point-origin-3500,irq=0))
    row('RX_R1_SCOPE',dict(generation=7,source_generation=19,epoch=5,held=300,dispatches=300,late=0,incomplete=0,rejected_late=0,
        clock_errors=0,backwards=0,samples=4,irq=0))
    for i in range(4):
        row('RX_R1_SAMPLE',dict(slot=i,generation=7,source_generation=19,epoch=5,group=65534+i,due_us=rx_due[i],deadline_us=rx_due[i]+2000,
            observed_us=rx_due[i]+40,bytes=320,status=0,irq=0))
        row('SAMPLE',dict(seq=(65534+i)%65536,frame=i,bytes=320,crc=f'{zlib.crc32(_pattern(3-node,i)):08x}',quality=0,capture_us=rx_due[i]+100,generation=19,irq=0))
    row('CONSUMPTION',dict(consumed=4,zero=0,skipped=0,expired=0,verified=0,unverified=4,local_max_us=60040,calibrated_max_us=0,scope='core-lifetime',irq=0))
    row('RX_PUBLIC',dict(received=4,consumed=4,rx_used=0,irq=0))
    row('SOURCE_RUN',dict(version=1,parent=7,generation=19,generated=4,first_index=0,last_index=3,first_us=origin+500,
        last_us=origin+30500,stop_observed_us=origin+1000000,stop_kind=1,clock_errors=0,scope='last-source-stream-actual-completion',irq=0))
    row('SERVICE_CHANNEL_READY',dict(generation=7,epoch=2,role=role,handle=3,wire=wire.hex()),'CTRL')
    return ('\n'.join(rows)+'\n').encode(),wire


class PeriodicBodyEvidence(unittest.TestCase):
    def test_diagnostic_prefix_keeps_fresh_task_projection_contract(self):
        raw,_=fixture(secure=True)
        raw=raw.replace(b'mapped=300',b'mapped=4').replace(b'phase_in_group=300',b'phase_in_group=4')
        row=b'[AUDIOPCM] RX_IDENTITY_DIAG version=2 parent=7 attempted=4 omitted=296 projections=300 projection_failures=0 capacity=4 scope=parent-lifetime-diagnostic-prefix-formal-projection-per-frame irq=0\n'
        meta=dict(build(True),pcm_rx_identity_diag_version=2)
        q=periodic_body_observation(raw+row,meta,7,19,2,0)
        self.assertTrue(q['checks']['owned_rx_projection'],q['checks'])
        self.assertFalse(q['full_acceptance'])
        for data,b in ((raw,meta),(raw+row,build(True)),(raw+row.replace(b'projections=300',b'projections=4'),meta)):
            self.assertFalse(periodic_body_observation(data,b,7,19,2,0)['checks']['owned_rx_projection'])

    def test_selected_native_frontier_requires_its_scope_even_without_rejections(self):
        raw,_=fixture(secure=True,host_us=2000)
        meta=dict(build(True),pcm_body_timing_policy_version=2,pcm_body_host_budget_us=2000,
            pcm_service_timing_policy=service_timing_policy(True,body_periodic=True,body_host_us=2000),
            pcm_body_task_service_version=1,pcm_post_phase_version=1,pcm_rx_admission_trace_version=1,
            pcm_tx_envelope_version=1,pcm_rx_envelope_version=1,pcm_rx_entry_version=2,
            pcm_rx_task_dispatch_version=1,pcm_tx_flush_version=1,pcm_r1_failures_audit=True,
            pcm_source_flush_version=1,pcm_pre_tx_ingress_version=1,pcm_tx_native_frontier_version=1)
        scope=b'[AUDIOPCM] SERVICE_TX_FRONTIER_SCOPE version=1 generation=7 source_generation=19 rejected=0 samples=0 omitted=0 capacity=4 scope=task-wall-not-copy-or-RF irq=0\n'
        self.assertFalse(periodic_body_observation(raw,meta,7,19,2,0)['checks']['selected_native_TX_frontier'])
        result=periodic_body_observation(raw+scope,meta,7,19,2,0)
        self.assertTrue(result['checks']['selected_native_TX_frontier'],result['native_tx_frontier'])
        self.assertFalse(result['native_tx_frontier']['exercised']);self.assertFalse(result['full_acceptance'])
        for bad in (scope+scope,scope.replace(b'samples=0',b'samples=1'),scope.replace(b'generation=7',b'generation=8')):
            self.assertFalse(periodic_body_observation(raw+bad,meta,7,19,2,0)['checks']['selected_native_TX_frontier'])
        legacy=periodic_body_observation(raw,dict(meta,pcm_tx_native_frontier_version=0),7,19,2,0)
        self.assertNotIn('selected_native_TX_frontier',legacy['checks'])
        unexpected=raw+b'[AUDIOPCM] SERVICE_REJECT_NATIVE version=1\n'
        self.assertFalse(periodic_body_observation(unexpected,dict(meta,pcm_tx_native_frontier_version=0),7,19,2,0)['checks']['selected_native_TX_frontier'])
        priority=dict(meta,pcm_source_priority_version=1)
        self.assertFalse(periodic_body_observation(raw+scope,priority,7,19,2,0)['checks']['selected_source_priority'])
        ledger=b'[AUDIOPCM] SOURCE_PRIORITY version=1 parent=7 session=1 generation=19 checks=30 runs=10 gated=20 query_errors=0 poll_errors=0 saturated=0 once_per_host=1 scope=endpoint-calls-not-SDUs irq=0\n'
        self.assertTrue(periodic_body_observation(raw+scope+ledger,priority,7,19,2,0)['checks']['selected_source_priority'])
        self.assertFalse(periodic_body_observation(raw+scope+ledger,meta,7,19,2,0)['checks']['selected_source_priority'])
        control=dict(priority,pcm_body_control_service_version=1)
        self.assertFalse(periodic_body_observation(raw+scope+ledger,control,7,19,2,0)['checks']['selected_BODY_control_service'])
        held=b'[AUDIOPCM] BODY_TASK_SERVICE version=1 parent=7 generation=19 epoch=2 entry=10 post_tx=5 gated=2 deferred=14 dispatch_runs=9 errors=0 reentry=0 running=0 saturated=0 scope=owner-lifetime-calls-not-SDU-counts irq=0\n'
        held+=b'[AUDIOPCM] BODY_CONTROL_SERVICE version=1 parent=7 generation=19 epoch=2 after_llcp=6 after_auth=4 scope=held-SDU-only-no-ingress irq=0\n'
        self.assertTrue(periodic_body_observation(raw+scope+ledger+held,control,7,19,2,0)['checks']['selected_BODY_control_service'])
        self.assertFalse(periodic_body_observation(raw+scope+ledger+held,priority,7,19,2,0)['checks']['selected_BODY_control_service'])
        readiness=dict(priority,pcm_body_control_service_version=2)
        self.assertFalse(periodic_body_observation(raw+scope+ledger+held,readiness,7,19,2,0)['checks']['selected_BODY_control_service'])
        ready=held.replace(b'BODY_CONTROL_SERVICE version=1',b'BODY_CONTROL_SERVICE version=2').replace(
            b'scope=held-SDU-only-no-ingress',b'ready_gated=1 ready_empty=2 ready_future=3 ready_due=4 ready_fallback=0 ready_errors=0 scope=held-SDU-readiness-no-ingress')
        self.assertTrue(periodic_body_observation(raw+scope+ledger+ready,readiness,7,19,2,0)['checks']['selected_BODY_control_service'])
        self.assertFalse(periodic_body_observation(raw+scope+ledger+ready,control,7,19,2,0)['checks']['selected_BODY_control_service'])

    def test_explicit_host_budget_uses_actual_wire_and_keeps_unknown_bounds(self):
        from pcm_profile import body_timing_policy
        from service_timing_evidence import periodic_body_scope
        for host in (1000,2000,4000):
            for role in (0,1):
                raw,wire=fixture(role,True,host_us=host)
                budget=dict(version=2,host_us=host)
                r=periodic_body_scope(raw,7,19,2,role,wire,body_budget=budget)
                self.assertTrue(r['observation_pass'],r)
                self.assertFalse(r['full_acceptance']);self.assertFalse(r['header_owner_proven'])
                bits=int.from_bytes(wire,'little')
                for off in (120,144):
                    bad=(bits^(125<<off)).to_bytes(56,'little')
                    self.assertFalse(periodic_body_scope(raw,7,19,2,role,bad,body_budget=budget)['observation_pass'])
                for before,after in ((b'host_verified=0',b'host_verified=1'),
                    (b'source_job_verified=0',b'source_job_verified=1'),
                    (b'host_end=owned-complete-SDU',b'host_end=application-callback'),
                    (b'host_us='+str(host).encode(),b'host_us=0')):
                    self.assertFalse(periodic_body_scope(raw.replace(before,after),7,19,2,role,wire,body_budget=budget)['observation_pass'])
                self.assertFalse(periodic_body_scope(raw,7,19,2,role,wire)['observation_pass'])
        meta=build(True)
        meta.update(pcm_body_timing_policy_version=2,pcm_body_host_budget_us=2000,
            pcm_body_task_service_version=1,pcm_post_phase_version=1,pcm_rx_admission_trace_version=1,
            pcm_tx_envelope_version=1,pcm_rx_envelope_version=1)
        self.assertEqual(body_timing_policy(meta),dict(version=2,host_us=2000))
        for key,value in (('pcm_body_host_budget_us',True),('pcm_body_host_budget_us',2100),
            ('pcm_body_timing_policy_version',True),('pcm_tx_block_start_version',1),
            ('pcm_secure_experiment',False),('pcm_rx_admission_trace_version',0)):
            with self.assertRaises(ValueError):body_timing_policy(dict(meta,**{key:value}))
        self.assertEqual(service_timing_policy(True,body_periodic=True)['body_policy']['host_us'],1000)
        with self.assertRaises(ValueError):service_timing_policy(True,body_host_us=2000)

    def test_public_policy2_observer_passes_manifest_revision_to_entry_checker(self):
        raw,_=fixture(secure=True,host_us=2000)
        raw+=b'[AUDIOPCM] RX_ENTRY_SCOPE version=1 parent=7 checks=1000 runs=800 gated=200 errors=0 saturated=0 max_records=1 stage=5 irq=0\n'
        meta=build(True)
        meta.update(pcm_body_timing_policy_version=2,pcm_body_host_budget_us=2000,
            pcm_service_timing_policy=service_timing_policy(True,body_periodic=True,body_host_us=2000),
            pcm_body_task_service_version=1,pcm_post_phase_version=1,pcm_rx_admission_trace_version=1,
            pcm_tx_envelope_version=1,pcm_rx_envelope_version=1,pcm_rx_entry_version=2,
            pcm_rx_task_dispatch_version=1,pcm_tx_flush_version=1,pcm_r1_failures_audit=True)
        result=periodic_body_observation(raw,meta,7,19,2,0)
        self.assertTrue(result['checks']['bounded_RX_entry_policy'],result['rx_entry'])
        self.assertTrue(result['body_policy']['observation_pass'])
        self.assertFalse(result['full_acceptance']);self.assertFalse(result['physical_bound_verified'])
        self.assertFalse(periodic_body_observation(raw.replace(b'errors=0',b'errors=1'),meta,7,19,2,0)['checks']['bounded_RX_entry_policy'])

    def test_failure_capture_is_typed_owned_and_required_when_selected(self):
        from test_secure_pcm_evidence import child_trace
        raw,_=fixture(0,True);meta=dict(build(True),child_crypto_failure_version=1)
        r=periodic_body_observation(raw,meta,7,19,2,0)
        self.assertFalse(r['checks']['selected_child_failure_evidence'])
        child=b'\n'.join(l for l in child_trace(0).splitlines() if b'] CHILD_CRYPTO_RETIRED ' in l)+b'\n'
        row=b'[AUDIOCTRL] CHILD_CRYPTO_FAILURE version=1 result=0 generation=7 epoch=2 failures=0 first=0 reason=0 origin_at_first=0 final_origin=1 first_us=0 first_irq=0 scope=first-local-rejection-not-MIC-or-air irq=0\n'
        r=periodic_body_observation(raw+child+row,meta,7,19,2,0)
        self.assertTrue(r['checks']['selected_child_failure_evidence']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(periodic_body_observation(raw+child+row,build(True),7,19,2,0)['checks']['selected_child_failure_evidence'])

    def test_identity_cache_needs_its_owned_ledger_not_a_successful_pcm_sample(self):
        from test_crypto_identity_evidence import cache_trace
        raw,_=fixture(0,True);meta=dict(build(True),pcm_crypto_identity_cache_version=1)
        r=periodic_body_observation(raw,meta,7,19,2,0)
        self.assertFalse(r['checks']['selected_crypto_identity_cache'])
        ledger=b'\n'.join(l for l in cache_trace().splitlines() if
            b'] CHILD_CRYPTO_RETIRED ' in l or b'] CRYPTO_IDENTITY_CACHE ' in l)+b'\n'
        r=periodic_body_observation(raw+ledger,meta,7,19,2,0)
        self.assertTrue(r['checks']['selected_crypto_identity_cache'])
        self.assertFalse(r['full_acceptance'])
        self.assertFalse(periodic_body_observation(raw+ledger,build(True),7,19,2,0)['checks']['selected_crypto_identity_cache'])
    def test_body_entry_requires_actual_owned_record_without_relaxing_timing(self):
        raw,_=fixture();meta=build();meta['pcm_rx_entry_version']=2
        x=periodic_body_observation(raw,meta,7,19,2,0)
        self.assertFalse(x['checks']['bounded_RX_entry_policy'])
        record=b'[AUDIOPCM] RX_ENTRY_SCOPE version=1 parent=7 checks=200 runs=180 gated=20 errors=0 saturated=0 max_records=1 stage=5 irq=0\n'
        # Preserve its one original BODY declaration. A duplicate declaration
        # correctly fails the independent encapsulation/timing observer.
        data=raw+record
        observed=periodic_body_observation(data,meta,7,19,2,0)
        self.assertTrue(observed['checks']['bounded_RX_entry_policy'])
        self.assertFalse(observed['full_acceptance'])
        baseline=periodic_body_observation(raw,build(),7,19,2,0)
        for k,v in baseline['checks'].items():
            if k!='bounded_RX_entry_policy':self.assertEqual(observed['checks'][k],v)
        self.assertFalse(periodic_body_observation(data,build(),7,19,2,0)['checks']['bounded_RX_entry_policy'])
    def test_explicit_profile_does_not_enable_ordinary_campaign_or_claim_rf(self):
        for secure in (False,True):
            m=build(secure);r=periodic_body_profile(m);self.assertEqual(r['mic_bytes'],4 if secure else 0)
            self.assertEqual(r['native_bytes'],323);self.assertFalse(r['full_acceptance'])
            with self.assertRaises(ValueError):campaign_profile({'a':m,'b':m})
        for key,value in (('pcm_body_periodic_version',True),('pcm_service_timing_experiment',1),('pcm_duration_ms',3000),
            ('pcm_receive_cache_ms',20),('pcm_secure_experiment',1),('parent_fresh_pair_experiment',True),
            ('pcm_source_jobs_audit',False),('pcm_recovery_experiment',True),('pcm_late_complete_version',1),
            ('pcm_late_complete_version',False),('control_node',True)):
            bad=build();bad[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):periodic_body_profile(bad)
        bad=build();bad['pcm_service_timing_policy']['body_policy']['clock_us']=0
        with self.assertRaises(ValueError):periodic_body_profile(bad)

    def test_both_roles_and_mic_queries_use_negotiated_A_R_and_separate_extents(self):
        for role in (0,1):
            for secure in (False,True):
                raw,wire=fixture(role,secure)
                r=service_timing_observation(raw,7,19,2,role,wire,True,body_periodic=True)
                self.assertTrue(r['observation_pass'],(role,secure,r['checks'],r['errors']))
                self.assertEqual(r['native_bytes'],323);self.assertEqual(r['business_bytes'],320)
                self.assertFalse(r['body_policy']['header_owner_proven']);self.assertFalse(r['physical_bound_verified'])
                self.assertFalse(r['full_acceptance']);self.assertTrue(r['quality_without_rejection'])
                self.assertFalse(service_timing_observation(raw,7,19,2,role,wire,True)['observation_pass'])
                self.assertTrue(acceptance_observation(raw,7,19,323,body_periodic=True)['observation_pass'])
                with self.assertRaises(ValueError):acceptance_observation(raw,7,19,323)

    def test_public_observer_checks_crc_and_local_consumption_separately_from_RF(self):
        for role in (0,1):
            for node in (1,2):
                for secure in (False,True):
                    with self.subTest(role=role,node=node,secure=secure):
                        raw,_=fixture(role,secure,node);r=periodic_body_observation(raw,build(secure,node),7,19,2,role)
                        self.assertTrue(r['observation_pass'],r['checks']);self.assertEqual(r['node'],node)
                        self.assertEqual(r['source_actual_completion_span_us'],30000)
                        for k in ('full_acceptance','standard_RF_proven','header_owner_proven','per_frame_consumption_correlated',
                                  'reset_provenance_proven','installed_image_proven','physical_bound_verified'):
                            self.assertFalse(r[k],k)

    def test_coarse_radio_wrap_and_16bit_sdu_wrap_keep_absolute_local_source_axis(self):
        instant=2**30-65535*80
        for role in (0,1):
            for secure in (False,True):
                raw,wire=fixture(role,secure,instant=instant)
                r=periodic_body_observation(raw,build(secure),7,19,2,role)
                self.assertTrue(r['observation_pass'],(r['checks'],r['errors']))
                self.assertEqual([v['group'] for v in r['records']['SERVICE_T_WINDOW'] if not v['kind']],
                    [2**30-80,0,80,160])
                self.assertEqual(r['source_actual_completion_span_us'],30000)

    def test_public_observer_rejects_missing_provenance_inputs_content_and_ledger_mismatch(self):
        raw,_=fixture()
        for before,after in ((b'frame=0 bytes=320',b'frame=1 bytes=320'),(b'quality=0',b'quality=1'),
            (b'crc=',b'bad_crc='),(b'calibrated_max_us=0',b'calibrated_max_us=1'),(b'unverified=4',b'unverified=3'),
            (b'first_index=0 last_index=3',b'first_index=4 last_index=3'),(b'generated=4',b'generated=0'),
            (b'last-source-stream-actual-completion',b'observation-window'),(b'consumed=4 rx_used=0',b'consumed=3 rx_used=0')):
            with self.subTest(before=before):
                self.assertFalse(periodic_body_observation(raw.replace(before,after,1),build(),7,19,2,0)['observation_pass'])
        for marker in (b'[AUDIOCTRL] FAIL reason=1',b'APP|exception:',b'SP error!',b'[AUDIOPCM] TRACE_FAULT code=1'):
            self.assertFalse(periodic_body_observation(raw+marker+b'\n',build(),7,19,2,0)['observation_pass'])
        bad=build(True)
        self.assertFalse(periodic_body_observation(raw,bad,7,19,2,0)['checks']['manifest_MIC_matches_policy'])
        for tag in ('SERVICE_CHANNEL_READY','BODY_PERIODIC_POLICY','SOURCE_RUN','CONSUMPTION'):
            line=next(l for l in raw.splitlines(keepends=True) if (' '+tag+' ').encode() in l)
            for data in (raw+line,raw.replace(line,b'',1)):
                with self.subTest(tag=tag):
                    if tag=='SERVICE_CHANNEL_READY':
                        with self.assertRaises(ValueError):periodic_body_observation(data,build(),7,19,2,0)
                    else:self.assertFalse(periodic_body_observation(data,build(),7,19,2,0)['observation_pass'])
        for owners in ((True,19,2,0),(7,19,0,0),(7,19,2,True),(7,19,2,1)):
            with self.assertRaises(ValueError):periodic_body_observation(raw,build(),*owners)

    def test_late_dispatch_is_visible_without_turning_observation_integrity_into_quality(self):
        raw,_=fixture();raw=raw.replace(b'dispatches=300 late=0',b'dispatches=300 late=1')
        r=periodic_body_observation(raw,build(),7,19,2,0)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['quality_without_rejection']);self.assertFalse(r['full_acceptance'])

    def test_complete_sdu_receipt_is_not_replaced_by_later_native_copy_acceptance(self):
        raw,_=fixture();original=periodic_body_observation(raw,build(),7,19,2,0)
        self.assertTrue(original['receipt']['all_attempts_recorded']);self.assertTrue(original['checks']['complete_SDU_receipt_join'])
        line=next(v for v in raw.splitlines(keepends=True) if b'SERVICE_SDU_RECEIPT version=1 kind=0 slot=0 ' in v)
        for bad in (raw.replace(line,b'',1),raw+line,
            raw.replace(line,line.replace(b'parent=7',b'parent=6'),1),
            raw.replace(line,re.sub(rb'before_us=\d+ after_us=\d+',b'before_us=1 after_us=2',line),1),
            raw.replace(line,re.sub(rb'before_us=\d+ after_us=\d+',b'before_us=9995001 after_us=9995002',line),1)):
            r=periodic_body_observation(bad,build(),7,19,2,0)
            # Native copy brackets can remain valid while the actual complete
            # SDU claim is outside the window, missing or later than capture.
            self.assertTrue(r['checks']['owned_acceptance']);self.assertFalse(r['checks']['complete_SDU_receipt_join'])
            self.assertFalse(r['observation_pass'])

    def test_new_journal_manifest_requires_actual_copied_lifecycle_and_wire_records(self):
        raw,_=fixture();meta=build();meta['pcm_body_periodic_journal_version']=1
        self.assertFalse(periodic_body_observation(raw,meta,7,19,2,0)['observation_pass'])
        records=[]
        def add(kind,g,line,opcode=0,n=0,m=0):
            i=len(records);records.append(f'[AUDIOPCM] CONTROL_RECORD version=2 parent=7 seq={i} kind={kind} generation={g} captured_us={10000+i} opcode={opcode} bytes={n} reply_bytes={m} irq=0\n'+line+'\n')
        for op,state,g in ((0,1,19),(1,2,19),(2,3,19),(3,4,19),(4,3,20),(5,0,21)):
            add(0,g,f'[AUDIOPCM] EVENT type=0 op={op} result=0 state={state} sync=0 generation={g} irq=0')
        add(2,19,'[AUDIOCTRL] SERVICE_LOCAL opcode=3 error=0 request=030102 response=03010200 irq=0',3,3,4)
        add(2,19,'[AUDIOCTRL] SERVICE_LOCAL opcode=4 error=0 request=04020102 response=040201000200 irq=0',4,4,6)
        header=f'[AUDIOPCM] CONTROL_JOURNAL version=2 parent=7 generation=21 begin_us=1000 records={len(records)} capacity=48 record_bytes=48 dropped=0 invalid=0 clock_errors=0 saturated=0 batch_records=1 gate=disconnected-media-released-control-local-idle-timer-quiescent scope=deferred-control-occurrence-order irq=0\n'
        end=f'[AUDIOPCM] CONTROL_JOURNAL_END version=2 parent=7 records={len(records)} dropped=0 invalid=0 clock_errors=0 saturated=0 irq=0\n'
        data=raw+(header+''.join(records)+end).encode();r=periodic_body_observation(data,meta,7,19,2,0)
        self.assertTrue(r['observation_pass'],(r['checks'],r.get('control_journal')))
        for old,new in ((b'dropped=0',b'dropped=1'),(b'kind=2 generation=19',b'kind=2 generation=18'),
                        (b'op=3 result=0 state=4',b'op=3 result=0 state=3'),(b'LOCAL opcode=4',b'LOCAL opcode=3')):
            self.assertFalse(periodic_body_observation(data.replace(old,new,1),meta,7,19,2,0)['observation_pass'])
        for value in (True,None,'1',2):
            bad=dict(meta,pcm_body_periodic_journal_version=value)
            with self.assertRaises(ValueError):periodic_body_profile(bad)

    def test_readonly_cli_requires_explicit_build_and_owners_and_retains_hashes(self):
        with tempfile.TemporaryDirectory() as name:
            p=Path(name);u=p/'uart.bin';m=p/'manifest.json';u.write_bytes(fixture()[0]);m.write_text(json.dumps(build()))
            argv=['periodic-body',str(u),'--build',str(m),'--parent','7','--generation','19','--epoch','2','--role','0']
            output=io.StringIO()
            with contextlib.redirect_stdout(output):self.assertEqual(main(argv),0)
            r=json.loads(output.getvalue());self.assertEqual(len(r['input_sha256']),64);self.assertEqual(len(r['build_manifest_sha256']),64)
            for bad in (argv[:-2],argv+['--late-complete'],argv+['--native'],argv+['--period-us','20000']):
                with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):main(bad)
            m.write_text('{}');output=io.StringIO()
            # Invalid metadata must be diagnosed before even reading the UART.
            argv[1]=str(p/'absent.uart')
            with contextlib.redirect_stdout(output):self.assertEqual(main(argv),2)
            self.assertIn('explicit periodic BODY',json.loads(output.getvalue())['error'])

    def test_version_owner_wire_policy_callback_extent_and_collection_corruption_fail(self):
        raw,wire=fixture()
        for old,new in ((b'version=3 anchor_us',b'version=2 anchor_us'),(b'timing=conditional',b'timing=local'),
            (b'RF_unique_head=unknown',b'RF_unique_head=proven'),(b'body=323',b'body=320'),(b'mic=0',b'mic=4'),
            (b'quantum_us=125',b'quantum_us=126'),(b'physical_bound_verified=0',b'physical_bound_verified=1'),
            (b'policy=1 anchor=6875',b'policy=1 anchor=8000'),(b'native_epoch=2',b'native_epoch=1'),
            (b'version=1 parent=7 generation=19',b'version=1 parent=7 generation=18'),
            (b'bytes=323',b'bytes=320'),(b'bytes=320',b'bytes=323'),(b'ordinal=0',b'ordinal=1'),
            (b'setup_us=1000',b'setup_us=0'),(b'ready_radius_us=2375',b'ready_radius_us=0')):
            with self.subTest(old=old):
                r=service_timing_observation(raw.replace(old,new,1),7,19,2,0,wire,True,body_periodic=True)
                self.assertFalse(r['observation_pass'])
        for off,width,value in ((120,24,8000),(144,24,6000),(304,11,320),(173,1,0),(264,20,5000)):
            b=int.from_bytes(wire,'little');w=((b&~(((1<<width)-1)<<off))|(value<<off)).to_bytes(56,'little')
            self.assertFalse(service_timing_observation(raw,7,19,2,0,w,True,body_periodic=True)['observation_pass'])
        for tag in ('BODY_TRANSPORT','BODY_PERIODIC_POLICY','SERVICE_T_CAPTURE','TX_ACCEPT','SAMPLE'):
            line=next(l for l in raw.splitlines(keepends=True) if (' '+tag+' ').encode() in l)
            for bad in (raw+line,raw.replace(line,b'',1)):
                self.assertFalse(service_timing_observation(bad,7,19,2,0,wire,True,body_periodic=True)['observation_pass'])
        for kwargs in ({'source_budget':False,'body_periodic':True},{'source_budget':True,'body_periodic':1}):
            with self.assertRaises(ValueError):service_timing_observation(raw,7,19,2,0,wire,**kwargs)
        self.assertFalse(service_timing_observation(raw,7,19,2,0,wire,True,1,body_periodic=True)['observation_pass'])


if __name__=='__main__':unittest.main()
