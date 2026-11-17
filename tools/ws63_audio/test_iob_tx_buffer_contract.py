"""Actual pinned member extraction plus counterexamples; no device access."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from audit_iob_abi import iob_tx_buffer_contract, framing_cpu_contract, framing_allocator_contract, framing_callback_veneers, FRAMING_SECTIONS
from prepare_overlay import LIB, PIN, TOOL, HOST_LIB, HOST_PIN


class IobTxBufferContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(LIB.read_bytes()).hexdigest() != PIN:
            raise RuntimeError('Controller identity changed')
        with tempfile.TemporaryDirectory(prefix='ws63-tx-contract-') as tmp:
            obj = Path(tmp)/'iob.o'
            obj.write_bytes(subprocess.check_output([
                str(TOOL/'riscv32-linux-musl-ar'), 'p', str(LIB), 'evt_task_gle_iob.c.obj']))
            cls.sections = [subprocess.check_output([
                str(TOOL/'riscv32-linux-musl-objdump'), '-dr', '-j', '.text.'+name, str(obj)
            ], text=True) for name in ('evt_task_gle_iob_fill_txpd',
                'evt_task_gle_iob_prog_hci_data', 'evt_task_gle_iob_tx_node_alloc',
                'evt_task_gle_iob_prog_tx_node')]

    def test_original_sections_are_only_software_evidence(self):
        r = iob_tx_buffer_contract(*self.sections)
        self.assertTrue(all(r['checks'].values()))
        for name in ('header_owner_proven', 'physical_fetch_mechanism_proven', 'hardware_validation'):
            self.assertIs(r[name], False)

    def test_address_length_mic_flags_and_publication_changes_fail_closed(self):
        for part, before, after in (
            (0, 'a5,4(a5)', 'a5,2(a5)'), (0, 'a5,4(s0)', 'a5,6(s0)'),
            (0, 's2,4(s1)', 's2,6(s1)'), (0, 's2,s2,4', 's2,s2,2'),
            (0, 's2,s2,2047', 's2,s2,1023'), (0, 'a5,8(s1)', 'a5,12(s1)'),
            (0, 'a5,168(s4)', 'a5,164(s4)'),
            (1, 'a2,22(s1)', 'a2,24(s1)'), (1, 'a5,28(s1)', 'a5,24(s1)'),
            (1, 'a5,a5,6', 'a5,a5,2'), (2, 's2,4(a5)', 's2,6(a5)'),
            (3, 'R_RISCV_CALL\tevt_task_gle_iob_fill_txpd', 'R_RISCV_CALL\twrong_constructor')):
            with self.subTest(part=part, before=before):
                rows = self.sections.copy()
                self.assertIn(before, rows[part])
                rows[part] = rows[part].replace(before, after, 1)
                with self.assertRaises(ValueError):iob_tx_buffer_contract(*rows)

    def test_an_extra_payload_writer_or_call_cannot_silently_pass(self):
        for extra in ('\n b6: 00051023 sb zero,0(a0)\n',
                      '\n b6: R_RISCV_CALL invented_header_writer\n'):
            rows = self.sections.copy();rows[0] += extra
            with self.assertRaises(ValueError):iob_tx_buffer_contract(*rows)

    def test_sections_cannot_be_swapped_or_missing(self):
        for index in range(4):
            rows = self.sections.copy();rows[index] = ''
            with self.subTest(index=index), self.assertRaises(ValueError):iob_tx_buffer_contract(*rows)


class FramingCpuContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for lib,pin in ((LIB,PIN),(HOST_LIB,HOST_PIN)):
            if hashlib.sha256(lib.read_bytes()).hexdigest()!=pin:raise RuntimeError('library identity changed')
        cls.parts={}
        with tempfile.TemporaryDirectory(prefix='ws63-framing-contract-') as tmp:
            objects={}
            for key,(host,name,fn) in FRAMING_SECTIONS.items():
                identity=(host,name)
                if identity not in objects:
                    obj=Path(tmp)/(('h-' if host else 'c-')+name)
                    obj.write_bytes(subprocess.check_output([str(TOOL/'riscv32-linux-musl-ar'),
                        'p',str(HOST_LIB if host else LIB),name]));objects[identity]=obj
                cls.parts[key]=subprocess.check_output([str(TOOL/'riscv32-linux-musl-objdump'),
                    '-dr','--section=.text.'+fn,str(objects[identity])],text=True)

    def test_real_software_boundaries_keep_silicon_and_identity_unproved(self):
        q=framing_cpu_contract(self.parts);self.assertTrue(all(q['checks'].values()))
        self.assertEqual(len(q['unresolved']),4)
        for name in ('header_owner_proven','standard_sdu_identity_proven','full_acceptance'):
            self.assertIs(q[name],False)
        # A function named ISO allocator really allocates. Neither an API
        # name nor absence of a parser in this section proves full ISO.
        self.assertTrue(q['checks']['iso_allocator_delegates_length_to_malloc'])
        self.assertFalse(q['tx']['header_owner_proven'])

    def test_length_mic_free_hci_and_callback_witness_changes_fail(self):
        for key,old,new in (
            ('rx_content','a0,a1,255','a0,a1,127'),
            ('rx_content','R_RISCV_CALL\tem_free_gle_rx_desc','R_RISCV_CALL\tother_free'),
            ('rx_iob','a5,265(a0)','a5,264(a0)'),
            ('rx_iob','R_RISCV_CALL\tevt_task_gle_iob_send_mic_failure_terminate','R_RISCV_CALL\tunproved_framing'),
            ('rx_length','s0,26(a1)','s0,24(a1)'),('rx_length','s0,s0,0x5','s0,s0,0x3'),
            ('rx_length','s0,s0,-4','s0,s0,-2'),
            ('iso_alloc','a0,a1','a0,zero'),
            ('iso_alloc','R_RISCV_CALL\tdts_malloc','R_RISCV_CALL\tinvented_header'),
            ('host_sync','a4,164','a4,163'),
            ('host_sync','R_RISCV_48_LLUI\tgle_hci_internal_data_send','R_RISCV_48_LLUI\tother_callback'),
            ('host_data','R_RISCV_CALL\tgle_hci_acl_data_send2tl','R_RISCV_CALL\tunknown_iso_path'),
            ('host_packet','a1,45','a1,46'),
            ('host_packet','s6,2(a0)','s6,4(a0)'),
            ('host_packet','R_RISCV_CALL\tgle_tx_acb_num_sub','R_RISCV_CALL\tunknown_iso_credit'),
            ('rx_forward','a2,a0,20','a2,a0,22'),('rx_forward','jr\ta5','jr\ta4')):
            with self.subTest(key=key,old=old):
                q=self.parts.copy();self.assertIn(old,q[key]);q[key]=q[key].replace(old,new,1)
                with self.assertRaises(ValueError):framing_cpu_contract(q)

    def test_hci_icb_stub_is_not_a_working_alternate_iso_sender(self):
        q=framing_cpu_contract(self.parts)
        self.assertEqual(q['version'],3)
        for key in ('hci_icb_input_copies_then_calls_selected_stub',
                    'hci_icb_allocator_is_malloc_not_em_node','hci_icb_selected_consumer_is_noop',
                    'acb_rx_software_reads_segment_and_subtracts_two',
                    'iob_create_zeroes368_before_init_and_scheduler',
                    'iob_init_copies_raw_phy_and_counter_inputs',
                    'iob_init_sed_zeroes196_then_delegates',
                    'iob_update_raw_e60_e61_reaches_sed168_and154'):
            self.assertTrue(q['checks'][key])
        self.assertIn('NOT air RX',q['hci_input_scope'])
        self.assertIn('not a transitive alias proof',q['initialization_scope'])
        self.assertIn('do not infer IOB hardware',q['acb_comparison_scope'])
        self.assertFalse(q['header_owner_proven'])

    def test_host_type164_reaches_stub_not_a_hidden_sdu_parser(self):
        q=framing_cpu_contract(self.parts)
        self.assertTrue(q['checks']['host_type164_queues_selected_icb_consumer'])
        self.assertTrue(q['checks']['selected_host_icb_rx_is_noop_not_sdu_parser'])
        self.assertIn('entire body is ret',q['host_rx_scope'])
        for key,old,new in (('host_rx_dispatch','a5,164','a5,163'),
            ('host_rx_dispatch','s0,a5,100','s0,a5,e4'),
            ('host_rx_dispatch','hci_tl_gle_recv_icb_data_proc','hci_tl_gle_recv_acb_data_proc'),
            ('host_rx_dispatch','fsm_event_func_external','fsm_event_func_internal'),
            ('host_icb_rx','ret','jr\ta5')):
            bad=dict(self.parts);bad[key]=bad[key].replace(old,new)
            with self.subTest(key=key,old=old),self.assertRaises(ValueError):framing_cpu_contract(bad)

    def test_raw_mode_producers_hci_input_and_acb_header_counterexamples(self):
        for key,old,new in (
            ('icb_input','a1,2(s0)','a1,4(s0)'),
            ('icb_input','a2,4(s0)','a2,6(s0)'),
            ('icb_input','R_RISCV_CALL\thci_gle_icb_received','R_RISCV_CALL\tinvented_sender'),
            ('icb_alloc','a0,a1','a0,zero'),
            ('icb_alloc','R_RISCV_CALL\tdts_malloc','R_RISCV_CALL\tem_node_alloc'),
            ('icb_consumer','ret','nop'),
            ('iob_create','a3,368','a3,264'),
            ('iob_create','R_RISCV_CALL\tevt_task_gle_iob_init','R_RISCV_CALL\tunknown_mode'),
            ('iob_init','a5,62(a1)','a5,64(a1)'),
            ('iob_init','a5,60(a0)','a5,264(a0)'),
            ('iob_init','a5,353(s0)','a5,351(s0)'),
            ('iob_init_sed','a3,196','a3,192'),
            ('iob_init_sed','R_RISCV_CALL\tevt_task_gle_iob_update_sed','R_RISCV_CALL\tunknown_framing'),
            ('iob_update_sed','a5,60(s1)','a5,264(s1)'),
            ('iob_update_sed','a5,a5,a4,sll,10','a5,a5,a4,sll,8'),
            ('iob_update_sed','a5,168(s0)','a5,164(s0)'),
            ('acb_rx_content','s5,s5,-2','s5,s5,-3'),
            ('acb_rx_content','lbu\ta5,0(a0)','lbu\ta5,2(a0)'),
            ('acb_rx_content','a5,a5,0x1','a5,a5,0x3')):
            q=self.parts.copy();self.assertIn(old,q[key]);q[key]=q[key].replace(old,new,1)
            with self.subTest(key=key,old=old),self.assertRaises(ValueError):framing_cpu_contract(q)

    def test_added_writer_callee_or_missing_part_cannot_silently_pass(self):
        for key in self.parts:
            q=self.parts.copy();del q[key]
            with self.subTest(missing=key),self.assertRaises(ValueError):framing_cpu_contract(q)
        for key in ('rx_content','rx_length','iso_alloc','host_sync','host_data','rx_forward'):
            for text in ('\n f0: 00051023 sb zero,0(a0)\n','\n f0: R_RISCV_CALL invented_header_writer\n'):
                q=self.parts.copy();q[key]+=text
                with self.subTest(key=key,text=text),self.assertRaises(ValueError):framing_cpu_contract(q)

    def test_linked_allocator_veneer_and_ram_metadata_are_versioned(self):
        fs={}
        for i,n in enumerate(('hw_em_get_gle_tx_buff_free_list','dts_disable_int','dts_enable_int')):
            address=0x320000+i*0x100
            fs[n]=dict(address=address,instructions=[])
            fs['__wrap_'+n]=dict(instructions=[(0x14cc00+i*8,'j16',format(address,'x')+' <'+n+'>')])
        fs['hw_em_get_gle_tx_buff_free_list']['instructions']=[(1,'l.li','a0,0xa45d4c'),(2,'addi','a0,a0,76'),(3,'ret','')]
        fs['dts_disable_int']['instructions']=[(1,'l.li','a4,0x183918'),(2,'sw','a5,0(a4)'),(3,'l.li','a3,0x18391c'),(4,'sh','a5,0(a3)')]
        fs['dts_enable_int']['instructions']=[(1,'l.li','a4,0x18391c'),(2,'sh','a5,0(a4)'),(3,'l.li','a5,0x183918')]
        q=framing_allocator_contract(fs);self.assertTrue(all(q['checks'].values()))
        self.assertFalse(q['header_owner_proven']);self.assertEqual(q['metadata_list'],0xa45d98)
        import copy
        for key,where,op,arg in (('hw_em_get_gle_tx_buff_free_list',1,'addi','a0,a0,80'),
            ('__wrap_dts_enable_int',0,'j16','320100 <dts_disable_int>'),
            ('dts_disable_int',1,'sw','a5,4(a4)')):
            bad=copy.deepcopy(fs);row=bad[key]['instructions'][where];bad[key]['instructions'][where]=(row[0],op,arg)
            with self.subTest(key=key),self.assertRaises(ValueError):framing_allocator_contract(bad)

    def test_zero_sized_veneer_requires_fixed_symbol_section_and_one_jump(self):
        import copy
        names=('__wrap_hw_em_get_gle_tx_buff_free_list','__wrap_dts_disable_int','__wrap_dts_enable_int')
        addresses=(0x14cce0,0x14caf0,0x14caf8)
        symbols='\n'.join(f'1: {a:08x} 0 FUNC GLOBAL DEFAULT 8 {n}' for a,n in zip(addresses,names))
        sect=[dict(index='8',name='.rom_ram_cb_text',flags='AX',address=0x14c000,size=0x2000)]
        asm='\n'.join(f' {a:x}: 1230006f j 320000 <target>\n {a+4:x}: ffff .2byte 0xffff' for a in addresses)
        q=framing_callback_veneers(symbols,sect,asm)
        self.assertTrue(all(v['size']==4 and v['declared_size']==0 and len(v['instructions'])==1 for v in q.values()))
        for sym,ss,code in ((symbols.replace(' 0 FUNC',' 8 FUNC',1),sect,asm),
            (symbols,sect,asm.replace('1230006f j','ffff .2byte',1)),
            (symbols+'\n'+symbols.splitlines()[0],sect,asm),
            (symbols,[dict(sect[0],flags='WA')],asm),
            (symbols.replace('0014cce0','0014cce4',1),sect,asm)):
            with self.assertRaises(ValueError):framing_callback_veneers(sym,ss,code)

    def test_cli_requires_only_saved_rom_before_creating_artifacts(self):
        import contextlib,io
        from unittest.mock import patch
        import audit_iob_abi as tool
        for extra in ([],['--rom','/missing','--clock-only'],['--rom','/missing','--high-rate']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(tool,'ROOT',Path(tmp)), \
                 patch('sys.argv',['audit_iob_abi','unused','--framing-only']+extra),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:tool.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])


if __name__ == '__main__':unittest.main()
