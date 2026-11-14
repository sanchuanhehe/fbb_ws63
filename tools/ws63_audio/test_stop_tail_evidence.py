import unittest
from stop_tail_evidence import board,cycle_tails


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


if __name__=='__main__':unittest.main()
