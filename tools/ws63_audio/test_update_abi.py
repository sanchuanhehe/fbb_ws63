"""Instruction-witness detector tests, not a native update implementation."""
import struct
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid
from audit_iob_abi import update_reference_contract, schedule_position_contract, schedule_domain_contract, schedule_future_contract,event_retirement_contract,acquisition_timing_contract,schedule_geometry_contract
from build_audio import schedule_end_link,channel_resource_link,native_event_fence_link
from rx_event_evidence import linked_rx_events


def fixture():
    return [bytes.fromhex('01458280'),struct.pack('<IIIIII',0xe0000,0,0xe0001,0,0xb0003,0),
        '00000014 R_RISCV_32 evt_task_gle_iob_set_param\n',
        'c8: R_RISCV_CALL\tevt_task_gle_iob_update_sed\n',
        '18: c487945b muliadd s0,a5,s0,196\n2e: 4581 li a1,0\n74: ac2e sh a1,26(s0)\n96: b04e sh a1,36(s0)\n',
        '2c: 08e51b23 sh a4,150(a0)\n58: 0af49223 sh a5,164(s1)\n']


class UpdateAbi(unittest.TestCase):
    @staticmethod
    def geometry_fixture():
        def rows(values):return '\n'.join(f'{a:x}: 00000013 {op} {arg}' for a,op,arg in values)
        task=rows([(i*4,'jal','ra,100 <'+name+'>') for i,name in enumerate(
            ('list_locate','es_check_param','es_update_elt_by_param','es_dur_compute'))])
        update=rows([(a,op,arg) for a,op,arg in (
            (0x139de0,'lw','a3,8(s1)'),(0x139de2,'lw','a5,8(s0)'),(0x139dea,'sw','a5,4(a3)'),
            (0x139dec,'lw','a4,12(s0)'),(0x139dee,'sw','a4,8(a3)'),
            (0x139df0,'lw','a5,16(s0)'),(0x139df2,'sw','a5,12(a3)'),
            (0x139df4,'lw','a2,20(s0)'),(0x139df6,'sw','a2,16(a3)'))])
        check=rows([(0x139cec,'lw','a5,12(a0)'),(0x139cf0,'lw','a0,16(a0)'),(0x139cf2,'snez','a0,a0')])
        wrapper=rows([(0,'jal','ra,100 <evt_sched_update_task>'),(4,'li','a0,-1')])
        return [task,update,check,wrapper]

    def test_full_geometry_native_witness_is_separate_from_future_tuple(self):
        self.assertTrue(all(schedule_geometry_contract(*self.geometry_fixture()).values()))

    def test_geometry_field_call_or_data_substitution_rejected(self):
        for index,before,after in ((0,'es_dur_compute','different'),(0,'es_check_param','different'),
            (0,'jal ra,100 <es_dur_compute>','.word ra,100 <es_dur_compute>'),
            (1,'a4,8(a3)','a4,4(a3)'),(1,'lw a5,16(s0)','.word a5,16(s0)'),
            (2,'12(a0)','8(a0)'),(3,'a0,-1','a0,0')):
            values=self.geometry_fixture();values[index]=values[index].replace(before,after)
            with self.assertRaises(ValueError):schedule_geometry_contract(*values)

    def test_exact_pinned_witnesses(self):
        self.assertTrue(all(update_reference_contract(*fixture()).values()))

    def test_nonstub_wrong_table_or_relocation_rejected(self):
        for index,value in ((0,bytes.fromhex('05458280')),(1,b''),(1,struct.pack('<IIIIII',0xe0000,0,0xe0001,0,0xb0004,0)),
                (2,'00000014 R_RISCV_32 different\n'),(2,'00000010 R_RISCV_32 evt_task_gle_iob_set_param\n')):
            args=fixture();args[index]=value
            with self.assertRaises(ValueError):update_reference_contract(*args)

    def test_writers_and_actual_initializer_edge_required(self):
        for index,old,new in ((3,'R_RISCV_CALL','not_call'),(4,'196','192'),(4,'li a1,0','li a1,1'),
                (4,'26(s0)','24(s0)'),(4,'36(s0)','38(s0)'),(5,'150(a0)','148(a0)'),(5,'164(s1)','166(s1)')):
            args=fixture();args[index]=args[index].replace(old,new)
            with self.assertRaises(ValueError):update_reference_contract(*args)


class ScheduleSourceAbi(unittest.TestCase):
    @staticmethod
    def fixture():
        return ['68: 4605 li a2,1\n6a: 02c408a3 sb a2,49(s0)\n',
            '139d78: 4681 li a3,0\n139d8c: 00d91c23 sh a3,24(s2)\n',
            '139efa: 2d9e lhu a5,24(a1)\n139efc: a51e sh a5,8(a0)\n139ef2: 2dbe lhu a5,26(a1)\n139ef4: a53e sh a5,10(a0)\n',
            '10: 00895703 lhu a4,8(s2)\n2c: 08e51b23 sh a4,150(a0)\n',
            '36: 241e lhu a5,8(s0)\n3c: 08f49b23 sh a5,150(s1)\n54: 0314c703 lbu a4,49(s1)\n5c: 0af49223 sh a5,164(s1)\n',
            '32643e: 979fd0ef jal ra,323db6 <evt_sched_insert_task>\n',
            '323dfa: 70315f7b jal16 139cfc <es_init_elt_by_param>\n']

    def test_complete_pinned_counter_chain(self):
        self.assertTrue(all(schedule_position_contract(*self.fixture()).values()))

    def test_no_timestamp_or_data_substitute(self):
        for i,old,new in ((0,'li a2,1','li a2,2'),(0,'49(s0)','48(s0)'),
                (1,'li a3,0','li a3,1'),(1,'24(s2)','26(s2)'),
                (2,'24(a1)','26(a1)'),(2,'8(a0)','10(a0)'),(2,'26(a1)','24(a1)'),
                (3,'150(a0)','148(a0)'),(4,'150(s1)','148(s1)'),(4,'164(s1)','162(s1)'),
                (5,'jal ra,','word ra,'),(6,'jal16','word'),(6,'139cfc','139dd4')):
            args=self.fixture();args[i]=args[i].replace(old,new)
            with self.subTest(i=i,new=new),self.assertRaises(ValueError):schedule_position_contract(*args)

    def test_actual_ee_clock_branch_not_es_type(self):
        args=['1e: 207c lbu a5,6(s0)\n26: 02f10423 sb a5,40(sp)\n42: 07d00593 li a1,125\n',
            '139d44: 625120ef jal ra,0x14cb68\n139d6e: 021517bb bnei a0,2,0x139dcc\n139d72: 56fd li a3,-1\n139d74: 8289 srli a3,a3,0x2\n',
            '322934: 8119 srli a0,a0,0x6\n322936: 8082 ret\n',
            '14cb68: dcdd50fb j16 322934 <es_get_ee_type>\n',
            '26df4c: 00694783 lbu a5,6(s2)\n26df50: 08300713 li a4,131\n26df54: 00e79c63 bne a5,a4,26e000 <matches+0xa0>\n']
        self.assertTrue(all(schedule_domain_contract(*args).values()))
        for i,old,new in ((0,'125','625'),(1,'0x14cb68','0x14cb70'),(1,'0x2','0x5'),
                (2,'0x6','0x7'),(3,'es_get_ee_type','es_get_es_type'),(4,'131','132')):
            changed=list(args);changed[i]=changed[i].replace(old,new)
            with self.subTest(new=new),self.assertRaises(ValueError):schedule_domain_contract(*changed)


class AcquisitionTimingAbi(unittest.TestCase):
    @staticmethod
    def fixture():
        def emit(rows):return '\n'.join(f'{a:x}: 00000013 {op} {arg}' for a,op,arg in rows)+'\n'
        def call(address,target):return emit([(address,'auipc','ra,0x0'),(address+4,'jalr','ra')])+f'{address:x}: R_RISCV_CALL {target}\n'
        return [emit([(0x60,'lhu','a5,16(a1)'),(0x62,'li','a4,125'),(0x68,'andi','a5,a5,1023'),
            (0x6c,'sub','a4,a4,a5'),(0x6e,'slli','s1,a4,0x10'),(0x72,'srli','s1,s1,0x10'),(0x9c,'sh','s1,142(s0)'),
            (0x74,'lbu','s3,49(a0)'),(0x8a,'lhu','a3,148(s0)'),(0x94,'add','a5,a3,s3'),(0x98,'div','a5,a5,s3'),
            (0xa8,'addi','a5,a5,1'),(0xaa,'mul','a5,a5,s3'),(0xba,'sh','a5,140(s0)')])+call(0xd6,'evt_sched_update_acl_param_with_instant'),
            emit([(0x38,'lbu','a5,118(a0)'),(0x5c,'l.li','a5,0x3b7f')])+call(0x40,'evt_task_gle_iob_connection_established'),
            emit([(0x18,'lhu','a5,8(s1)'),(0x1c,'sh','a5,148(a0)')])+call(0x64,'evt_task_gle_iob_recv_data_isr'),
            emit([(0x2a,'lhu','a5,8(s1)'),(0x2e,'sh','a5,148(a0)')])+call(0x34,'evt_task_gle_iob_recv_data_isr')]

    def test_exact_original_representation_and_event_source(self):
        self.assertTrue(all(acquisition_timing_contract(*self.fixture()).values()))

    def test_wrong_units_fields_or_missing_real_call_fails(self):
        for i,a,b in ((0,'a4,125','a4,625'),(0,'a5,16(a1)','a5,18(a1)'),(0,'a5,a5,1023','a5,a5,127'),
                      (0,'s1,142(s0)','s1,140(s0)'),(0,'a3,148(s0)','a3,150(s0)'),(0,'s3,49(a0)','s3,48(a0)'),
                      (0,'evt_sched_update_acl_param_with_instant','unused'),(1,'a5,118(a0)','a5,119(a0)'),
                      (1,'0x3b7f','0x8000'),(2,'a5,148(a0)','a5,150(a0)'),(3,'a5,8(s1)','a5,10(s1)'),
                      (3,'auipc','word')):
            args=self.fixture();args[i]=args[i].replace(a,b)
            with self.subTest(i=i,b=b),self.assertRaises(ValueError):acquisition_timing_contract(*args)

    def test_relocation_or_data_alone_is_not_instruction_evidence(self):
        for i in range(4):
            args=self.fixture();args[i]=args[i].replace('00000013','notbytes')
            with self.subTest(i=i),self.assertRaises(ValueError):acquisition_timing_contract(*args)


class FutureScheduleAbi(unittest.TestCase):
    @staticmethod
    def fixture():
        def body(*ops):return '\n'.join(f'{i*4:x}: 00000013 {op}' for i,op in enumerate(ops))+'\n'
        return [body('lw s4,0(a0)','lhu s5,14(a0)','lw s2,4(a0)','lw s1,8(a0)','lhu s3,12(a0)',
            'addi a0,a0,1896 # 182768 <g_es_env+0x20>','l.li a1,0x139c36','jal ra,13492a <list_locate>',
            'lhu a4,24(s0)','sub a3,a4,s5','uxth a3','bgeu a2,a3,14e254 <evt_sched_update_acl_param_with_instant+0x5a>',
            'lw a5,8(s0)','li a4,1','sb a4,70(a5)','sh s5,56(a5)','sw s2,60(a5)','sw s1,64(a5)','sh s3,68(a5)'),
            body('lw a5,8(a0)','lhu a4,24(a0)','add a4,a4,a3','sh a4,24(a0)','lbu a3,26(a5)',
            'bnez a3,14e874 <es_calc_next_sn_and_timestamp+0x82>','lbu a3,70(a5)','lhu a3,56(a5)',
            'beq a3,a4,14e83a <es_calc_next_sn_and_timestamp+0x48>','lw a4,64(a5)','sb zero,70(a5)',
            'sw a4,12(a0)','lhu a4,68(a5)','sh a4,26(a0)','lw a4,60(a5)','sw a4,4(a5)'),
            body('mv s2,a0','sw s2,4(a0)'),
            body('lw a5,4(a0)','lw a4,0(a1)','lw a5,0(a5)','seqz a0,a0'),
            body('lw s0,8(s2)','sb zero,70(s0)','sb a5,25(s0)','sb a0,26(s0)','sb a0,27(s0)','sb a5,29(s0)'),
            body('lbu a0,83(a0)','lbu a0,103(a0)')]

    def test_native_future_tuple_and_early_consumption(self):
        self.assertTrue(all(schedule_future_contract(*self.fixture()).values()))

    def test_field_domain_and_branch_counterexamples(self):
        for i,old,new in ((0,'14(a0)','12(a0)'),(0,'0x20','0x2c'),(0,'139c36','139c62'),
                (0,'+0x5a','+0x6a'),(0,'70(a5)','69(a5)'),(0,'56(a5)','54(a5)'),
                (0,'60(a5)','64(a5)'),(0,'68(a5)','66(a5)'),(1,'24(a0)','26(a0)'),
                (1,'26(a5)','27(a5)'),(1,'+0x48','+0x64'),(1,'zero,70','zero,69'),
                (1,'12(a0)','16(a0)'),(1,'4(a5)','8(a5)'),(2,'4(a0)','8(a0)'),
                (3,'0(a5)','4(a5)'),(4,'70(s0)','68(s0)'),(5,'103(a0)','70(a0)')):
            a=self.fixture();a[i]=a[i].replace(old,new)
            with self.subTest(i=i,new=new),self.assertRaises(ValueError):schedule_future_contract(*a)

    def test_symbols_and_data_do_not_replace_instructions(self):
        a=self.fixture();a[0]=a[0].replace('00000013 jal ra,13492a <list_locate>','list_locate: data jal ra,13492a <list_locate>')
        with self.assertRaises(ValueError):schedule_future_contract(*a)

    def test_future_mode_rejects_mixed_missing_or_wrong_rom_without_output(self):
        root=Path(__file__).resolve().parents[2]
        with tempfile.NamedTemporaryFile() as bad:
            bad.write(b'not the pinned ROM');bad.flush()
            for flags in (['--schedule-future-only'],
                    ['--schedule-future-only','--schedule-position-only','--rom',bad.name,'--layout-elf',bad.name],
                    ['--schedule-future-only','--rom',bad.name,'--layout-elf',bad.name]):
                name='test-schedule-future-'+uuid.uuid4().hex
                p=subprocess.run([sys.executable,str(root/'tools/ws63_audio/audit_iob_abi.py'),name,*flags],capture_output=True,text=True)
                self.assertNotEqual(p.returncode,0,p.stdout+p.stderr)
                self.assertFalse((root/'artifacts/ws63-audio'/name).exists())


class ScheduleEndLink(unittest.TestCase):
    @staticmethod
    def fixture():
        rows=[]
        for address,name,targets in ((0x100,'evt_task_gle_iob_task_end',('evt_task_gle_iob_end_process',)),
                (0x200,'evt_task_gle_iob_ending_event_abnormal',('evt_task_gle_iob_end_process',)),
                (0x300,'evt_task_gle_iob_ending_event_int',('evt_task_gle_iob_end_process',)),
                (0x400,'evt_task_gle_iob_end_process',('native_evt_task_gle_iob_end_process',)),
                (0x500,'native_evt_task_gle_iob_end_process',('__wrap_evt_task_comm_task_end',)),
                (0x600,'__wrap_evt_task_comm_task_end',('evt_task_comm_task_end',)),
                (0x700,'evt_task_comm_task_end',('evt_sched_delete_task',)),
                (0x800,'evt_task_gle_iob_connection_established',('ws63_native_iob_schedule_acquire_gate',
                    'native_evt_task_gle_iob_connection_established','ws63_native_iob_sync_acquired'))):
            rows.append(f'{address:08x} <{name}>:\n')
            for i,target in enumerate(targets):rows.append(f' {address+4*i:x}: 00000013 '+('j' if address==0x600 else 'jal ra,')+f' 1000 <{target}>\n')
            rows.append('\n')
        return ''.join(rows)

    def test_real_end_and_owned_acquisition_edges(self):
        self.assertTrue(all(schedule_end_link(self.fixture())['checks'].values()))
        x=self.fixture().replace('00000013 j 1000 <evt_task_comm_task_end>','00000013 j 1000 <evt_task_comm_task_end>\n 604: 00000013 ret')
        with self.assertRaises(ValueError):schedule_end_link(x)

    def test_missing_data_recursion_or_wrong_order_is_not_retirement(self):
        for old,new in (('00000013 jal ra, 1000 <evt_task_gle_iob_end_process>','00000013 .word 1000 <evt_task_gle_iob_end_process>'),
                ('<evt_sched_delete_task>','<different>'),('1000 <native_evt_task_gle_iob_end_process>','1000 <evt_task_gle_iob_end_process>'),
                ('<ws63_native_iob_schedule_acquire_gate>','<different>'),('<native_evt_task_gle_iob_connection_established>','<different>')):
            with self.subTest(new=new),self.assertRaises(ValueError):schedule_end_link(self.fixture().replace(old,new))


class ChannelResourceLink(unittest.TestCase):
    def test_actual_plaintext_work_or_inlined_poll_edge(self):
        for name in ('ws63_native_channel_work','ws63_native_channel_work.constprop.0','ws63_native_channel_poll'):
            x=f'00000100 <{name}>:\n 100: 12345678 jal ra,200 <ws63_native_iob_reap_configured>\n'
            self.assertTrue(channel_resource_link(x)['pass_'])

    def test_missing_data_or_unrelated_edge_is_not_resource_fence(self):
        for text in ('',
                '00000100 <ws63_native_channel_work>:\n 100: 12345678 .word 200 <ws63_native_iob_reap_configured>\n',
                '00000100 <unrelated>:\n 100: 12345678 jal ra,200 <ws63_native_iob_reap_configured>\n'):
            with self.assertRaises(ValueError):channel_resource_link(text)


class NativeEventFenceLink(unittest.TestCase):
    @staticmethod
    def fixture(observed=False):
        rows=[];dispatch=[]
        for i,suffix in enumerate(('evt_cbk','late_cbk','sket_cbk')):
            address=0x100+i*0x100;hook='evt_task_gle_iob_'+suffix
            rows.append(f'{address:08x} <{hook}>:\n')
            for j,target in enumerate(('ws63_native_iob_event_enter','native_'+hook,'ws63_native_iob_event_leave')):
                rows.append(f' {address+4*j:x}: 00000013 jal ra,1000 <{target}>\n')
            rows.append(f'\n{address+0x40:08x} <native_{hook}>:\n {address+0x40:x}: 8082 ret\n\n')
            dispatch.append(f' {0x800+4*i:x}: 00000013 j 1000 <{hook}>\n')
        rows.append('00000800 <'+('native_' if observed else '')+'evt_task_gle_iob_isr_cbk>:\n'+''.join(dispatch))
        return ''.join(rows)

    def test_all_callbacks_forward_in_order(self):
        for selected in (False,True):self.assertTrue(all(native_event_fence_link(self.fixture(selected),selected)['checks'].values()))

    def test_shared_end_alias_needs_full_fence_proof_without_rx_sampling(self):
        symbols='00000140 T native_evt_task_gle_iob_evt_cbk\n'
        self.assertFalse(linked_rx_events(self.fixture(),symbols,'',False)['enabled'])
        with self.assertRaises(ValueError):linked_rx_events('',symbols,'',False)
        with self.assertRaises(ValueError):linked_rx_events(self.fixture(),symbols+'00000400 T native_evt_task_gle_iob_rx_cbk\n','',False)

    def test_missing_duplicate_data_or_misordered_edge_rejected(self):
        raw=self.fixture()
        for x in (raw.replace('native_evt_task_gle_iob_evt_cbk>','different>'),
                  raw.replace('1000 <ws63_native_iob_event_enter>','1000 <ws63_native_iob_event_leave>'),
                  raw.replace('00000013 jal ra,1000 <ws63_native_iob_event_enter>','00000013 .word 1000 <ws63_native_iob_event_enter>'),
                  raw.replace('8082 ret','00000013 j 1000 <evt_task_gle_iob_evt_cbk>')):
            with self.assertRaises(ValueError):native_event_fence_link(x)


class EventRetirementABI(unittest.TestCase):
    @staticmethod
    def fixture():
        def body(operations):return '\n'.join(f' {i*4:x}: 00000013 {op}' for i,op in enumerate(operations))
        start=body(('lbu a5,7(s0)','add a5,a5,a4','sb a5,7(s0)'))
        def end(source):return body((f'lbu a5,7({source})','mv s0,a0','addi a5,a5,-1',f'sb a5,7({source})','sh a5,148(a0)'))
        program=body(('lw a1,4(s0)','lw a5,8(a1)','jalr a5'))
        return [start,end('s0'),end('a0'),end('a0'),body(('sh a5,164(s1)',)),program]

    def test_exact_task_reference_witnesses(self):
        self.assertTrue(all(event_retirement_contract(*self.fixture()).values()))

    def test_wrong_register_field_or_data_not_proof(self):
        for index,old,new in ((2,'7(a0)','7(s0)'),(3,'mv s0,a0','mv s0,a1'),(1,'148(a0)','150(a0)'),
                              (0,'sb a5,7(s0)','.word a5,7(s0)'),(5,'4(s0)','8(s0)')):
            x=self.fixture();x[index]=x[index].replace(old,new)
            with self.assertRaises(ValueError):event_retirement_contract(*x)




class SharedCopyAbi(unittest.TestCase):
    @staticmethod
    def fixture():
        def rows(data):return '\n'.join(f'{a:x}: 00000013 {op} {arg}' for a,op,arg in data)
        copy=rows([(4,'li','a0,32'),(0x14,'li','a3,28'),(0x16,'addi','a2,s1,4'),
                   (0x1a,'mv','a1,a3'),(0x1c,'addi','a0,a0,4'),(0x26,'sw','zero,0(s0)')])
        copy+='\n8: R_RISCV_CALL dts_malloc\n1e: R_RISCV_CALL memcpy_s\n'
        insert='18: R_RISCV_CALL es_create_elt_and_cpy_without_hdr\n3a: R_RISCV_CALL es_elt_insert\n48: R_RISCV_CALL es_calc_next_sn_and_timestamp\n'
        destroy=''.join('0: R_RISCV_HI20\tg_es_env+'+v+'\n' for v in ('0x2c','0x38','0x44'))+'es_elt_cmp_task_id\n'
        cancel=rows([(0x139f10,'addi','a0,a0,1932'),(0x139f16,'jal','ra,0x13486a')])
        return [copy,insert,destroy,cancel]

    def test_actual_copy_pointer_and_insert_order_witness(self):
        from audit_iob_abi import schedule_copy_reference_contract
        self.assertTrue(all(schedule_copy_reference_contract(*self.fixture()).values()))

    def test_wrong_extent_field_queue_or_data_substitution_rejected(self):
        from audit_iob_abi import schedule_copy_reference_contract
        for i,old,new in ((0,'a0,32','a0,72'),(0,'a3,28','a3,24'),(0,'a2,s1,4','a2,s1,8'),
            (0,'sw zero,0(s0)','.word zero,0(s0)'),(0,'memcpy_s','other'),
            (1,'18: R_RISCV_CALL','48: R_RISCV_CALL'),(1,'es_elt_insert','other'),
            (2,'+0x38','+0x50'),(2,'es_elt_cmp_task_id','other'),(3,'1932','1920'),(3,'jal','word')):
            values=self.fixture();values[i]=values[i].replace(old,new)
            with self.assertRaises(ValueError):schedule_copy_reference_contract(*values)

if __name__=='__main__':unittest.main()
