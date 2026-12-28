"""Synthetic byte positions only. No target or session state."""
import unittest
from bmic_input import placed, prepare


class PublicPositions(unittest.TestCase):
    @staticmethod
    def args():
        ops={}
        pc=0x54ade
        for dest,base,n in ((16,38,16),(8,54,8)):
            for i in range(0,n,2):
                ops[pc]=('lh',['a1',f'{base+i}(a0)'])
                ops[pc+2]=('sh',['a1',f'{dest+i}(sp)'])
                pc+=8
        ops[0x54b88]=('addi',['a2','sp','16'])
        ops[0x54b94]=('addi',['a2','sp','8'])
        return ops

    def test_stores(self):
        ops=self.args()
        expect=list(range(16)),list(range(8))
        self.assertEqual(prepare(ops),expect)
        ops[0x54ae0]=('sb',['a1','16(sp)'])
        ops[0x54ae2]=('srli',['a4','a1','8'])
        ops[0x54ae4]=('sb',['a4','17(sp)'])
        self.assertEqual(prepare(ops),expect)
        ops[0x54ae2]=('srli',['a4','a1','7'])
        with self.assertRaises(ValueError):
            prepare(ops)

    def test_incomplete_and_duplicate(self):
        for change in (None, ('sh',['a1','18(sp)']), ('sh',['a1','40(sp)'])):
            ops=self.args()
            if change:
                ops[0x54ae0]=change
            else:
                del ops[0x54ae0]
            with self.assertRaises(ValueError):
                prepare(ops)

    def test_arguments_and_pack_operands(self):
        ops=self.args()
        ops[0x54b88]=('addi',['a2','sp','8'])
        with self.assertRaises(ValueError):
            prepare(ops)
        rows={0:('lb',['a2','0(a1)']),1:('lbu',['a3','1(a1)']),
              2:('orshf',['a3','a3','a2','0','8']),3:('sh',['a3','38(a0)'])}
        self.assertEqual(placed(rows,[0,1],38),[1,0])
        rows[2]=('orshf',['a3','a2','a3','0','8'])
        self.assertEqual(placed(rows,[0,1],38),[0,1])
        rows[3]=('sh',['a3','40(a0)'])
        with self.assertRaises(ValueError):
            placed(rows,[0,1],38)
