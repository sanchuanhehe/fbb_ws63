import copy
import struct
import unittest
from native_prepare_evidence import FUNCTIONS,SUBMIT_FUNCTIONS,placement,section_bytes,runtime_compare


class PreparePlacement(unittest.TestCase):
    def layout(self,enabled=True):
        base=0xa10000 if enabled else 0x280000
        return dict(functions=[dict(name=n,address=base+i*64,size=32) for i,n in enumerate(FUNCTIONS)],
            sections=[dict(index='1',name='.text_sram' if enabled else '.plat_text_flash',
                address=base,size=4096,flags='AX')])

    def test_exact_sized_functions_region_and_permissions(self):
        for enabled in [False,True]:
            q=placement(self.layout(enabled),enabled);self.assertEqual(q['selected_function_bytes'],384)
            self.assertFalse(q['full_acceptance'])
        base=self.layout()
        for change in ['missing','duplicate','zero','section','flags','outside']:
            x=copy.deepcopy(base)
            if change=='missing':x['functions'].pop(0)
            if change=='duplicate':x['functions'].append(x['functions'][0])
            if change=='zero':x['functions'][0]['size']=0
            if change=='section':x['sections'][0]['name']='.plat_text_flash'
            if change=='flags':x['sections'][0]['flags']='A'
            if change=='outside':
                x['sections'][0]['address']=0xb00000
                for f in x['functions']:f['address']+=0xf0000
            with self.subTest(change=change),self.assertRaises(ValueError):placement(x,True)
        with self.assertRaises(ValueError):placement(base,1)
        base['functions']=base['functions'][:-2]
        self.assertEqual(placement(base,True)['optional_not_separate'],list(FUNCTIONS[-2:]))

    def test_readonly_ELF_section_extraction_checks_real_table_bounds(self):
        raw=bytearray(164);raw[:6]=b'\x7fELF\x01\x01';struct.pack_into('<I',raw,32,52)
        struct.pack_into('<HH',raw,46,40,2)
        struct.pack_into('<10I',raw,92,0,1,6,0xa10000,132,32,0,0,4,0);raw[132:]=bytes(range(32))
        sec=dict(index='1',address=0xa10000,size=32)
        self.assertEqual(section_bytes(bytes(raw),sec),bytes(range(32)))
        for bad in [bytes(raw[:100]),b'bad'+bytes(raw[3:]),bytes(raw[:150])]:
            with self.assertRaises(ValueError):section_bytes(bad,sec)
        with self.assertRaises(ValueError):section_bytes(bytes(raw),dict(sec,size=33))

    def test_submit_requires_all_selected_actual_functions_and_same_copy_section(self):
        x=self.layout()
        x['functions'] += [dict(name=n,address=0xa10400+i*64,size=32) for i,n in enumerate(SUBMIT_FUNCTIONS)]
        self.assertEqual(placement(x,True,True)['selected_function_bytes'],32*(len(FUNCTIONS)+len(SUBMIT_FUNCTIONS)))
        self.assertEqual(placement(x,True),placement(self.layout(),True)) # old result unchanged
        for name in SUBMIT_FUNCTIONS:
            bad=copy.deepcopy(x);bad['functions']=[f for f in bad['functions'] if f['name']!=name]
            with self.subTest(name=name),self.assertRaises(ValueError):placement(bad,True,True)
        for a,b in [(False,True),(True,1)]:
            with self.assertRaises(ValueError):placement(x,a,b)
        bad=copy.deepcopy(x);bad['functions'][-1]['address']=0x280000
        with self.assertRaises(ValueError):placement(bad,True,True)

    def test_paired_flag_needs_typed_v2_observer(self):
        from pcm_profile import periodic_body_capture_profile
        from test_rx_controller_clock import candidate
        b={sn:dict(candidate(n),node=n,pcm_fault_source_version=1,pcm_fault_stream_version=1,pcm_fault_live_version=1,
            pcm_body_host_history_version=1,pcm_host_stage_version=1,pcm_host_history_version=1,pcm_rx_admission_trace_version=1,
            native_event_anomaly_version=1,native_event_source_version=1,native_period_cost_version=2,native_prepare_sram_version=1)
            for sn,n in [('23121301',1),('23121305',2)]}
        periodic_body_capture_profile(b)
        for value in [True,2]:
            x=copy.deepcopy(b)
            for sn in x:x[sn]['pcm_submit_sram_version']=value
            with self.subTest(submit=value),self.assertRaises(ValueError):periodic_body_capture_profile(x)
        x=copy.deepcopy(b);x['23121301']['pcm_submit_sram_version']=1
        with self.assertRaises(ValueError):periodic_body_capture_profile(x)
        for sn in x:x[sn]['pcm_submit_sram_version']=1
        periodic_body_capture_profile(x)
        for sn in x:x[sn]['native_prepare_sram_version']=0
        with self.assertRaises(ValueError):periodic_body_capture_profile(x)
        for key,value in [('native_prepare_sram_version',0),('native_prepare_sram_version',True),
                ('native_prepare_sram_version',2),('native_period_cost_version',1)]:
            x=copy.deepcopy(b);x['23121305'][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_capture_profile(x)

    def test_submit_o2_is_typed_paired_and_keeps_existing_placement(self):
        from pcm_profile import periodic_body_profile,periodic_body_capture_profile
        from test_rx_controller_clock import candidate
        b={sn:dict(candidate(n),node=n,pcm_fault_source_version=1,pcm_fault_stream_version=1,pcm_fault_live_version=1,
            pcm_body_host_history_version=1,pcm_host_stage_version=1,pcm_host_history_version=1,pcm_rx_admission_trace_version=1,
            native_event_anomaly_version=1,native_event_source_version=1,native_period_cost_version=2,native_prepare_sram_version=1)
            for sn,n in [('23121301',1),('23121305',2)]}
        old=periodic_body_profile(b['23121301'])
        self.assertNotIn('pcm_submit_o2_version',old)
        self.assertEqual(old,periodic_body_profile(dict(b['23121301'],pcm_submit_o2_version=0)))
        for sn in b:b[sn]['pcm_submit_o2_version']=1
        periodic_body_capture_profile(b)
        self.assertEqual(periodic_body_profile(b['23121301'])['pcm_submit_o2_version'],1)
        for key,value in [('pcm_submit_o2_version',False),('pcm_submit_o2_version',True),
                          ('pcm_submit_o2_version',2),('pcm_submit_o2_version','1'),
                          ('native_prepare_sram_version',0),('pcm_submit_sram_version',1)]:
            x=copy.deepcopy(b);x['23121305'][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):periodic_body_capture_profile(x)
        x=copy.deepcopy(b);x['23121305']['pcm_submit_o2_version']=0
        with self.assertRaises(ValueError):periodic_body_capture_profile(x)

    def test_submit_o2_cannot_enter_sdk_without_its_existing_profile(self):
        import build_audio,contextlib,io,sys
        from unittest.mock import patch
        for args in (['--pcm-submit-o2'],['--pcm-submit-o2','--pcm-submit-sram']):
            with patch.object(sys,'argv',['build','bad',*args]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()

    def test_live_bytes_must_match_exact_ELF_functions(self):
        sec=dict(address=0xa10000,size=64);f=[dict(name='hot',address=0xa10010,size=16)]
        expected=bytes(range(64));self.assertTrue(runtime_compare(sec,f,expected,expected)['pass_'])
        bad=bytearray(expected);bad[20]^=1
        self.assertFalse(runtime_compare(sec,f,expected,bytes(bad))['pass_'])
        self.assertFalse(runtime_compare(sec,f,expected,expected[:-1])['pass_'])
        self.assertFalse(runtime_compare(sec,[dict(f[0],address=0xa10040)],expected,expected)['pass_'])
        bad=bytearray(expected);bad[0]^=1
        self.assertTrue(runtime_compare(sec,f,expected,bytes(bad))['pass_']) # outside selected code is not claimed

    def test_shared_event_clock_is_part_of_the_prepare_runtime_copy(self):
        layout=self.layout()
        layout['functions'].append(dict(name='event_time_locked',address=0xa10800,size=96))
        result=placement(layout,True)
        self.assertEqual(result['selected_function_bytes'],480)
        self.assertIn('event_time_locked',{row['name'] for row in result['functions']})
        layout['functions'][-1]['address']=0x280000
        with self.assertRaises(ValueError):placement(layout,True)

    def test_event_map_link_requires_fresh_checked_worker_under_one_lock(self):
        from build_audio import event_map_clock_link
        def body(names):
            return '\n'.join(f'{0x1000+4*i:x}: 000000ef jal ra,2000 <{n}>' for i,n in enumerate(names))
        wrapper=('__wrap_osal_irq_lock','event_time_locked','__wrap_osal_irq_restore')
        worker=('controller_live','uapi_tcxo_get_us','reference_locked_at','audio_radio_unproject')
        result=event_map_clock_link(body(wrapper),body(wrapper),body(worker),'')
        self.assertTrue(result['event_map_consumes_fresh_parent_time'])
        self.assertTrue(result['event_time_uses_one_exclusion'])
        self.assertFalse(result['event_map_cache_pins_pure_conversion'])
        nested=event_map_clock_link(body(wrapper),body(wrapper),body(worker+('osal_irq_lock',)),'')
        self.assertFalse(nested['event_time_uses_one_exclusion'])
        stale=event_map_clock_link(body(wrapper),body(wrapper),body(worker[1:]),'')
        self.assertFalse(stale['event_map_consumes_fresh_parent_time'])

        # The discovery-server link may discard the standalone media observer.
        # The event-map entry, its worker and converter remain independently audited.
        query=event_map_clock_link(body(wrapper),None,body(worker),'',query_server=True)
        self.assertEqual(query,result)
        media=event_map_clock_link(body(wrapper),None,body(worker),'')
        self.assertFalse(media['event_map_consumes_fresh_parent_time'])
        self.assertFalse(media['event_time_uses_one_exclusion'])
        broken=event_map_clock_link(body(wrapper),'',body(worker),'',query_server=True)
        self.assertFalse(broken['event_map_consumes_fresh_parent_time'])
        self.assertFalse(broken['event_time_uses_one_exclusion'])
        for calls,helpers,check in [(wrapper[:-1],worker,'event_time_uses_one_exclusion'),
                (wrapper,worker+('osal_irq_lock',),'event_time_uses_one_exclusion'),
                (wrapper,worker[1:],'event_map_consumes_fresh_parent_time'),
                (wrapper[:1]+wrapper[2:],worker,'event_map_consumes_fresh_parent_time')]:
            with self.subTest(calls=calls,helpers=helpers):
                self.assertFalse(event_map_clock_link(body(calls),None,body(helpers),'',query_server=True)[check])


if __name__=='__main__':unittest.main()
