import copy
import unittest

from parameter_evidence import decode_parameters, open_exchange_observation, runtime_exercise_observation, runtime_source_observation, parameter_timing_observation, parameter_failure_joins, parameter_trace_observation, admission_phase_observation, rx_admission_chain_observation, rx_entry_observation
from pcm_profile import expected_wire


def set_bits(raw, offset, width, value):
    n = int.from_bytes(raw, 'little')
    mask = ((1 << width)-1) << offset
    return ((n & ~mask) | (value << offset)).to_bytes(len(raw), 'little')


def packets(tag=3):
    establish = expected_wire(123)
    req = establish[:2]+establish[6:]
    req = set_bits(req, 136, 5, tag)
    req = set_bits(set_bits(req, 384, 8, 0), 392, 8, 0)
    rsp = set_bits(req, 141, 1, 0)
    for at, width in ((294, 9), (303, 9), (312, 4), (316, 4)):
        actual = (int.from_bytes(req, 'little') >> at) & ((1 << width)-1)
        rsp = set_bits(rsp, at, width, actual-1)
    return req, rsp


def trace(role, req, rsp, *, generation=None, epoch=None, sequence=1, origin=1):
    g = generation or (91 if role == 0 else 72)
    e = epoch or (4 if role == 0 else 9)
    lines = []
    for op, data in ((35, req), (36, rsp)):
        side = 'tx' if (op == 35) == (role == 0) else 'rx'
        lines.append(f'[AUDIOCTRL] IOB_PARAMETER_PACKET generation={g} epoch={e} side={side} opcode={op} length=52 irq=0 bytes={data.hex()}')
    lines.append(f'[AUDIOCTRL] IOB_PARAMETERS_SCOPE version=2 generation={g} epoch={e} role={role} sequence={sequence} tag={req[17]&15} result=0 accepted=1 requests={sequence} responses={sequence} acks={sequence} cancelled=0 timeouts=0 parent_close=0 origin={origin} iso_update=0 irq=0')
    return ('\r\n'.join(lines)+'\r\n').encode()


class Parameters(unittest.TestCase):
    def test_actual_counts_direction_and_exact_bytes(self):
        req, rsp = packets()
        a, b = decode_parameters(35, req.hex()), decode_parameters(36, rsp.hex())
        self.assertEqual(a, b)
        self.assertEqual([a[k] for k in ('tag', 'receiver_order', 'first_sdu', 'first_period_us', 'first_max_time', 'first_new_packets', 'first_flush')],
                         [3, 1, 320, 10000, 23, 1, 1])
        self.assertTrue(open_exchange_observation(trace(0, req, rsp), trace(1, req, rsp))['observation_pass'])

    def test_max_response_counts_and_reserved_fields(self):
        req, rsp = packets()
        for offset, width, maximum, key in ((294, 9, 511, 'first_max_time'),
                (312, 4, 15, 'first_new_packets'), (384, 8, 255, 'first_flush')):
            changed = set_bits(rsp, offset, width, maximum)
            self.assertEqual(decode_parameters(36, changed.hex())[key], maximum+1)
        for changed in (set_bits(req, 140, 1, 1), set_bits(req, 411, 5, 1),
                        set_bits(req, 294, 9, 0), set_bits(req, 192, 4, 14)):
            with self.assertRaises(ValueError):decode_parameters(35, changed.hex())
        for op, value in ((True, req.hex()), (34, req.hex()), (35, req[:-1].hex()), (35, ' '*104)):
            with self.assertRaises(ValueError):decode_parameters(op, value)

    def test_reports_cannot_replace_missing_or_changed_wire(self):
        req, rsp = packets()
        g, t = trace(0, req, rsp), trace(1, req, rsp)
        for bad in (t.replace(b'opcode=35', b'opcode=34'),
                    t.replace(req.hex().encode(), set_bits(req, 294, 9, 24).hex().encode()),
                    t.replace(b'acks=1', b'acks=0'), t.replace(b'accepted=1', b'accepted=0'),
                    t.replace(b'irq=0', b'irq=1'), t.replace(b'origin=1', b'origin=3'),
                    t.replace(b'iso_update=0', b'iso_update=1'), t.replace(b'version=2', b'version=1'),
                    t+t, t.replace(b'epoch=9 side=', b'epoch=8 side=')):
            self.assertFalse(open_exchange_observation(g, bad)['observation_pass'])

    def test_sequence_scope_and_packet_order(self):
        req, rsp = packets();g, t = trace(0, req, rsp), trace(1, req, rsp)
        # Exact field bytes alone do not prove completion after the packets.
        lines = t.splitlines()
        self.assertFalse(open_exchange_observation(g, b'\n'.join([lines[2], *lines[:2]])+b'\n')['observation_pass'])
        self.assertFalse(open_exchange_observation(g, t.replace(b'requests=1', b'requests=0'))['observation_pass'])
        result = open_exchange_observation(g, t)
        other = copy.deepcopy(result);other['procedures'][0]['canonical']['first_sdu'] = 1
        self.assertEqual(result['procedures'][0]['canonical']['first_sdu'], 320)
        self.assertFalse(result['full_acceptance'])


def runtime_traces():
    g = t = b''
    for i in range(3):
        req, rsp = packets(i)
        g += trace(0, req, rsp, sequence=i+1, origin=1 if not i else 2)
        t += trace(1, req, rsp, sequence=i+1, origin=1 if not i else 3)
    for i in (1, 2):
        requested = i*1000000
        g += (f'[AUDIOCTRL] IOB_PARAMETER_RUNTIME version=1 generation=91 epoch=4 stream={i} sequence={i+1} tag={i} '
              f'startup_returns=4 periodic_delivered=4 eligible_us={requested-100} requested_us={requested} '
              f'deadline_us={requested+2000000} finished_us={requested+20000} result=0 accepted=1 finished=1 iso_update=0 irq=0\r\n').encode()
    g += b'[AUDIOCTRL] IOB_PARAMETER_EXERCISE version=1 generation=91 role=0 records=2 fault=0 iso_update=0 irq=0\r\n'
    t += b'[AUDIOCTRL] IOB_PARAMETER_EXERCISE version=1 generation=72 role=1 records=0 fault=0 iso_update=0 irq=0\r\n'
    return g, t


def phase_traces(ms):
    g,t=runtime_traces()
    g+=f'[AUDIOCTRL] IOB_PARAMETER_PHASE version=1 generation=91 role=0 delay_us={ms*1000} records=2 irq=0\n'.encode()
    t+=f'[AUDIOCTRL] IOB_PARAMETER_PHASE version=1 generation=72 role=1 delay_us={ms*1000} records=0 irq=0\n'.encode()
    for i in (1,2):
        arm=i*1000000-100-ms*1000
        g+=f'[AUDIOCTRL] IOB_PARAMETER_PHASE_ROW version=1 generation=91 epoch=4 stream={i} sequence={i+1} armed_us={arm} irq=0\n'.encode()
    return g,t


class RuntimeParameters(unittest.TestCase):
    def test_explicit_phase_requires_actual_arm_delay_and_both_policies(self):
        for ms in (250,500,750):
            g,t=phase_traces(ms)
            x=runtime_exercise_observation(g,t,ms)
            self.assertTrue(x['observation_pass'],x)
            self.assertEqual(x['diagnostic_phase']['delay_ms'],ms)
            self.assertFalse(runtime_exercise_observation(g,t)['observation_pass'])
            for bad in (g.replace(b'armed_us=',b'wrong_arm='),g.replace(b'epoch=4 stream=1 sequence=2 armed',b'epoch=11 stream=1 sequence=2 armed'),
                        g.replace(b'role=0 delay_us=',b'role=1 delay_us='),g.replace(b'records=2 irq=0',b'records=1 irq=0')):
                self.assertFalse(runtime_exercise_observation(bad,t,ms)['observation_pass'])
            self.assertFalse(runtime_exercise_observation(g,t,750 if ms!=750 else 250)['observation_pass'])
        g,t=runtime_traces()
        for bad in (True,0,1000,'500'):
            self.assertFalse(runtime_exercise_observation(g,t,bad)['observation_pass'])
        self.assertFalse(runtime_exercise_observation(g,t,500)['observation_pass'])

    def test_explicit_arm_must_belong_to_actual_local_source(self):
        g,t=phase_traces(500);runtime=runtime_exercise_observation(g,t,500)
        timing=dict(version=2,observation_pass=True,records=dict(CYCLE_TIME=[],CYCLE_SOURCE=[]))
        for i in (1,2):
            req=i*1000000
            timing['records']['CYCLE_TIME'].append(dict(parent=91,generation=i,request_us=req-600000,
                start_us=req-590000,end_us=req+200000))
            timing['records']['CYCLE_SOURCE'].append(dict(generation=i,generated=66,first_us=req-550000,
                last_us=req+100000,stop_observed_us=req+150000))
        self.assertTrue(runtime_source_observation(runtime,timing)['observation_pass'])
        bad=copy.deepcopy(timing)
        bad['records']['CYCLE_SOURCE'][0]['first_us']=runtime['diagnostic_phase']['arms'][0]['armed_us']+1
        result=runtime_source_observation(runtime,bad)
        self.assertFalse(result['observation_pass'])
        self.assertIn('actual diagnostic arm',result['error'])

    def test_same_generation_actual_source_window_join(self):
        g, t = runtime_traces();runtime = runtime_exercise_observation(g, t)
        timing = dict(version=2, observation_pass=True, records=dict(CYCLE_TIME=[], CYCLE_SOURCE=[]))
        for i in (1, 2):
            start = i*1000000
            timing['records']['CYCLE_TIME'].append(dict(parent=91, generation=i, request_us=start-2000,
                start_us=start-1000, end_us=start+500000))
            timing['records']['CYCLE_SOURCE'].append(dict(generation=i, generated=30, first_us=start-500,
                last_us=start+300000, stop_observed_us=start+400000))
        self.assertTrue(runtime_source_observation(runtime, timing)['observation_pass'])
        for group, key, value in (('CYCLE_TIME','parent',92), ('CYCLE_SOURCE','generation',2),
                ('CYCLE_SOURCE','last_us',1000001), ('CYCLE_SOURCE','first_us',1000001),
                ('CYCLE_TIME','end_us',True)):
            bad=copy.deepcopy(timing);bad['records'][group][0][key]=value
            self.assertFalse(runtime_source_observation(runtime, bad)['observation_pass'])
        bad=copy.deepcopy(timing);bad['observation_pass']=False
        self.assertFalse(runtime_source_observation(runtime,bad)['observation_pass'])

    def test_explicit_mode_and_two_owner_receipts(self):
        g, t = runtime_traces()
        self.assertFalse(open_exchange_observation(g, t)['observation_pass'])
        result = runtime_exercise_observation(g, t)
        self.assertTrue(result['observation_pass'], result)
        self.assertEqual([p['tag'] for p in result['procedures']], [0, 1, 2])
        self.assertFalse(result['full_acceptance'])

    def test_no_acceptance_without_activity_safe_receipt_and_original_deadline(self):
        g, t = runtime_traces()
        for bad in (g.replace(b'startup_returns=4', b'startup_returns=0'),
                    g.replace(b'periodic_delivered=4', b'periodic_delivered=0'),
                    g.replace(b'finished=1', b'finished=0'), g.replace(b'result=0', b'result=-8'),
                    g.replace(b'deadline_us=3000000', b'deadline_us=3000001'),
                    g.replace(b'finished_us=1020000', b'finished_us=3000000'),
                    g.replace(b'stream=2', b'stream=1'), g.replace(b'records=2', b'records=1'),
                    g.replace(b'parent_close=0', b'parent_close=1')):
            self.assertFalse(runtime_exercise_observation(bad, t)['observation_pass'])

    def test_wrong_parent_and_epoch_or_missing_second_procedure(self):
        g, t = runtime_traces()
        for bad in (t.replace(b'generation=72', b'generation=73', 1),
                    t.replace(b'epoch=9', b'epoch=8', 1),
                    t.replace(b'origin=3', b'origin=2'), t.replace(b'acks=3', b'acks=2'),
                    t.replace(b'records=0', b'records=2')):
            self.assertFalse(runtime_exercise_observation(g, bad)['observation_pass'])
        req, rsp = packets(0)
        self.assertFalse(runtime_exercise_observation(trace(0, req, rsp), trace(1, req, rsp))['observation_pass'])


def timing_trace(role=0):
    parent = 91 if role == 0 else 72
    lines = [f'[AUDIOCTRL] IOB_PARAMETER_TIMING version=1 generation={parent} role={role} buckets=6 invalid_stage=0 scope=wall-includes-preemption-not-WCET irq=0']
    for stage in range(3):
        for phase in range(2):
            calls = (2 if stage != 1 else 1)*(2 if phase else 1)
            duration = (stage+1)*100
            op = 35 if stage == 0 else 0
            origin = (2 if role == 0 else 3) if phase else 1
            lines.append(f'[AUDIOCTRL] IOB_PARAMETER_TIMING_ROW version=1 generation={parent} role={role} stage={stage} phase={phase} calls={calls} valid={calls} invalid=0 saturated=0 min_us={duration} total_us={duration*calls} max_us={duration} before_us=1000 after_us={1000+duration} epoch=4 stream={phase} sequence={phase+1} tag={phase} opcode={op} origin={origin} media={3*phase} result=0 irq=0')
    return ('\r\n'.join(lines)+'\r\n').encode()


class ParameterTiming(unittest.TestCase):
    def test_independent_stage_phase_counts_and_outcome(self):
        for role in (0, 1):
            data = timing_trace(role)
            result = parameter_timing_observation(data, role)
            self.assertTrue(result['observation_pass'], result)
            self.assertEqual(len(result['rows']), 6)
            self.assertEqual([r['max_us'] for r in result['rows']], [100,100,200,200,300,300])
            self.assertFalse(result['full_acceptance'])
            # A slow BUSY validation is a valid observation, not a fabricated
            # successful call. Protocol outcomes remain separate.
            self.assertTrue(parameter_timing_observation(data.replace(b'result=0',b'result=-5'),role)['observation_pass'])

    def test_unknown_or_invalid_observations_cannot_supply_a_bound(self):
        data = timing_trace()
        for bad in (data.replace(b'calls=2',b'calls=3',1),data.replace(b'saturated=0',b'saturated=1'),
                    data.replace(b'invalid=0',b'invalid=1'),data.replace(b'after_us=1100',b'after_us=999'),
                    data.replace(b'total_us=200',b'total_us=199',1),data.replace(b'media=3',b'media=0'),
                    data.replace(b'origin=2',b'origin=0'),data.replace(b'irq=0',b'irq=1'),
                    data.replace(b'version=1',b'version=2'),data.replace(b'buckets=6',b'buckets=5')):
            self.assertFalse(parameter_timing_observation(bad,0)['observation_pass'])

    def test_no_repeated_missing_or_unreported_stage(self):
        data = timing_trace();lines = data.splitlines()
        for bad in (data+data,b'\n'.join(lines[:-1])+b'\n',data.replace(b'stage=2',b'stage=3'),
                    data.replace(b'phase=1',b'phase=0'),data+b'[AUDIOCTRL] IOB_PARAMETER_TIMING_UNAVAILABLE version=1\n'):
            self.assertFalse(parameter_timing_observation(bad,0)['observation_pass'])
        self.assertFalse(parameter_timing_observation(data,True)['observation_pass'])


class FailureEpochJoin(unittest.TestCase):
    @staticmethod
    def fixture():
        # Retained native lifecycle, two RX epochs: equal numeric epochs are
        # deliberately absent so the original accidental join cannot pass.
        timing = dict(observation_pass=True, generation=91, rows=[dict(phase=1,valid=2,
            stream=1,epoch=4,before_us=1100,after_us=1200,sequence=2,tag=1,stage=0,max_us=100)])
        failure = dict(observation_pass=True,owner_semantics_version=2,parent=91,current_stream=2,
            local_budget_parts=[dict(parent=91,generation=1,epoch=11,post=7,group=9,
                target_us=1150,cutoff_us=3150,intervals=[dict(name='LLCP',begin_us=1000,end_us=1300)])])
        cycle = dict(observation_pass=True,wire_checks=dict(one_native_lifecycle=True),
            records=dict(CYCLE_NATIVE=[dict(parent=91,generation=i,native_epoch=4,rx_epoch=10+i,result=0) for i in (1,2)]),
            timing=dict(observation_pass=True,version=2,records=dict(CYCLE_TIME=[
                dict(parent=91,generation=i,request_us=1000*i,end_us=1000*i+900) for i in (1,2)])))
        return timing,failure,cycle

    def test_retained_old_stream_joins_distinct_epoch_domains(self):
        result=parameter_failure_joins(*self.fixture())
        self.assertTrue(result['observation_pass'],result)
        self.assertTrue(result['exercised'])
        self.assertEqual((result['matches'][0]['native_epoch'],result['matches'][0]['rx_epoch']),(4,11))
        self.assertFalse(result['full_acceptance'])
        self.assertFalse(result['matches'][0]['exclusive_root_cause'])

    def test_ambiguous_owners_or_unvalidated_windows_fail_closed(self):
        for kind in range(8):
            t,f,c=self.fixture()
            if kind==0:f['parent']=92
            elif kind==1:f['local_budget_parts'][0]['epoch']=4
            elif kind==2:t['rows'][0]['epoch']=11
            elif kind==3:c['records']['CYCLE_NATIVE'].append(copy.deepcopy(c['records']['CYCLE_NATIVE'][0]))
            elif kind==4:c['timing']['records']['CYCLE_TIME'][0]['end_us']=1199
            elif kind==5:c['wire_checks']['one_native_lifecycle']=False
            elif kind==6:c['timing']['observation_pass']=False
            else:c['records']['CYCLE_NATIVE'][1]['native_epoch']=5
            self.assertFalse(parameter_failure_joins(t,f,c)['observation_pass'],kind)

    def test_no_overlap_is_not_exclusion_of_a_cause(self):
        t,f,c=self.fixture();f['local_budget_parts'][0]['intervals'][0]['begin_us']=1150
        result=parameter_failure_joins(t,f,c)
        self.assertTrue(result['observation_pass'])
        self.assertFalse(result['exercised'])
        self.assertEqual(result['matches'],[])


class AdmissionPhase(unittest.TestCase):
    @staticmethod
    def fixture():
        timing,failure,cycle=FailureEpochJoin.fixture()
        failure['local_budget_parts'][0]['slot']=0
        failure['local_budget_parts'][0]['intervals'][0]['name']='llcp'
        failure['failure']=dict(record=dict(admission_late=1),records=dict(
            failures=[dict(slot=0,kind=1,parent=91,generation=1,epoch=11,group=9,due_us=1150,observed_us=1250,deadline_us=3150)],
            hosts=[dict(slot=0,result=0,running=1,host_enter_us=1050,post=7)]))
        sources=[];receipts=[]
        for i,w in enumerate(cycle['timing']['records']['CYCLE_TIME'],1):
            w['start_us']=i*1000+20
            sources.append(dict(generation=i,generated=30,first_us=i*1000+40,last_us=i*1000+800,stop_observed_us=i*1000+850))
            receipts.append(dict(generation=91,stream=i,sequence=i+1,tag=i,eligible_us=i*1000+100,
                requested_us=i*1000+120,finished_us=i*1000+150))
        cycle['timing']['records']['CYCLE_SOURCE']=sources
        trace=dict(observation_pass=True,generation=91,role=0,rows=[dict(generation=91,epoch=4,stream=1,
            origin=2,captured_us=1130,kind=1,sequence=2,tag=1)])
        runtime=dict(observation_pass=True,runtime_receipts=receipts)
        return timing,failure,cycle,trace,runtime

    def test_local_early_host_late_admission_with_remaining_cutoff_is_association(self):
        x=admission_phase_observation(*self.fixture())
        self.assertTrue(x['observation_pass'],x)
        self.assertFalse(x['causation_proven']);self.assertFalse(x['native_enqueue_time_available'])
        r=x['rows'][0]
        self.assertEqual((r['native_epoch'],r['rx_epoch']),(4,11))
        self.assertEqual((r['host_enter_lead_us'],r['admission_late_us'],r['cutoff_slack_us']),(100,100,1900))
        self.assertEqual((r['local_source_to_decision_us'],r['copy_to_decision_us'],r['local_request_after_source_us']),(210,120,80))
        self.assertEqual(r['llcp_stage_walls_us'],[300]);self.assertEqual(r['cause'],'UNKNOWN')

    def test_aliased_epochs_bad_post_or_unowned_trace_fail_closed(self):
        for kind in range(5):
            t,f,c,v,r=self.fixture()
            if kind==0:f['failure']['records']['failures'][0]['epoch']=4
            elif kind==1:f['failure']['records']['hosts'][0]['post']=8
            elif kind==2:v['rows'][0]['epoch']=11
            elif kind==3:c['timing']['records']['CYCLE_SOURCE'][0]['first_us']=1260
            else:f['owner_semantics_version']=1
            self.assertFalse(admission_phase_observation(t,f,c,v,r)['observation_pass'],kind)

    def test_partial_samples_never_mean_complete_observation(self):
        t,f,c,v,r=self.fixture();f['failure']['record']['admission_late']=2
        x=admission_phase_observation(t,f,c,v,r)
        self.assertFalse(x['observation_pass']);self.assertTrue(x['metadata_consistent'])
        self.assertFalse(x['complete_admission_samples'])

    def test_no_nearby_copy_does_not_exclude_control_or_invent_time(self):
        t,f,c,v,r=self.fixture();v['rows'][0]['captured_us']=1260
        x=admission_phase_observation(t,f,c,v,r)
        self.assertTrue(x['observation_pass']);self.assertIsNone(x['rows'][0]['copy_to_decision_us'])
        self.assertFalse(x['causation_proven'])

    def test_passive_T_never_subtracts_remote_request_clock(self):
        t,f,c,v,r=self.fixture();v['role']=1;v['rows'][0]['origin']=3
        self.assertFalse(admission_phase_observation(t,f,c,v,r)['observation_pass'])
        x=admission_phase_observation(t,f,c,v)
        self.assertTrue(x['observation_pass']);self.assertIsNone(x['rows'][0]['local_request_after_source_us'])


def retired_trace(role):
    data=runtime_traces()[role];parent=91 if role==0 else 72;epoch=4 if role==0 else 9
    payload=[line for line in data.splitlines() if b'] IOB_PARAMETER_PACKET ' in line or b'] IOB_PARAMETERS_SCOPE ' in line]
    lines=[b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation='+str(parent).encode(),
        f'[AUDIOCTRL] IOB_PARAMETER_TRACE version=1 generation={parent} role={role} records=9 overflow=0 invalid=0 saturated=0 retired=1 irq=0'.encode()]
    for i,line in enumerate(payload):
        transaction,part=divmod(i,3);origin=1 if not transaction else (2 if not role else 3)
        lines.append((f'[AUDIOCTRL] IOB_PARAMETER_TRACE_ROW version=1 generation={parent} ordinal={i} captured_us={1000+i} '
            f'epoch={epoch} stream={max(1,transaction)} sequence={transaction+1} kind={int(part==2)} tag={transaction} '
            f'origin={origin} media={3 if transaction else 0} result=0 irq=0').encode());lines.append(line)
    return b'\n'.join(lines)+b'\n'


class RetiredTrace(unittest.TestCase):
    def test_render_revision_and_complete_vendor_lines_between_records(self):
        for role in (0,1):
            data=retired_trace(role).replace(b'retired=1',b'retired=1 render=whole-line')
            interrupted=b'\n'.join(part for line in data.splitlines() for part in (line,b'xo update temp:3,diff:0,xo:0x3083c'))+b'\n'
            self.assertTrue(parameter_trace_observation(interrupted,role,1)['observation_pass'])
            self.assertFalse(parameter_trace_observation(data,role)['observation_pass'])
            self.assertFalse(parameter_trace_observation(retired_trace(role),role,1)['observation_pass'])
            # Whole unrelated rows may coexist; an owned value split inside
            # the bytes remains corrupt, even if its fragments look repairable.
            broken=data.replace(b'bytes=',b'bytes=xo update temp:3\n',1)
            self.assertFalse(parameter_trace_observation(broken,role,1)['observation_pass'])
            for revision in (True,2,None):
                self.assertFalse(parameter_trace_observation(data,role,revision)['observation_pass'])

    def test_copied_identity_and_original_raw_exchange_remain_separate(self):
        for role in (0,1):
            data=retired_trace(role);result=parameter_trace_observation(data,role)
            self.assertTrue(result['observation_pass'],result)
            self.assertEqual(len(result['rows']),9);self.assertFalse(result['full_acceptance'])
        self.assertTrue(runtime_exercise_observation(*[retired_trace(i)+b'\n'+b'\n'.join(
            line for line in runtime_traces()[i].splitlines() if b'] IOB_PARAMETER_RUNTIME ' in line or
            b'] IOB_PARAMETER_EXERCISE ' in line)+b'\n' for i in (0,1)])['observation_pass'])

    def test_missing_overflow_reorder_stale_or_early_output_is_not_evidence(self):
        data=retired_trace(0);lines=data.splitlines()
        bads=[data.replace(b'overflow=0',b'overflow=1'),data.replace(b'invalid=0',b'invalid=1'),
            data.replace(b'saturated=0',b'saturated=1'),data.replace(b'ordinal=1',b'ordinal=0'),
            data.replace(b'captured_us=1002',b'captured_us=999'),data.replace(b'epoch=4 stream=2',b'epoch=5 stream=2'),
            data.replace(b'stream=2',b'stream=1'),data.replace(b'records=9',b'records=8'),
            data.replace(b'stream=1 sequence=1',b'stream=0 sequence=1'),
            data.replace(b'SERVICE_CHANNEL_RETIRED generation=91',b'SERVICE_CHANNEL_RETIRED generation=92'),
            b'\n'.join(lines[1:])+b'\n',b'\n'.join(lines[:4]+lines[6:])+b'\n',
            data+b'[AUDIOCTRL] IOB_PARAMETER_TRACE_UNAVAILABLE version=1\n']
        for bad in bads:self.assertFalse(parameter_trace_observation(bad,0)['observation_pass'])

    def test_timing_must_explicitly_distinguish_copy_from_print(self):
        data=timing_trace().replace(b' scope=wall-includes-preemption-not-WCET',b' output=retired scope=wall-includes-preemption-not-WCET')
        self.assertFalse(parameter_timing_observation(data,0)['observation_pass'])
        result=parameter_timing_observation(data,0,1)
        self.assertTrue(result['observation_pass'],result);self.assertIn('copy',result['scope'])
        self.assertFalse(parameter_timing_observation(timing_trace(),0,1)['observation_pass'])




class AdmissionChain(unittest.TestCase):
    @staticmethod
    def fixture(**changes):
        timing,failure,cycle,trace,runtime=AdmissionPhase.fixture()
        failure['failure']['records']['failures'][0]['ordinal']=0
        cycle['child_install']=dict(observation_pass=True,records=dict(child=dict(generation=91,epoch=4,iob=3)))
        fields=dict(version=1,slot=0,parent=91,generation=1,epoch=11,ordinal=0,native_parent=91,
            native_rx_epoch=11,handle=3,event=9,sed_group=9,air_control=0,native_base=9,
            enqueue_before_us=1070,enqueue_after_us=1080,dequeued_us=1100,preproject_us=1110,projected_us=1230,
            time_valid=1,irq=0)
        fields.update(changes)
        header=b'[AUDIOPCM] R1_RX_CHAIN_SCOPE version=1 parent=91 admission_late=1 captured=1 omitted=0 invalid=0 capacity=4 irq=0\n'
        line=('[AUDIOPCM] R1_RX_CHAIN '+' '.join(f'{k}={v}' for k,v in fields.items())+'\n').encode()
        return header+line,timing,failure,cycle

    def test_body_prefix_shares_parts_without_faking_retained_cycle_archive(self):
        from unittest.mock import patch
        from service_timing_evidence import periodic_body_rx_chain_observation as observe
        data,_,failure,cycle=self.fixture()
        f=failure['failure'];f['observation_pass']=True;f['records']['failures'][0]['group']=9
        child=cycle['child_install']
        build=dict(pcm_rx_admission_trace_version=1,pcm_r1_failures_audit=True,pcm_service_timing_experiment=True,
            pcm_body_periodic_version=1,pcm_body_transport_version=2,pcm_body_task_service_version=1,
            pcm_post_phase_version=1,pcm_secure_experiment=True,pcm_sdu_bytes=320,pcm_period_us=10000)
        data+=b'[AUDIOPCM] RX_IDENTITY_SCOPE generation=91 origin=0 irq=0\n'
        data+=b'[AUDIOCTRL] SERVICE_CHANNEL_READY wire='+b'00'*56+b'\n'
        wire={d+'_'+k:1 for d in ('first','second') for k in ('new_packets','flush')}
        def run(raw,**overrides):
            with patch('wake_budget_evidence.r1_failure_observation',return_value=f),patch('secure_pcm_evidence.child_install_observation',return_value=child),patch('parameter_evidence.decode_wire',return_value=wire):
                return observe(raw,dict(build,**overrides),91,1,4,0)
        r=run(data);self.assertTrue(r['observation_pass'],r);self.assertTrue(r['full_failure_coverage'])
        self.assertEqual(r['rows'][0]['queue_wait_min_us'],20);self.assertFalse(r['all_failure_causes_proven'])
        for a,b in [(b'dequeued_us=1100',b'dequeued_us=0'),(b'native_rx_epoch=11',b'native_rx_epoch=4'),
            (b'native_base=9',b'native_base=10'),(b'ordinal=0',b'ordinal=1'),(b'air_control=0',b'air_control=8'),
            (b'capacity=4',b'capacity=5'),(b'handle=3',b'handle=4')]:
            self.assertFalse(run(data.replace(a,b))['observation_pass'],(a,b))
        self.assertFalse(run(data+data)['observation_pass'])
        self.assertFalse(run(data,pcm_rx_admission_trace_version=0)['observation_pass'])
        f['record']['admission_late']=9
        r=run(data.replace(b'admission_late=1 captured=1 omitted=0',b'admission_late=9 captured=1 omitted=8'))
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_failure_coverage']);self.assertEqual(r['uncaptured_admission_failures'],8)

    def test_same_entry_local_wall_partition_is_not_cause_or_rf(self):
        x=rx_admission_chain_observation(*self.fixture())
        self.assertTrue(x['observation_pass'],x);r=x['rows'][0]
        self.assertEqual((r['native_epoch'],r['queue_wait_min_us'],r['queue_wait_max_us']),(4,20,30))
        self.assertEqual((r['take_to_preproject_us'],r['projection_wall_us'],r['projection_to_decision_us']),(10,120,20))
        self.assertEqual(r['queue_relation'],'PUBLISHED_BEFORE_CONDITIONAL_TARGET')
        self.assertFalse(x['causation_proven']);self.assertFalse(x['full_acceptance'])

    def test_wrong_owner_epoch_identity_and_duplicate_fail_closed(self):
        for change in (dict(native_rx_epoch=4),dict(epoch=4),dict(native_parent=92),dict(generation=2),dict(handle=4),
                dict(ordinal=1),dict(irq=1),dict(time_valid=0)):
            self.assertFalse(rx_admission_chain_observation(*self.fixture(**change))['observation_pass'],change)
        data,t,f,c=self.fixture();line=data.splitlines()[-1]+b'\n'
        self.assertFalse(rx_admission_chain_observation(data+line,t,f,c)['observation_pass'])
        c['child_install']['observation_pass']=False
        self.assertFalse(rx_admission_chain_observation(data,t,f,c)['observation_pass'])

    def test_existing_host_post_context_is_signed_not_a_receive_wake_claim(self):
        data,t,f,c=self.fixture();host=f['failure']['records']['hosts'][0]
        host.update(previous_post=7,previous_exit_us=1090,enqueue_begin_us=1095,enqueue_end_us=0,host_enter_us=1098)
        r=rx_admission_chain_observation(data,t,f,c);self.assertTrue(r['observation_pass'],r)
        q=r['rows'][0]['host_post_context']
        self.assertEqual((q['publication_to_host_enter_us'],q['host_enter_to_take_us'],
            q['publication_to_previous_host_exit_us'],q['post_enqueue_to_host_enter_us']),(18,2,10,3))
        self.assertEqual(q['enqueue_end_us'],0);self.assertFalse(q['post_submission_attributable_to_this_rx'])
        host.update(previous_exit_us=1000,host_enter_us=1050,enqueue_begin_us=0)
        q=rx_admission_chain_observation(data,t,f,c)['rows'][0]['host_post_context']
        self.assertEqual(q['publication_to_host_enter_us'],-30)
        self.assertEqual(q['publication_to_previous_host_exit_us'],-80)
        self.assertIsNone(q['post_enqueue_to_host_enter_us'])

    def test_invalid_clock_and_omission_stay_unknown(self):
        data,t,f,c=self.fixture(enqueue_before_us=0,time_valid=0)
        data=data.replace(b' invalid=0 ',b' invalid=1 ')
        x=rx_admission_chain_observation(data,t,f,c)
        self.assertFalse(x['observation_pass']);self.assertTrue(x['metadata_consistent'])
        self.assertEqual(x['rows'][0]['queue_relation'],'UNKNOWN_CLOCK')
        self.assertIsNone(x['rows'][0]['queue_wait_min_us'])
        data,t,f,c=self.fixture();data=data.splitlines()[0].replace(b'captured=1 omitted=0',b'captured=0 omitted=1')+b'\n'
        x=rx_admission_chain_observation(data,t,f,c)
        self.assertFalse(x['observation_pass']);self.assertTrue(x['metadata_consistent'])
        self.assertFalse(x['exercised'])

    def test_target_straddle_and_no_admission_do_not_exclude_factors(self):
        data,t,f,c=self.fixture(enqueue_before_us=1140,enqueue_after_us=1160,dequeued_us=1170,preproject_us=1180)
        x=rx_admission_chain_observation(data,t,f,c)
        self.assertTrue(x['observation_pass'],x)
        self.assertEqual(x['rows'][0]['queue_relation'],'PUBLICATION_STRADDLES_TARGET')
        data,t,f,c=self.fixture();f['failure']['record']['admission_late']=0
        f['failure']['records']['failures']=[];f['failure']['records']['hosts']=[];f['local_budget_parts']=[]
        data=data.splitlines()[0].replace(b'admission_late=1 captured=1',b'admission_late=0 captured=0')+b'\n'
        x=rx_admission_chain_observation(data,t,f,c)
        self.assertTrue(x['observation_pass'],x);self.assertFalse(x['exercised']);self.assertFalse(x['causation_proven'])



class PreTxIngress(unittest.TestCase):
    def test_body_control_service_requires_both_checkpoints_and_call_accounting(self):
        from parameter_evidence import body_control_service_observation
        raw=b'[AUDIOPCM] BODY_TASK_SERVICE version=1 parent=7 generation=19 epoch=2 entry=10 post_tx=5 gated=2 deferred=14 dispatch_runs=9 errors=0 reentry=0 running=0 saturated=0 scope=owner-lifetime-calls-not-SDU-counts irq=0\n'
        raw+=b'[AUDIOPCM] BODY_CONTROL_SERVICE version=1 parent=7 generation=19 epoch=2 after_llcp=6 after_auth=4 scope=held-SDU-only-no-ingress irq=0\n'
        r=body_control_service_observation(raw,7,19,2,1)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        for before,after in ((b'parent=7',b'parent=8'),(b'epoch=2',b'epoch=3'),(b'after_llcp=6',b'after_llcp=0'),
            (b'after_auth=4',b'after_auth=5'),(b'deferred=14',b'deferred=13'),(b'errors=0',b'errors=1'),
            (b'running=0',b'running=1'),(b'held-SDU-only',b'new-native-data'),(b'irq=0',b'irq=1')):
            with self.subTest(before=before):self.assertFalse(body_control_service_observation(raw.replace(before,after),7,19,2,1)['observation_pass'])
        for data in (b'',raw+raw):self.assertFalse(body_control_service_observation(data,7,19,2,1)['observation_pass'])
        self.assertFalse(body_control_service_observation(raw,7,19,2,0)['observation_pass'])
        self.assertTrue(body_control_service_observation(b'',7,19,2,0)['observation_pass'])
        for revision in (True,'1',2):self.assertFalse(body_control_service_observation(raw,7,19,2,revision)['observation_pass'])

    def test_body_control_readiness_never_relabels_v1_or_proves_delivery(self):
        from parameter_evidence import body_control_service_observation
        raw=b'[AUDIOPCM] BODY_TASK_SERVICE version=1 parent=7 generation=19 epoch=2 entry=10 post_tx=5 gated=2 deferred=14 dispatch_runs=9 errors=0 reentry=0 running=0 saturated=0 scope=owner-lifetime-calls-not-SDU-counts irq=0\n'
        raw+=b'[AUDIOPCM] BODY_CONTROL_SERVICE version=2 parent=7 generation=19 epoch=2 after_llcp=6 after_auth=4 ready_gated=1 ready_empty=2 ready_future=3 ready_due=4 ready_fallback=0 ready_errors=0 scope=held-SDU-readiness-no-ingress irq=0\n'
        r=body_control_service_observation(raw,7,19,2,2)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertFalse(body_control_service_observation(raw,7,19,2,1)['observation_pass'])
        for before,after in ((b'ready_empty=2',b'ready_empty=3'),(b'ready_errors=0',b'ready_errors=1'),
            (b'ready_future=3',b'ready_future=-1'),(b'ready_gated=1',b'ready_gated=3'),
            (b'ready_due=4',b'ready_due=0'),(b'ready_due=4',b'ready_due=4294967296'),
            (b'version=2',b'version=1'),(b'held-SDU-readiness',b'held-SDU-only')):
            with self.subTest(before=before):self.assertFalse(body_control_service_observation(raw.replace(before,after),7,19,2,2)['observation_pass'])
        self.assertFalse(body_control_service_observation(raw+raw,7,19,2,2)['observation_pass'])

    def test_source_priority_is_a_typed_endpoint_call_ledger(self):
        from parameter_evidence import source_priority_observation
        raw=b'[AUDIOPCM] SOURCE_PRIORITY version=1 parent=7 session=1 generation=19 checks=300 runs=100 gated=200 query_errors=0 poll_errors=0 saturated=0 once_per_host=1 scope=endpoint-calls-not-SDUs irq=0\n'
        r=source_priority_observation(raw,7,19,1);self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
        for before,after in ((b'parent=7',b'parent=8'),(b'generation=19',b'generation=18'),
            (b'checks=300',b'checks=301'),(b'runs=100',b'runs=0'),(b'query_errors=0',b'query_errors=1'),
            (b'poll_errors=0',b'poll_errors=1'),(b'saturated=0',b'saturated=1'),(b'once_per_host=1',b'once_per_host=0'),
            (b'calls-not-SDUs',b'delivered-SDUs'),(b'irq=0',b'irq=1')):
            with self.subTest(before=before):self.assertFalse(source_priority_observation(raw.replace(before,after),7,19,1)['observation_pass'])
        for data in (b'',raw+raw):self.assertFalse(source_priority_observation(data,7,19,1)['observation_pass'])
        self.assertFalse(source_priority_observation(raw,7,19,0)['observation_pass'])
        self.assertTrue(source_priority_observation(b'',7,19,0)['observation_pass'])
        for revision in (True,'1',2):self.assertFalse(source_priority_observation(raw,7,19,revision)['observation_pass'])

    def test_typed_owner_call_ledger_never_proves_media_delivery(self):
        from parameter_evidence import pre_tx_ingress_observation
        raw=b'[AUDIOPCM] PRE_TX_INGRESS version=1 parent=7 generation=19 epoch=2 checks=100 runs=99 gated=1 errors=0 saturated=0 budget=1 dispatch=deferred scope=owner-calls-not-SDUs irq=0\n'
        r=pre_tx_ingress_observation(raw,7,19,2,1);self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(pre_tx_ingress_observation(raw,7,19,2,0)['observation_pass'])
        for before,after in ((b'parent=7',b'parent=8'),(b'epoch=2',b'epoch=3'),(b'checks=100',b'checks=101'),
            (b'budget=1',b'budget=2'),(b'dispatch=deferred',b'dispatch=application'),(b'errors=0',b'errors=1'),
            (b'saturated=0',b'saturated=1'),(b'irq=0',b'irq=1')):
            self.assertFalse(pre_tx_ingress_observation(raw.replace(before,after),7,19,2,1)['observation_pass'])
        for data in (b'',raw+raw):self.assertFalse(pre_tx_ingress_observation(data,7,19,2,1)['observation_pass'])
        for version in (True,'1',2):self.assertFalse(pre_tx_ingress_observation(raw,7,19,2,version)['observation_pass'])


class RxEntry(unittest.TestCase):
    def test_timing_policy2_requires_explicit_typed_selection_and_owned_rows(self):
        raw=b'[AUDIOPCM] RX_ENTRY_SCOPE version=1 parent=91 checks=2000 runs=1800 gated=200 errors=0 saturated=0 max_records=1 stage=5 irq=0\n'
        transport=b'[AUDIOCTRL] BODY_TRANSPORT version=2 parent=91 policy=2 irq=0\n[AUDIOPCM] BODY_PERIODIC_POLICY version=2 parent=91 irq=0\n'
        data=transport+raw
        self.assertFalse(rx_entry_observation(data,91,2)['observation_pass'])
        result=rx_entry_observation(data,91,2,body_timing_revision=2)
        self.assertTrue(result['observation_pass']);self.assertFalse(result['full_acceptance'])
        for before,after in ((b'policy=2',b'policy=1'),(b'version=2 parent=91 irq=0',b'version=1 parent=91 irq=0'),
            (b'parent=91 policy=2',b'parent=90 policy=2'),(b'errors=0',b'errors=1'),(b'irq=0',b'irq=1')):
            self.assertFalse(rx_entry_observation(data.replace(before,after,1),91,2,body_timing_revision=2)['observation_pass'])
        self.assertFalse(rx_entry_observation(data+transport,91,2,body_timing_revision=2)['observation_pass'])
        for version in (True,'2',None,0,3):
            self.assertFalse(rx_entry_observation(data,91,2,body_timing_revision=version)['observation_pass'])
        for revision in (0,1):
            self.assertFalse(rx_entry_observation(data,91,revision,body_timing_revision=2)['observation_pass'])

    def test_body_build_contract_reuses_record_schema_but_requires_transport(self):
        raw=b'[AUDIOPCM] RX_ENTRY_SCOPE version=1 parent=91 checks=2000 runs=1800 gated=200 errors=0 saturated=0 max_records=1 stage=5 irq=0\n'
        transport=b'[AUDIOCTRL] BODY_TRANSPORT version=2 mode=periodic\n[AUDIOPCM] BODY_PERIODIC_POLICY version=1 parent=91\n'
        self.assertFalse(rx_entry_observation(raw,91,2)['observation_pass'])
        self.assertTrue(rx_entry_observation(transport+raw,91,2)['observation_pass'])
        self.assertFalse(rx_entry_observation(transport+raw,91,0)['observation_pass'])
    def test_calls_are_not_sdu_counts_or_quality(self):
        raw=b'[AUDIOPCM] RX_ENTRY_SCOPE version=1 parent=91 checks=2000 runs=1800 gated=200 errors=0 saturated=0 max_records=1 stage=5 irq=0\n'
        x=rx_entry_observation(raw,91,1)
        self.assertTrue(x['observation_pass']);self.assertTrue(x['selected']);self.assertFalse(x['full_acceptance'])
        for old,new in ((b'parent=91',b'parent=92'),(b'checks=2000',b'checks=1999'),(b'errors=0',b'errors=1'),
                (b'runs=1800',b'runs=0'),(b'saturated=0',b'saturated=1'),(b'max_records=1',b'max_records=2'),
                (b'stage=5',b'stage=2'),(b'irq=0',b'irq=1')):
            self.assertFalse(rx_entry_observation(raw.replace(old,new),91,1)['observation_pass'])
        self.assertFalse(rx_entry_observation(raw+raw,91,1)['observation_pass'])
        self.assertFalse(rx_entry_observation(raw,91,0)['observation_pass'])

    def test_unselected_and_missing_or_untyped_policy(self):
        self.assertTrue(rx_entry_observation(b'',91,0)['observation_pass'])
        self.assertFalse(rx_entry_observation(b'',91,1)['observation_pass'])
        for rev in (True,'1',None,2):self.assertFalse(rx_entry_observation(b'',91,rev)['observation_pass'])

if __name__ == '__main__':
    unittest.main()
