import unittest
from stop_tail_evidence import board,cycle_tails,cancel_observation
from pcm_profile import campaign_profile
from pathlib import Path
import subprocess
import sys


def record(**changes):
    q=dict(version=1,generation=1,token=5,policy=0,phase=2,eligible=2,consumed=2,cancel_before=1,
        cancel_after=0,expired=0,result=0,native_quiet=1,associated=0,clock_valid=1,accepted_us=1000000,
        deadline_us=1100000,tx_retired_us=1003000,tail_done_us=1060001,consume_us=1060000,
        consume_due_us=1059999,tardiness_max_us=1,completed_us=1060002,restarted_us=0,
        released_us=1065000,scope='core-last-stop-not-peer-or-air',irq=0)
    q.update(changes)
    return ('[AUDIOPCM] STOP_TAIL '+' '.join(f'{k}={v}' for k,v in q.items())+'\r\n').encode()


class TailEvidence(unittest.TestCase):
    def test_normal_drain_and_separate_immediate_policy(self):
        self.assertTrue(board(record())['observation_pass'])
        self.assertTrue(board(record(policy=1,consumed=0,cancel_after=2,result=-9,
            consume_us=0,consume_due_us=0,tardiness_max_us=0))['observation_pass'])
        self.assertFalse(board(record())['full_acceptance'])

    def test_missing_duplicate_unknown_version_and_context(self):
        for raw in (b'',record()+record(),record(version=0),record(irq=1),record(clock_valid=0),
                    record()+b'[AUDIOPCM] STOP_TAIL malformed\n',record(scope='air-success')):
            self.assertFalse(board(raw)['observation_pass'])

    def test_timeout_expiry_and_discard_cannot_pass_drain(self):
        for q in (dict(consumed=1,cancel_after=1,result=-8),dict(consumed=1,expired=1,result=-8),
                  dict(result=-8),dict(eligible=3),dict(consumed=2,cancel_after=1),dict(eligible=13,consumed=13)):
            self.assertFalse(board(record(**q))['observation_pass'])


def two_tails():
    a=record(associated=1,released_us=0,restarted_us=1900001).replace(b'] STOP_TAIL ',b'] CYCLE_STOP_TAIL ')
    z=record(generation=2,token=7,accepted_us=2000000,deadline_us=2100000,tx_retired_us=2003000,
        tail_done_us=2060001,consume_us=2060000,consume_due_us=2059999,completed_us=2060002,released_us=2065000)
    windows=[dict(generation=1,start_us=900000,end_us=1060020,request_us=899000),
             dict(generation=2,start_us=1900002,end_us=2060020,request_us=1900000)]
    return a+z.replace(b'] STOP_TAIL ',b'] CYCLE_STOP_TAIL ')+z,windows


class RetainedStopEvidence(unittest.TestCase):
    def test_cancel_mode_needs_explicit_request_and_real_nonempty_cancellation(self):
        data,windows=two_tails()
        marker=b'[AUDIOPCM] STOP_CANCEL_SCOPE version=1 node=1 local_policy=1 peer_policy=0 restart=1 scope=local-initiator-only irq=0\r\n'
        cancelled=data.replace(b'policy=0 ',b'policy=1 ').replace(b'consumed=2 ',b'consumed=0 ').replace(b'cancel_after=0 ',b'cancel_after=2 ').replace(b'result=0 ',b'result=-9 ')
        tails=cycle_tails(cancelled,windows)
        self.assertTrue(tails['observation_pass'])
        self.assertTrue(cancel_observation(marker+cancelled,1,tails)['observation_pass'])
        current=marker.replace(b'version=1',b'version=2').replace(b'restart=1',b'streams=2')
        self.assertTrue(cancel_observation(current+cancelled,1,tails,2)['observation_pass'])
        self.assertFalse(cancel_observation(current+cancelled,1,tails,1)['observation_pass'])
        self.assertFalse(cancel_observation(marker+cancelled,1,tails,2)['observation_pass'])
        with self.assertRaises(ValueError):cancel_observation(current+cancelled,1,tails,True)
        for raw in (cancelled,marker+marker+cancelled,marker.replace(b'node=1',b'node=2')+cancelled,
                    marker.replace(b'local_policy=1',b'local_policy=0')+cancelled):
            self.assertFalse(cancel_observation(raw,1,tails)['observation_pass'])
        self.assertFalse(cancel_observation(marker+data,1,cycle_tails(data,windows))['observation_pass'])
        empty=cancelled.replace(b'eligible=2 ',b'eligible=0 ').replace(b'cancel_after=2 ',b'cancel_after=0 ')
        self.assertFalse(cancel_observation(marker+empty,1,cycle_tails(empty,windows))['observation_pass'])
        peer=marker.replace(b'node=1 local_policy=1',b'node=2 local_policy=0')
        self.assertTrue(cancel_observation(peer+data,2,cycle_tails(data,windows))['observation_pass'])
        with self.assertRaises(ValueError):cancel_observation(marker+data,True,tails)

    def test_cancel_capture_is_typed_paired_and_cannot_enable_recovery(self):
        p=dict(pcm_stop_cancel_version=1,pcm_session_audit=True,pcm_restart_experiment=True)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for key,value in [('pcm_stop_cancel_version',True),('pcm_stop_cancel_version',0),
                          ('pcm_restart_experiment',False),('pcm_recovery_experiment',True)]:
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,**{key:value})})
        driver=Path(__file__).with_name('build_audio.py')
        for args in ([],['--service-channel','--pcm-session']):
            result=subprocess.run([sys.executable,str(driver),'rejected-cancel-fixture','--pcm-stop-cancel',*args],capture_output=True,text=True)
            self.assertEqual(result.returncode,2);self.assertIn('--pcm-stop-cancel requires',result.stderr)

    def test_first_retains_then_final_releases(self):
        data,windows=two_tails();q=cycle_tails(data,windows)
        self.assertTrue(q['observation_pass'],q);self.assertFalse(q['full_acceptance'])
        self.assertEqual(q['cycles'][0]['record']['associated'],1)
        self.assertEqual(q['cycles'][1]['record']['associated'],0)

    def test_missing_duplicate_wrong_identity_or_released_before_restart(self):
        data,windows=two_tails();lines=data.splitlines(True)
        for bad in (b'',data.replace(lines[0],b''),data+lines[0],data.replace(b'associated=1',b'associated=0'),
                    data.replace(b'token=7',b'token=5'),data.replace(b'restarted_us=1900001',b'restarted_us=899999'),
                    data.replace(b'generation=2',b'generation=1'),data.replace(b'phase=2',b'phase=1'),
                    data.replace(lines[-1],lines[-1].replace(b'token=7',b'token=8'))):
            self.assertFalse(cycle_tails(bad,windows)['observation_pass'])

    def test_wrong_windows_and_discarded_tail_fail_without_losing_legacy_defaults(self):
        data,windows=two_tails()
        for wrong in ([],windows[:1],[dict(windows[0],generation=2),windows[1]],
                      [windows[0],dict(windows[1],start_us=1899999)]):
            self.assertFalse(cycle_tails(data,wrong)['observation_pass'])
        self.assertFalse(cycle_tails(data.replace(b'consumed=2',b'consumed=1'),windows)['observation_pass'])
        self.assertTrue(board(record())['observation_pass'])

    def test_no_retirement_or_release_and_rebased_bad_clocks(self):
        for q in (dict(native_quiet=0),dict(associated=1),dict(released_us=0),dict(phase=1),
                  dict(consume_us=1100000),dict(consume_due_us=1060001),dict(tx_retired_us=0),
                  dict(tail_done_us=1060003),dict(restarted_us=999999),dict(tardiness_max_us=0),
                  dict(deadline_us=1200000),dict(completed_us=0),dict(released_us=2**64),dict(restarted_us=-1)):
            self.assertFalse(board(record(**q))['observation_pass'])


class TimedCustodyTail(unittest.TestCase):
    @staticmethod
    def fixture(node=1):
        from test_pcm_restart_evidence import timed_trace
        from test_rx_custody_evidence import fixture
        from test_secure_pcm_evidence import child_trace
        fmt=dict(sample_rate_hz=48000,interval_us=10000,sdu_bytes=1440,bits=24,channels=1,signed_samples=1,little_endian=1)
        data=timed_trace(node)+child_trace(node-1)
        data+=fixture(offered=24,freed=24,blocked=0).splitlines(True)[0]
        data+=b'[AUDIOPCM] RX_DRAIN_NATIVE version=1 blocked_descriptors=0 discarded_copies=0 scope=component-lifetime-not-air irq=0\n'
        a=record(accepted_us=1100000,deadline_us=1200000,tx_retired_us=1120000,tail_done_us=1160000,
            consume_us=1159999,consume_due_us=1159998,completed_us=1160001,associated=1,released_us=0,restarted_us=1999950)
        z=record(generation=2,token=7,accepted_us=2100000,deadline_us=2200000,tx_retired_us=2120000,tail_done_us=2160000,
            consume_us=2159999,consume_due_us=2159998,completed_us=2160001,associated=0,released_us=2180000)
        data+=a.replace(b'] STOP_TAIL ',b'] CYCLE_STOP_TAIL ')+z.replace(b'] STOP_TAIL ',b'] CYCLE_STOP_TAIL ')+z
        expected=dict(node=node,pcm_format=fmt,pcm_timed_restart_version=1,pcm_cycle_time_version=2,native_rx_custody_version=1,
            pcm_receive_budget_version=1,native_rx_drain_version=1,pcm_session_audit=True,pcm_restart_experiment=True,
            pcm_secure_experiment=True,pcm_service_timing_experiment=True)
        manifest=dict(expected,control_node=node)
        return data,expected,manifest

    def test_high_format_uses_its_real_crc_windows_and_native_custody(self):
        from stop_tail_evidence import timed_tail_observation
        for node in (1,2):
            d,e,m=self.fixture(node);q=timed_tail_observation(d,e,m)
            self.assertTrue(q['observation_pass'],q['checks']);self.assertEqual(q['version'],3)
            self.assertFalse(q['original_restart']['pass']);self.assertFalse(q['full_acceptance'])

    def test_missing_custody_wrong_format_late_stop_and_bad_crc_keep_failure(self):
        from stop_tail_evidence import timed_tail_observation
        d,e,m=self.fixture()
        sample=next(l for l in d.splitlines(True) if b'CYCLE_SAMPLE ' in l)
        import re
        for bad in (d.replace(b'[AUDIOPCM] RX_CUSTODY ',b'[AUDIOPCM] MISSING_CUSTODY '),
                    d.replace(sample,re.sub(rb'crc=[0-9a-f]{8}',b'crc=00000000',sample)),
                    d.replace(b'borrowed=0',b'borrowed=1'),d.replace(b'eligible=2',b'eligible=3'),
                    d.replace(b'parent_protection=3840',b'parent_protection=0'),d.replace(b'fault=0 submitted',b'fault=-8 submitted')):
            self.assertFalse(timed_tail_observation(bad,e,m)['observation_pass'])
        for key,value in (('native_rx_custody_version',0),('pcm_timed_restart_version',True),('native_rx_drain_version',0)):
            with self.assertRaises(ValueError):timed_tail_observation(d,dict(e,**{key:value}),m)
        with self.assertRaises(ValueError):timed_tail_observation(d,e,dict(m,control_node=True))
        with self.assertRaises(ValueError):timed_tail_observation(d,dict(e,pcm_format=dict(e['pcm_format'],bits=16)),m)


def failure_record(**changes):
    q=dict(version=1,result=0,generation=1,token=5,seen=1,overflow=0,reason=1,seq=65535,axis_seq=65535,
        period_us=10000,have_axis=1,due_valid=1,slot_state=2,quality=0,time_error_us=0,epoch=1,missed=1,
        decision_us=1060000,poll_us=1059900,previous_sink_us=1049999,axis_due_us=1050000,
        frame_due_us=1050000,arrival_us=1000000,reference_us=0,drain_deadline_us=1100000,previous_consume_us=0,
        scope='first-core-stop-decision',irq=0)
    q.update(changes)
    return ('[AUDIOPCM] STOP_FAILURE '+' '.join(f'{k}={v}' for k,v in q.items())+'\n').encode()


class ActualFailureEvidence(unittest.TestCase):
    def trace(self,**changes):
        return record(consumed=1,expired=1,result=-8)+failure_record(**changes)

    def test_cursor_proof_is_independent_of_failed_policy(self):
        from stop_tail_evidence import stop_failure
        q=stop_failure(self.trace())
        self.assertTrue(q['evidence_complete'],q);self.assertFalse(q['stop_policy_pass'])
        self.assertEqual(q['classification'],'LOCAL_PLAY_CURSOR_SKIPPED_FORMAL_TAIL')
        self.assertFalse(q['completion_snapshot_same_host_post']);self.assertFalse(q['full_acceptance'])

    def test_actual_branches_and_consumed_return_are_separate(self):
        from stop_tail_evidence import stop_failure
        self.assertTrue(stop_failure(self.trace(reason=2,arrival_us=1060001))['evidence_complete'])
        self.assertFalse(stop_failure(self.trace(reason=2))['evidence_complete'])
        d=record(consumed=1,cancel_after=1,result=-8,tail_done_us=1100000,completed_us=1100001)+failure_record(
            reason=3,decision_us=1100000,poll_us=1100000)
        self.assertTrue(stop_failure(d)['evidence_complete'])
        d=record(result=-8,tail_done_us=1100000,completed_us=1100001)+failure_record(
            reason=4,decision_us=1100000,poll_us=1059999,missed=0)
        q=stop_failure(d);self.assertTrue(q['evidence_complete'],q)
        self.assertIn('CONSUMED_TAIL',q['classification']);self.assertFalse(q['stop_policy_pass'])

    def test_missing_duplicate_false_identity_overflow_and_bad_due_are_unknown(self):
        from stop_tail_evidence import stop_failure
        self.assertFalse(stop_failure(record())['evidence_complete'])
        for raw in (self.trace()+failure_record(),self.trace(version=0),self.trace(generation=2),self.trace(token=6),
                    self.trace(irq=1),self.trace(seen=2,overflow=1),self.trace(reason=5),self.trace(missed=0),
                    self.trace(frame_due_us=1050001),self.trace(axis_seq=32767),self.trace(quality=2),
                    self.trace(slot_state=1),self.trace(decision_us=1060002),self.trace(poll_us=1060001),
                    self.trace(period_us=0),self.trace(time_error_us=2**32),self.trace(due_valid=0)):
            self.assertFalse(stop_failure(raw)['evidence_complete'],raw)

    def test_completion_snapshot_is_not_fabricated_decision_time_or_timer_identity(self):
        from stop_tail_evidence import stop_failure
        host=b'[AUDIOPCM] STOP_FAILURE_HOST version=1 generation=1 token=5 result=0 captured_us=1060010 entered_us=1059800 enqueue_begin_us=1059700 enqueue_end_us=1059750 previous_exit_us=1049900 stage_begin_us=1059850 wait_begin_us=1059000 wait_return_us=1059600 post=10 previous_post=9 running=1 stage=9 stage_post=10 wait_sequence=10 scope=stop-completion-snapshot-not-decision irq=0\n'
        timer=b'[AUDIOPCM] STOP_FAILURE_TIMER version=1 generation=1 token=5 result=0 due_us=1050000 armed_us=1049900 fire_due_us=1050000 fire_us=1050100 timer_generation=1 timer_token=20 active=1 armed=0 fault=0 fire_generation=1 fire_token=20 scope=stop-completion-last-timer-not-causal irq=0\n'
        q=stop_failure(self.trace()+host+timer,require_host=True)
        self.assertTrue(q['evidence_complete'],q);self.assertTrue(q['completion_snapshot_same_host_post'])
        self.assertTrue(q['last_firing_matches_original_axis'])
        self.assertEqual(q['local_wall_time_parts']['core_poll_to_decision_us'],100)
        q=stop_failure(self.trace()+host.replace(b'entered_us=1059800',b'entered_us=1060001')+timer.replace(b'fire_generation=1',b'fire_generation=2'),require_host=True)
        self.assertTrue(q['evidence_complete']);self.assertFalse(q['completion_snapshot_same_host_post'])
        self.assertFalse(q['last_firing_matches_original_axis']);self.assertEqual(q['local_wall_time_parts'],{})
        self.assertFalse(stop_failure(self.trace()+host,require_host=True)['evidence_complete'])

    def test_complete_healthy_cycle_records_and_last_identity(self):
        from stop_tail_evidence import failure_observation
        from stop_tail_evidence import FAILURE_FIELDS
        data,_=two_tails()
        empty={k:0 for k in FAILURE_FIELDS.split() if k not in ('version','result','generation','token')}
        a=failure_record(**empty)
        z=failure_record(**empty,generation=2,token=7)
        d=data+a.replace(b'] STOP_FAILURE ',b'] CYCLE_STOP_FAILURE ')+z.replace(b'] STOP_FAILURE ',b'] CYCLE_STOP_FAILURE ')+z
        q=failure_observation(d,restart=True,require_host=True)
        self.assertTrue(q['evidence_complete'],q)
        for bad in (d+z,d.replace(a.replace(b'] STOP_FAILURE ',b'] CYCLE_STOP_FAILURE '),b''),
                    d.replace(z,z.replace(b'token=7',b'token=8')),d.replace(z,b'')):
            self.assertFalse(failure_observation(bad,restart=True)['evidence_complete'])
        # Metadata belonging to no recorded STOP must not be silently dropped
        # while constructing the per-cycle view, even if the two tails pass.
        for tag in ('CYCLE_STOP_FAILURE_HOST','CYCLE_STOP_FAILURE_TIMER'):
            orphan=(f'[AUDIOPCM] {tag} version=1 generation=3 token=9 result=0 irq=0\n').encode()
            self.assertFalse(failure_observation(d+orphan,restart=True)['evidence_complete'])


if __name__=='__main__':unittest.main()
