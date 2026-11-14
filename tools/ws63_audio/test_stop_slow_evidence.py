"""Controlled slow-consumer model evidence; never radio/normal-DRAIN success."""
import unittest
import re
import subprocess
import sys
from pathlib import Path
from stop_slow_evidence import observe
from pcm_profile import campaign_profile
from test_stop_tail_evidence import record,failure_record


def line(tag,**q):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in q.items())+'\n').encode()


def fixture(node=1,target=1):
    data=line('STOP_SLOW_SCOPE',version=1,node=node,target=target,configured_us=120000,streams=2,trace=1,
        scope='controlled-task-consumer',irq=0)
    for i in (0,1):
        gen=1+i*2;token=5+i*2;t=1000000+i*1000000;slow=node==target
        end=t+(170000 if slow else 70000)
        data+=record(generation=gen,token=token,eligible=3,consumed=1 if slow else 3,cancel_after=2 if slow else 0,
            expired=0,result=-8 if slow else 0,accepted_us=t,deadline_us=t+100000,tx_retired_us=t+1000,
            tail_done_us=end,consume_us=end,tardiness_max_us=end-t-50000,
            consume_due_us=t+50000 if slow else t+70000,
            completed_us=end+1000,associated=1 if not i else 0,restarted_us=end+2000 if not i else 0,
            released_us=0 if not i else end+2000).replace(b'STOP_TAIL ',b'CYCLE_STOP_TAIL ')
        data+=failure_record(generation=gen,token=token,seen=3 if slow else 0,overflow=2 if slow else 0,
            reason=4 if slow else 0,seq=10 if slow else 0,axis_seq=10 if slow else 0,
            period_us=10000 if slow else 0,have_axis=int(slow),due_valid=int(slow),slot_state=2 if slow else 0,
            quality=0,time_error_us=0,epoch=int(slow),missed=0,decision_us=end if slow else 0,
            poll_us=t+50000 if slow else 0,previous_sink_us=t+49999 if slow else 0,
            axis_due_us=t+50000 if slow else 0,frame_due_us=t+50000 if slow else 0,
            arrival_us=t if slow else 0,reference_us=0,drain_deadline_us=t+100000 if slow else 0,
            previous_consume_us=0).replace(b'STOP_FAILURE ',b'CYCLE_STOP_FAILURE ')
        data+=line('CYCLE_STOP_TRACE',version=1,index=i,result=0,generation=gen,token=token,records=3,eligible=3,
            consumed=1 if slow else 3,cancelled=2 if slow else 0,expired=0,fault=0,clock_valid=1,
            scope='core-slot-outcomes-before-START',irq=0)
        for j in range(3):data+=line('CYCLE_STOP_TRACE_ROW',version=1,index=i,generation=gen,token=token,slot=j,
            seq=10+j,outcome=2 if slow and j else 1,reason=(3 if j else 4) if slow else 0,due_valid=1,
            due_us=t+50000+j*10000,decision_us=end if slow else t+50000+j*10000,irq=0)
        data+=line('CYCLE_STOP_SLOW',version=1,index=i,injected=int(slow),generation=gen if slow else 0,
            token=token if slow else 0,seq=10 if slow else 0,due_us=t+50000 if slow else 0,
            entry_us=t+50000 if slow else 0,return_us=end if slow else 0,configured_us=120000,target=target,
            scope='controlled-task-delay',irq=0)
    return data


class SlowStop(unittest.TestCase):
    def test_empty_peer_tail_is_neutral_not_a_nonempty_exercise(self):
        raw=fixture(2,1);parts=[]
        for ln in raw.splitlines(keepends=True):
            if b'CYCLE_STOP_TRACE_ROW ' in ln:continue
            if b'CYCLE_STOP_TAIL ' in ln:
                ln=ln.replace(b'eligible=3',b'eligible=0').replace(b'consumed=3',b'consumed=0')
                for k in ('consume_us','consume_due_us','tardiness_max_us'):ln=re.sub(k.encode()+rb'=\d+',k.encode()+b'=0',ln)
            if b'CYCLE_STOP_TRACE ' in ln:ln=ln.replace(b'records=3',b'records=0').replace(b'eligible=3',b'eligible=0').replace(b'consumed=3',b'consumed=0')
            parts.append(ln)
        raw=b''.join(parts);q=observe(raw,2,1,120000)
        self.assertEqual(q['version'],2)
        self.assertTrue(q['controlled_trial_pass'],q);self.assertTrue(q['normal_drain_pass'])
        self.assertFalse(q['nonempty_control_tail_exercised'])
        self.assertFalse(observe(raw.replace(b'node=2',b'node=1'),1,1,120000)['controlled_trial_pass'])
        self.assertFalse(observe(raw.replace(b'eligible=0',b'eligible=1',1),2,1,120000)['controlled_trial_pass'])
        self.assertFalse(observe(raw+next(x for x in fixture(2,1).splitlines(keepends=True) if b'CYCLE_STOP_TRACE_ROW ' in x),2,1,120000)['controlled_trial_pass'])

    def test_invalid_build_selection_is_rejected_before_build_or_device(self):
        root=Path(__file__).resolve().parents[2]
        common=['--control-node','1','--service-db','--service-properties','--service-config',
            '--service-channel','--pcm-session','--pcm-restart']
        for extra,message in ((['--pcm-stop-sink-delay-us','120000'],'requires --pcm-stop-sink-node'),
            (['--pcm-stop-sink-node','1','--pcm-stop-cancel'],'requires isolated normal DRAIN/START'),
            (['--pcm-stop-sink-node','1','--pcm-stop-sink-delay-us','100000'],'requires101..500'),
            (['--pcm-stop-sink-node','1','--pcm-stop-sink-delay-us','120001'],'requires101..500'),
            (['--pcm-stop-sink-node','1','--pcm-stop-sink-delay-us','501000'],'requires101..500')):
            name='invalid-stop-slow-cli-test'
            p=subprocess.run([sys.executable,str(root/'tools/ws63_audio/build_audio.py'),name]+common+extra,
                capture_output=True,text=True)
            self.assertEqual(p.returncode,2);self.assertIn(message,p.stderr)
            self.assertFalse((root/'artifacts/ws63-audio'/name).exists())

    def test_explicit_timeout_does_not_become_normal_pass(self):
        for target in (1,2):
            for node in (1,2):
                q=observe(fixture(node,target),node,target,120000)
                self.assertTrue(q['controlled_trial_pass'],q)
                self.assertEqual(q['normal_drain_pass'],node!=target)
                self.assertFalse(q['full_acceptance'])
                for c in q['cycles']:
                    f=c['original_first_failure']
                    self.assertTrue(f['first_decision_proved'])
                    self.assertEqual(f['evidence_complete'],node!=target)
                    self.assertEqual(f['record']['overflow'],2 if node==target else 0)

    def test_counterexamples_fail_closed(self):
        good=fixture()
        for before,after in (
            (b'target=1',b'target=2'),(b'streams=2',b'streams=1'),
            (b'decision_us=1170000',b'decision_us=1169999'),
            (b'outcome=2 reason=3',b'outcome=1 reason=3'),(b'outcome=2 reason=3',b'outcome=2 reason=5'),
            (b'overflow=2',b'overflow=0'),(b'return_us=1170000',b'return_us=1169999'),
            (b'clock_valid=1',b'clock_valid=0'),(b'slot=1 seq=11',b'slot=1 seq=10'),
            (b'index=1 result=0',b'index=0 result=0'),(b'fault=0 clock_valid',b'fault=1 clock_valid'),
            (b'outcome=1 reason=4 due_valid=1',b'outcome=1 reason=4 due_valid=0'),
            (b'configured_us=120000',b'configured_us=121000'),
        ):
            self.assertIn(before,good)
            self.assertFalse(observe(good.replace(before,after,1),1,1,120000)['controlled_trial_pass'],(before,after))
        row=next(x for x in good.splitlines(keepends=True) if b'CYCLE_STOP_TRACE_ROW ' in x)
        self.assertFalse(observe(good.replace(row,b'',1),1,1,120000)['controlled_trial_pass'])
        self.assertFalse(observe(good+row,1,1,120000)['controlled_trial_pass'])
        self.assertFalse(observe(good+row.replace(b'index=0',b'index=2'),1,1,120000)['controlled_trial_pass'])
        with self.assertRaises(ValueError):observe(good+row.replace(b'version=1',b'version=1 version=1'),1,1,120000)
        with self.assertRaises(ValueError):observe(good+row.rstrip()+b'\x00\n',1,1,120000)

    def test_profile_types_and_pairing(self):
        p=dict(pcm_session_audit=True,service_channel_audit=True,pcm_restart_experiment=True,
            pcm_stop_slow_version=1,pcm_stop_slow_node=1,pcm_stop_slow_us=120000)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,320,False))
        for key,v in (('pcm_stop_slow_version',True),('pcm_stop_slow_version',0),('pcm_stop_slow_node',True),
            ('pcm_stop_slow_us',120001),('pcm_stop_slow_us',100000),('pcm_stop_slow_us',501000)):
            with self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,**{key:v})})
        for key,v in (('pcm_restart_experiment',False),('pcm_stop_cancel_version',2),('pcm_recovery_experiment',True)):
            bad=dict(p,**{key:v})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':dict(bad)})


if __name__=='__main__':unittest.main()
