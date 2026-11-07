"""Local retained owner counterexamples, not hardware quality evidence."""
import re
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from host_failure_evidence import review
from test_host_history_evidence import history
from test_wake_budget_evidence import line
from wake_budget_evidence import r1_failure_observation,host_history_observation
from pcm_restart_evidence import _CYCLE_SCHEMAS


def manifest():
    return dict(pcm_timed_restart_version=1,pcm_cycle_time_version=2,pcm_receive_budget_version=1,
                pcm_host_history_version=1,pcm_r1_failures_audit=True)


def retained():
    data=history();lines=[]
    for raw in data.decode().splitlines():
        if 'R1_FAILURE_SCOPE ' in raw:
            raw=raw.replace('generation=19','generation=2').replace('epoch=1 native_epoch=1 epoch_seen=3','epoch=2 native_epoch=2 epoch_seen=1')
        elif 'RX_R1_SCOPE ' in raw:
            raw=raw.replace('source_generation=19 epoch=1 late=1 incomplete=1 rejected_late=1','source_generation=2 epoch=2 late=0 incomplete=1 rejected_late=0')
        elif any(tag in raw for tag in ('R1_FAILURE_SAMPLE ','R1_STAGE_HISTORY ','R1_FAILURE_TIMER ')):
            slot=int(re.search(r' slot=(\d+)',raw)[1]);generation=1 if slot<2 else 2
            raw=raw.replace('generation=19',f'generation={generation}')
            if slot==2 and 'R1_FAILURE_TIMER ' not in raw:raw=raw.replace('epoch=1 ordinal=2','epoch=2 ordinal=0')
        lines.append(raw)
    for index,(request,end,first,last,close) in enumerate(((90000,113000,91000,111000,112000),(119000,140000,119050,130000,135000))):
        g=index+1
        values={
            'CYCLE_TIME':dict(index=index,parent=7,session=1,generation=g,request_us=request,start_us=request+1,end_us=end,period_us=10000,bytes=1440,valid=1,frozen=1),
            'CYCLE_SOURCE':dict(index=index,generation=g,generated=2,first_index=0,last_index=1,first_us=first,last_us=last,stop_observed_us=close,stop_kind=1,clock_errors=0),
            'CYCLE_RX':dict(index=index,generation=g),
            'CYCLE_REJECT':dict(index=index,generation=g),
            'CYCLE_LATE':dict(index=index,generation=g)}
        for tag,(fields,scope) in _CYCLE_SCHEMAS.items():
            if tag=='CYCLE_TIME':fields=fields.replace('start_us','request_us start_us');scope='accepted-request-to-completed-STOP-local'
            lines.append(line(tag,version=2,**{k:values[tag].get(k,0) for k in fields.split()},scope=scope,irq=0).strip())
        lines.append(line('CYCLE_APP_DEVIATION',version=1,parent=7,generation=g,epoch=0,first_generation=0,last_generation=0,
            samples=0,invalid=0,early=0,cutoff=0,saturated=0,min_us=0,max_us=0,
            **{'b'+str(i):0 for i in range(8)},max_generation=0,max_sequence=0,max_target_us=0,max_observed_us=0,
            scope='per-stream-content-valid-callback-local-target',physical_bound_verified=0,irq=0).strip())
    return ('\n'.join(lines)+'\n').encode()


class RetainedFailure(unittest.TestCase):
    def test_actual_parent_lifetime_keeps_old_stream_and_legacy_rejection(self):
        data=retained();r=review(data,manifest(),7);self.assertTrue(r['observation_pass'],r)
        self.assertFalse(r['legacy_owner_v1']['failure']['observation_pass'])
        self.assertFalse(r['legacy_owner_v1']['history']['observation_pass'])
        self.assertEqual([f['generation'] for f in r['failure']['samples']],[1,1,2])
        self.assertEqual([f['epoch'] for f in r['history']['samples']],[1,1,2])
        self.assertEqual(r['failure']['record']['seen'],3)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        self.assertTrue(all(not s['root_cause_proven'] and not s['pure_cpu'] for s in r['history']['samples']))

    def test_exact_timer_uses_failed_stream_not_final_stream(self):
        r=review(retained(),manifest(),7)
        self.assertTrue(r['failure']['samples'][0]['exact_due_firing_observed'])
        self.assertEqual(r['failure']['samples'][0]['timer_lateness_us'],10)
        q=retained().replace(b'fire_generation=1',b'fire_generation=2')
        r=review(q,manifest(),7);self.assertTrue(r['observation_pass'],r)
        self.assertFalse(r['failure']['samples'][0]['exact_due_firing_observed'])
        self.assertIsNone(r['failure']['samples'][0]['timer_lateness_us'])

    def test_wall_budget_partitions_count_unknown_without_double_counting(self):
        r=review(retained(),manifest(),7);first,late,unknown=r['local_budget_parts']
        self.assertEqual(first['topology'],'ENTERED_AFTER_LOCAL_TARGET')
        self.assertEqual(first['host_enter_minus_target_us'],50)
        self.assertEqual(first['intervals'][0]['name'],'UNKNOWN')
        self.assertEqual(sum(p['target_to_cutoff_us'] for p in first['intervals']),50)
        self.assertEqual(late['host_enter_minus_target_us'],1000)
        self.assertEqual(sum(p['target_to_cutoff_us'] for p in late['intervals']),1000)
        self.assertEqual(sum(p['after_cutoff_us'] for p in late['intervals']),300)
        self.assertEqual(unknown['topology'],'UNKNOWN');self.assertFalse(unknown['intervals'])
        self.assertTrue(all(not p['root_cause_proven'] and not p['pure_cpu'] for p in r['local_budget_parts']))
        q=retained().replace(b'mark=199',b'mark=198')
        self.assertFalse(review(q,manifest(),7)['local_budget_parts'])

    def test_local_source_context_is_same_generation_and_never_excludes_failure(self):
        r=review(retained(),manifest(),7)
        self.assertEqual([s['local_source_context']['phase'] for s in r['failure']['samples']],
            ['BEFORE_LOCAL_CLOSE','AFTER_LOCAL_CLOSE','BEFORE_LOCAL_CLOSE'])
        self.assertEqual([s['local_source_context']['generation'] for s in r['failure']['samples']],[1,1,2])
        self.assertEqual(r['failure']['samples'][1]['local_source_context']['observed_minus_close_us'],300)
        self.assertTrue(r['failure']['failure_exercised']);self.assertFalse(r['failure']['no_recorded_timing_failure'])

    def test_unknown_wrong_epoch_owner_or_history_owner_is_not_numeric_age(self):
        data=retained()
        changes=[(b'R1_FAILURE_SAMPLE slot=0 parent=7 generation=1',b'R1_FAILURE_SAMPLE slot=0 parent=7 generation=3'),
            (b'R1_FAILURE_SAMPLE slot=0 parent=7 generation=1',b'R1_FAILURE_SAMPLE slot=0 parent=7 generation=2'),
            (b'R1_STAGE_HISTORY version=1 slot=0 parent=7 generation=1',b'R1_STAGE_HISTORY version=1 slot=0 parent=7 generation=2'),
            (b'R1_FAILURE_SAMPLE slot=2 parent=7 generation=2 epoch=2 ordinal=0',b'R1_FAILURE_SAMPLE slot=2 parent=7 generation=2 epoch=1 ordinal=2'),
            (b'R1_FAILURE_SAMPLE slot=0 parent=7',b'R1_FAILURE_SAMPLE slot=0 parent=8')]
        for old,new in changes:
            with self.subTest(new=new):
                self.assertIn(old,data);self.assertFalse(review(data.replace(old,new),manifest(),7)['observation_pass'])

    def test_receipt_time_overlap_wrong_parent_latest_generation_and_missing_fail_closed(self):
        data=retained()
        changes=[(b'end_us=113000',b'end_us=120000'),(b'end_us=113000',b'end_us=112200'),
            (b'CYCLE_TIME version=2 index=0 parent=7',b'CYCLE_TIME version=2 index=0 parent=8'),
            (b'captured_us=112500',b'captured_us=113001'),
            (b'valid=1 frozen=1',b'valid=0 frozen=1')]
        for old,new in changes:
            with self.subTest(new=new):
                self.assertIn(old,data);self.assertFalse(review(data.replace(old,new),manifest(),7)['observation_pass'])
        row=next(x for x in data.splitlines(True) if b'CYCLE_TIME version=2 index=0 ' in x)
        for changed in (data.replace(row,b''),data+row):
            self.assertFalse(review(changed,manifest(),7)['observation_pass'])
        r=r1_failure_observation(data,7,1,owner_revision=2,expected_cycles=2)
        self.assertFalse(r['observation_pass'])

    def test_strict_metadata_and_explicit_owner_revision(self):
        for key in manifest():
            for bad in (None,False,'1',2,True):
                if bad==2 and key=='pcm_cycle_time_version':continue
                if bad is True and key=='pcm_r1_failures_audit':continue
                with self.subTest(key=key,bad=bad),self.assertRaises(ValueError):review(retained(),dict(manifest(),**{key:bad}),7)
        for revision,cycles in ((True,2),(0,None),(3,2),(1,2),(2,None),(2,True),(2,0),(2,4)):
            with self.assertRaises(ValueError):r1_failure_observation(retained(),7,2,owner_revision=revision,expected_cycles=cycles)

    def test_existing_single_stream_api_is_unchanged(self):
        data=history();r=r1_failure_observation(data,7,19)
        self.assertTrue(r['observation_pass']);self.assertNotIn('owner_semantics_version',r)
        self.assertTrue(host_history_observation(data,7,19)['observation_pass'])
        self.assertFalse(r1_failure_observation(data,7,19,owner_revision=2,expected_cycles=2)['observation_pass'])

    def test_cli_is_read_only_and_rejects_unselected_multiple_boots(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'manifest.json').write_text(json.dumps(manifest()))
            uart=root/'selected.uart.bin';boot=b'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT fixture\n'
            tool=Path(__file__).with_name('host_failure_evidence.py')
            for data,expected in ((boot+retained(),0),(retained(),1),(boot+boot+retained(),1)):
                uart.write_bytes(data);before=uart.read_bytes()
                r=subprocess.run([sys.executable,str(tool),str(uart),'--build',str(root),'--parent','7'],capture_output=True,text=True)
                self.assertEqual(r.returncode,expected,r.stderr+r.stdout)
                self.assertEqual(uart.read_bytes(),before)
                report=json.loads(r.stdout);self.assertFalse(report['full_acceptance'])
                if not expected:self.assertFalse(report['legacy_owner_v1']['failure']['observation_pass'])


if __name__=='__main__':unittest.main()
