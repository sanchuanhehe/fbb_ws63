"""Offline zero attribution tests; upstream lifecycle/R1 parsers modeled here."""
import copy
import unittest
from unittest.mock import patch
from zero_trace_evidence import board,classify


def fixture():
    m=dict(pcm_zero_trace_version=1,pcm_rx_admission_trace_version=1,pcm_r1_failures_audit=True,
        pcm_1440_session_experiment=True,pcm_service_timing_experiment=True,pcm_timed_restart_version=1,
        pcm_receive_budget_version=1,pcm_cold_control_version=1,pcm_start_budget_version=1,
        pcm_pending_start_rx_version=1,control_node=1,pcm_format={})
    z=dict(version=1,parent=91,slot=0,generation=11,seq=7,planned_us=1000,decision_before_us=1010,
        decision_after_us=1011,enter_us=1012,return_us=1013,callback=1,clock_valid=1,
        match_state=0,used_before=0,used_after=0,radio_lost=0,rebuffering=0,skipped=0,irq=0)
    e=dict(version=1,parent=91,slot=0,generation=11,seq=7,native_valid=1,push_seen=1,counter=7,
        native_epoch=4,rx_epoch=3,enqueue_before_us=800,enqueue_after_us=801,dequeued_us=900,
        target_us=950,host_us=960,push_result=-8,formal_seen=0,formal_us=0,late_seen=0,late_us=0,irq=0)
    cycle=dict(observation_pass=True,child_install=dict(observation_pass=True,records=dict(child=dict(generation=91,epoch=4,iob=3))),
        timing=dict(records=dict(CYCLE_TIME=[dict(parent=91,generation=11),dict(parent=91,generation=12)],
            CYCLE_RX=[dict(generation=11,zero=1),dict(generation=12,zero=0)])),
        records=dict(CYCLE_NATIVE=[dict(parent=91,generation=11,native_epoch=4,rx_epoch=3),dict(parent=91,generation=12,native_epoch=4,rx_epoch=5)]))
    failures=[dict(parent=91,kind=1,generation=11,epoch=3,group=7,due_us=950,observed_us=955)]
    return m,z,e,cycle,failures


def raw(z,e):
    line=lambda tag,d:('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in d.items())+'\n').encode()
    return (b'[AUDIOCTRL] BOOT node=1\n[AUDIOPCM] BOOT node=1\n'
        b'[AUDIOPCM] ZERO_SCOPE version=1 parent=91 seen=1 records=1 overflow=0 invalid=0 saturated=0 history_overwrites=200 capacity=32 history_capacity=16 match_window_us=1000000 retired=1 irq=0\n'+
        line('ZERO_ROW',z)+line('ZERO_CHAIN',e)+
        b'[AUDIOPCM] ZERO_TX_SCOPE version=1 parent=91 seen=0 records=0 overflow=0 capacity=32 retired=1 irq=0\n'
        b'[AUDIOPCM] TX_OUTCOME completed=0 unconfirmed=100 expired=0 cancelled=0 failed=0 irq=0\n')


class ZeroEvidence(unittest.TestCase):
    def observe(self,case,data=None):
        m,z,e,c,f=case
        with patch('zero_trace_evidence.timed_restart_observation',return_value=c),patch(
                'zero_trace_evidence.review',return_value=dict(observation_pass=True,failure=dict(records=dict(failures=f)))):
            return board(raw(z,e) if data is None else data,m)

    def test_exact_host_rejection_is_local_mechanism_not_content_or_air_loss(self):
        x=self.observe(fixture());self.assertTrue(x['observation_pass'],x)
        a=x['zeros'][0]['attribution'];self.assertEqual(a['reason'],'HOST_TIMED_ADMISSION_REJECTED')
        self.assertTrue(a['proven_local_mechanism']);self.assertFalse(a['air_loss_proven']);self.assertFalse(a['content_validated'])

    def test_current_cold2_retired_report_is_supported(self):
        case=fixture();case[0]["pcm_cold_control_version"]=2
        x=self.observe(case);self.assertTrue(x["observation_pass"],x)

    def test_native_records_do_not_substitute_for_cycle_timing_zero_counts(self):
        case=fixture();case[3]['records']['CYCLE_RX']=case[3]['timing']['records'].pop('CYCLE_RX')
        self.assertFalse(self.observe(case)['observation_pass'])

    def test_counts_or_nearby_wrong_frame_do_not_replace_exact_witness(self):
        for key,value in (('parent',92),('generation',12),('epoch',4),('group',8),('due_us',951),('kind',2)):
            case=fixture();case[-1][0][key]=value
            a=self.observe(case)['zeros'][0]['attribution'];self.assertFalse(a['proven_local_mechanism'])

    def test_native_queued_before_zero_but_taken_afterwards_and_late_disposition(self):
        case=fixture();case[2].update(dequeued_us=1020,host_us=1030,late_seen=1,late_us=1040)
        a=self.observe(case)['zeros'][0]['attribution'];self.assertEqual(a['reason'],'NATIVE_QUEUED_HOST_TAKEN_AFTER_ZERO')
        self.assertTrue(a['later_disposition'][0]['after_zero'])

    def test_matching_cache_and_radio_states_are_explicit(self):
        m,z,e,c,f=fixture()
        for key,v,reason in (('match_state',1,'MATCHING_PUBLIC_CALLBACK_PENDING'),
                ('match_state',3,'MATCHING_PUBLIC_COPY_EXPIRED_AT_CONSUMPTION'),
                ('radio_lost',1,'LOCAL_RADIO_FENCE_OR_REBUFFER')):
            q=dict(z,**{key:v});self.assertEqual(classify(q,e,f)['reason'],reason)

    def test_scope_overflow_reports_incomplete_without_discarding_rows(self):
        case=fixture();case[3]['timing']['records']['CYCLE_RX'][0]['zero']=2
        data=raw(case[1],case[2]).replace(b'seen=1 records=1 overflow=0',b'seen=2 records=1 overflow=1')
        r=self.observe(case,data);self.assertFalse(r['observation_pass']);self.assertEqual(len(r['zeros']),1)

    def test_bad_owner_clock_epoch_alias_and_missing_rows_fail(self):
        for change in range(7):
            case=fixture();m,z,e,c,f=case
            if change==0:e['native_epoch']=3
            if change==1:e['rx_epoch']=4
            if change==2:e['seq']=8
            if change==3:z['generation']=12
            if change==4:z['enter_us']=1009
            if change==5:e['enqueue_after_us']=950
            if change==6:z['slot']=1
            self.assertFalse(self.observe(case)['observation_pass'],change)

    def test_historical_counter_closure_is_not_trace_evidence(self):
        case=fixture();case[0]['pcm_zero_trace_version']=0
        self.assertFalse(self.observe(case)['observation_pass'])
        self.assertIn('historical counts',self.observe(case)['error'])

    def test_source_expiry_records_keep_window_selection_distinct_from_native_acceptance(self):
        case=fixture();data=raw(case[1],case[2]).replace(
            b'ZERO_TX_SCOPE version=1 parent=91 seen=0 records=0',b'ZERO_TX_SCOPE version=1 parent=91 seen=1 records=1').replace(
            b'expired=0 cancelled=0 failed=0',b'expired=1 cancelled=0 failed=0')
        data+=b'[AUDIOPCM] ZERO_TX version=1 parent=91 slot=0 generation=11 ticket=5 source_index=7 result=-8 scheduled_us=600 generated_us=601 deadline_us=900 completed_us=950 window_valid=1 counter=7 stage=3 native_called=1 native_accepted=0 irq=0\n'
        x=self.observe(case,data);self.assertTrue(x['observation_pass'],x)
        self.assertFalse(x['tx_failures'][0]['native_accepted'])
        for a,b in ((b'result=-8',b'result=-14'),(b'counter=7 stage=3',b'counter=-7 stage=3'),
                    (b'window_valid=1 counter=7',b'window_valid=0 counter=7'),
                    (b'completed_us=950',b'completed_us=600'),(b'ticket=5',b'ticket=0')):
            self.assertFalse(self.observe(case,data.replace(a,b))['observation_pass'],b)


if __name__=='__main__':unittest.main()
