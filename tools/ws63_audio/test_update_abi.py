"""Instruction-witness detector tests, not a native update implementation."""
import struct
import unittest
from audit_iob_abi import update_reference_contract, schedule_position_contract, schedule_domain_contract


def fixture():
    return [bytes.fromhex('01458280'),struct.pack('<IIIIII',0xe0000,0,0xe0001,0,0xb0003,0),
        '00000014 R_RISCV_32 evt_task_gle_iob_set_param\n',
        'c8: R_RISCV_CALL\tevt_task_gle_iob_update_sed\n',
        '18: c487945b muliadd s0,a5,s0,196\n2e: 4581 li a1,0\n74: ac2e sh a1,26(s0)\n96: b04e sh a1,36(s0)\n',
        '2c: 08e51b23 sh a4,150(a0)\n58: 0af49223 sh a5,164(s1)\n']


class UpdateAbi(unittest.TestCase):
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


if __name__=='__main__':unittest.main()
