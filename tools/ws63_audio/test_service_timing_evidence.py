"""Counterexamples for explicit conditional service timing, no hardware claim."""
import re
import unittest
import contextlib
import io
import json
from pathlib import Path
import tempfile
from service_timing_evidence import linked_service_timing,service_timing_observation,failed_service_timing_observation,linked_deferred_reporting,periodic_cause_observation,receive_budget_observation
from pcm_profile import expected_wire,campaign_profile
from service_timing_evidence import linked_receive_admission,receive_admission_observation,stop_acceptance_observation
from rx_identity_evidence import conditional_task_window
import test_tx_acceptance_evidence as tx_fixture
from test_pcm_profile import high_pcm_build


def selected_build():
    return dict(high_pcm_build(),pcm_service_timing_experiment=True,pcm_tx_checked_copy_experiment=True,
        pcm_tx_acceptance_audit=True,pcm_tx_origin_audit=True,pcm_source_lead_us=0,
        pcm_source_5ms_lead_experiment=False,pcm_duration_ms=3000,pcm_1440_event_margin='first1',
        pcm_service_timing_policy=dict(version=1,anchor_us=8000,reference_us=6000,source_phase_us=2000,
            setup_us=1000,dispatch_grace_us=2000,physical_bound_verified=False))


def fixture(role=0):
    data,_=tx_fixture.CollectionPhase.trace(role)
    # Modify independent literal RX fixtures to the accepted A8/R6 transaction.
    lines=[];rx_due={}
    for line in data.decode().splitlines():
        tag=line.split()[1]
        fields=dict(x.split('=',1) for x in line.split()[2:])
        if tag=='RX_IDENTITY':fields['delivery']=str((int(fields['delivery'])+64)%2**30)
        if tag=='RX_IDENTITY_PROFILE':fields.update(anchor_us='8000',reference_us='6000')
        if tag=='RX_TASK_WINDOW':
            for k in ('earliest_us','latest_us','delta_us'):fields[k]=str(int(fields[k])+8000)
            rx_due[int(fields['slot'])]=int(fields['latest_us'])
        if tag in ('SOURCE_SCHEDULE','TX_ORIGIN','TX_ACCEPT') and 'deadline_us' in fields:
            fields['deadline_us']=str(int(fields['deadline_us'])+6)
        if tag=='SOURCE_SCHEDULE':fields['scheduled_us']=str(int(fields['scheduled_us'])+6)
        lines.append('[AUDIOPCM] '+tag+' '+' '.join(k+'='+v for k,v in fields.items()))
    def row(tag,fields):lines.append('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in fields.items()))
    row('SERVICE_TIMING_SCOPE',dict(generation=7,source_generation=19,version=1,anchor_us=8000,reference_us=6000,
        phase_us=2000,setup_us=1000,grace_us=2000,attempts=4,accepted=4,rejected=0,rx_mapped=300,
        clock_errors=0,origins=1,origin_valid=1,samples=4,bound_verified=0,irq=0))
    for kind,i in [(1,0)]+[(0,i) for i in range(4)]:
        base=10000000+i*10000;counter=65534+i;group=(10000+counter*80)%2**30
        offset=52 if kind else 30;before=base-offset*125
        capture=dict(slot=i,kind=kind,generation=7,source_generation=19,ticket=0 if kind else i+1,
            current=counter,counter=counter,observed_us=before+7,before_us=before,after_us=before+5,
            local=(group+(400 if role else 0)-offset)%2**30,remote=(group-offset)%2**30,fine=0,irq=0)
        reference=dict(slot=i,kind=kind,generation=7,owner=7,sequence=100+i,event=counter%65536,remote=group,
            local=(group+(400 if role else 0))%2**30,fine=0,interval=80,observed_us=before-500,role=role,irq=0)
        p=conditional_task_window(dict(capture,local_tick=capture['local'],remote_fine=0),reference,group)
        window=dict(slot=i,kind=kind,generation=7,counter=counter,group=group,earliest_us=p['earliest_us'],
            latest_us=p['latest_us'],after_us=p['latest_us']-6000,through_us=p['earliest_us']-1000,irq=0)
        for tag,r in (('SERVICE_T_CAPTURE',capture),('SERVICE_T_REFERENCE',reference),('SERVICE_T_WINDOW',window)):row(tag,r)
        if not kind:row('TX_COLLECT',dict(slot=i,generation=7,source_generation=19,ticket=i+1,targeted=1,valid=1,
            target=counter,after_us=window['after_us'],through_us=window['through_us'],wire=counter,irq=0))
        else:row('SOURCE_ORIGIN',dict(generation=19,producer_us=before-100,origin_us=window['after_us']+2000,
            pending=0,waiting=0,period_us=10000,lead_us=0,irq=0))
    row('RX_R1_SCOPE',dict(generation=7,source_generation=19,epoch=5,held=300,dispatches=300,late=0,
        incomplete=0,rejected_late=0,clock_errors=0,backwards=0,samples=4,irq=0))
    for i in range(4):
        row('RX_R1_SAMPLE',dict(slot=i,generation=7,source_generation=19,epoch=5,group=65534+i,
            due_us=rx_due[i],deadline_us=rx_due[i]+2000,observed_us=rx_due[i]+40,bytes=1440,status=0,irq=0))
        row('SAMPLE',dict(seq=(65534+i)%65536,bytes=1440,capture_us=rx_due[i]+100,generation=19,irq=0))
    return ('\n'.join(lines)+'\n').encode(),expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3,margin_mode='first1',service_timing=True)


def source_budget_fixture(role=0):
    raw,wire=fixture(role);lines=[]
    for line in raw.decode().splitlines():
        tag=line.split()[1];f=dict(p.split('=',1) for p in line.split()[2:])
        if tag=='SERVICE_TIMING_SCOPE':f.update(version='2',phase_us='250')
        if tag=='SOURCE_ORIGIN':
            f['origin_us']=str(int(f['origin_us'])-1750);f['producer_us']=str(int(f['producer_us'])-500)
        if tag=='SERVICE_T_CAPTURE' and f['kind']=='1':
            # Capture500us earlier as well: retain the real >=1ms startup
            # lead gate instead of weakening it for the earlier source phase.
            for k in ('before_us','after_us','observed_us'):f[k]=str(int(f[k])-500)
            for k in ('local','remote'):f[k]=str((int(f[k])-4)%2**30)
        if tag=='SERVICE_T_REFERENCE' and f['kind']=='1':f['observed_us']=str(int(f['observed_us'])-500)
        if tag=='SOURCE_SCHEDULE':f['scheduled_us']=str(int(f['scheduled_us'])-1750)
        if tag in ('SOURCE_SCHEDULE','TX_ORIGIN','TX_ACCEPT'):f['deadline_us']=str(int(f['deadline_us'])-1750)
        lines.append('[AUDIOPCM] '+tag+' '+' '.join(k+'='+v for k,v in f.items()))
    # Literal independent vector: opening9994006, cutoff9998874,
    # opposite periodic RX earliest9997874. 250+3000+500 leaves118us;
    # the next125us-aligned phase375 would miss by7us.
    lines.append('[AUDIOPCM] SOURCE_PHASE_BUDGET generation=7 source_generation=19 checks=1 failures=0 valid=1 minimum_us=250 preferred_us=2000 quantum_us=125 source_job_us=3000 handoff_us=500 phase_us=250 due_us=9994256 source_end_us=9997256 rx_ready_us=9997756 collection_slack_us=1618 receive_slack_us=118 irq=0')
    return ('\n'.join(lines)+'\n').encode(),wire


class RetainedRxWait(unittest.TestCase):
    @staticmethod
    def fixture():
        from test_relay_source import fixture as relay
        from test_wake_budget_evidence import line
        data=(b'[AUDIOCTRL] BOOT fixture\n[AUDIOPCM] BOOT fixture\n'
              b'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=7 epoch=3 role=0 wire='+
              expected_wire(10000).hex().encode()+b'\n'+relay(post=True,retained=True))
        # Keep one unrelated failure. The second admission sees the returned
        # post that was running at the first admission.
        data=data.replace(b'admission_late=1 dispatch_late=1',b'admission_late=2 dispatch_late=0')
        data=data.replace(b'late=1 incomplete=1 rejected_late=1',b'late=0 incomplete=1 rejected_late=2')
        data=data.replace(b'ordinal=1 kind=2',b'ordinal=1 kind=1').replace(b'length=1440 status=2',b'length=320 status=2')
        data=data.replace(b'observed_us=10112300 length=0',b'observed_us=10112300 length=320')
        data=b''.join(row.replace(b'epoch=1 ',b'epoch=2 ') if row.startswith(
            (b'[AUDIOPCM] R1_FAILURE_',b'[AUDIOPCM] RX_R1_SCOPE ')) else row for row in data.splitlines(keepends=True))
        data+=line('R1_RX_CHAIN_SCOPE',version=1,parent=7,admission_late=2,captured=2,omitted=0,invalid=0,capacity=4,irq=0).encode()
        for i,(begin,take) in enumerate(((10099950,10100060),(10109000,10111020))):
            data+=line('R1_RX_CHAIN',version=1,slot=i,parent=7,generation=19,epoch=2,ordinal=i,
                native_parent=7,native_rx_epoch=2,handle=3,event=100+i,sed_group=100+i,air_control=0,
                native_base=100+i,enqueue_before_us=begin,enqueue_after_us=begin+5,dequeued_us=take,
                preproject_us=take+4,projected_us=take+20,time_valid=1,irq=0).encode()
        return data

    @staticmethod
    def observe(data,late=(0,2),*,wake=False,irq_windows=False,**overrides):
        from unittest.mock import patch
        from test_relay_source import selected_relay
        from service_timing_evidence import periodic_body_rx_wait_observation,periodic_body_rx_wake_observation
        # Keep the real two-cycle, R1, source, RX-chain and interval parsers.
        child=dict(observation_pass=True,records=dict(child=dict(generation=7,epoch=3,iob=3)))
        native=dict(observation_pass=True,deltas=[dict(push_late=n) for n in late],records=dict(CYCLE_NATIVE=[
            dict(parent=7,generation=g,native_epoch=3,rx_epoch=e) for g,e in ((18,1),(19,2))]))
        with patch('secure_pcm_evidence.child_install_observation',return_value=child), \
                patch('pcm_restart_evidence.cycle_native_observation',return_value=native):
            reader=periodic_body_rx_wake_observation if wake else periodic_body_rx_wait_observation
            return reader(data,dict(selected_relay(),**overrides),7,19,3,0,
                          **(dict(irq_windows=True) if irq_windows else {}))

    def test_exact_previous_tail_and_post_gap_use_publication_bracket(self):
        r=self.observe(self.fixture())
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual((r['admission_late'],r['captured'],r['omitted'],r['classified']),(2,2,0,2))
        gap,tail=r['rows']
        self.assertEqual((gap['bucket'],tail['bucket']),('previous_post_exited','previous_tail_overlap'))
        self.assertEqual(gap['crossing']['queue_wait_us'],[105,110])
        self.assertEqual(gap['publication_end_to_post_enqueue_begin_us'],35)
        self.assertEqual(tail['host_post_context']['publication_to_previous_host_exit_us'],1095)
        self.assertEqual(tail['crossing']['offsets_us']['fifo_dequeue'],1020)
        self.assertEqual((tail['take_to_preproject_us'],tail['projection_wall_us'],tail['projection_to_decision_us']),(4,16,1260))
        self.assertFalse(tail['host_post_context']['post_submission_attributable_to_this_rx'])
        self.assertFalse(any(r[k] for k in ('causation_proven','rf_proven','full_acceptance','physical_bound_verified')))

    def test_same_post_and_ambiguous_boundaries(self):
        raw=self.fixture()
        for begin,bucket in ((10100051,'same_post'),(10100050,'unknown'),(10100047,'unknown'),
                             (10099890,'unknown'),(10099885,'unknown'),(10099800,'unknown')):
            data=raw.replace(b'enqueue_before_us=10099950 enqueue_after_us=10099955',
                f'enqueue_before_us={begin} enqueue_after_us={begin+5}'.encode())
            r=self.observe(data)
            self.assertTrue(r['observation_pass'],r)
            self.assertEqual(r['rows'][0]['bucket'],bucket,begin)
            self.assertEqual(r['full_failure_coverage'],bucket!='unknown')
        data=raw.replace(b'enqueue_before_us=10109000 enqueue_after_us=10109005',
            b'enqueue_before_us=10100089 enqueue_after_us=10100094')
        self.assertEqual(self.observe(data)['rows'][1]['bucket'],'unknown')

    def test_missing_previous_entry_is_not_inferred_from_exit_or_nearby_post(self):
        raw=self.fixture()
        for tag in (b'R1_SOURCE_POST ',b'R1_RELAY_JOB '):
            old,unknown=[x for x in raw.splitlines() if tag in x][1:]
            raw=raw.replace(old,unknown.replace(b'slot=2 post=102',b'slot=1 post=101'))
        r=self.observe(raw)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['rows'][1]['reason'],'previous_entry_unobserved')
        self.assertEqual(r['counts']['unknown'],1)
        self.assertFalse(r['full_failure_coverage'])

    def test_slot_after_other_failure_uses_its_own_previous_post(self):
        raw=self.fixture()
        raw=b''.join(row for row in raw.splitlines(keepends=True) if b' R1_RX_CHAIN version=1 slot=0 ' not in row)
        raw=raw.replace(b'admission_late=2 dispatch_late=0 incomplete=1',b'admission_late=1 dispatch_late=0 incomplete=2')
        raw=raw.replace(b'incomplete=1 rejected_late=2',b'incomplete=2 rejected_late=1')
        raw=raw.replace(b'ordinal=0 kind=1',b'ordinal=0 kind=3').replace(b'observed_us=10100100 length=320',b'observed_us=10100100 length=0')
        raw=raw.replace(b'admission_late=2 captured=2',b'admission_late=1 captured=1')
        r=self.observe(raw,late=(0,1))
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual([(v['record']['slot'],v['source_post']['slot'],v['bucket']) for v in r['rows']],
            [(1,1,'previous_tail_overlap')])

    def test_foreign_publication_and_corrupt_post_evidence(self):
        raw=self.fixture()
        r=self.observe(raw.replace(b'enqueue_before_us=10099950',b'enqueue_before_us=8000000'))
        self.assertFalse(r['observation_pass'])
        self.assertEqual(r['counts']['conflict'],1)
        self.assertFalse(r['full_failure_coverage'])
        foreign=b''.join(row.replace(b'generation=19 ',b'generation=18 ') if
            b' R1_SOURCE_POST ' in row or b' R1_RELAY_JOB ' in row else row for row in raw.splitlines(keepends=True))
        r=self.observe(foreign)
        self.assertEqual(r['counts']['conflict'],2)
        self.assertFalse(r['observation_pass'])
        for bad in (raw+b'[AUDIOPCM] BOOT other\n',raw.replace(b'epoch=3 role=0',b'epoch=3 role=1'),
                    raw.replace(b'previous_post=100 ',b'previous_post=99 '),
                    raw.replace(b'R1_SOURCE_POST version=1 slot=1',b'R1_SOURCE_POST version=1 slot=0'),
                    raw.replace(b'native_rx_epoch=2',b'native_rx_epoch=1'),
                    raw.replace(b'CYCLE_TIME version=2 index=0',b'CYCLE_TIME version=2 index=1')):
            r=self.observe(bad)
            self.assertFalse(r['observation_pass'])
            self.assertFalse(r['rows'])
        self.assertFalse(self.observe(raw,pcm_rx_admission_trace_version=0)['observation_pass'])

    def test_omitted_admissions_are_never_bucketed(self):
        raw=self.fixture()
        raw+=b''.join(row.replace(b'slot=2 ',b'slot=3 ').replace(b'ordinal=2 ',b'ordinal=3 ').replace(
            b'group=102 ',b'group=103 ') for row in raw.splitlines(keepends=True) if b' R1_' in row and b'slot=2 ' in row)
        raw=raw.replace(b'seen=3 admission_late=2 dispatch_late=0 incomplete=1 samples=3 omitted=0',
            b'seen=5 admission_late=3 dispatch_late=0 incomplete=2 samples=4 omitted=1')
        raw=raw.replace(b'epoch_seen=3 ',b'epoch_seen=5 ').replace(b'incomplete=1 rejected_late=2',b'incomplete=2 rejected_late=3')
        raw=raw.replace(b'admission_late=2 captured=2 omitted=0',b'admission_late=3 captured=2 omitted=1')
        r=self.observe(raw,late=(0,3))
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual((r['admission_late'],r['captured'],r['omitted'],sum(r['counts'].values())),(3,2,1,2))
        self.assertFalse(r['full_failure_coverage'])
        self.assertEqual([(c['generation'],c['admission_late'],c['captured'],c['omitted'])
            for c in r['cycles']],[(18,0,0,0),(19,3,2,1)])
        for late in ((0,2),(2,1)):
            self.assertFalse(self.observe(raw,late=late)['observation_pass'])


class RetainedRxWake(unittest.TestCase):
    @staticmethod
    def fixture(**first):
        from test_wake_budget_evidence import line
        data=RetainedRxWait.fixture()
        for i in range(2):
            fields=dict(version=1,slot=i,parent=7,generation=19,epoch=2,ordinal=i,group=100+i,
                notify_token=102+i,notify_post=99+i,dirty=0,state=5 if i else 0,route=2 if i else 4,
                take_token=103+i,take_post=100+i,reserve_us=10110150 if i else 10099980,
                coalesced=0,prepare_kicks=0,cancelled=0,valid=1,irq=0)
            if not i:fields.update(first)
            data+=line('R1_RX_WAKE',**fields).encode()
        return data

    @staticmethod
    def observe(data,**overrides):
        build=dict(pcm_rx_wake_drain_version=4,pcm_source_prepare_version=1)
        build.update(overrides)
        return RetainedRxWait.observe(data,wake=True,**build)

    def test_wake_is_opt_in_and_does_not_claim_wake_causality(self):
        raw=self.fixture()
        self.assertEqual(RetainedRxWait.observe(raw),RetainedRxWait.observe(RetainedRxWait.fixture()))
        r=self.observe(raw)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual([v['route'] for v in r['rows']],['event_written','active_deferred'])
        self.assertEqual([v['publication_end_to_reserve_us'] for v in r['rows']],[25,1145])
        self.assertEqual([v['reserve_to_post_enqueue_us'] for v in r['rows']],[10,50])
        self.assertFalse(any(r[k] for k in ('causation_proven','rf_proven','full_acceptance','physical_bound_verified')))
        for code,route in ((1,'disabled'),(5,'event_write_error')):
            self.assertEqual(self.observe(self.fixture(route=code))['rows'][0]['route'],route)

    def test_reserved_producer_has_an_older_post_counter(self):
        r=self.observe(self.fixture(notify_token=103,state=3,reserve_us=10099930,coalesced=1))
        self.assertTrue(r['observation_pass'],r)
        first=r['rows'][0]
        self.assertTrue(first['same_reservation'])
        self.assertEqual(first['publication_end_to_reserve_us'],-25)
        self.assertEqual(first['reserve_to_post_enqueue_us'],60)
        self.assertEqual(first['receipt']['notify_post'],99)
        self.assertEqual(first['receipt']['take_post'],100)

    def test_queued_and_active_notifications_keep_their_own_boundaries(self):
        raw=self.fixture(notify_token=103,notify_post=100,state=1,route=3)
        self.assertFalse(self.observe(raw)['observation_pass'])  # before the claimed enqueue
        queue=b'enqueue_before_us=10100010 enqueue_after_us=10100015'
        raw=raw.replace(b'enqueue_before_us=10099950 enqueue_after_us=10099955',queue)
        self.assertEqual(self.observe(raw)['rows'][0]['route'],'queued_deferred')
        active=raw.replace(b'state=1 route=3',b'state=5 route=2')
        self.assertFalse(self.observe(active)['observation_pass'])  # before Host entry
        active=active.replace(queue,b'enqueue_before_us=10100051 enqueue_after_us=10100056')
        self.assertEqual(self.observe(active)['rows'][0]['route'],'active_deferred')
        self.assertFalse(self.observe(active.replace(b'notify_token=103 notify_post=100',
            b'notify_token=102 notify_post=100'))['observation_pass'])

    def test_wake_rejects_missing_ambiguous_or_impossible_receipts(self):
        raw=self.fixture()
        for damaged in (RetainedRxWait.fixture(),raw+raw.splitlines(keepends=True)[-1],
                        raw.replace(b'group=100 notify_token',b'group=100 group=100 notify_token'),
                        raw.replace(b'notify_token=102',b'notify_token=bad')):
            self.assertFalse(self.observe(damaged)['observation_pass'])
        for changes in (dict(valid=0),dict(irq=1),dict(epoch=1),dict(generation=18),dict(group=101),
                        dict(slot=1),dict(ordinal=1),dict(take_post=99),dict(notify_token=104),
                        dict(reserve_us=0),dict(reserve_us=10099991),dict(notify_token=103),
                        dict(state=4),dict(state=7),dict(state=13,route=2),dict(route=3),
                        dict(state=1,route=2),dict(dirty=128),dict(prepare_kicks=1),dict(cancelled=2),
                        dict(extra=0),dict(coalesced=2**32),dict(take_token=104)):
            self.assertFalse(self.observe(self.fixture(**changes))['observation_pass'],changes)
        for kwargs in (dict(pcm_source_prepare_version=True),dict(pcm_rx_wake_drain_version=3)):
            self.assertFalse(self.observe(raw,**kwargs)['observation_pass'])


class InterPostIrq(unittest.TestCase):
    versions=dict(pcm_host_wall_version=1,pcm_rx_reserve_irq_version=1,pcm_runtime_irq_totals_version=2)

    def test_firmware_marker_and_paired_ownership(self):
        from pcm_profile import rx_reserve_irq_policy,periodic_body_capture_profile
        owner=dict(self.versions,pcm_rx_wake_drain_version=4)
        marker=b'[AUDIOPCM] R1_RX_GAP version=1 slot=%u'
        self.assertEqual(rx_reserve_irq_policy(owner,marker),self.versions)
        self.assertEqual(rx_reserve_irq_policy(dict(pcm_host_wall_version=1),b''),{})
        for build,raw in ((owner,b''),({},marker),(self.versions,marker),
                          (dict(owner,pcm_runtime_irq_totals_version=1),marker),
                          (dict(owner,pcm_rx_reserve_irq_version=True),marker)):
            with self.assertRaises(ValueError):rx_reserve_irq_policy(build,raw)
        with self.assertRaisesRegex(ValueError,'matching inter-post'):
            periodic_body_capture_profile({'23121301':dict(owner,node=1),'23121305':dict(node=2)})

    def rows(self):
        from test_wake_budget_evidence import line
        data=RetainedRxWake.fixture()
        for i in range(2):
            data+=line('R1_RX_GAP',version=1,slot=i,parent=7,generation=19,epoch=2,ordinal=i,group=100+i,
                       prior_parent=7,prior_gen=19,exit_token=102+i,reserve_token=103+i,
                       exit_irq_us=2**32-60 if not i else 50,reserve_irq_us=20 if not i else 83,irq=0).encode()
        return data

    def test_counter_wrap_and_previous_tail(self):
        result=RetainedRxWake.observe(self.rows(),**self.versions)
        self.assertTrue(result['observation_pass'],result)
        first,second=[x['interpost'] for x in result['rows']]
        self.assertEqual(first['bounds'],dict(interpost_us=90,interpost_irq_us=80,
            publication_to_reserve_us=25,tracked_irq_us=[15,25],outside_tracked_irq_us=[0,10],
            advance_needed_us=101,tracked_irq_too_short=True))
        self.assertIsNone(second['bounds'])
        self.assertEqual(second['reason'],'not_between_exit_and_reservation')
        self.assertNotIn('interpost',RetainedRxWake.observe(RetainedRxWake.fixture())['rows'][0])

    def parts(self,**first):
        from test_wake_budget_evidence import line
        data=self.rows().replace(b'R1_RX_GAP version=1',b'R1_RX_GAP version=2')
        for i in range(2):
            fields=dict(version=1,slot=i,parent=7,generation=19,exit=102+i,reserve=103+i)
            if i:
                fields.update(x47=30,x27=10,xo=10,xn=4,r47=50,r27=21,ro=12,rn=8)
            else:
                fields.update(x47=2**32-68,x27=5,xo=3,xn=2**32-2,r47=2,r27=9,ro=9,rn=1)
                fields.update(first)
            data+=line('R1_IRQ_PART',**fields,irq=0).encode()
        return data

    def test_paired_versions_and_companion_are_both_required(self):
        from pcm_profile import periodic_body_capture_profile,rx_reserve_irq_policy
        old=dict(self.versions,pcm_rx_wake_drain_version=4)
        v2=dict(old,pcm_rx_reserve_irq_version=2)
        marker=b'R1_RX_GAP version=2 slot=%u'
        part=b'R1_IRQ_PART version=1 slot=%u'
        self.assertEqual(rx_reserve_irq_policy(v2,marker+part)['pcm_rx_reserve_irq_version'],2)
        for owner,raw in ((old,marker+part),({},part),(v2,marker),(v2,part),(v2,marker+part+part),
                          (v2,marker+part.replace(b'=1 ',b'=2 ')),(dict(v2,pcm_rx_reserve_irq_version=3),b'')):
            with self.assertRaises(ValueError):rx_reserve_irq_policy(owner,raw)
        with self.assertRaisesRegex(ValueError,'matching inter-post'):
            periodic_body_capture_profile({'23121301':dict(old,node=1),'23121305':dict(v2,node=2)})

    def test_entry_manifest_and_signed_profile(self):
        from pcm_profile import periodic_body_capture_profile,rx_reserve_irq_policy
        old=dict(self.versions,pcm_rx_wake_drain_version=4,pcm_rx_reserve_irq_version=2)
        owner=dict(old,pcm_rx_entry_irq_version=1)
        marker=b'R1_RX_GAP version=2 slot=%u R1_IRQ_PART version=1 slot=%u '
        extra=b'R1_ENTRY_IRQ version=1 slot=%u'
        self.assertEqual(rx_reserve_irq_policy(owner,marker+extra)['pcm_rx_entry_irq_version'],1)
        self.assertNotIn('pcm_rx_entry_irq_version',rx_reserve_irq_policy(old,marker))
        for build,image in ((owner,marker),(old,marker+extra),(owner,marker+extra+extra),
                (owner,marker+extra.replace(b'=1 ',b'=2 ')),(dict(owner,pcm_rx_reserve_irq_version=1),None)):
            with self.assertRaises(ValueError):rx_reserve_irq_policy(build,image)
        for version in (False,True,0,2,None,'1'):
            with self.assertRaises(ValueError):rx_reserve_irq_policy(dict(owner,pcm_rx_entry_irq_version=version))
        with self.assertRaisesRegex(ValueError,'matching inter-post'):
            periodic_body_capture_profile({'23121301':dict(owner,node=1),'23121305':dict(old,node=2)})

    def entries(self,current=True):
        from test_wake_budget_evidence import line
        data=self.parts()
        if current:
            data=data.replace(b'notify_token=102 notify_post=99 dirty=0 state=0',
                              b'notify_token=103 notify_post=99 dirty=0 state=3')
            data=data.replace(b'reserve_us=10099980',b'reserve_us=10099930')
            data=data.replace(b'exit_irq_us=4294967236',b'exit_irq_us=4294967286')
            data=data.replace(b'x47=4294967228',b'x47=4294967278')
        for i in range(2):
            v=dict(post=100,token=103,at_us=10100050,total=24,gle=4,timer=10,other=10,n=2)
            if not current and not i:v=dict.fromkeys(v,0)
            data+=line('R1_ENTRY_IRQ',version=1,slot=i,parent=7,generation=19,epoch=2,ordinal=i,
                       group=100+i,**v,irq=0).encode()
        return data

    def test_same_entry_splits_adjacent_reservation_and_exit(self):
        versions=dict(self.versions,pcm_rx_reserve_irq_version=2,pcm_rx_entry_irq_version=1)
        review=RetainedRxWake.observe(self.entries(),**versions)
        self.assertTrue(review['observation_pass'],review)
        entry=review['entry_irq']
        self.assertTrue(entry['exercised'])
        self.assertFalse(entry['causation_proven'] or entry['full_acceptance'])
        current,previous=entry['rows']
        self.assertEqual((current['scope'],previous['scope']),('reservation_to_entry','previous_entry_to_exit'))
        self.assertEqual(current['window']['tracked_irq_us'],[0,4])
        self.assertEqual(previous['window']['tracked_irq_us'],[0,26])
        self.assertTrue(current['tracked_irq_too_short'])
        self.assertEqual(current['record']['post'],previous['record']['post'])
        self.assertNotEqual(current['record']['post'],review['rows'][0]['receipt']['notify_post'])
        no_owner=RetainedRxWake.observe(self.entries(current=False),**versions)
        self.assertTrue(no_owner['observation_pass'],no_owner)
        self.assertEqual(no_owner['entry_irq']['covered'],1)
        self.assertIsNone(no_owner['entry_irq']['rows'][0]['window'])
        older=RetainedRxWake.observe(self.entries().replace(b'prior_gen=19 ',b'prior_gen=18 '),**versions)
        self.assertTrue(older['observation_pass'],older)
        self.assertEqual(older['entry_irq']['rows'][1]['reason'],'previous_owner_differs')

    def test_reject_malformed_unmatched_or_missing_host_entry(self):
        old=dict(self.versions,pcm_rx_reserve_irq_version=2)
        versions=dict(old,pcm_rx_entry_irq_version=1)
        raw=self.entries()
        self.assertFalse(RetainedRxWake.observe(raw,**old)['observation_pass'])
        one=raw[raw.rfind(b'[AUDIOPCM] R1_ENTRY_IRQ'):]
        prefix=raw[:-len(one)]
        for bad in (self.parts(),raw[:-9],prefix,raw+one,raw.replace(b'total=24 ',b'total=25 '),
                    raw.replace(b'total=24 gle=4 ',b'total=25 gle=5 ',1),
                    raw.replace(b'total=24 gle=4 ',b'total=23 gle=3 ',1),
                    raw.replace(b'total=24 gle=4 ',b'total=244 gle=224 '),
                    raw.replace(b'n=2 irq=0',b'n=4294967296 irq=0'),
                    prefix+one.replace(b'parent=7 ',b'parent=8 '),
                    prefix+one.replace(b'post=100 ',b'post=99 '),
                    prefix+one.replace(b'token=103 ',b'token=102 '),
                    prefix+one.replace(b'at_us=10100050 ',b'at_us=10100051 '),
                    self.entries(False).replace(b'post=0 token=0 at_us=0',b'post=100 token=0 at_us=0')):
            self.assertFalse(RetainedRxWake.observe(bad,**versions)['observation_pass'])
    def test_entry_not_all_waits_have_a_right_edge(self):
        from service_timing_evidence import _rx_entry_irqs
        empty=_rx_entry_irqs(b'',dict(rows=[],omitted=0),[])
        self.assertFalse(empty['exercised'])
        self.assertFalse(empty['full_acceptance'])
        with self.assertRaises(ValueError):_rx_entry_irqs(self.entries(),dict(rows=[],omitted=0),[])
        versions=dict(self.versions,pcm_rx_reserve_irq_version=2,pcm_rx_entry_irq_version=1)
        raw=self.entries().replace(b'notify_post=99 dirty=0 state=3 route=4',b'notify_post=100 dirty=0 state=5 route=2')
        raw=raw.replace(b'enqueue_before_us=10099950 enqueue_after_us=10099955',
                        b'enqueue_before_us=10100051 enqueue_after_us=10100056')
        result=RetainedRxWake.observe(raw,**versions)
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['entry_irq']['rows'][0]['reason'],'publication_after_entry')
        self.assertIsNone(result['entry_irq']['rows'][0]['window'])

    def test_irq_class_wrap_ownership_and_conservation(self):
        versions=dict(self.versions,pcm_rx_reserve_irq_version=2)
        raw=self.parts()
        report=RetainedRxWake.observe(raw,**versions)
        self.assertTrue(report['observation_pass'],report)
        first,last=[x['interpost'] for x in report['rows']]
        self.assertEqual(first['bounds']['outer'],dict(completed_mod32=3,
            interpost_us=dict(irq47=70,irq27=4,other=6),
            publication_to_reserve_us=dict(irq47=[5,25],irq27=[0,4],other=[0,6])))
        self.assertIsNone(last['bounds'])
        previous=RetainedRxWake.observe(raw.replace(b'prior_gen=19 ',b'prior_gen=18 '),**versions)
        self.assertTrue(previous['observation_pass'])
        self.assertIsNone(previous['rows'][0]['interpost']['bounds'])
        self.assertFalse(RetainedRxWake.observe(raw,**self.versions)['observation_pass'])
        for bad in (self.rows(),raw.rsplit(b'[AUDIOPCM]',1)[0],raw+raw[raw.rfind(b'[AUDIOPCM]'):],
                    self.parts(slot=1),self.parts(parent=6),self.parts(generation=18),
                    self.parts(exit=101),self.parts(reserve=102),self.parts(rn=2**32),
                    self.parts(xo=2,ro=8),self.parts(r47=0,r27=0,ro=20)):
            self.assertFalse(RetainedRxWake.observe(bad,**versions)['observation_pass'])

    def test_optional_stream_timer_and_same_post_irq_window(self):
        versions=dict(self.versions,pcm_rx_reserve_irq_version=2)
        def extra(line):
            if b'R1_FAILURE_SAMPLE ' in line:
                return line.replace(b' irq=',b' complete_us=0 held_us=0 irq=')
            if b'R1_FAILURE_TIMER ' in line:
                return (line.replace(b' irq=',b' arm_origin=2 fire_origin=2 irq=')
                        .replace(b'due_us=10100000',b'due_us=10099900')
                        .replace(b'fire_us=10100010',b'fire_us=10099979'))
            return line
        data=b''.join(extra(line) for line in self.parts().splitlines(keepends=True))
        ordinary=RetainedRxWake.observe(data,**versions)
        self.assertTrue(ordinary['observation_pass'],ordinary)
        self.assertNotIn('irq_windows',ordinary)
        result=RetainedRxWake.observe(data,irq_windows=True,**versions)
        self.assertTrue(result['observation_pass'],result)
        review=result.pop('irq_windows')
        self.assertEqual(ordinary,result)
        self.assertFalse(review['causation_proven'])
        first,last=review['rows']
        self.assertEqual(first['timer']['fire_minus_target_us'],79)
        self.assertEqual(first['timer']['fire_minus_delivery_us'],-21)
        self.assertEqual(first['timer_window']['tracked_irq_us'],[69,79])
        self.assertEqual(first['timer_window']['marginal_us']['irq47'],[59,70])
        self.assertEqual(first['timer_window']['one_irq47_at_least_us_if_count_unaliased'],70)
        self.assertIsNone(last['timer_window'])
        pair,=review['matched_posts']
        self.assertEqual((pair['token'],pair['post']),(103,100))
        bound=pair['fifo_wait_union']
        self.assertEqual(bound['portions_us'],[[10099980,10100060],[10109005,10110100]])
        self.assertEqual(bound['covered_us'],1175)
        self.assertEqual(bound['tracked_irq_us'],[0,30])
        self.assertFalse(RetainedRxWake.observe(self.rows(),irq_windows=True,**self.versions)['observation_pass'])
        for bad in (data.replace(b'prior_gen=19 ',b'prior_gen=18 '),data.replace(b'exit_token=103 ',b'exit_token=101 ')
                    .replace(b'exit=103 ',b'exit=101 ')):
            review=RetainedRxWake.observe(bad,irq_windows=True,**versions)
            self.assertTrue(review['observation_pass'],review)
            self.assertFalse(review['irq_windows']['matched_posts'])

    def test_disjoint_inflight_waits_are_clipped_and_overlap_is_counted_once(self):
        from service_timing_evidence import _irq_window
        x=(100,0,{'47':0,'27':0,'o':0,'n':0})
        y=(200,90,{'47':75,'27':9,'o':6,'n':7})
        intervals=[(180,210),(70,110),(125,148),(130,140),(125,145),(150,150)]
        r=_irq_window(x,y,intervals)
        self.assertEqual(r['covered_us'],53)
        self.assertEqual(r['tracked_irq_us'],[43,53])
        self.assertEqual(r['marginal_us']['irq47'],[28,53])
        self.assertEqual(r['one_irq47_at_least_us_if_count_unaliased'],15)
        self.assertEqual(_irq_window(x,y,[])['covered_us'],0)
        with self.assertRaises(ValueError):_irq_window(x,y,[(180,177)])
        with self.assertRaises(ValueError):_irq_window(x,(200,91,y[2]),intervals)
        with self.assertRaises(ValueError):_irq_window(x,(185,90,y[2]),intervals)

    def test_stream_timer_uses_a_live_same_token_not_a_nearby_firing(self):
        from service_timing_evidence import _stream_firing
        t=dict(token=7,fire_token=7,active=1,armed=0,fault=0,result=0,generation=8,fire_generation=8,
               due_us=100,fire_due_us=100,arm_origin=2,fire_origin=2,armed_us=140,fire_us=146)
        row=dict(record=dict(generation=8),decision_us=160,target_us=110,cutoff_us=125)
        timer=_stream_firing(t,row)
        self.assertEqual((timer['positive_wait_us'],timer['arm_minus_target_us'],timer['fire_minus_cutoff_us']),(6,40,21))
        for key,val in [('fire_token',6),('result',-12),('fire_generation',7),('arm_origin',0),('active',0),
                        ('fire_origin',1),('fire_due_us',99),('armed',1),('fault',1),('fire_us',170),('armed_us',150)]:
            with self.subTest(key=key):self.assertIsNone(_stream_firing(dict(t,**{key:val}),row))

    def test_individual_bounds_are_sharp_but_not_jointly_attainable(self):
        from itertools import product
        from service_timing_evidence import _irq_part_bounds,_reserve_irq_interval
        kinds=('irq47','irq27','other')
        for length in range(6):
            possibilities={}
            for seq in product(range(4),repeat=length):
                counts=tuple(seq.count(i) for i in range(3))
                for cut in range(length+1):
                    possibilities.setdefault((cut,counts),set()).add(tuple(seq[cut:].count(i) for i in range(3)))
            for (cut,(g,t,o)),vectors in possibilities.items():
                bounds=_reserve_irq_interval(1,1+cut,1+length,0,g+t+o)
                parts=dict(x47=0,x27=0,xo=0,xn=0,r47=g,r27=t,ro=o,rn=length)
                result=_irq_part_bounds(parts,bounds)['publication_to_reserve_us']
                for key,values in zip(kinds,zip(*vectors),strict=True):
                    self.assertEqual(result[key],[min(values),max(values)])
        self.assertNotIn((1,1,0),possibilities[(4,(1,1,0))])

    def test_missing_foreign_impossible_and_reordered(self):
        raw=self.rows()
        for bad in (raw.rsplit(b'[AUDIOPCM]',1)[0],raw+raw[raw.rfind(b'[AUDIOPCM]'):],
                    raw.replace(b'R1_RX_GAP version=1 slot=0',b'R1_RX_GAP version=1 slot=1'),
                    raw.replace(b'reserve_irq_us=20 ',b'reserve_irq_us=31 '),
                    raw.replace(b'exit_token=102 ',b'exit_token=0 '),
                    raw.replace(b'reserve_token=103 ',b'reserve_token=101 ')):
            r=RetainedRxWake.observe(bad,**self.versions)
            self.assertFalse(r['observation_pass'],r)
            self.assertFalse(r['rows'])
        self.assertFalse(RetainedRxWake.observe(raw)['observation_pass'])
        self.assertFalse(RetainedRxWake.observe(RetainedRxWake.fixture(),**self.versions)['observation_pass'])
        self.assertFalse(RetainedRxWake.observe(raw,**dict(self.versions,pcm_host_wall_version=True))['observation_pass'])

    def test_new_owner_and_skipped_post_have_no_bounds(self):
        for stamp,reason in ((b'prior_gen=18 exit_token=102','previous_owner_differs'),
                             (b'prior_gen=19 exit_token=101','nonconsecutive_publication')):
            result=RetainedRxWake.observe(self.rows().replace(b'prior_gen=19 exit_token=102',stamp),**self.versions)
            self.assertTrue(result['observation_pass'],result)
            gap=result['rows'][0]['interpost']
            self.assertIsNone(gap['bounds'])
            self.assertEqual(gap['reason'],reason)

    def test_exact_small_partitions_and_invalid_time(self):
        from service_timing_evidence import _reserve_irq_interval
        for left in range(9):
            for right in range(9):
                for delta in range(left+right+1):
                    possible=[irq for irq in range(right+1) if 0<=delta-irq<=left]
                    r=_reserve_irq_interval(1,1+left,1+left+right,0,delta)
                    self.assertEqual(r['tracked_irq_us'],[min(possible),max(possible)])
                    self.assertEqual(r['outside_tracked_irq_us'],[right-max(possible),right-min(possible)])
        for times in ((0,1,1),(2,1,3),(1,3,2),(1,2,1+2**32)):
            with self.assertRaises(ValueError): _reserve_irq_interval(*times,0,0)


class ServiceTiming(unittest.TestCase):
    @staticmethod
    def admission_v2():
        def line(tag,**fields):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in fields.items())+'\n').encode()
        raw=line('RX_ADMISSION_SCOPE',version=2,parent=7,generation=19,guarded=1,closed=1,closures=1,cancelled=2,state=5,
            before_us=123000,after_us=123010,clock_valid=1,stop_before_us=100,stop_after_us=110,stop_token=44,stop_clock_valid=1,
            before_target=1,in_window=0,after_deadline=1,unknown=0,late_ready=1,samples=2,irq=0)
        raw+=line('RX_PERIODIC',cancelled=3,used=0,irq=0)
        raw+=line('STOP_ACCEPT',version=1,generation=19,token=44,current_generation=21,state=0,active=0,before_us=100,after_us=110,clock_valid=1,scope='core-lifetime-last-stop',irq=0)
        for i,(target,deadline,kind) in enumerate(((1000,2000,0),(50,90,2))):
            raw+=line('STOP_CANCEL',version=1,slot=i,parent=7,generation=19,token=44,closure=1,group=i+300,
                target_us=target,deadline_us=deadline,stop_before_us=100,stop_after_us=110,timed=1,ready=1,status=0,kind=kind,irq=0)
        return raw

    def test_actual_stop_boundary_and_preexisting_deadline_remain_visible(self):
        raw=self.admission_v2();r=receive_admission_observation(raw,7,revision=2)
        self.assertTrue(r['observation_pass'],r);self.assertTrue(r['local_clock_witness'])
        self.assertEqual(r['record']['late_ready'],1);self.assertEqual(r['cancel_records'][1]['kind'],2)
        self.assertFalse(r['full_acceptance']);self.assertFalse(receive_admission_observation(raw,7,revision=1)['observation_pass'])
        b=dict(selected_build(),pcm_session_audit=True,pcm_stop_admission_version=2)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for bad in (raw.replace(b'after_deadline=1',b'after_deadline=0'),raw.replace(b'late_ready=1',b'late_ready=0'),
                    raw.replace(b'core-lifetime-last-stop',b'source-intent'),
                    raw.replace(b'kind=2',b'kind=0'),raw.replace(b'group=301',b'group=300'),raw.replace(b'stop_token=44',b'stop_token=43'),
                    raw.replace(b'current_generation=21',b'current_generation=18'),raw.replace(b'active=0 before_us',b'active=1 before_us'),
                    raw.replace(b'samples=2',b'samples=1'),raw.replace(b'stop_after_us=110',b'stop_after_us=120',1)):
            self.assertFalse(receive_admission_observation(bad,7,revision=2)['observation_pass'])

    def test_stop_boundary_crossing_and_bad_clock_stay_unknown(self):
        raw=self.admission_v2().replace(b'stop_before_us=100',b'stop_before_us=85').replace(b'stop_after_us=110',b'stop_after_us=95')
        raw=raw.replace(b'active=0 before_us=100 after_us=110',b'active=0 before_us=85 after_us=95')
        raw=raw.replace(b'after_deadline=1 unknown=0 late_ready=1',b'after_deadline=0 unknown=1 late_ready=0').replace(b'kind=2',b'kind=3')
        self.assertTrue(receive_admission_observation(raw,7,revision=2)['observation_pass'])
        raw=self.admission_v2().replace(b'stop_before_us=100',b'stop_before_us=200').replace(b'stop_after_us=110',b'stop_after_us=100')
        raw=raw.replace(b'active=0 before_us=100 after_us=110 clock_valid=1',b'active=0 before_us=200 after_us=100 clock_valid=0')
        raw=raw.replace(b'stop_clock_valid=1',b'stop_clock_valid=0').replace(b'before_target=1 in_window=0 after_deadline=1 unknown=0 late_ready=1',
            b'before_target=0 in_window=0 after_deadline=0 unknown=2 late_ready=0').replace(b'kind=0',b'kind=3').replace(b'kind=2',b'kind=3')
        r=receive_admission_observation(raw,7,revision=2);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['local_clock_witness'])
        stop=stop_acceptance_observation(raw);self.assertTrue(stop['known']);self.assertFalse(stop['clock_witness'])

    @staticmethod
    def admission_fixture(**changes):
        fields=dict(version=1,parent=7,generation=19,guarded=1,closed=1,closures=1,cancelled=2,
            state=5,before_us=123000,after_us=123010,clock_valid=1,irq=0)
        fields.update(changes)
        return ('[AUDIOPCM] RX_ADMISSION_SCOPE '+' '.join(f'{k}={v}' for k,v in fields.items())+'\n'
            '[AUDIOPCM] RX_PERIODIC cancelled=3 used=0 irq=0\n').encode()

    def test_admission_scope_retains_cancellations_without_claiming_stop_or_delivery(self):
        r=receive_admission_observation(self.admission_fixture(),7)
        self.assertTrue(r['observation_pass']);self.assertTrue(r['fence_exercised']);self.assertFalse(r['full_acceptance'])
        self.assertTrue(r['local_clock_witness']);self.assertEqual(r['record']['cancelled'],2)
        r=receive_admission_observation(self.admission_fixture(generation=0,closed=0,closures=0,cancelled=0,state=0,before_us=0,after_us=0,clock_valid=0),7)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['fence_exercised'])
        r=receive_admission_observation(self.admission_fixture(before_us=0,after_us=0,clock_valid=0),7)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['local_clock_witness'])

    def test_admission_bad_owner_counter_clock_or_retained_copy_is_rejected(self):
        raw=self.admission_fixture()
        for bad in (raw+raw,raw.replace(b'used=0',b'used=1'),raw.replace(b'cancelled=3 used',b'cancelled=1 used'),b''):
            self.assertFalse(receive_admission_observation(bad,7)['observation_pass'])
        for k,v in (('version',0),('parent',8),('guarded',0),('closed',2),('generation',0),('generation',2**32),
                    ('cancelled',13),('closures',0),('state',4),('before_us',123011),('clock_valid',0),('irq',1)):
            self.assertFalse(receive_admission_observation(self.admission_fixture(**{k:v}),7)['observation_pass'],(k,v))

    def test_admission_revision_and_real_link_guards(self):
        b=dict(selected_build(),pcm_session_audit=True,pcm_stop_admission_version=1)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for v in (True,False,-1,0,2,'1',None):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_stop_admission_version=v)})
        edges={'bind_media':['audio_service_session_pcm_bind_context'],
            'audio_service_session_pcm_bind_context':['ws63_service_channel_media_context'],
            'ws63_service_channel_media_context':['media'],'media':['audio_backend_generation'],
            'receive_admission':['audio_backend_generation','audio_get_state','rx_stop'],
            'rx_stop':['audio_periodic_stop'],'work':['receive_admission'],'rx':['receive_admission'],'due_owned':['receive_admission']}
        def assembly(table):return ''.join('100 <'+name+'>:\n'+''.join(f' {0x100+i*4:x}: 000000ef jal ra,800 <{n}>\n' for i,n in enumerate(calls))+' 180: 8082 ret\n\n' for name,calls in table.items())
        self.assertTrue(all(linked_receive_admission(assembly(edges),priority=True)['checks'].values()))
        revised=dict(edges,receive_admission=['audio_backend_stop_snapshot','rx_stop'],
            audio_backend_stop_snapshot=[],report_totals=['audio_backend_stop_snapshot'],receive_admission_report=[])
        self.assertTrue(all(linked_receive_admission(assembly(revised),priority=True,revision=2)['checks'].values()))
        with self.assertRaises(ValueError):linked_receive_admission(assembly(edges),priority=True,revision=2)
        renamed=assembly(edges).replace('<bind_media>', '<bind_media.isra.1>')
        self.assertTrue(all(linked_receive_admission(renamed,priority=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_receive_admission(renamed+assembly({'bind_media':[]}),priority=True)
        for name,calls in (('bind_media',[]),('due_owned',[]),('receive_admission',['audio_get_state','rx_stop']),
                           ('receive_admission',edges['receive_admission']+['ws63_native_tx_close'])):
            with self.assertRaises(ValueError):linked_receive_admission(assembly(dict(edges,**{name:calls})),priority=True)
    def test_actual_folded_multicycle_report_keeps_endpoint_and_func_boundaries(self):
        from unittest.mock import patch
        edges={'bind_media':['audio_service_session_pcm_bind_context'],
            'audio_service_session_pcm_bind_context':['ws63_service_channel_media_context'],
            'ws63_service_channel_media_context':['media'],'media':['audio_backend_generation'],
            'receive_admission':['audio_backend_stop_snapshot','rx_stop'],'rx_stop':['audio_periodic_stop'],
            'work':['receive_admission'],'rx':['receive_admission'],'audio_backend_stop_snapshot':[],
            'receive_admission_report':[],'report.part.10':['audio_backend_stop_snapshot'],
            'pcm_endpoint_poll_owned':['report.part.10']}
        funcs=[];lines=[]
        for i,(name,targets) in enumerate(edges.items()):
            start=0x1000+i*0x100;funcs.append(dict(name=name,address=start,size=0x40))
            lines.append(f'{start:x} <{name}>:')
            lines.extend(f' {start+j*4:x}: 000000ef jal ra,ff00 <{target}>' for j,target in enumerate(targets))
            lines.append(f' {start+0x30:x}: 8082 ret\n')
        asm='\n'.join(lines);layout=dict(functions=funcs)
        with patch('kernel_context_evidence.image_layout',return_value=layout):
            result=linked_receive_admission(asm,Path('/no-device'),revision=2)
            self.assertEqual(result['quiet_report_layout']['function'],'report.part.10')
            self.assertTrue(all(result['checks'].values()));self.assertFalse(result['full_acceptance'])
            # Explicit cold candidate retains a real standalone report FUNC.
            # Old scope must not silently start accepting that different layout.
            plain_asm=asm.replace('report.part.10','report')
            plain_funcs=[dict(f,name='report') if f['name']=='report.part.10' else dict(f) for f in funcs]
            with patch('kernel_context_evidence.image_layout',return_value=dict(functions=plain_funcs)):
                with self.assertRaises(ValueError):linked_receive_admission(plain_asm,Path('/no-device'),revision=2)
                r=linked_receive_admission(plain_asm,Path('/no-device'),revision=2,cold_control=True)
                self.assertEqual(r['quiet_report_layout']['function'],'report')
                for old,new in (('<report>','<other>'),('<audio_backend_stop_snapshot>','<other>')):
                    with self.assertRaises(ValueError):linked_receive_admission(plain_asm.replace(old,new),Path('/no-device'),revision=2,cold_control=True)
                address=next(f['address'] for f in plain_funcs if f['name']=='report')
                bad=plain_asm.replace(f' {address:x}:',f' {address+0x50:x}:')
                with self.assertRaises(ValueError):linked_receive_admission(bad,Path('/no-device'),revision=2,cold_control=True)
            for old,new in (('<report.part.10>','<other>'),('<audio_backend_stop_snapshot>','<other>')):
                with self.assertRaises(ValueError):linked_receive_admission(asm.replace(old,new),Path('/no-device'),revision=2)
            # An adjacent text/data-looking call cannot supply a missing call
            # inside the real sized report FUNC.
            address=next(f['address'] for f in funcs if f['name']=='report.part.10')
            bad=asm.replace(f' {address:x}:',f' {address+0x50:x}:')
            with self.assertRaises(ValueError):linked_receive_admission(bad,Path('/no-device'),revision=2)
            funcs.append(dict(name='report.part.11',address=0x8000,size=0x40))
            with self.assertRaises(ValueError):linked_receive_admission(asm,Path('/no-device'),revision=2)

    def test_actual_run_and_callback_return_are_local_distinct_scopes(self):
        from service_timing_evidence import runtime_time_observation,main
        raw=(b'[AUDIOPCM] SOURCE_RUN version=1 parent=7 generation=9 generated=3 first_index=0 last_index=3 first_us=1000 last_us=31100 stop_observed_us=40000 stop_kind=1 clock_errors=0 irq=0\n'
             b'[AUDIOPCM] CONSUME_RETURN version=1 samples=2 invalid=0 min_us=60100 max_us=65000 over_target=2 tardiness_max_us=5000 callback_max_us=4000 irq=0\n'
             b'[AUDIOPCM] RECEIVE_CACHE version=1 samples=2 min_us=60000 max_us=61000 over_target=1 consume_tardiness_max_us=1000 irq=0\n')
        r=runtime_time_observation(raw,7,9)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['actual_generation_span_us'],30100);self.assertEqual(r['observed_source_until_close_us'],39000)
        for bad in (raw+raw.splitlines(keepends=True)[0],raw.replace(b'parent=7',b'parent=8'),
                    raw.replace(b'last_us=31100',b'last_us=900'),raw.replace(b'clock_errors=0',b'clock_errors=1'),
                    raw.replace(b'invalid=0',b'invalid=1'),raw.replace(b'samples=2',b'samples=-1'),
                    raw.replace(b'generated=3',b'generated=5'),raw.replace(b'stop_kind=1',b'stop_kind=0'),
                    raw.replace(b'max_us=65000',b'max_us=18446744073709551616'),
                    raw.replace(b'callback_max_us=4000',b'callback_max_us=70000')):
            self.assertFalse(runtime_time_observation(bad,7,9)['observation_pass'],bad)
        invalid=raw.replace(b'samples=2 invalid=0',b'samples=1 invalid=1').replace(b'over_target=2',b'over_target=1')
        self.assertTrue(runtime_time_observation(invalid,7,9)['consume_ledger_consistent'])
        self.assertFalse(runtime_time_observation(invalid,7,9)['observation_pass'])
        self.assertFalse(runtime_time_observation(b'historical missing stamps\n',7,9)['exercised'])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'uart.bin';p.write_bytes(raw)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['runtime-time',str(p),'--parent','7','--generation','9']),0)
                self.assertEqual(main(['runtime-time',str(p),'--parent','7','--generation','10']),1)

    def test_receive_budget_is_a_local_witness_not_latency_acceptance(self):
        raw=(b'[AUDIOPCM] RECEIVE_BUDGET version=1 anchors=1 invalid=0 expired=0 bracket_max_us=10 dispatch_wait_max_us=7990 observations=10 ignored=1 advance_us=0 delay_us=4 physical_bound_verified=0 irq=0\n'
             b'[AUDIOPCM] RECEIVE_CACHE version=1 samples=2 min_us=60000 max_us=60100 over_target=1 consume_tardiness_max_us=100 irq=0\n'
             b'[AUDIOPCM] RX_PUBLIC consumed=2\n'
             b'[AUDIOPCM] RECEIVE_TIME version=1 slot=0 parent=7 generation=9 frame=0 seq=600 metadata=2 buffer_us=60000 complete_valid=1 complete_before_us=1000 complete_after_us=1010 target_us=9000 dispatch_us=9001 callback_us=9100 consumed=1 due_us=61000 consume_enter_us=61100 validated_us=61110 projection=1 schedule_epoch=3 mapping=8 irq=0\n')
        r=receive_budget_observation(raw,7,9);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        from service_timing_evidence import main
        with tempfile.TemporaryDirectory() as directory:
            uart=Path(directory)/'board.uart.bin';uart.write_bytes(raw)
            stream=io.StringIO()
            with contextlib.redirect_stdout(stream):
                self.assertEqual(main(['receive-budget',str(uart),'--parent','7','--generation','9']),0)
            self.assertEqual(json.loads(stream.getvalue())['input'],str(uart.resolve()))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(['receive-budget',str(uart),'--parent','7','--generation','10']),1)
                self.assertEqual(main(['receive-budget',str(uart)+'missing','--parent','7','--generation','9']),2)
        self.assertEqual(r['captured_cache_upper_us'],[60110]);self.assertEqual(r['captured_callback_queue_us'],[99])
        for bad in (raw.replace(b'callback_us=9100',b'callback_us=9000'),raw.replace(b'metadata=2',b'metadata=1'),
                    raw.replace(b'physical_bound_verified=0',b'physical_bound_verified=1'),raw.replace(b'samples=2',b'samples=3'),
                    raw+raw.splitlines(keepends=True)[-1],raw.replace(b'complete_valid=1',b'complete_valid=0')):
            self.assertFalse(receive_budget_observation(bad,7,9)['observation_pass'])
        self.assertFalse(receive_budget_observation(raw,7,10)['observation_pass'])
    def test_independent_local_cause_ledger(self):
        raw=(b'[AUDIOPCM] PERIODIC_PUSH_CAUSES version=1 parent=7 stream=9 epoch=3 archived=1 attempts=5 accepted=2 late=1 full=1 invalid=0 duplicate=1 stale=0 clock=0 other=0 irq=0\n'
             b'[AUDIOPCM] PERIODIC_DISPATCH_CAUSES version=1 parent=7 stream=9 epoch=3 archived=1 dispatches=2 valid=1 invalid=0 incomplete=1 host_late=0 irq=0\n')
        r=periodic_cause_observation(raw,7)
        self.assertTrue(r['ledger_consistent']);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['fragments']['late'],1);self.assertEqual(r['sdus']['incomplete'],1)
        active=raw.replace(b'archived=1',b'archived=0')
        self.assertEqual(periodic_cause_observation(raw+active,7)['sdus']['valid'],2)
        for bad in (raw+raw,raw.replace(b'attempts=5',b'attempts=6'),raw.replace(b'full=1',b'full=-1'),
                    raw.replace(b'version=1',b'version=2'),raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'dispatches=2',b'dispatches=3'),
                    raw.replace(b'epoch=3 archived=1 dispatches',b'epoch=4 archived=1 dispatches'),
                    raw.replace(b'late=1',b'late=18446744073709551616')):
            self.assertFalse(periodic_cause_observation(bad,7)['ledger_consistent'],bad)
        self.assertFalse(periodic_cause_observation(raw,8)['ledger_consistent'])
        old=periodic_cause_observation(b'old retained report\n',7)
        self.assertFalse(old['present']);self.assertFalse(old['ledger_consistent'])
        with self.assertRaises(ValueError):periodic_cause_observation(raw,True)

    def test_periodic_semantics_revision_is_paired(self):
        b=dict(selected_build(),pcm_delivery_semantics_version=1)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for version in (True,'1',2,0):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_delivery_semantics_version=version)})
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_service_timing_experiment=False)})
        new=dict(b,pcm_receive_budget_version=1,pcm_playout_tracking_experiment=False)
        self.assertEqual(campaign_profile({'a':new,'b':new}),(10000,1440,False))
        for bad in (dict(new,pcm_receive_budget_version=0),dict(new,pcm_receive_budget_version=True),
                    dict(new,pcm_playout_tracking_experiment=True),dict(new,pcm_delivery_semantics_version=0)):
            with self.assertRaises(ValueError):campaign_profile({'a':new,'b':bad})

    def test_source_phase_recomputed_from_same_capture_and_opposite_deadline(self):
        for role in (0,1):
            raw,wire=source_budget_fixture(role);r=service_timing_observation(raw,7,19,2,role,wire,True)
            self.assertTrue(r['observation_pass'],(r['checks'],r['errors']));self.assertFalse(r['full_acceptance'])
            self.assertEqual(r['source_phase_budget']['recomputed_phase_us'],250)
            self.assertEqual(r['source_phase_budget']['feasible_phases_us'],[250])
            self.assertFalse(r['source_phase_budget']['physical_bound_verified'])
            self.assertFalse(service_timing_observation(raw,7,19,2,role,wire)['observation_pass'])

    def test_source_phase_missing_or_unjustified_policy_cannot_authorize(self):
        raw,wire=source_budget_fixture()
        for old,new in ((b'source_job_us=3000',b'source_job_us=2999'),(b'phase_us=250',b'phase_us=375'),
            (b'rx_ready_us=9997756',b'rx_ready_us=9997755'),(b'receive_slack_us=118',b'receive_slack_us=119'),
            (b'minimum_us=250',b'minimum_us=125'),(b'failures=0 valid=1',b'failures=1 valid=1')):
            self.assertFalse(service_timing_observation(raw.replace(old,new,1),7,19,2,0,wire,True)['observation_pass'],old)
        row=next(l for l in raw.splitlines(keepends=True) if b'SOURCE_PHASE_BUDGET ' in l)
        for bad in (raw+row,raw.replace(row,b'')):
            self.assertFalse(service_timing_observation(bad,7,19,2,0,wire,True)['observation_pass'])

    def test_source_budget_manifest_requires_paired_typed_versioned_policy(self):
        from pcm_profile import service_timing_policy
        b=dict(selected_build(),pcm_source_budget_experiment=True,pcm_wake_budget_audit=True,
            pcm_service_timing_policy=service_timing_policy(True))
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for bad in (selected_build(),dict(b,pcm_source_budget_experiment=1),
            dict(b,pcm_service_timing_policy=service_timing_policy()),dict(b,pcm_wake_budget_audit=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':bad})
        for key,value in (('version',True),('source_job_us',3000.0),('quantum_us',250)):
            policy=service_timing_policy(True);policy['source_phase_policy'][key]=value
            bad=dict(b,pcm_service_timing_policy=policy)
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})

    def observe(self,data,wire,role=0):return service_timing_observation(data,7,19,2,role,wire)

    def test_exact_owned_both_roles_and_distinct_rx_fence(self):
        for role in (0,1):
            raw,wire=fixture(role);r=self.observe(raw,wire,role)
            self.assertTrue(r['observation_pass'],(r['checks'],r['errors']))
            self.assertTrue(r['quality_without_rejection']);self.assertFalse(r['physical_bound_verified'])
            self.assertFalse(r['full_acceptance']);self.assertEqual(r['r1_record']['epoch'],5)

    def test_deferred_reporting_requires_cold_return_and_actual_terminal_setter(self):
        raw=''
        for name,base,target in [('raw_report_once',0x100,'tx_raw_report'),('ledger_report_once',0x200,'tx_ledger_report'),
            ('radio_report_if_quiet',0x300,'ws63_pcm_layout_report')]:
            raw+=f'''{base:08x} <{name}>:
 {base:x}: 00000000 l.li a5,0xa10000
 {base+4:x}: 00000000 lbu a5,0(a5)
 {base+8:x}: 00000000 beqz a5,{base+16:x} <{name}+0x10>
 {base+12:x}: 000000ef jal ra,1000 <{target}>
 {base+16:x}: 00008067 ret
'''
        raw+='''00000400 <audio_service_session_rx_events_report>:
 400: 000000ef jal ra,1000 <audio_service_session_media_quiescent>
 404: 00000000 l.li s0,0xa10000
 408: 00000000 li a5,1
 40c: 00000000 sb a5,0(s0)
 410: 000000ef jal ra,100 <raw_report_once>
 414: 000000ef jal ra,200 <ledger_report_once>
 418: 000000ef jal ra,300 <radio_report_if_quiet>
00000500 <audio_service_session_channel_poll>:
 500: 000000ef jal ra,100 <raw_report_once>
00000600 <parent_auth_retired>:
 600: 000000ef jal ra,400 <audio_service_session_rx_events_report>
'''
        symbols='00a10000 00000001 b timing_reports_released\n'
        self.assertTrue(all(linked_deferred_reporting(raw,symbols)['checks'].values()))
        for old,new in [('beqz a5','bnez a5'),('lbu a5','lw a5'),('li a5,1','li a5,0'),
            ('1000 <audio_service_session_media_quiescent>','1000 <fake>'),
            ('100 <raw_report_once>\n00000600','100 <tx_raw_report>\n00000600')]:
            with self.assertRaises(ValueError):linked_deferred_reporting(raw.replace(old,new),symbols)
        guarded=raw
        for name,base in [('raw_report_once',0x100),('ledger_report_once',0x200),('radio_report_if_quiet',0x300)]:
            guarded=guarded.replace(f'{base:08x} <{name}>:\n',
                f'{base-8:08x} <{name}>:\n {base-8:x}: 000000ef jal ra,800 <normal_output_held>\n'
                f' {base-4:x}: 00000000 bnez a0,{base+16:x} <{name}+0x18>\n')
        guarded+='00000800 <normal_output_held>:\n 800: 00000000 l.li a5,0xa20000\n 804: 00000000 lbu a0,0(a5)\n 808: 00008067 ret\n'
        owned=symbols+'00a20000 00000100 b channel\n00a20100 00000100 b owner\n00a20200 00000001 b normal_reports_released\n'
        self.assertTrue(all(linked_deferred_reporting(guarded,owned)['checks'].values()))
        for old,new in [('jal ra,800','jal ra,804'),('bnez a0','beqz a0'),('lbu a0,0','sb a0,0'),
            ('lbu a0,0(a5)','lbu a0,65536(a5)'),('0xa20000','0x44000000'),
            ('808: 00008067 ret','806: 000000ef jal ra,1000 <osal_printk>\n 808: 00008067 ret')]:
            with self.assertRaises(ValueError):linked_deferred_reporting(guarded.replace(old,new),owned)
        with self.assertRaises(ValueError):linked_deferred_reporting(guarded,symbols)
        for bad in ('',symbols+symbols,symbols.replace('00000001','00000004')):
            with self.assertRaises(ValueError):linked_deferred_reporting(raw,bad)

    def test_periodic_body_deferred_reports_use_normal_retirement_gate(self):
        raw=''
        for name,base in [('raw_report_once',0x100),('ledger_report_once',0x200),('radio_report_if_quiet',0x300)]:
            raw+=f'{base:08x} <{name}>:\n {base:x}: 00000000 l.li a5,0xa10000\n {base+4:x}: 00000000 lbu a5,0(a5)\n {base+8:x}: 00000000 beqz a5,{base+16:x} <{name}+0x10>\n {base+12:x}: 000000ef jal ra,1000 <output>\n {base+16:x}: 00008067 ret\n'
        raw+='''00000400 <audio_service_session_reports_flush>:
 400: 000000ef jal ra,700 <audio_service_session_reports_ready>
 404: 00000000 bnez a0,430 <audio_service_session_reports_flush+0x30>
 408: 00000000 li a5,1
 40c: 00000000 l.li s0,0xa10000
 410: 00000000 sb a5,0(s0)
 414: 000000ef jal ra,100 <raw_report_once>
 418: 000000ef jal ra,300 <radio_report_if_quiet>
 41c: 000000ef jal ra,800 <retired_detail_report.part.5>
 430: 00008067 ret
00000500 <audio_service_session_channel_poll>:
 500: 000000ef jal ra,100 <raw_report_once>
00000600 <audio_pcm_endpoint_reports_flush>:
 600: 000000ef jal ra,400 <audio_service_session_reports_flush>
00000700 <audio_service_session_reports_ready>:
 700: 000000ef jal ra,1000 <audio_service_session_media_quiescent>
 704: 000000ef jal ra,1000 <ws63_native_ssap_quiescent>
 708: 000000ef jal ra,1000 <ws63_native_llcp_parent_retired>
00000800 <retired_detail_report.part.5>:
 800: 000000ef jal ra,200 <ledger_report_once>
'''
        symbols='00a10000 00000001 b timing_reports_released\n'
        r=linked_deferred_reporting(raw,symbols,body_periodic=True)
        self.assertTrue(all(r['checks'].values()));self.assertEqual(r['terminal'],'audio_service_session_reports_flush')
        restored=raw.replace(' 430: 00008067 ret',''' 430: 03810293 addi t0,sp,56
 434: 8522 mv a0,s0
 436: 01a2868b ldmia {ra,s0-s2,s4-s5},(t0)
 43a: 6161 addi sp,sp,80
 43c: 8082 ret''')
        self.assertTrue(all(linked_deferred_reporting(restored,symbols,body_periodic=True)['checks'].values()))
        for old,new in [('ldmia {ra,s0-s2,s4-s5},(t0)','stmia {ra,s0-s2,s4-s5},(t0)'),
                        ('addi t0,sp,56','addi t0,a5,56'),('mv a0,s0','mv a0,zero')]:
            with self.subTest(old=old),self.assertRaises(ValueError):
                linked_deferred_reporting(restored.replace(old,new),symbols,body_periodic=True)
        pacing=raw.replace(' 600: 000000ef jal ra,400 <audio_service_session_reports_flush>', ''' 600: 000000ef jal ra,1000 <audio_service_session_media_quiescent>
 604: 000000ef jal ra,1000 <ws63_native_deadline_quiescent>
 608: 000000ef jal ra,700 <audio_service_session_reports_ready>
 60c: 000000ef jal ra,1000 <ws63_control_journal_flush>
 610: 000000ef jal ra,1000 <ws63_retired_output_begin>
 614: 000000ef jal ra,400 <audio_service_session_reports_flush>
 618: 000000ef jal ra,1000 <ws63_retired_output_end>''')+'''00000900 <ws63_retired_output_after>:
 900: 000000ef jal ra,1000 <LOS_TaskDelay>
'''
        self.assertTrue(all(linked_deferred_reporting(pacing,symbols,body_periodic=True,paced=True)['checks'].values()))
        for old,new in [('60c: 000000ef jal ra,1000 <ws63_control_journal_flush>',
                         '61c: 000000ef jal ra,1000 <ws63_control_journal_flush>'),
                        ('<LOS_TaskDelay>','<LOS_TaskYield>'),('<ws63_retired_output_end>','<unrelated>')]:
            with self.subTest(old=old),self.assertRaises(ValueError):
                linked_deferred_reporting(pacing.replace(old,new),symbols,body_periodic=True,paced=True)
        with self.assertRaises(ValueError):linked_deferred_reporting(raw,symbols)
        for old,new in [('bnez a0,430','beqz a0,430'),('li a5,1','li a5,0'),
            ('430: 00008067 ret','430: 000000ef jal ra,1000 <output>\n 434: 00008067 ret'),
            ('<ws63_native_llcp_parent_retired>','<unrelated>'),('<ws63_native_ssap_quiescent>','<unrelated>'),
            ('800: 000000ef jal ra,200 <ledger_report_once>','800: 000000ef jal ra,200 <unrelated>')]:
            with self.subTest(old=old),self.assertRaises(ValueError):linked_deferred_reporting(raw.replace(old,new),symbols,body_periodic=True)
        with self.assertRaises(ValueError):linked_deferred_reporting(raw,symbols,body_periodic=1)

    def test_failed_epoch_diagnostics_never_authorize_normal_lifetime(self):
        raw,wire=fixture()
        ready=f'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=7 epoch=2 role=0 handle=3 irq=0 wire={wire.hex()}\n'.encode()
        scope=b'[AUDIOPCM] TX_STARTUP_SCOPE parent=7 generation=19 count=4 irq=0\n'
        r=failed_service_timing_observation(raw+ready+scope,0)
        self.assertTrue(r['observation_pass'],r['checks']);self.assertFalse(r['normal_lifetime_accepted'])
        self.assertFalse(r['full_acceptance']);self.assertTrue(r['scope'].startswith('FAILED'))
        for bad in (raw,raw+ready+ready+scope,raw+ready+scope.replace(b'parent=7',b'parent=6')):
            self.assertFalse(failed_service_timing_observation(bad,0)['observation_pass'])

    def test_missing_duplicate_owner_clock_counter_and_target_fail_closed(self):
        raw,wire=fixture()
        for old,new in ((b'bound_verified=0',b'bound_verified=1'),(b'anchor_us=8000',b'anchor_us=0'),
            (b'kind=1 generation=7',b'kind=1 generation=8'),(b'owner=7 sequence=100',b'owner=8 sequence=100'),
            (b'targeted=1',b'targeted=0'),(b'valid=1 target=',b'valid=0 target='),
            (b'target=65534',b'target=65535'),(b'kind=0 generation=7 source_generation=19 ticket=1',b'kind=0 generation=7 source_generation=20 ticket=1'),
            (b'lead_us=0',b'lead_us=5000'),(b'phase_us=2000',b'phase_us=1000'),
            (b'epoch=5 group=65534',b'epoch=2 group=65534'),(b'bytes=1440 status=0',b'bytes=1440 status=1'),
            (b'current=65534 counter=65534',b'current=65535 counter=65534')):
            self.assertIn(old,raw)
            self.assertFalse(self.observe(raw.replace(old,new,1),wire)['observation_pass'],old)
        for tag in ('SERVICE_T_CAPTURE','SERVICE_T_REFERENCE','SERVICE_T_WINDOW','TX_COLLECT','RX_R1_SAMPLE'):
            line=next(l for l in raw.splitlines(keepends=True) if (' '+tag+' ').encode() in l)
            for bad in (raw+line,raw.replace(line,b'',1),raw.replace(line,line.replace(b'irq=0',b'irq=1'),1)):
                self.assertFalse(self.observe(bad,wire)['observation_pass'],tag)
        self.assertFalse(self.observe(raw,expected_wire(10000,psk4m=True,pcm1440=True))['observation_pass'])
        for args in ((True,19,2,0,wire),(7,0,2,0,wire),(7,19,2,True,wire),(7,19,2,0,wire[:-1])):
            with self.assertRaises(ValueError):service_timing_observation(raw,*args)

    def test_boundaries_not_just_plausible_integers(self):
        raw,wire=fixture()
        for tag,key in (('SERVICE_T_WINDOW','after_us'),('TX_COLLECT','through_us'),('RX_R1_SAMPLE','due_us'),('SOURCE_ORIGIN','origin_us')):
            pattern=rb'(\[AUDIOPCM\] '+tag.encode()+rb' [^\n]*?'+key.encode()+rb'=)(\d+)'
            changed,n=re.subn(pattern,lambda m:m[1]+str(int(m[2])+1).encode(),raw,count=1)
            self.assertEqual(n,1);self.assertFalse(self.observe(changed,wire)['observation_pass'],(tag,key))

    def test_paired_exact_manifest_types_and_wire(self):
        b=selected_build();self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for key,value in (('pcm_service_timing_experiment',1),('pcm_tx_checked_copy_experiment',False),
            ('pcm_source_lead_us',False),('pcm_1440_event_margin','first2'),('pcm_duration_ms',5000)):
            bad=dict(b,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
        for key,value in (('version',True),('physical_bound_verified',0),('anchor_us',8000.0),('reference_us',5000)):
            bad=dict(b,pcm_service_timing_policy=dict(b['pcm_service_timing_policy'],**{key:value}))
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':high_pcm_build()})

    def test_window_native_acceptance_entry_is_explicit(self):
        from tx_acceptance_evidence import linked_acceptance
        raw=tx_fixture.AcceptanceLink.assembly().replace('ws63_native_tx_submit_origin','ws63_native_tx_submit_window')
        self.assertTrue(all(linked_acceptance(raw,'ws63_native_tx_submit_window')['checks'].values()))
        with self.assertRaises(ValueError):linked_acceptance(raw)
        with self.assertRaises(ValueError):linked_acceptance(raw,'arbitrary_wrapper')

    def test_actual_link_witnesses_do_not_accept_strings_or_other_functions(self):
        # One literal edge per required stage; no code/data section scanning.
        pairs=[('ws63_service_channel_submit_origin','ws63_service_timing_submit'),
          ('ws63_service_timing_submit','ws63_native_tx_current_group'),('ws63_service_timing_submit','ws63_native_llcp_task_clock'),
          ('ws63_service_timing_submit','audio_iob_collect_select'),('ws63_service_timing_submit','ws63_native_tx_submit_window'),
          ('ws63_service_timing_origin','audio_iob_collect_at'),('receive_identity','ws63_service_timing_project'),
          ('ws63_service_timing_project','ws63_native_llcp_task_clock'),('ws63_service_timing_project','audio_radio_task_project'),
          ('receive_init','audio_periodic_init_timed'),('rx','audio_periodic_push_timed'),('work','audio_periodic_poll_timed'),
          ('arm_stream_deadline','audio_ws63_host_next_receive'),('arm_stream_deadline','ws63_native_deadline_at'),
          ('ws63_service_channel_next_delivery','audio_periodic_next_delivery')]
        pairs += [('ws63_service_timing_origin','plan_source_phase'),
            ('plan_source_phase','audio_iob_collect_next_receive'),('plan_source_phase','audio_iob_source_phase_measure'),
            ('audio_iob_collect_next_receive','audio_radio_task_project')]
        names=list(dict.fromkeys(n for p in pairs for n in p));addresses={n:0x1000+i*0x100 for i,n in enumerate(names)}
        raw='\n'.join(f'{addresses[n]:08x} <{n}>:\n'+''.join(f' {addresses[n]+4*i:x}: 000000ef jal ra,{addresses[t]:x} <{t}>\n' for i,(c,t) in enumerate(pairs) if c==n)+' 0: 00008067 ret\n' for n in names)
        self.assertTrue(all(linked_service_timing(raw)['checks'].values()))
        self.assertTrue(all(linked_service_timing(raw,direct_shape=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_service_timing(raw,direct_shape=1)
        self.assertTrue(all(linked_service_timing(raw,True)['checks'].values()))
        # New builds must prove the addressed ownership wrapper/metadata path;
        # selecting the new contract must not silently accept a legacy edge.
        with self.assertRaises(ValueError):linked_service_timing(raw,retirement_join=True)
        join_pairs=[('ws63_service_channel_submit_origin','submit')]+[(c,t) for c,t in pairs if c!='ws63_service_channel_submit_origin']
        join_pairs += [('submit',n) for n in ('ws63_service_tx_prepare','ws63_service_tx_publish',
            'ws63_service_tx_abort','ws63_service_timing_submit')]
        join_names=list(dict.fromkeys(n for p in join_pairs for n in p));join_addresses={n:0x1000+i*0x100 for i,n in enumerate(join_names)}
        join_raw='\n'.join(f'{join_addresses[n]:08x} <{n}>:\n'+''.join(f' {join_addresses[n]+4*i:x}: 000000ef jal ra,{join_addresses[t]:x} <{t}>\n' for i,(c,t) in enumerate(join_pairs) if c==n)+' 0: 00008067 ret\n' for n in join_names)
        joined=linked_service_timing(join_raw,retirement_join=True)
        self.assertTrue(joined['tx_sdu_map']['pass_']);self.assertEqual(joined['retirement_join_version'],1)
        with self.assertRaises(ValueError):linked_service_timing(join_raw,retirement_join=1)
        media_pairs=[(c,'ws63_service_update_submit' if c=='ws63_service_channel_submit_origin' else t) for c,t in pairs]
        media_pairs += [('ws63_service_update_submit','ws63_service_timing_submit'),
            ('ws63_service_update_submit','ws63_service_timing_submit_cutover'),
            ('ws63_service_timing_submit_cutover','ws63_service_timing_submit'),
            ('ws63_service_timing_submit','audio_iob_collect_select_cutover')]
        media_names=list(dict.fromkeys(n for p in media_pairs for n in p));media_addresses={n:0x1000+i*0x100 for i,n in enumerate(media_names)}
        media_raw='\n'.join(f'{media_addresses[n]:08x} <{n}>:\n'+''.join(f' {media_addresses[n]+4*i:x}: 000000ef jal ra,{media_addresses[t]:x} <{t}>\n' for i,(c,t) in enumerate(media_pairs) if c==n)+' 0: 00008067 ret\n' for n in media_names)
        self.assertTrue(all(linked_service_timing(media_raw,True,media_update=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_service_timing(media_raw,True)
        with self.assertRaises(ValueError):linked_service_timing(raw,True,media_update=True)
        with self.assertRaises(ValueError):linked_service_timing(media_raw,True,media_update=1)

        projected=raw.replace('audio_periodic_push_timed','audio_periodic_push_projected')
        with self.assertRaises(ValueError):linked_service_timing(projected,True,True)
        # A real bounded wrapper->core edge is also required, not just a symbol.
        target=addresses['audio_periodic_push_timed']
        projected=projected.replace(f'{target:08x} <audio_periodic_push_projected>:\n',
            f'{target:08x} <audio_periodic_push_projected>:\n {target:x}: 000000ef jal ra,ff000 <push_timed>\n')
        projected+='\n000ff000 <push_timed>:\n ff000: 00008067 ret\n'
        self.assertTrue(all(linked_service_timing(projected,True,True)['checks'].values()))
        with self.assertRaises(ValueError):linked_service_timing(projected,True)
        anchored=raw
        for name in ('audio_iob_collect_select','audio_iob_collect_at','audio_iob_collect_next_receive'):
            anchored=anchored.replace(name,name+'_origin')
        self.assertTrue(all(linked_service_timing(anchored,True,radio_anchor=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_service_timing(anchored,True,radio_anchor=True,receipt=True)
        received=anchored.replace('audio_iob_collect_select_origin','audio_iob_collect_assign_received_origin')
        label=f"{addresses['audio_iob_collect_select']:08x} <audio_iob_collect_assign_received_origin>:\n"
        target=addresses['audio_iob_collect_at']
        received=received.replace(label,label+f' {addresses["audio_iob_collect_select"]:x}: 000000ef jal ra,{target:x} <audio_iob_collect_at_origin>\n')
        self.assertTrue(all(linked_service_timing(received,True,radio_anchor=True,receipt=True)['checks'].values()))
        worker_address=0x30000
        worker='audio_iob_collect_project_origin'
        project=addresses['audio_radio_task_project']
        at_label=f'{target:08x} <audio_iob_collect_at_origin>:\n'
        # Keep the first source-origin edge; only the receipt search and
        # single-anchor wrapper reach the new worker directly.
        receipt_edge=f' {addresses["audio_iob_collect_select"]:x}: 000000ef jal ra,{target:x} <audio_iob_collect_at_origin>\n'
        reuse=received.replace(receipt_edge,receipt_edge.replace(f'{target:x} <audio_iob_collect_at_origin>',
            f'{worker_address:x} <{worker}>'))
        reuse=reuse.replace(at_label,at_label+f' {target:x}: 000000ef jal ra,{worker_address:x} <{worker}>\n')
        reuse+=f'\n{worker_address:08x} <{worker}>:\n {worker_address:x}: 000000ef jal ra,{project:x} <audio_radio_task_project>\n'
        self.assertTrue(all(linked_service_timing(reuse,True,radio_anchor=True,receipt=True,opening_reuse=True)['checks'].values()))
        leaf='audio_iob_periodic_admit_single_wire'
        orphan=reuse+f'\n00031000 <{leaf}>:\n 31000: 00008067 ret\n'
        with self.assertRaises(ValueError):linked_service_timing(orphan,True,radio_anchor=True,receipt=True,opening_reuse=True)
        joined=orphan.replace(f'<{worker}>:\n',f'<{worker}>:\n 30004: 000000ef jal ra,31000 <{leaf}>\n')
        self.assertTrue(linked_service_timing(joined,True,radio_anchor=True,receipt=True,opening_reuse=True)['checks'][worker+'_single_wire_admission'])
        with self.assertRaises(ValueError):linked_service_timing(reuse,True,radio_anchor=True,receipt=True)
        with self.assertRaises(ValueError):linked_service_timing(received,True,radio_anchor=True,receipt=True,opening_reuse=True)
        with self.assertRaises(ValueError):linked_service_timing(received,True,radio_anchor=True)
        with self.assertRaises(ValueError):linked_service_timing(received,True,radio_anchor=True,receipt=1)
        with self.assertRaises(ValueError):linked_service_timing(anchored,True)
        with self.assertRaises(ValueError):linked_service_timing(raw,True,radio_anchor=True)
        with self.assertRaises(ValueError):linked_service_timing(anchored,True,radio_anchor=1)
        for name in ('plan_source_phase','audio_iob_source_phase_measure','audio_iob_collect_next_receive'):
            with self.assertRaises(ValueError):linked_service_timing(raw.replace('<'+name+'>','<fake>'),True)
        for old,new in (('jal ra,','jalr ra,'),('<audio_iob_collect_select>','<audio_iob_collect_select+0x4>'),
            ('<audio_periodic_push_timed>','<fake>')):
            with self.assertRaises(ValueError):linked_service_timing(raw.replace(old,new))
        observed='ws63_native_llcp_task_clock_observed';latch='ws63_native_clock_latch_observed'
        captured=[(c,observed if c=='ws63_service_timing_submit' and t=='ws63_native_llcp_task_clock' else t) for c,t in pairs]
        captured += [('ws63_native_llcp_task_clock',observed),(observed,latch),('ws63_native_clock_latch',latch)]
        names=list(dict.fromkeys(n for p in captured for n in p));addr={n:0x1000+i*0x100 for i,n in enumerate(names)}
        cap='\n'.join(f'{addr[n]:08x} <{n}>:\n'+''.join(f' {addr[n]+4*i:x}: 000000ef jal ra,{addr[t]:x} <{t}>\n' for i,(c,t) in enumerate(captured) if c==n)+' 0: 00008067 ret\n' for n in names)
        self.assertTrue(all(linked_service_timing(cap,True,clock_capture=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_service_timing(cap,True)
        for n in (observed,latch):
            with self.assertRaises(ValueError):linked_service_timing(cap.replace('<'+n+'>','<fake>'),True,clock_capture=True)
        budgeted='ws63_native_llcp_task_clock_budgeted';owner='task_clock_owned';cont='ws63_native_clock_continue'
        deadline=[(c,budgeted if c=='ws63_service_timing_submit' and t==observed else owner if c==observed else t) for c,t in captured]
        deadline += [(budgeted,owner),(owner,latch),(owner,cont),(cont,'uapi_tcxo_get_us')]
        names=list(dict.fromkeys(n for p in deadline for n in p));addr={n:0x1000+i*0x100 for i,n in enumerate(names)}
        addr['uapi_tcxo_get_us']=0x10d34a
        text='\n'.join(f'{addr[n]:08x} <{n}>:\n'+''.join(f' {addr[n]+4*i:x}: 000000ef jal ra,{addr[t]:x} <{t}>\n' for i,(c,t) in enumerate(deadline) if c==n)+' 0: 00008067 ret\n' for n in names)
        self.assertTrue(all(linked_service_timing(text,True,clock_capture=True,clock_deadline=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_service_timing(text,True,clock_capture=True)
        with self.assertRaises(ValueError):linked_service_timing(text,True,clock_deadline=True)
        with self.assertRaises(ValueError):linked_service_timing(text.replace('10d34a','10d34c'),True,clock_capture=True,clock_deadline=True)
        for n in (budgeted,owner,cont,'uapi_tcxo_get_us'):
            with self.assertRaises(ValueError):linked_service_timing(text.replace('<'+n+'>','<fake>'),True,clock_capture=True,clock_deadline=True)


class DeliveryDistribution(unittest.TestCase):
    @staticmethod
    def fixture():
        def row(tag,**v):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={x}' for k,x in v.items())+'\n').encode()
        p=dict(version=1,parent=7,generation=19,epoch=5,first_generation=19,last_generation=19,
            samples=3,invalid=0,early=0,cutoff=2,saturated=0,min_us=0,max_us=4000,
            b0=1,b1=0,b2=0,b3=0,b4=0,b5=1,b6=1,b7=0,max_generation=19,max_sequence=0,
            max_target_us=10000,max_observed_us=14000,physical_bound_verified=0,irq=0,
            scope='retained-assembler-epoch-decision-local-target')
        a=dict(p,epoch=0,min_us=1000,max_us=9000,b0=0,b4=1,b6=0,b7=1,max_sequence=65535,
            max_observed_us=19000,scope='endpoint-lifetime-content-valid-callback-observation-local-target')
        return row('PERIODIC_DEVIATION',**p)+row('APP_RX_DEVIATION',**a)+row('RX_R1_SCOPE',generation=7,
            source_generation=19,epoch=5,dispatches=3,irq=0)+row('END',received=3,irq=0)

    def observe(self,raw=None):
        from service_timing_evidence import delivery_distribution_observation
        return delivery_distribution_observation(self.fixture() if raw is None else raw,7,19)

    def test_two_boundaries_never_become_delivery_or_physical_acceptance(self):
        r=self.observe();self.assertTrue(r['observation_pass'],r);self.assertTrue(r['complete_local_observations'])
        self.assertEqual(r['records']['PERIODIC_DEVIATION']['max_us'],4000)
        self.assertEqual(r['records']['APP_RX_DEVIATION']['max_us'],9000)
        self.assertFalse(r['physical_bound_verified']);self.assertFalse(r['full_acceptance'])

    def test_missing_duplicate_malformed_and_foreign_records(self):
        raw=self.fixture()
        for bad in (b'',raw+raw,raw.replace(b'parent=7',b'parent=8'),raw.replace(b'generation=19',b'generation=20'),
            raw.replace(b'version=1',b'version=0'),raw.replace(b'irq=0',b'irq=1'),raw.replace(b'b7=1',b'b7=1 b7=1'),
            raw.replace(b'samples=3',b'samples=-1'),raw.replace(b'samples=3',b'samples=4294967296'),
            raw.replace(b'samples=3',b'samples=true'),raw.replace(b'endpoint-lifetime-content-valid-callback-observation-local-target',b'calibrated')):
            self.assertFalse(self.observe(bad)['observation_pass'],bad)

    def test_partition_and_extrema_counterexamples(self):
        raw=self.fixture()
        for old,new in ((b'b0=1',b'b0=2'),(b'cutoff=2',b'cutoff=4'),(b'max_sequence=65535',b'max_sequence=65536'),
            (b'min_us=1000',b'min_us=999'),(b'max_us=9000',b'max_us=8000'),(b'max_us=9000',b'max_us=3000'),
            (b'max_observed_us=19000',b'max_observed_us=9999'),(b'max_generation=19',b'max_generation=0'),
            (b'first_generation=19',b'first_generation=0'),(b'saturated=0',b'saturated=1'),
            (b'physical_bound_verified=0',b'physical_bound_verified=1')):
            self.assertFalse(self.observe(raw.replace(old,new))['observation_pass'],(old,new))

    def test_ledger_scope_and_epoch_counterexamples(self):
        raw=self.fixture()
        for bad in (raw.replace(b'dispatches=3',b'dispatches=4'),raw.replace(b'received=3',b'received=2'),
            raw.replace(b'epoch=5',b'epoch=0'),raw.replace(b'APP_RX_DEVIATION version=1 parent=7 generation=19 epoch=0',
                b'APP_RX_DEVIATION version=1 parent=7 generation=19 epoch=5')):
            self.assertFalse(self.observe(bad)['observation_pass'])

    def test_explicit_invalid_early_are_not_removed_from_denominator(self):
        raw=self.fixture().replace(b'b0=1 b1=0',b'b0=0 b1=0').replace(b'samples=3 invalid=0 early=0 cutoff=2',
            b'samples=3 invalid=1 early=0 cutoff=2',1).replace(b'min_us=0',b'min_us=2000')
        r=self.observe(raw);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['complete_local_observations'])
        raw=raw.replace(b'invalid=1 early=0',b'invalid=0 early=1')
        r=self.observe(raw);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['complete_local_observations'])

    def test_endpoint_lifetime_keeps_previous_generation_maximum(self):
        raw=self.fixture().replace(b'APP_RX_DEVIATION version=1 parent=7 generation=19 epoch=0 first_generation=19',
            b'APP_RX_DEVIATION version=1 parent=7 generation=19 epoch=0 first_generation=17')
        raw=raw.replace(b'b7=1 max_generation=19',b'b7=1 max_generation=17')
        self.assertTrue(self.observe(raw)['observation_pass'])

    def test_declaration_must_be_paired_typed_and_have_receive_budget(self):
        b=dict(selected_build(),pcm_receive_budget_version=1,pcm_delivery_semantics_version=1,
            pcm_playout_tracking_experiment=False,pcm_delivery_distribution_version=1)
        campaign_profile({'a':b,'b':dict(b)})
        for value in (None,True,False,'1',-1,0,2):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_delivery_distribution_version=value)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_receive_budget_version=0),
            'b':dict(b,pcm_receive_budget_version=0)})

    def test_cli_requires_generation_and_writes_original_input_hash(self):
        from service_timing_evidence import main
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'uart.bin';p.write_bytes(self.fixture());out=io.StringIO()
            with contextlib.redirect_stdout(out):self.assertEqual(main(['delivery-distribution',str(p),'--parent','7','--generation','19']),0)
            r=json.loads(out.getvalue());self.assertTrue(r['observation_pass']);self.assertEqual(r['input'],str(p.resolve()))
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):main(['delivery-distribution',str(p),'--parent','7'])


class ServiceDuration(unittest.TestCase):
    @staticmethod
    def selected(duration=60000):
        return dict(selected_build(),pcm_service_duration_version=1,pcm_duration_ms=duration,pcm_duration_explicit=True)

    def test_existing_three_seconds_and_longer_explicit_windows(self):
        from pcm_profile import service_duration_ms,capture_budget_ms
        for duration in (3000,3010,60000,3600000,86400000):
            b=self.selected(duration);self.assertEqual(service_duration_ms(b),duration)
            self.assertEqual(campaign_profile({'a':b,'b':dict(b)}),(10000,1440,False))
            self.assertEqual(capture_budget_ms({'a':b,'b':dict(b)}),duration+15000)

    def test_legacy_missing_or_zero_remains_three_seconds(self):
        from pcm_profile import service_duration_ms
        b=selected_build();self.assertEqual(service_duration_ms(b),3000)
        self.assertEqual(service_duration_ms(dict(b,pcm_service_duration_version=0)),3000)
        for duration in (None,True,3000.0,3010,60000):
            with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_duration_ms=duration),'b':dict(b,pcm_duration_ms=duration)})

    def test_strict_revision_pair_and_explicit_selection(self):
        b=self.selected()
        for value in (None,True,False,'1',-1,0,2):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,pcm_service_duration_version=value)})
        for value in (None,False,1,'true'):
            with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_duration_explicit=value),'b':dict(b,pcm_duration_explicit=value)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_service_timing_experiment=False),'b':dict(b,pcm_service_timing_experiment=False)})

    def test_range_quantum_mismatch_and_existing_fault_guards(self):
        for duration in (None,True,False,60000.0,'60000',-1,0,2990,3001,86400010,2**32):
            b=self.selected(duration)
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b)})
        b=self.selected()
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':self.selected(60010)})
        for key in ('pcm_recovery_experiment','pcm_restart_experiment','pcm_reconfigure_experiment','pcm_gpio_trace_experiment'):
            bad=dict(b,**{key:True})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})



class TxFrontier(unittest.TestCase):
    @staticmethod
    def fixture():
        def line(tag,**f):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in f.items())+'\n').encode()
        raw=line('SERVICE_TX_FRONTIER_SCOPE',version=1,generation=7,source_generation=19,rejected=6,samples=4,omitted=2,capacity=4,scope='task-wall-not-copy-or-RF',irq=0)
        for i,(stage,observed,selected,finished,through) in enumerate(((2,1100,1120,1130,0),(3,1900,2000,2200,2100),(3,3000,3200,3210,3100),(3,3900,4000,4050,4100))):
            raw+=line('SERVICE_REJECT',slot=i,generation=7,source_generation=19,ticket=100+i,stage=stage,flags=3 if stage==2 else 7,result=-8,raw_result=-8,current=50+i,group_ticks=80,observed_us=observed,finished_us=finished,generated_us=1000,deadline_us=100000,target=0 if stage==2 else 51+i,after_us=0 if stage==2 else 1500,through_us=through,irq=0)
            raw+=line('SERVICE_REJECT_FRONTIER',version=1,slot=i,generation=7,source_generation=19,ticket=100+i,selected_us=selected,irq=0)
        return raw

    def test_distinguishes_selected_window_and_native_intervals_not_cpu(self):
        from service_timing_evidence import tx_frontier_observation
        q=tx_frontier_observation(self.fixture(),7,19)
        self.assertTrue(q['observation_pass'],q);self.assertFalse(q['all_rejections_recorded']);self.assertTrue(q['exercised'])
        self.assertEqual([s['classification'] for s in q['samples']],['COLLECTION_SELECTION_TIMEOUT','NATIVE_INTERVAL_CROSSED_WINDOW','WINDOW_PASSED_BEFORE_NATIVE','NATIVE_TIMEOUT_BEFORE_WINDOW_END_UNKNOWN'])
        self.assertEqual(q['samples'][1]['selection_wall_us'],100);self.assertEqual(q['samples'][1]['native_interval_wall_us'],200)
        self.assertFalse(q['full_acceptance']);self.assertFalse(q['physical_bound_verified'])

    def test_missing_duplicate_identity_clock_and_omitted_counter_fail(self):
        from service_timing_evidence import tx_frontier_observation
        x=self.fixture()
        bad=[x.replace(b'omitted=2',b'omitted=0'),x.replace(b'selected_us=2000',b'selected_us=1800'),
             x.replace(b'selected_us=2000',b'selected_us=2300'),x.replace(b'ticket=101 selected_us',b'ticket=102 selected_us'),
             x.replace(b'capacity=4',b'capacity=8'),x.replace(b'samples=4',b'samples=5'),
             x.replace(b'flags=3',b'flags=0'),x.replace(b'task-wall-not-copy-or-RF',b'copy-CPU-time'),
             x.replace(b'through_us=2100',b'through_us=-1')]
        bad+=[x+b'[AUDIOPCM] SERVICE_REJECT_FRONTIER version=1 slot=0 generation=7 source_generation=19 ticket=100 selected_us=1120 irq=0\n']
        bad+=[x.replace(x.splitlines(keepends=True)[2],b'')]
        for raw in bad:self.assertFalse(tx_frontier_observation(raw,7,19)['observation_pass'])

    def test_empty_scope_is_not_exercised_and_legacy_is_not_upgraded(self):
        from service_timing_evidence import tx_frontier_observation
        raw=b'[AUDIOPCM] SERVICE_TX_FRONTIER_SCOPE version=1 generation=7 source_generation=19 rejected=0 samples=0 omitted=0 capacity=4 scope=task-wall-not-copy-or-RF irq=0\n'
        q=tx_frontier_observation(raw,7,19);self.assertTrue(q['observation_pass']);self.assertFalse(q['exercised'])
        self.assertFalse(tx_frontier_observation(b'',7,19)['observation_pass'])
        with self.assertRaises(ValueError):tx_frontier_observation(raw,True,19)

    def test_sdu_deadline_is_separate_and_clock_stage_was_not_selected(self):
        from service_timing_evidence import tx_frontier_observation
        raw=self.fixture().replace(b'finished_us=4050',b'finished_us=100001')
        q=tx_frontier_observation(raw,7,19);self.assertTrue(q['observation_pass']);self.assertEqual(q['samples'][-1]['classification'],'SOFTWARE_DEADLINE_REACHED_AT_RETURN')
        raw=self.fixture().replace(b'stage=2 flags=3',b'stage=1 flags=1').replace(b'selected_us=1120',b'selected_us=0')
        q=tx_frontier_observation(raw,7,19);self.assertTrue(q['observation_pass']);self.assertIsNone(q['samples'][0]['selection_wall_us'])
        self.assertFalse(tx_frontier_observation(raw.replace(b'selected_us=0',b'selected_us=1120'),7,19)['observation_pass'])

    def test_cli_versioned_raw_observation_has_no_device_actions(self):
        from service_timing_evidence import main
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'selected.uart.bin';p.write_bytes(self.fixture())
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code=main(['tx-frontier',str(p),'--parent','7','--generation','19'])
            q=json.loads(out.getvalue());self.assertEqual(code,0);self.assertTrue(q['observation_pass'])
            self.assertIn('input_sha256',q)


class NativeTxFrontier(unittest.TestCase):
    @staticmethod
    def fixture(kind='irq'):
        raw=TxFrontier.fixture()+b'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=7 epoch=5 role=0 handle=1 associated=3\n'
        for i in range(4):
            n=dict(version=1,slot=i,generation=7,source_generation=19,ticket=100+i,read=0,
                native_generation=7,native_source=19,native_ticket=100+i,handle=1,serial=i,
                valid=1,flags=1,result=-8,enter_us=0,locked_us=0,eligible_us=0,copied_us=0,published_us=0,unlock_us=0,irq=0)
            if i==0:
                n.update(read=-4,native_generation=0,native_source=0,native_ticket=0,handle=0,serial=0,valid=0,flags=0,result=0)
            elif i==1:
                n.update(enter_us=2001,locked_us=2150,eligible_us=2160,unlock_us=2190)
                if kind=='entry':n.update(enter_us=2150,locked_us=2160,eligible_us=2170)
                if kind=='guard':n.update(locked_us=2010,eligible_us=2150)
                if kind=='copy':n.update(locked_us=2010,eligible_us=2020,copied_us=2150,flags=3)
                if kind=='publish':n.update(locked_us=2010,eligible_us=2020,copied_us=2030,published_us=2150,flags=7)
            elif i==2:n.update(enter_us=3201,locked_us=3202,eligible_us=3203,unlock_us=3205)
            else:n.update(enter_us=4001,locked_us=4002,eligible_us=4003,unlock_us=4040)
            raw+=('[AUDIOPCM] SERVICE_REJECT_NATIVE '+' '.join(f'{k}={v}' for k,v in n.items())+'\n').encode()
        return raw

    def test_splits_actual_irq_guard_copy_publication_brackets(self):
        from service_timing_evidence import tx_frontier_observation
        expected={'entry':'WINDOW_PASSED_BY_ENTRY_OBSERVATION','irq':'WINDOW_PASSED_BY_LOCK_OBSERVATION','guard':'GUARD_INTERVAL_CROSSED_WINDOW',
            'copy':'OWNED_COPY_INTERVAL_CROSSED_WINDOW','publish':'PUBLICATION_INTERVAL_CROSSED_WINDOW'}
        for kind,cause in expected.items():
            q=tx_frontier_observation(self.fixture(kind),7,19,native=True);self.assertTrue(q['observation_pass'],q)
            self.assertEqual(q['samples'][0]['native_classification'],'NOT_SUBMITTED')
            self.assertEqual(q['samples'][1]['native_classification'],cause)
            self.assertEqual(q['samples'][2]['native_classification'],'WINDOW_PASSED_BEFORE_NATIVE')
            self.assertEqual(q['samples'][3]['native_classification'],'NATIVE_TIMEOUT_ORIGIN_UNKNOWN')
            self.assertEqual(q['samples'][1]['caller_to_entry_wall_us'],150 if kind=='entry' else 1)
            self.assertFalse(q['all_rejections_recorded']);self.assertFalse(q['full_acceptance'])

    def test_exact_owner_clock_reached_bits_result_and_serial_required(self):
        from service_timing_evidence import tx_frontier_observation
        raw=self.fixture()
        for before,after in ((b'native_ticket=101',b'native_ticket=999'),(b'native_source=19',b'native_source=20'),
            (b'read=0 native_generation',b'read=-7 native_generation'),(b'locked_us=2150',b'locked_us=1900'),
            (b'unlock_us=2190',b'unlock_us=2300'),(b'serial=2',b'serial=1'),(b'valid=1',b'valid=0'),
            (b'flags=1 result=-8',b'flags=9 result=-8'),(b'eligible_us=2160',b'eligible_us=0'),
            (b'copied_us=0 published_us',b'copied_us=2165 published_us'),(b'handle=1 associated',b'handle=2 associated'),
            (b'flags=0 result=0',b'flags=1 result=0')):
            with self.subTest(before=before):self.assertFalse(tx_frontier_observation(raw.replace(before,after),7,19,native=True)['observation_pass'])
        self.assertFalse(tx_frontier_observation(TxFrontier.fixture(),7,19,native=True)['observation_pass'])
        with self.assertRaises(ValueError):tx_frontier_observation(raw,7,19,native=1)

    def test_legacy_result_is_identical_when_native_observation_not_requested(self):
        from service_timing_evidence import tx_frontier_observation
        self.assertEqual(tx_frontier_observation(self.fixture(),7,19),tx_frontier_observation(TxFrontier.fixture(),7,19))

    def test_build_flag_cannot_enable_on_ordinary_profiles(self):
        import subprocess,sys
        p=subprocess.run([sys.executable,str(Path(__file__).with_name('build_audio.py')),
            'native-frontier-refused-fixture','--pcm-tx-native-frontier'],capture_output=True,text=True)
        self.assertEqual(p.returncode,2);self.assertIn('requires isolated --iob-media-update',p.stderr)

    def test_BODY_native_frontier_cannot_skip_pre_TX_owner_or_mix_storage(self):
        import subprocess,sys
        base=[sys.executable,str(Path(__file__).with_name('build_audio.py')),'native-frontier-BODY-refused-fixture',
            '--control-node','1','--service-db','--service-properties','--service-config','--service-channel',
            '--pcm-session','--startup-policy','ready-gate','--iob-open-lead-events','20','--parent-timeout-ms','5000',
            '--pcm-duration-ms','1000','--pcm-body-periodic','--pcm-secure','--parent-fresh-pair',
            '--pcm-layout-capture','--pcm-tx-envelope','--pcm-rx-envelope','--pcm-post-phases','--pcm-body-task-service',
            '--pcm-rx-admission-trace','--pcm-body-host-budget-us','2000','--pcm-tx-native-frontier']
        for extra,expected in (([],b'requires isolated --iob-media-update'),
            (['--pcm-pre-tx-ingress','--pcm-tx-block-start'],b'no block-start')):
            p=subprocess.run(base+extra,capture_output=True)
            self.assertEqual(p.returncode,2);self.assertIn(expected,p.stderr)
        p=subprocess.run(base[:-1]+['--pcm-pre-tx-ingress','--pcm-source-priority'],capture_output=True)
        self.assertEqual(p.returncode,2);self.assertIn(b'requires isolated pre-TX BODY and native TX frontier',p.stderr)
        p=subprocess.run(base+['--pcm-pre-tx-ingress','--pcm-body-control-service'],capture_output=True)
        self.assertEqual(p.returncode,2);self.assertIn(b'requires the isolated source-priority BODY owner',p.stderr)


class RejectedTxCost(unittest.TestCase):
    @staticmethod
    def fixture():
        raw=NativeTxFrontier.fixture()
        def line(tag,**fields):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in fields.items())+'\n').encode()
        for i,(begin,end) in enumerate(((1090,1130),(1890,2200),(2990,3210),(0,0))):
            owner=dict(version=1,slot=i,parent=7,generation=19,ticket=100+i)
            raw+=line('SERVICE_REJECT_IRQ',**owner,result=-2 if i==3 else 0,valid=int(i!=3),begin_us=begin,end_us=end,total_us=40 if i==1 else 0,irq=0)
            raw+=line('SERVICE_REJECT_IRQ_MAX',**owner,calls=int(i==1),completed=int(i==1),nested=0,depth=int(i==1),errors=0,overflow=0,number=47 if i==1 else 0,handler=0x128000 if i==1 else 0,begin_us=2100 if i==1 else 0,end_us=2140 if i==1 else 0,irq=0)
            raw+=line('SERVICE_REJECT_TASK',**owner,switches=2 if i==1 else 0,away_us=55 if i==1 else 0,number=6 if i==1 else 0,begin_us=2090 if i==1 else 0,end_us=2145 if i==1 else 0,identity=int(i==1),entry=0x201234 if i==1 else 0,priority=5 if i==1 else 0,state=16 if i==1 else 0,irq=0)
        return raw

    def observe(self,raw,version=1):
        from service_timing_evidence import tx_rejected_cost_observation,tx_frontier_observation
        return tx_rejected_cost_observation(raw,7,19,version,tx_frontier_observation(raw,7,19,native=True))

    def test_exact_rejected_ticket_and_optional_identity_not_disjoint_CPU(self):
        q=self.observe(self.fixture());self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['sampled_rejections'],3);self.assertEqual(q['unmeasured_rejections'],1)
        self.assertFalse(q['all_saved_rejections_measured']);self.assertFalse(q['CPU_bound']);self.assertFalse(q['full_acceptance'])
        self.assertEqual(q['records'][1]['maximum_outer_overlap_us']['entry_to_lock'],40)
        self.assertEqual(q['records'][1]['maximum_task_overlap_us']['entry_to_lock'],55)
        self.assertIsNone(q['records'][3]['cost'])
        raw=self.fixture().replace(b'identity=1 entry=2101812 priority=5 state=16',b'identity=0 entry=0 priority=0 state=0')
        q=self.observe(raw);self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['records'][1]['task']['identity'],0)

    def test_missing_duplicate_owner_identity_interval_and_unmeasured_fail_closed(self):
        raw=self.fixture()
        bad=[raw.replace(b'identity=1 entry=2101812',b'identity=0 entry=2101812'),
             raw.replace(b'priority=5 state=16',b'priority=-1 state=16'),raw.replace(b'priority=5 state=16',b'priority=5 state=-16'),
             raw.replace(b'identity=1 entry=2101812',b'extra=99 identity=1 entry=2101812'),
             raw.replace(b'priority=5 state=16',b'priority=32 state=16'),raw.replace(b'priority=5 state=16',b'priority=5 state=17'),
             raw.replace(b'end_us=2140',b'end_us=2180'),raw.replace(b'end_us=2145',b'end_us=2180'),
             raw.replace(b'end_us=2200 total_us',b'end_us=2201 total_us'),
             raw.replace(b'result=-2 valid=0',b'result=-2 valid=1'),raw.replace(b'result=-2 valid=0',b'result=-8 valid=0'),
             raw.replace(b'ticket=101 result=0 valid',b'ticket=102 result=0 valid')]
        line=next(x for x in raw.splitlines(keepends=True) if b'] SERVICE_REJECT_TASK ' in x)
        bad.extend((raw+line,raw.replace(line,b'')))
        for x in bad:
            with self.subTest(raw=x[-200:]):self.assertFalse(self.observe(x)['observation_pass'])

    def test_default_scope_and_zero_rejections_are_not_claimed_exercised(self):
        self.assertFalse(self.observe(self.fixture(),0)['observation_pass'])
        self.assertTrue(self.observe(NativeTxFrontier.fixture(),0)['observation_pass'])
        from service_timing_evidence import tx_rejected_cost_observation
        q=tx_rejected_cost_observation(b'',7,19,1,dict(observation_pass=True,samples=[]))
        self.assertTrue(q['observation_pass']);self.assertFalse(q['exercised']);self.assertFalse(q['all_saved_rejections_measured'])


if __name__=='__main__':unittest.main()
