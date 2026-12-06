import unittest
from unittest.mock import patch
from tx_acceptance_evidence import acceptance_observation,linked_acceptance,linked_copy,copy_observation,window_rejections
import test_pcm_observation_evidence as origin_fixture


class WindowRejections(unittest.TestCase):
    def trace(self):
        return b'[AUDIOPCM] TX_WINDOW_SCOPE version=1 generation=2 receipt=1 before_copy=7 after_copy=3 publication=2 saturated=0 scope=single-PDU-owner-lifetime irq=0\r\n'

    def test_counts_are_observations_not_deadline_or_air_verdicts(self):
        r=window_rejections(self.trace(),2)
        self.assertTrue(r['observation_pass']);self.assertEqual(r['observed_collection_rejections'],13)
        self.assertFalse(r['full_acceptance'])
        self.assertFalse(window_rejections(b'',2)['observation_pass'])

    def test_ambiguous_stale_bad_and_saturated_records_fail(self):
        raw=self.trace()
        for bad in (raw+raw,raw[:-1],raw+b'[AUDIOPCM] TX_WINDOW_SCOPE ',raw.replace(b'version=1',b'version=2'),
                    raw.replace(b'generation=2',b'generation=3'),raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'saturated=0',b'saturated=1'),raw.replace(b'receipt=1',b'receipt=-1'),
                    raw.replace(b'receipt=1',b'receipt=4294967296'),raw.replace(b' receipt=1',b''),
                    raw.replace(b' irq=0',b' receipt=1 irq=0'),raw.replace(b'publication=2',b'publication=?'),
                    raw.replace(b'scope=single-PDU-owner-lifetime',b'scope=stream')):
            r=window_rejections(bad,2)
            self.assertFalse(r['observation_pass'],bad);self.assertIsNone(r['observed_collection_rejections'])
        for generation in (0,-1,True,2**32):
            with self.assertRaises(ValueError):window_rejections(raw,generation)


def trace(pcm_bytes=1440):
    rows=['[AUDIOPCM] TX_ACCEPT_SCOPE generation=2 expired_before_copy=0 expired_after_copy=0 clock_errors=0 saturated=0 irq=0']
    for i in range(4):
        generated=i*10000+1250
        rows.append(f'[AUDIOPCM] TX_ACCEPT slot={i} generation=2 source_generation=9 ticket={i+1} valid=1 copy_begin_us={generated+2} before_us={generated+5} after_us={generated+8} deadline_us={i*10000+100000} bytes={pcm_bytes} irq=0')
    return origin_fixture.SourceOrigin.trace()+('\n'.join(rows)+'\n').encode()


class Acceptance(unittest.TestCase):
    def test_owned_brackets_are_separate_from_source_and_air(self):
        for length in (320,640,1440):
            r=acceptance_observation(trace(length),2,9,length)
            self.assertTrue(r['observation_pass'],r['checks']);self.assertFalse(r['full_acceptance'])
            self.assertFalse(r['post_copy_expiry_rejection_observed']);self.assertFalse(r['clock_rejection_observed'])
            self.assertEqual(r['samples'][0]['generated_to_native_acceptance_window_us'],[5,8])
        raw=trace().replace(b'expired_after_copy=0',b'expired_after_copy=1')
        self.assertTrue(acceptance_observation(raw,2,9,1440)['post_copy_expiry_rejection_observed'])

    def test_old_malformed_clock_or_extended_expiry_is_rejected(self):
        raw=trace()
        for old,new in ((b'TX_ACCEPT_SCOPE generation=2',b'TX_ACCEPT_SCOPE generation=1'),
            (b'TX_ACCEPT slot=0 generation=2',b'TX_ACCEPT slot=0 generation=1'),
            (b'source_generation=9 ticket=1 valid=1 copy_begin',b'source_generation=2 ticket=1 valid=1 copy_begin'),
            (b'valid=1 copy_begin',b'valid=0 copy_begin'),(b'copy_begin_us=1252',b'copy_begin_us=0'),
            (b'copy_begin_us=1252',b'copy_begin_us=1256'),(b'before_us=1255',b'before_us=1254'),
            (b'after_us=1258',b'after_us=1254'),(b'after_us=1258',b'after_us=1281'),
            (b'after_us=1258',b'after_us=100000'),(b'deadline_us=100000 bytes',b'deadline_us=100001 bytes'),
            (b'bytes=1440',b'bytes=320'),(b'saturated=0',b'saturated=1'),
            (b'clock_errors=0',b'clock_errors=4294967296')):
            self.assertFalse(acceptance_observation(raw.replace(old,new,1),2,9,1440)['observation_pass'],old)
        row=next(l for l in raw.splitlines(keepends=True) if b'TX_ACCEPT slot=0 ' in l)
        for bad in (raw+row,raw.replace(row,b'',1)):
            self.assertFalse(acceptance_observation(bad,2,9,1440)['observation_pass'])
        for args in ((True,9,1440),(2,0,1440),(2,9,80),(2,9,True)):
            with self.assertRaises(ValueError):acceptance_observation(raw,*args)

    def test_manifest_requires_paired_source_origin_contract(self):
        from test_pcm_profile import high_pcm_build
        from pcm_profile import campaign_profile
        base=dict(high_pcm_build(),pcm_tx_origin_audit=True);b=dict(base,pcm_tx_acceptance_audit=True)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':base})
        for key,value in (('pcm_tx_acceptance_audit',1),('pcm_tx_origin_audit',False)):
            bad=dict(b,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})

    def test_campaign_uses_actual_native_and_stream_owners(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import phy_evidence
        from test_pcm_profile import high_pcm_build
        from test_phy_evidence import fixture
        from pcm_profile import expected_wire
        for enabled,damage,passed in ((False,'missing',True),(True,'good',True),
            (True,'missing',False),(True,'owner',False),(True,'copy-good',True),
            (True,'copy-missing',False),(True,'copy-owner',False)):
            base=high_pcm_build()
            if enabled:base.update(pcm_tx_origin_audit=True,pcm_tx_acceptance_audit=True)
            checked=damage.startswith('copy-')
            if checked:base['pcm_tx_checked_copy_experiment']=True
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp);(p/'campaign.json').write_text(json.dumps({'expected_boards':
                    {str(role):dict(base,node=role+1) for role in (0,1)}}))
                for role in (0,1):
                    data,_,ready=fixture(role)
                    data=data.replace(ready,ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
                        expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3).hex().encode()))
                    extra=trace().replace(b'generation=2',b'generation=7').replace(b'generation=9',b'generation=19').replace(b'parent=2',b'parent=7')
                    if damage=='missing':extra=b''
                    if damage=='owner':extra=extra.replace(b'TX_ACCEPT slot=0 generation=7',b'TX_ACCEPT slot=0 generation=6')
                    if checked and damage!='copy-missing':
                        extra+=b'[AUDIOPCM] TX_COPY_SCOPE generation='+ (b'6' if damage=='copy-owner' else b'7')+b' checked=1 rejected=0 irq=0\n'
                    extra+=b'[AUDIOPCM] TX_STARTUP_SCOPE parent=7 generation=19 count=4 irq=0\n'
                    (p/(str(role)+'.uart.bin')).write_bytes(data+origin_fixture.Pcm1440Observation.trace(role).replace(b'generation=7',b'generation=19')+extra)
                def selected(uart,*args):return uart.read_bytes(),{'reset_offset':0}
                output=io.StringIO()
                with patch('sys.argv',['phy_evidence',tmp]),patch.object(phy_evidence,'campaign_boot_epoch',side_effect=selected), \
                     patch.object(phy_evidence,'campaign_child_epoch',side_effect=selected),contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit) as e:phy_evidence.main()
                result=json.loads(output.getvalue());self.assertEqual(e.exception.code,0 if passed else 1)
                if enabled:self.assertEqual(result['tx_acceptance_pair_observed'],True if checked else passed)
                else:self.assertNotIn('tx_acceptance_pair_observed',result)
                if checked:self.assertEqual(result['tx_copy_pair_observed'],passed)
                else:self.assertNotIn('tx_copy_pair_observed',result)
                self.assertFalse(result['full_acceptance'])


class AcceptanceLink(unittest.TestCase):
    def test_explicit_body_fifo_route_without_legacy_fallback(self):
        raw=self.assembly().replace('ws63_native_tx_submit_origin','submit_input.isra.0')
        entry='ws63_native_tx_submit_input_origin'
        raw+='\n00000400 <'+entry+'>:\n 400: 0000006f j16 100 <submit_input.isra.0>\n'
        r=linked_acceptance(raw,entry)
        self.assertEqual(r['entry_route'],[entry,'submit_input.isra.0','ws63_tx_submit_owned'])
        self.assertFalse(r['full_acceptance'])
        for bad in (raw.replace('100 <submit_input.isra.0>','100 <other_helper>'),
                    raw+'\n00000400 <'+entry+'>:\n 400: 0000006f j16 100 <submit_input.isra.0>\n',
                    raw.replace(' 400: 0000006f j16 100 <submit_input.isra.0>',
                                ' 400: 0000006f j16 100 <submit_input.isra.0>\n 404: 0000006f j16 100 <submit_input.isra.0>')):
            with self.assertRaises(ValueError):linked_acceptance(bad,entry)
        with self.assertRaises(ValueError):linked_acceptance(self.assembly(),entry)
        with self.assertRaises(ValueError):linked_acceptance(raw,'submit_input.isra.0')

    @staticmethod
    def assembly():
        return '''00000100 <ws63_native_tx_submit_origin>:
 100: 000000ef jal ra,200 <ws63_tx_submit_owned>
00000200 <ws63_tx_submit_owned>:
 200: 000000ef jal ra,1000 <uapi_tcxo_get_us>
 204: 000000ef jal ra,1000 <uapi_tcxo_get_us>
 208: 000000ef jal ra,300 <ws63_tx_publish_queued>
 20c: 000000ef jal ra,1000 <uapi_tcxo_get_us>
 210: 00008067 ret
00000300 <ws63_tx_publish_queued>:
 300: 4785 li a5,1
 302: 00f50aa3 sb a5,21(a0)
 306: 00008067 ret
'''
    def test_actual_call_order_and_leaf_store(self):
        r=linked_acceptance(self.assembly());self.assertTrue(all(r['checks'].values()));self.assertFalse(r['full_acceptance'])
        cloned=self.assembly().replace('ws63_tx_submit_owned','ws63_tx_submit_owned.isra.1').replace('ws63_tx_publish_queued','ws63_tx_publish_queued.isra.0').replace('21(a0)','0(a0)')
        cloned+='\n00000400 <submit>:\n 400: 00008067 ret\n'
        r=linked_acceptance(cloned);self.assertEqual(r['publication_function'],'ws63_tx_publish_queued.isra.0')
        self.assertEqual(r['publication_store'][1],'0') # compiler passed state pointer
        thunked=self.assembly().replace('1000 <uapi_tcxo_get_us>','214 <ws63_tx_submit_owned+0x14>')
        thunked=thunked.replace(' 210: 00008067 ret',' 210: 00008067 ret\n 214: 0000006f j16 1000 <uapi_tcxo_get_us>')
        r=linked_acceptance(thunked);self.assertEqual([w['thunk'] for w in r['clock_witnesses']],[0x214]*3)
        with self.assertRaises(ValueError):linked_acceptance(thunked.replace('j16 1000','jal ra,1000'))
        for old,new in ((' 204: 000000ef jal ra,1000 <uapi_tcxo_get_us>',''),
            (' 208: 000000ef jal ra,300 <ws63_tx_publish_queued>',' 208: 000000ef jal ra,1000 <uapi_tcxo_get_us>'),
            ('a5,1','a5,0'),(' 306: 00008067 ret',' 306: 000000ef jal ra,2000 <alloc>')):
            with self.assertRaises(ValueError):linked_acceptance(self.assembly().replace(old,new))
        with self.assertRaises(ValueError):linked_acceptance(self.assembly()+self.assembly())

    def test_local_saved_register_link_is_tracked_and_clobbers_fail_closed(self):
        raw=self.assembly().replace(' 208: 000000ef jal ra,300 <ws63_tx_publish_queued>',
            ' 206: 000000ef jal s3,230 <ws63_tx_submit_owned+0x30>\n 208: 000000ef jal ra,300 <ws63_tx_publish_queued>')
        raw=raw.replace(' 210: 00008067 ret',' 210: 00008067 ret\n 230: 000000ef jal ra,2000 <opaque_ABI_call>\n 234: 00002023 sw s4,0(a0)\n 238: 00008067 jr s3')
        q=linked_acceptance(raw);self.assertTrue(q['checks']['ordered_bracket'])
        self.assertEqual(q['bracket_instruction_order']['alternate_link_calls'],[dict(call=0x206,target=0x230,resume=0x208,link='s3')])
        for bad in (raw.replace('jr s3','jr s2'),raw.replace('sw s4,0(a0)','addi s3,s3,4'),
                    raw.replace('jal s3,230','jal a0,230'),raw.replace('jr s3','ret'),
                    raw.replace('jal s3,230 <ws63_tx_submit_owned+0x30>','jr s3')):
            with self.assertRaises(ValueError):linked_acceptance(bad)

    def test_later_address_first_clock_requires_actual_branch_return_route(self):
        raw=self.assembly().replace(' 200: 000000ef jal ra,1000 <uapi_tcxo_get_us>',
            ' 200: 0000006f j 220 <ws63_tx_submit_owned+0x20>')
        raw=raw.replace(' 210: 00008067 ret',' 210: 00008067 ret\n 220: 000000ef jal ra,1000 <uapi_tcxo_get_us>\n 224: 0000006f j 204 <ws63_tx_submit_owned+0x4>')
        result=linked_acceptance(raw)
        self.assertEqual(result['bracket_instruction_order']['order'],[0x220,0x204,0x208,0x20c])
        self.assertFalse(result['full_acceptance'])
        early=raw.replace(' 224: 0000006f j 204 <ws63_tx_submit_owned+0x4>',
            ' 224: 0000006f bnez a0,204 <ws63_tx_submit_owned+0x4>\n 228: 00008067 ret')
        self.assertTrue(linked_acceptance(early)['checks']['ordered_bracket'])  # refusal before publication is allowed
        for before,after in (('j 204 <','j 208 <'),('j 204 <','j 20c <'),
            ('j 220 <','j 208 <'),('j 204 <','j 224 <'),
            ('j 204 <','jr s1 # '),(' 224: 0000006f j 204 <ws63_tx_submit_owned+0x4>',
                ' 224: 0000006f bnez a0,204 <ws63_tx_submit_owned+0x4>\n 228: 0000006f j 208 <ws63_tx_submit_owned+0x8>')):
            with self.subTest(after=after),self.assertRaises(ValueError):linked_acceptance(raw.replace(before,after))


class CheckedCopy(unittest.TestCase):
    @staticmethod
    def assembly():
        return '''00000200 <ws63_tx_submit_owned>:
 200: 000000ef jal ra,300 <ws63_tx_copy_payload>
00000300 <ws63_tx_copy_payload>:
 300: 000000ef jal ra,10aeb4 <memcpy_s>
0014ce68 <__wrap_memcpy>:
 14ce68: 0000006f j16 a10000 <memcpy>
00a10000 <memcpy>:
 a10000: 00052703 lw a4,0(a0)
 a10004: 00e5a023 sw a4,0(a1)
 a10008: 00054703 lbu a4,0(a0)
 a1000c: 00e58023 sb a4,0(a1)
'''

    def test_actual_checked_edge_and_linked_veneer_required(self):
        raw=self.assembly();r=linked_copy(raw)
        self.assertTrue(all(r['checks'].values()));self.assertFalse(r['full_acceptance'])
        self.assertEqual(linked_copy(raw.replace('ws63_tx_copy_payload','ws63_tx_copy_payload.isra.0'))['copy_function'][1],
            'ws63_tx_copy_payload.isra.0')
        for old,new in (('jal ra,300','j16 300'),('10aeb4 <memcpy_s>','10aeec <memcpy_sOptAsm>'),
            ('0014ce68','0014ce6c'),('j16 a10000','jal ra,a10000'),
            ('sw a4','sh a4'),('sb a4','sh a4'),('j16 a10000 <memcpy>','j16 a10004 <memcpy>')):
            with self.assertRaises(ValueError):linked_copy(raw.replace(old,new))
        with self.assertRaises(ValueError):linked_copy(raw+raw)

    def test_composed_prefix_and_body_need_both_actual_checked_calls(self):
        raw=self.assembly().replace('200: 000000ef jal ra,300 <ws63_tx_copy_payload>',
            '200: 000000ef jal ra,300 <ws63_tx_copy_payload>\n 204: 000000ef jal ra,400 <ws63_tx_copy_input>')
        raw+='00000400 <ws63_tx_copy_input>:\n 400: 000000ef jal ra,10aeb4 <memcpy_s>\n 404: 000000ef jal ra,10aeb4 <memcpy_s>\n'
        self.assertTrue(all(linked_copy(raw,composition=True)['checks'].values()))
        for old,new in [('204: 000000ef jal ra,400 <ws63_tx_copy_input>','204: 000000ef jal ra,400 <other_copy>'),
            ('404: 000000ef jal ra,10aeb4 <memcpy_s>','404: 000000ef jal ra,10aeec <memcpy_sOptAsm>')]:
            with self.assertRaises(ValueError):linked_copy(raw.replace(old,new),composition=True)
        with self.assertRaises(ValueError):linked_copy(raw,composition=1)

    def test_default_byte_witness_uses_sized_function_ranges(self):
        from tx_acceptance_evidence import linked_byte_copy
        raw='00000300 <ws63_tx_copy_payload>:\n 300: 00054703 lbu a4,0(a0)\n 304: 00e58023 sb a4,0(a1)\n00000400 <ws63_tx_copy_input>:\n 400: 00054703 lbu a4,0(a0)\n 404: 00e58023 sb a4,0(a1)\n'
        symbols='00000300 00000008 t ws63_tx_copy_payload\n00000400 00000008 t ws63_tx_copy_input\n'
        self.assertTrue(all(linked_byte_copy(raw,symbols)['checks'].values()))
        with self.assertRaises(ValueError):linked_byte_copy(raw.replace('sb a4','sw a4'),symbols)
        with self.assertRaises(ValueError):linked_byte_copy(raw,symbols.replace('00000008','00000004'))

    def test_owned_copy_counter_never_upgrades_acceptance(self):
        raw=b'[AUDIOPCM] TX_COPY_SCOPE generation=2 checked=1 rejected=0 irq=0\n'
        r=copy_observation(raw,2);self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
        for bad in (b'',raw+raw,raw.replace(b'generation=2',b'generation=3'),raw.replace(b'checked=1',b'checked=0'),
            raw.replace(b'rejected=0',b'rejected=1'),raw.replace(b'irq=0',b'irq=1')):
            self.assertFalse(copy_observation(bad,2)['observation_pass'])
        with self.assertRaises(ValueError):copy_observation(raw,True)

    def test_paired_manifest_scope(self):
        from test_pcm_profile import high_pcm_build
        from pcm_profile import campaign_profile
        base=dict(high_pcm_build(),pcm_tx_origin_audit=True,pcm_tx_acceptance_audit=True)
        b=dict(base,pcm_tx_checked_copy_experiment=True)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':base})
        for key,value in (('pcm_tx_checked_copy_experiment',1),('pcm_tx_acceptance_audit',False),
            ('pcm_1440_session_experiment',False),('pcm_tx_align4_experiment',False)):
            bad=dict(b,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})

    def test_original_write_direction_and_rom_witnesses(self):
        from audit_iob_abi import tx_copy_witnesses
        acb='''R_RISCV_CALL\tem_alloc_gle_pri_tx_buff
lhu a5,4(a0)
lhu a3,22(s0)
lw a2,28(s0)
lui a0,0x49010
add a0,a0,a5
mv a1,a3
R_RISCV_CALL\tmemcpy_s
R_RISCV_CALL\tem_free_gle_pri_tx_buff
R_RISCV_CALL\tdts_free'''
        rom='bltu a1,a3,0x10aedc\njal ra,0x14ce68'
        veneer='j16 a10000 <memcpy>';copy='lw a0,0(a1)\nsw a0,0(a2)\nlbu a0,0(a1)\nsb a0,0(a2)'
        self.assertTrue(all(tx_copy_witnesses(acb,rom,veneer,copy).values()))
        for original,changed in ((acb,acb.replace('mv a1,a3','mv a1,a2')),
            (acb,acb.replace('add a0,a0,a5','add a2,a0,a5')),(rom,rom.replace('14ce68','14ce6c'))):
            args=[acb,rom,veneer,copy];args[0 if original==acb else 1]=changed
            with self.assertRaises(RuntimeError):tx_copy_witnesses(*args)


class CollectionPhase(unittest.TestCase):
    @staticmethod
    def trace(role):
        from test_rx_identity_evidence import task_fixture
        data,wire=task_fixture(role)
        rows=['[AUDIOPCM] TX_ACCEPT_SCOPE generation=7 expired_before_copy=0 expired_after_copy=0 clock_errors=0 saturated=0 irq=0',
            '[AUDIOPCM] TX_COUNTER_SCOPE generation=7 groups=70000 quota_waits=0 faults=0 new_packets=1 used=1 batch_high=1 descriptor_base=65538 wire_base=65537 irq=0',
            '[AUDIOPCM] TX_LEDGER generation=7 valid=1 submitted=4 programmed=4 returned=4 collected=4 cancelled=0 expired=0 security=0 free=2 queued=0 inflight=0 done=0 irq=0']
        for i in range(4):
            base=10000000+i*10000;before=base-3500;after=before+7;gen=base-3900;scheduled=base-4000;deadline=scheduled+100000
            values={
                'TX_STARTUP':dict(slot=i,parent=7,generation=19,ticket=i+1,bytes=1440,raw=1,packet=65535+i,wire=65534+i,
                    event=(65534+i)%65536,submitted_us=before,programmed_us=base-1000,returned_us=base+3000,collected_us=base+4000,result=-14,irq=0),
                'TX_ORIGIN':dict(slot=i,generation=7,source_generation=19,ticket=i+1,valid=1,generated_us=gen,deadline_us=deadline,submitted_us=before,programmed_us=base-1000,irq=0),
                'SOURCE_SAMPLE':dict(slot=i,generation=19,ticket=i+1,index=i,generated_us=gen,before_us=gen+1,accepted_us=gen+2,irq=0),
                'SOURCE_SCHEDULE':dict(slot=i,generation=19,ticket=i+1,index=i,scheduled_us=scheduled,generated_us=gen,deadline_us=deadline,irq=0),
                'TX_ACCEPT':dict(slot=i,generation=7,source_generation=19,ticket=i+1,valid=1,copy_begin_us=before-100,before_us=before,after_us=after,deadline_us=deadline,bytes=1440,irq=0)}
            for tag,fields in values.items():rows.append('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in fields.items()))
        return data+('\n'.join(rows)+'\n').encode(),wire

    def test_strict_threshold_uncertainty_and_next_window(self):
        from tx_acceptance_evidence import collection_phase as phase
        self.assertEqual(phase([100,100],[100,110],1000,0)['phase'],'before')
        self.assertEqual(phase([110,111],[100,110],1000,0)['phase'],'ambiguous')
        self.assertEqual(phase([111,120],[100,110],1000,0)['phase'],'inside')
        self.assertEqual(phase([1100,1100],[100,110],1000,0)['phase'],'inside')
        self.assertEqual(phase([1101,1110],[100,110],1000,0)['phase'],'ambiguous')
        self.assertEqual(phase([1111,1111],[100,110],1000,0)['phase'],'after')
        for args in (([2,1],[3,4],1000,0),([1,2],[3,4],0,0),([1,2],[3,4],1000,5)):
            with self.assertRaises(ValueError):phase(*args)

    def test_actual_counter_not_slot_pairing_and_distinct_owners(self):
        from tx_acceptance_evidence import collection_observation as check
        for role in (0,1):
            data,wire=self.trace(role);r=check(data,7,19,2,role,wire,1440)
            self.assertTrue(r['evidence_integrity_pass'],r['checks'])
            self.assertFalse(r['physical_bound_verified']);self.assertFalse(r['execution_authorized']);self.assertFalse(r['full_acceptance'])
            self.assertEqual([s['group'] for s in r['samples']],[65534,65535,65536,65537])
            self.assertEqual(r['samples'][0]['capture_relation'],'following')
            self.assertEqual(r['samples'][1]['capture_slot'],0) # not same-index TX/RX slot pairing
            self.assertEqual(r['samples'][1]['capture_relation'],'preceding')
            for s in r['samples']:
                self.assertEqual(s['reference_trials']['0']['phase'],'before')
                self.assertEqual(s['reference_trials']['2500']['phase'],'before')
                self.assertEqual(s['reference_trials']['5000']['phase'],'inside')
                self.assertLessEqual(s['conditional_reference_interval_us'][0],5000)

    def test_mixed_counter_stream_parent_or_clock_records_fail_closed(self):
        from tx_acceptance_evidence import collection_observation as check
        data,wire=self.trace(0)
        for old,new in ((b'packet=65535 wire=65534',b'packet=65536 wire=65535'),
            (b'event=65534',b'event=65533'),(b'parent=7 generation=19',b'parent=6 generation=19'),
            (b'source_generation=19 ticket=1',b'source_generation=7 ticket=1'),
            (b'new_packets=1 used=1',b'new_packets=2 used=1'),(b'bound_verified=0',b'bound_verified=1')):
            self.assertFalse(check(data.replace(old,new,1),7,19,2,0,wire,1440)['evidence_integrity_pass'],old)

class NativeAttemptLink(unittest.TestCase):
    @staticmethod
    def fixture():
        edges={'ws63_tx_submit_owned':['ws63_tx_attempt_clock','__wrap_osal_irq_lock','ws63_tx_attempt_clock','ws63_tx_attempt_start','ws63_tx_attempt_finish'],
            'ws63_tx_attempt_clock':['uapi_tcxo_get_us'],'ws63_tx_attempt_finish':['uapi_tcxo_get_us'],
            'ws63_tx_attempt_start':[],'ws63_service_timing_submit':['ws63_native_tx_attempt_read'],
            'service_rejection_point':['service_native_rejection_point']}
        result=''
        for i,(name,targets) in enumerate(edges.items()):
            address=0x1000+0x100*i;result+=f'{address:08x} <{name}>:\n'
            for j,target in enumerate(targets):result+=f' {address+j*4:x}: 123456ef jal ra,9000 <{target}>\n'
            result+='\n'
        return result

    def test_native_calls_bracket_irq_and_preserve_explicit_extra_clocks(self):
        from tx_acceptance_evidence import linked_native_frontier
        q=linked_native_frontier(self.fixture());self.assertTrue(all(q['checks'].values()));self.assertFalse(q['hardware_execution'])
        self.assertEqual(q['clock_sites'],[0x1000,0x1008]);self.assertFalse(q['full_acceptance'])

    def test_data_decoy_wrong_order_missing_and_duplicate_fail(self):
        from tx_acceptance_evidence import linked_native_frontier
        raw=self.fixture()
        bad=[raw.replace('jal ra,9000 <ws63_tx_attempt_clock>','.word 9000 <ws63_tx_attempt_clock>',1),
            raw.replace('<ws63_tx_attempt_finish>','<unrelated_finish>',1),
            raw.replace('jal ra,9000 <uapi_tcxo_get_us>','jal ra,9000 <another_clock>'),
            raw.replace('jal ra,9000 <ws63_native_tx_attempt_read>','jal ra,9000 <guessed_stats>'),
            raw.replace('jal ra,9000 <__wrap_osal_irq_lock>','jal ra,9000 <no_lock>'),
            raw+'00009000 <ws63_tx_attempt_start>:\n 9000: 00008067 ret\n']
        for value in bad:
            with self.assertRaises(ValueError):linked_native_frontier(value)

    def test_outlined_optional_preparation_clock_requires_the_metadata_lock_path(self):
        from tx_acceptance_evidence import linked_preparation
        code = [
            (0x10, 'jal', 'ra,9000 <ws63_tx_attempt_clock>'),
            (0x14, 'jal16', '8000 <__wrap_osal_irq_lock>'),
            (0x18, 'jal16', '8008 <__wrap_osal_irq_restore>'),
            (0x1c, 'bnei', 'a5,1,28 <submit_input+0x18>'),
            (0x20, 'jal', 'ra,9010 <ws63_tx_submit_owned>'),
            (0x24, 'popret', '{ra},16'),
            (0x28, 'jal', 'ra,9000 <ws63_tx_attempt_clock>'),
            (0x2c, 'j', '20 <submit_input+0x10>'),
        ]
        selected = {name: {'instructions': []} for name in ('submit_input', 'ws63_tx_submit_owned',
                                                           'service_native_prepare_point')}
        selected['submit_input']['instructions'] = code
        with patch('kernel_context_evidence.image_layout'), patch('kernel_context_evidence.selected_functions', return_value=selected):
            self.assertTrue(linked_preparation('', None)['checks']['selected_order'])
            code.insert(0, (0x0c, 'bnez', 'a2,20 <submit_input+0x14>'))
            with self.assertRaisesRegex(ValueError, 'selected_order'):
                linked_preparation('', None)
