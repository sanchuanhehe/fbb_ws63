"""Static math witnesses and independent bit-list PN derivation, no devices."""
import unittest
from audit_syncword_math import linked,linked_validation
from syncword_reference import encode


class SyncwordMath(unittest.TestCase):
    def test_fixed_sequence_from_independent_bit_list(self):
        # PID0 data1 has degree5 parity5; strip it to recover the fixed PN.
        self.assertEqual(encode(0,0)^(1|(5<<26)),0x0dd4259f)

    def test_compiled_helper_is_bounded_pure_32bit_subset(self):
        symbols='00000100 00000020 T audio_iob_syncword_encode\n00000200 00000020 t encode_frame0\n'
        asm='100: 12345678 jal ra,200 <encode_frame0>\n200: 12345678 l.li a1,0xdd4259f\n204: 12345678 sll a0,a0,a2\n208: 12345678 ret\n'
        self.assertTrue(all(linked(asm,symbols)['checks'].values()))
        for text in (asm.replace('<encode_frame0>','<wrong>'),asm.replace('0xdd4259f','0xdd4259e'),
            asm.replace('sll a0,a0,a2','jal ra,300 <__ashldi3>'),asm.replace('sll a0,a0,a2','j 300 <__ashldi3>'),
            asm.replace('sll a0,a0,a2','jr a5'),asm.replace('sll a0,a0,a2','beqz a0,300 <foreign>'),
            asm.replace('sll a0,a0,a2','lw a0,0(a2)')):
            with self.assertRaises(ValueError):linked(text,symbols)
        with self.assertRaises(ValueError):linked(asm,symbols.replace(' t ',' B '))

    def test_word_constraint_helper_is_actual_pure_acyclic_code(self):
        symbols='00000100 00000020 t validate_words\n00000200 00000040 t validate_frame0_word\n'
        asm=('100: 12345678 j 200 <validate_frame0_word>\n'
             '200: 12345678 and a0,a0,a1\n204: 12345678 beqz a0,210 <validate_frame0_word+0x10>\n'
             '208: 12345678 li a0,0\n20c: 12345678 ret\n210: 12345678 li a0,-7\n214: 12345678 ret\n')
        self.assertTrue(all(linked_validation(asm,symbols)['checks'].values()))
        for text in (asm.replace('<validate_frame0_word>','<wrong>'),asm.replace('and a0,a0,a1','lw a0,0(a1)'),
            asm.replace('li a0,0','jal ra,300 <external>'),asm.replace('ret\n210','j 200 <validate_frame0_word>\n210'),
            asm.replace('210 <validate_frame0_word+0x10>','300 <external>'),asm.replace('and a0,a0,a1','jalr a5'),
            asm.replace('and a0,a0,a1','ecall')):
            with self.subTest(text=text),self.assertRaises(ValueError):linked_validation(text,symbols)
