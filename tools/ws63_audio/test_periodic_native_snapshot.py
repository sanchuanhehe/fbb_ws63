"""Offline parser/address guards only; never attach to a target."""
import unittest
from periodic_native_snapshot import QUIET,fields,locations,observations,quiet,frozen_report_available,source_phase_observation,first_rx_source_relation,task_service_observation


class SnapshotTests(unittest.TestCase):
    def test_split_timer_requires_two_distinct_unarmed_handles(self):
        from periodic_native_snapshot import source_timer_observation
        snapshot={lane+'_timer_'+name:0 for lane in ('host','source')
                  for name in ('handle','active','armed','fault')}
        snapshot.update(host_timer_handle=0x180448,source_timer_handle=0x180468)
        self.assertTrue(source_timer_observation(snapshot)['quiet'])
        for change in ({'source_timer_handle':0},{'source_timer_handle':True},
                       {'source_timer_handle':snapshot['host_timer_handle']},
                       {'source_timer_armed':1},{'host_timer_active':1},{'source_timer_fault':1}):
            self.assertFalse(source_timer_observation(snapshot|change)['quiet'])

    @staticmethod
    def epoch_fixture():
        from periodic_native_snapshot import r1_epoch_fields
        v=dict.fromkeys(r1_epoch_fields(),0)
        v.update(r1_parent=1,r1_stream=2,r1_rx_stream=2,r1_epoch=2,
            r1_max_sdu=320,r1_max_pdu=320,
            r1_failures=1,r1_samples=1,failure0_group=326,failure0_delivery=9762364,
            failure0_deadline=9764364,failure0_observed=9762680,
            failure0_length=320,failure0_kind=1,failure0_status=2)
        return v

    def test_retained_epoch_is_explicit_and_does_not_expand_resource_verdict(self):
        from periodic_native_snapshot import r1_epoch_fields
        self.assertEqual(fields(False),QUIET)
        self.assertEqual(fields(False,r1_epoch=True),dict(QUIET,**r1_epoch_fields()))
        self.assertEqual(len(r1_epoch_fields()),38)
        self.assertTrue(quiet(dict.fromkeys(QUIET,0)|self.epoch_fixture()))
        for periodic,selected in ((True,True),(False,1),(False,None)):
            with self.assertRaises(ValueError):fields(periodic,r1_epoch=selected)

    def test_retained_epoch_exposes_local_rejection_before_deadline(self):
        from periodic_native_snapshot import r1_epoch_observation
        r=r1_epoch_observation(self.epoch_fixture(),True)
        self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['records'][0]['local_target_deviation_us'],316)
        self.assertEqual(r['records'][0]['local_deadline_remaining_us'],1684)
        self.assertFalse(r['full_acceptance'])

    def test_retained_epoch_missing_old_stream_overflow_corruption_unquiet_fail(self):
        from periodic_native_snapshot import r1_epoch_observation
        v=self.epoch_fixture()
        for k,bad in (('r1_rx_stream',1),('r1_parent',0),('r1_epoch',0),('r1_samples',5),
                      ('r1_saturated',1),('r1_overflow',1),('failure0_kind',0),
                      ('failure0_length',321),('r1_max_sdu',0),('r1_max_pdu',65536),('failure0_deadline',9762364),
                      ('failure0_observed',9762363),('failure1_group',1),('r1_samples',True),
                      ('r1_failures',2**40)):
            with self.subTest(k=k,bad=bad):
                self.assertFalse(r1_epoch_observation(dict(v,**{k:bad}),True)['observation_pass'])
        for k in v:
            missing=dict(v);del missing[k]
            self.assertFalse(r1_epoch_observation(missing,True)['observation_pass'])
        self.assertFalse(r1_epoch_observation(v,False)['observation_pass'])

    def test_retained_epoch_records_are_bounded_not_complete_history(self):
        from periodic_native_snapshot import r1_epoch_fields,r1_epoch_observation
        empty=dict.fromkeys(r1_epoch_fields(),0)
        empty.update(r1_parent=1,r1_stream=2,r1_rx_stream=2,r1_epoch=3)
        empty.update(r1_max_sdu=640,r1_max_pdu=320)
        self.assertTrue(r1_epoch_observation(empty,True)['observation_pass'])
        self.assertEqual(r1_epoch_observation(empty,True)['records'],[])
        v=self.epoch_fixture();v.update(r1_samples=4,r1_failures=9,r1_overflow=5)
        for i in range(1,4):
            for k in ('group','delivery','deadline','observed','length','kind','status'):
                v[f'failure{i}_{k}']=v[f'failure0_{k}']
            v[f'failure{i}_kind']=i+1
        r=r1_epoch_observation(v,True)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(len(r['records']),4)
        self.assertFalse(r['full_acceptance'])

    def test_retained_epoch_exact_target_deadline_and_late_dispatch(self):
        from periodic_native_snapshot import r1_epoch_observation
        v=self.epoch_fixture()
        for observed,delta,remaining in ((9762364,0,2000),(9764364,2000,0),(9764365,2001,-1)):
            r=r1_epoch_observation(dict(v,failure0_observed=observed),True)
            self.assertTrue(r['observation_pass'],r)
            self.assertEqual(r['records'][0]['local_target_deviation_us'],delta)
            self.assertEqual(r['records'][0]['local_deadline_remaining_us'],remaining)

    def test_retained_epoch_capture_requires_audit_before_any_target_access(self):
        import hashlib,json
        from pathlib import Path
        from unittest.mock import patch
        from periodic_native_snapshot import capture,ROOT
        from test_body_restart_evidence import restart_build
        payload=b'test';digest=hashlib.sha256(payload).hexdigest()
        base=dict(restart_build(1),files={k:{'sha256':digest} for k in ('ws63-audio.elf','ws63-audio-sign.bin')})
        flash=dict(serial='23121301',flash_exit=0,reset_exit=0,image_sha256=digest)
        for revision,body,selected in ((False,True,True),(1,True,True),(None,True,True),
                                      (True,False,True),(True,True,1)):
            m=dict(base,pcm_r1_failures_audit=revision)
            with self.subTest(revision=revision,body=body,selected=selected), \
                 patch.object(Path,'read_text',side_effect=lambda p,*a,**kw:json.dumps(m if p.name=='manifest.json' else flash),autospec=True), \
                 patch.object(Path,'read_bytes',return_value=payload), \
                 patch('periodic_native_snapshot.subprocess.check_output') as gdb, \
                 patch('periodic_native_snapshot.subprocess.Popen') as target:
                with self.assertRaisesRegex(ValueError,'retained R1 epoch'):
                    capture('23121301',ROOT/'artifacts/nonexistent-build',ROOT/'artifacts/nonexistent-output',
                        Path('/tmp/nonexistent-flash.json'),False,body_restart=body,r1_epoch=selected)
                gdb.assert_not_called();target.assert_not_called()

    def test_worker_identity_is_eight_fixed_scalars_not_an_expanded_resource_verdict(self):
        from periodic_native_snapshot import CRYPTO_WORKER
        self.assertEqual(fields(False),QUIET)
        self.assertEqual(fields(False,crypto_worker=True),dict(QUIET,**CRYPTO_WORKER))
        self.assertEqual(len(CRYPTO_WORKER),8)
        self.assertTrue(all(x.startswith("'ws63_native_crypto_worker.c'::") for x in CRYPTO_WORKER.values()))
        v=dict.fromkeys(QUIET,0);v.update(dict.fromkeys(CRYPTO_WORKER,1));v['worker_tid']=16
        self.assertTrue(quiet(v)) # Identity/counters are metadata, never zero-valued resource substitutes.
        del v['rx_borrowed'];self.assertFalse(quiet(v))
        for periodic,selected in ((True,True),(False,1),(False,None)):
            with self.assertRaises(ValueError):fields(periodic,crypto_worker=selected)

    def test_worker_capture_rejects_wrong_candidate_before_gdb_or_hardware(self):
        import hashlib,json
        from pathlib import Path
        from unittest.mock import patch
        from periodic_native_snapshot import capture,ROOT
        from pcm_profile import body_restart_policy
        from test_body_restart_evidence import restart_build
        payload=b'test';digest=hashlib.sha256(payload).hexdigest()
        base=dict(restart_build(1),files={k:{'sha256':digest} for k in ('ws63-audio.elf','ws63-audio-sign.bin')},
            pcm_tx_irq_cost_version=1)
        self.assertEqual(body_restart_policy(base),1)
        flash=dict(serial='23121301',flash_exit=0,reset_exit=0,image_sha256=digest)
        # A real candidate, body_restart_policy, flash hashes and output guards remain independent.
        for revision,body,periodic,selected in ((True,True,False,True),(0,True,False,True),
                (2,True,False,True),(None,True,False,True),(1,False,False,True),
                (1,True,True,True),(1,True,False,1)):
            m=dict(base,pcm_tx_irq_cost_version=revision)
            with self.subTest(revision=revision,body=body,periodic=periodic,selected=selected), \
                 patch.object(Path,'read_text',side_effect=lambda p,*a,**kw:json.dumps(m if p.name=='manifest.json' else flash),autospec=True), \
                 patch.object(Path,'read_bytes',return_value=payload), \
                 patch('periodic_native_snapshot.subprocess.check_output') as gdb, \
                 patch('periodic_native_snapshot.subprocess.Popen') as target:
                with self.assertRaisesRegex(ValueError,'BODY restart resource-only' if periodic else 'retired crypto worker identity'):
                    capture('23121301',ROOT/'artifacts/nonexistent-build',ROOT/'artifacts/nonexistent-output',
                        Path('/tmp/nonexistent-flash.json'),periodic,body_restart=body,crypto_worker=selected)
                gdb.assert_not_called();target.assert_not_called()

    def test_control_service_adds_only_two_owned_counters(self):
        task=fields(True,True,True,True);control=fields(True,True,True,True,True)
        self.assertEqual(set(control)-set(task),{'task_service_after_llcp','task_service_after_auth'})
        v=dict.fromkeys((k for k in control if k.startswith('task_')),0)
        v.update(task_service_entry=10,task_service_post_tx=2,task_service_after_llcp=5,task_service_after_auth=4,
            task_service_gated=1,task_service_deferred=19,task_service_dispatch_runs=1,
            task_public_calls=2,task_public_runs=1,task_public_state=1,task_public_delivered=1)
        self.assertTrue(task_service_observation(v,True,True)['observation_pass'])
        for k,n in (('task_service_after_auth',0),('task_service_deferred',18),('task_service_after_llcp',True)):
            self.assertFalse(task_service_observation(dict(v,**{k:n}),True,True)['observation_pass'])
        del v['task_service_after_auth'];self.assertFalse(task_service_observation(v,True,True)['observation_pass'])
        with self.assertRaises(ValueError):task_service_observation(v,True,1)

    def test_v2_readiness_adds_six_fixed_counters_and_keeps_full_guard_accounting(self):
        old=fields(True,True,True,True,True)
        new=fields(True,True,True,True,True,control_revision=2)
        self.assertEqual(len(new)-len(old),6);self.assertEqual(len(new),304)
        v=dict.fromkeys((k for k in new if k.startswith('task_')),0)
        v.update(task_service_entry=10,task_service_post_tx=2,task_service_after_llcp=5,task_service_after_auth=4,
            task_service_gated=1,task_service_deferred=19,task_service_dispatch_runs=1,
            task_public_calls=2,task_public_runs=1,task_public_state=1,task_public_delivered=1,
            task_due_checks=2,task_service_ready_gated=1,task_service_ready_empty=3,task_service_ready_future=3,
            task_service_ready_due=2)
        r=task_service_observation(v,True,True,control_revision=2)
        self.assertTrue(r['observation_pass'],r);self.assertEqual(r['version'],2);self.assertFalse(r['full_acceptance'])
        for k,n in (('task_service_ready_future',4),('task_service_ready_errors',1),
            ('task_service_ready_empty',True),('task_due_checks',1),('task_service_ready_gated',2)):
            self.assertFalse(task_service_observation(dict(v,**{k:n}),True,True,control_revision=2)['observation_pass'])
        del v['task_service_ready_due']
        self.assertFalse(task_service_observation(v,True,True,control_revision=2)['observation_pass'])
        for revision in (True,0,3):
            with self.assertRaises(ValueError):fields(True,control=True,control_revision=revision)

    def test_task_service_fixed_layout_and_retirement_are_not_pcm_acceptance(self):
        base=fields(True,True,True);task=fields(True,True,True,True)
        self.assertEqual(len(task)-len(base),27);self.assertLess(len(task),320)
        self.assertEqual(fields(False,task=True),QUIET)
        v=dict.fromkeys((k for k in task if k.startswith('task_')),0)
        v.update(task_service_entry=10,task_service_post_tx=2,task_service_dispatch_runs=1,
            task_public_calls=2,task_public_runs=1,task_public_state=1,task_public_delivered=1)
        self.assertTrue(task_service_observation(v,True)['observation_pass'])
        self.assertFalse(task_service_observation(v,True)['full_acceptance'])
        for key,n in (('task_service_running',1),('task_service_saturated',1),('task_service_errors',1),
                      ('task_service_reentry',1),('task_service_post_tx',0),('task_due_errors',1),
                      ('task_public_context',1),('task_public_calls',True),('task_public_delivered',13)):
            self.assertFalse(task_service_observation(dict(v,**{key:n}),True)['observation_pass'],key)
        self.assertFalse(task_service_observation(v,False)['observation_pass'])
        v.pop('task_public_runs');self.assertFalse(task_service_observation(v,True)['observation_pass'])

    def test_exact_layout(self):
        self.assertEqual(locations('$1 = 0xa00000\n$2 = 8\n',{'counter':'x'}),{'counter':{'address':0xa00000,'size':8}})

    def test_incomplete_and_unbounded_layout(self):
        for text in ('$1 = 0xa00000\n','$1 = 0x49010000\n$2 = 8\n',
                     '$1 = 0xa7ffff\n$2 = 4\n','$1 = 0xa00000\n$2 = 8192\n'):
            with self.assertRaises(ValueError):locations(text,{'x':'x'})

    def test_signed_enum_and_64bit(self):
        v,a=observations('SNAPSHOT_endpoint_fault=0xf8\nSNAPSHOT_time=1 2 3 4 5 6 7 8\nSNAPSHOT_RESUMED=running\n',
            {'endpoint_fault':{'size':1},'time':{'size':8}})
        self.assertEqual(v,{'endpoint_fault':-8,'time':0x0807060504030201});self.assertEqual(a,{})

    def test_exact_array(self):
        blob=bytes(range(28));v,a=observations('SNAPSHOT_pd='+' '.join(map(str,blob))+'\n',{'pd':{'size':28}})
        self.assertEqual(v,{});self.assertEqual(a,{'pd':blob.hex()})

    def test_bad_or_missing_field(self):
        for text in ('','SNAPSHOT_x=0\n','SNAPSHOT_a=0\n','SNAPSHOT_a=0 1\nSNAPSHOT_a=0 1\n',
                     'SNAPSHOT_a=0 256\n','SNAPSHOT_a=-1 0\n'):
            with self.assertRaises(ValueError):observations(text,{'a':{'size':2}})

    def test_quiet_requires_every_zero(self):
        v=dict.fromkeys(QUIET,0);self.assertTrue(quiet(v));v.pop('rx_borrowed');self.assertFalse(quiet(v))
        v=dict.fromkeys(QUIET,0);v['tx_reserved_pd']=1;self.assertFalse(quiet(v))

    def test_profile_bounded(self):
        self.assertEqual(fields(False),QUIET)
        p=fields(True);self.assertLess(len(p),160)
        self.assertIn('body1_data',p);self.assertIn('callback3_crc',p)
        self.assertTrue(all('retired_reports.slots[0]' in x for k,x in p.items() if k.startswith('endpoint_')))

    def test_emitted_or_overflowed_report_is_not_zero_pcm(self):
        self.assertTrue(frozen_report_available({'retired_used':1,'retired_dropped':0}))
        for row in ({},{'retired_used':0,'retired_dropped':0},{'retired_used':1,'retired_dropped':1},{'retired_used':2,'retired_dropped':0}):
            self.assertFalse(frozen_report_available(row))

    def test_optional_entry_counters_use_only_the_selected_layout(self):
        base=fields(True);early=fields(True,True)
        self.assertEqual(set(early)-set(base),{'rx_entry_'+k for k in ('checks','runs','gated','errors','saturated')})
        self.assertLess(len(early),160)
        self.assertEqual(fields(False,True),QUIET)

    def source_values(self):
        v=dict.fromkeys((k for k in fields(True,post=True) if k.startswith('source_')),0)
        v.update(source_parent=1,source_generation=2,source_channel_parent=1,source_channel_stream=2,source_channel_epoch=3,
            source_samples=1,source_marks=1,source_completed=1,source_phase_attempts=1,source_phase_submitted=1,source_phase_flushed=1)
        p=dict(parent=1,generation=2,index=0,ticket=1,post=5,valid=1,result=0,phase_mask=7,flush_result=-14,
            due_us=900,host_enter_us=1000,generation_enter_us=1100,generated_us=1200,submit_enter_us=1210,
            submitted_us=1250,flush_enter_us=1270,flush_return_us=1500,host_exit_us=1510)
        v.update({'source_post0_'+k:n for k,n in p.items()});return v

    def test_optional_phase_layout_has_fixed_scalar_capacity(self):
        a=fields(True);b=fields(True,post=True)
        self.assertLess(len(b),280);self.assertEqual(fields(False,post=True),QUIET)
        self.assertTrue(all('source_jobs.' in b[k] or 'channel.' in b[k] or 'rx_envelope.' in b[k] for k in set(b)-set(a)))
        self.assertNotIn('source_post4_host_enter_us',b)
        v,_=observations('SNAPSHOT_source_post0_flush_result=242 255 255 255\n',{'source_post0_flush_result':{'size':4}})
        self.assertEqual(v['source_post0_flush_result'],-14)

    def test_retired_phase_partition_keeps_wall_time_and_no_pcm_verdict(self):
        v=self.source_values();r=source_phase_observation(v,True)
        self.assertTrue(r['complete'],r);self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        p=r['samples'][0]['partitions'];self.assertEqual(sum(p.values()),510);self.assertEqual(p['flush_us'],230)
        # A currently running non-source Host post cannot mutate the first4.
        v['source_running']=1;self.assertTrue(source_phase_observation(v,True)['complete'])

    def test_phase_missing_wrong_owner_unsettled_or_partial_remains_incomplete(self):
        v=self.source_values()
        for k,n in (('source_marked',1),('source_completed',0),('source_samples',5),('source_channel_epoch',0),
                    ('source_channel_stream',3),('source_post0_phase_mask',3),('source_post0_flush_return_us',1600),
                    ('source_clock_errors',1),('source_post0_valid',0),('source_phase_flushed',2),('source_parent',True)):
            r=source_phase_observation(dict(v,**{k:n}),True);self.assertFalse(r['complete'],(k,r))
        self.assertFalse(source_phase_observation(v,False)['complete'])
        v.pop('source_post0_index');self.assertFalse(source_phase_observation(v,True)['complete'])

    def test_first_rx_matches_explicit_identity_and_nested_phase(self):
        v=self.source_values();v.update(rx_first_used=1,rx_first_valid=1,rx_first_reason=0,rx_first_begin_us=1300,
            rx_first_end_us=1380,rx_first_status_before=0x8080,rx_first_status_after=0x8080,body1_captured=1)
        for k,n in dict(counter=11,generation=1,epoch=3,handle=1,event=11,length=323,index=0).items():
            v['rx_first_'+k]=v['body1_'+k]=n
        p=source_phase_observation(v,True);r=first_rx_source_relation(v,p)
        self.assertTrue(r['observation_pass']);self.assertEqual(r['matches'][0]['contained_in'],['flush'])
        self.assertFalse(r['full_acceptance']);self.assertEqual(r['matches'][0]['local_TX_index'],0)
        for key,n in (('rx_first_counter',12),('rx_first_epoch',4),('rx_first_valid',0),('rx_first_reason',1),
                      ('rx_first_status_after',0x8001),('rx_first_end_us',0)):
            self.assertFalse(first_rx_source_relation(dict(v,**{key:n}),p)['observation_pass'])
        later=dict(v,rx_first_begin_us=1700,rx_first_end_us=1780)
        r=first_rx_source_relation(later,p);self.assertTrue(r['observation_pass']);self.assertFalse(r['mapped_to_sampled_post'])


    def test_frozen_fault_public_partition_keeps_original_resource_gate(self):
        from periodic_native_snapshot import FAULT_PUBLIC,frozen_outcomes
        self.assertEqual(fields(False),QUIET)
        self.assertEqual(fields(False,fault_public=True),dict(QUIET,**FAULT_PUBLIC))
        for bad in (True,1,None):
            with self.assertRaises(ValueError):fields(True,fault_public=bad)
        v=dict.fromkeys(FAULT_PUBLIC,0)
        v.update(retired_used=1,frozen_parent=1,frozen_session=1,frozen_node=2,frozen_source_generation=1,
            frozen_capture_us=13376931,frozen_submitted=65,frozen_tx_unconfirmed=62,
            frozen_tx_cancelled=2,frozen_tx_failed=1,frozen_credits=2)
        q=frozen_outcomes(v,True);self.assertTrue(q['observation_pass'])
        self.assertFalse(q['per_ticket_native_mapping_proven']);self.assertFalse(q['formal_RX_proven']);self.assertFalse(q['air_success_proven'])
        self.assertFalse(frozen_outcomes(v,False)['observation_pass'])
        for k,bad in (('retired_used',0),('retired_dropped',1),('frozen_parent',0),('frozen_node',3),
            ('frozen_tx_unconfirmed',63),('frozen_credits',1),('frozen_tx_used',1),('frozen_tx_cancelled',True)):
            with self.subTest(k=k):self.assertFalse(frozen_outcomes(dict(v,**{k:bad}),True)['observation_pass'])
        for k in v:
            small=dict(v);small.pop(k);self.assertFalse(frozen_outcomes(small,True)['observation_pass'])



class ImageWitnessTests(unittest.TestCase):
    def test_requires_both_exact_witnesses(self):
        from periodic_native_snapshot import image_witness_result,image_witnesses
        image=bytes(range(256))*3
        witnesses=image_witnesses(image)
        self.assertEqual(dict(witnesses),{0x230128:image[0x128:0x148],0x230280:image[0x280:0x2a0]})
        entries=[f'IMAGE_WITNESS_{address:#x}='+' '.join(f'{value:#x}' for value in expected)
                 for address,expected in witnesses.items()]
        self.assertTrue(image_witness_result('\n'.join(entries),witnesses)['matches'])
        for rows in (entries[:1],entries*2,[entries[0],entries[1][:-5]], [entries[0],entries[1]+' invalid']):
            with self.subTest(rows=rows):
                self.assertFalse(image_witness_result('\n'.join(rows),witnesses)['matches'])
        self.assertFalse(image_witness_result('\n'.join([entries[0].replace('0x28','0x00',1),entries[1]]),
                                              witnesses)['matches'])

    def test_image_mismatch_does_not_authorize_resource_interpretation(self):
        import hashlib,json,tempfile
        from pathlib import Path
        from unittest.mock import Mock,patch
        import periodic_native_snapshot as module
        from test_body_restart_evidence import restart_build
        image=bytes(range(256))*3
        digest=hashlib.sha256(image).hexdigest()
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            build=root/'build';build.mkdir()
            out=root/'artifacts'/'snapshot';out.parent.mkdir()
            flash=root/'flash.json'
            flash.write_text(json.dumps(dict(serial='23121301',flash_exit=0,reset_exit=0,image_sha256=digest)))
            files={name:{'sha256':digest} for name in ('ws63-audio-sign.bin','ws63-audio.elf')}
            (build/'manifest.json').write_text(json.dumps(dict(restart_build(1),files=files)))
            for name in files:(build/name).write_bytes(image)
            layout='\n'.join(f'${i*2+1} = 0xa00000\n${i*2+2} = 4' for i in range(len(QUIET)))
            # Even syntactically valid scalar records cannot bypass the live-image witness.
            log=('IMAGE_WITNESS_0x230128=0\nIMAGE_WITNESS_0x230280=0\nHALT_REQUESTED=0\n'
                 'SNAPSHOT_RESUMED=running\n'+''.join(f'SNAPSHOT_{key}=0 0 0 0\n' for key in QUIET))
            def process(command,stdout,stderr):
                stdout.write(log.encode())
                return Mock(pid=42,wait=Mock(return_value=0))
            with patch.object(module,'ROOT',root),patch.object(module.subprocess,'check_output',return_value=layout), \
                 patch.object(module.subprocess,'Popen',side_effect=process):
                result=module.capture('23121301',build,out,flash,False,body_restart=True)
            self.assertTrue(result['resumed'])
            self.assertFalse(result['halt_requested'])
            self.assertFalse(result['quiet'])
            self.assertNotIn('values',result)
            self.assertIn('identity unverified',result['error'])
            script=(out/'snapshot.tcl').read_text()
            self.assertLess(script.index('signed application witness mismatch'),script.index('halt 2000'))


class PairResourceTests(unittest.TestCase):
    def run_pair(self,side_effect):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import periodic_native_snapshot as module
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'artifacts').mkdir()
            requests=[dict(serial=sn,build=root/sn,flash_record=root/(sn+'.json'))
                for sn in ('23121301','23121305')]
            with patch.object(module,'ROOT',root),patch.object(module,'capture',side_effect=side_effect) as mocked:
                result=module.capture_pair_resources(requests,root/'artifacts'/'pair',crypto_worker=True)
                saved=__import__('json').loads((root/'artifacts/pair/pair-resources.json').read_text())
                self.assertEqual(saved,result);return result,mocked.call_args_list

    def test_missing_first_owner_does_not_gate_second_capture(self):
        # Owner parsing belongs AFTER this API. This first snapshot deliberately
        # contains no media owner/timing/pool; it is not PCM/credit qualification.
        r,calls=self.run_pair([dict(quiet=True,resumed=True,values={}),
            dict(quiet=True,resumed=True,values={'tx_active':0})])
        self.assertEqual(len(calls),2);self.assertTrue(r['completed']);self.assertTrue(r['resources_quiet'])
        self.assertTrue(r['CPU_resumed']);self.assertFalse(r['full_acceptance'])
        for call in calls:
            self.assertIs(call.args[4],False)
            self.assertEqual(call.kwargs,dict(body_restart=True,fault_public=False,crypto_worker=True))

    def test_terminal_first_capture_error_preserves_second_and_fails(self):
        r,calls=self.run_pair([ValueError('missing layout'),dict(quiet=True,resumed=True,values={})])
        self.assertEqual(len(calls),2);self.assertFalse(r['completed']);self.assertFalse(r['resources_quiet'])
        self.assertFalse(r['CPU_resumed']);self.assertEqual(r['boards']['23121301']['phase'],'observation_error')
        self.assertTrue(r['boards']['23121305']['quiet'])

    def test_unquiet_first_board_is_not_cleaned_or_ignored(self):
        r,calls=self.run_pair([dict(quiet=False,resumed=True,values={'tx_active':1}),
            dict(quiet=True,resumed=True,values={})])
        self.assertEqual(len(calls),2);self.assertTrue(r['completed']);self.assertFalse(r['resources_quiet'])
        self.assertTrue(r['CPU_resumed']);self.assertEqual(r['boards']['23121301']['values']['tx_active'],1)

    def test_image_mismatch_leaves_pair_resource_capture_incomplete(self):
        r,calls=self.run_pair([dict(quiet=False,resumed=True,image_witness={'matches':False}),
            dict(quiet=True,resumed=True,values={'tx_active':0},image_witness={'matches':True})])
        self.assertEqual(len(calls),2)
        self.assertTrue(r['CPU_resumed'])
        self.assertFalse(r['resources_quiet'])
        self.assertFalse(r['completed'])
        self.assertEqual(r['boards']['23121301']['phase'],'identity_unverified')
        self.assertEqual(r['boards']['23121301']['values'],{})

    def test_interrupt_is_not_converted_to_a_terminal_observation(self):
        with self.assertRaises(KeyboardInterrupt):self.run_pair([KeyboardInterrupt(),dict(quiet=True,resumed=True)])

    def test_bad_pair_or_destination_never_touches_target(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import periodic_native_snapshot as module
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'artifacts').mkdir()
            good=[dict(serial=sn,build=root/sn,flash_record=root/(sn+'.json')) for sn in ('23121301','23121305')]
            bad=[good[:1],good+[good[0]],[good[0],good[0]],
                [good[0],dict(good[1],serial='23121309')],[good[0],dict(good[1],unknown=1)]]
            with patch.object(module,'ROOT',root),patch.object(module,'capture') as mocked:
                for requests in bad:
                    with self.assertRaises(ValueError):module.capture_pair_resources(requests,root/'artifacts/pair')
                with self.assertRaises(ValueError):module.capture_pair_resources(good,root/'outside')
                for options in (dict(body_restart=1),dict(crypto_worker=1),dict(fault_public=None)):
                    with self.assertRaises(ValueError):module.capture_pair_resources(good,root/'artifacts/pair',**options)
                mocked.assert_not_called()

if __name__=='__main__':unittest.main()
