"""Instruction-witness detector tests, not a native update implementation."""
import struct
import unittest
from audit_iob_abi import update_reference_contract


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


if __name__=='__main__':unittest.main()
