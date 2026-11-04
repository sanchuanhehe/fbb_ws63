import unittest
from audit_radio_math import linked_math,header_extension,ADDITIVE_HEADERS,ADDITIVE_GUARDS,ROOT,REFERENCE,COMPONENT


class RadioMathAudit(unittest.TestCase):
    def test_pinned_additions_never_allow_a_changed_existing_header(self):
        import subprocess,hashlib
        changes=dict(ADDITIVE_HEADERS,**{n:hashlib.sha256(b).hexdigest() for n,b in ADDITIVE_GUARDS.items()})
        for name,expected in changes.items():
            rel=COMPONENT+'/core/'+name
            original=subprocess.check_output(['git','show',REFERENCE+':'+rel],cwd=ROOT)
            current=(ROOT/rel).read_bytes()
            self.assertIsNone(header_extension(name,original,original))
            self.assertEqual(header_extension(name,original,current),expected)
            for bad in (b' '+current,current.replace(b'#define ',b'#define BAD_',1),
                        current.replace(b'#endif\n',b'#define MUTATE_OLD_ABI 1\n#endif\n'),current[:-1]):
                with self.assertRaises(ValueError):header_extension(name,original,bad)
    @staticmethod
    def assembly():return '''00000100 <audio_radio_unproject>:
 100: 00008067 ret
00000200 <audio_iob_collect_at>:
 200: 00008067 ret
00000300 <audio_radio_task_project>:
 300: 00000000 mv s1,a6
 304: 00000000 lw a5,4(s1)
 308: 00000000 beqz a5,320 <audio_radio_task_project+0x20>
 30c: 00000000 mul a0,a0,a5
 310: 000000ef jal ra,900 <__wrap___udivdi3>
 314: 00008067 ret
 320: 00000000 li a0,0
 324: 00000000 li a1,0
 328: 0000006f j 314 <audio_radio_task_project+0x14>
'''

    def test_actual_zero_branch_and_nonzero_rate_path(self):
        r=linked_math(self.assembly());self.assertTrue(all(r['checks'].values()));self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['zero_rate_witness']['division'],0x310)

    def test_callee_presence_or_unrelated_zero_is_not_enough(self):
        raw=self.assembly()
        for old,new in [(' 100: 00008067 ret',' 100: 000000ef jal ra,900 <__divdi3>'),
            (' 200: 00008067 ret',' 200: 000000ef jal ra,910 <__moddi3>'),('4(s1)','8(s1)'),
            ('beqz a5','bnez a5'),('li a1,0','li a1,1'),('j 314','j 310'),('mv s1,a6','mv s1,a5'),
            ('mul a0,a0,a5','j 314 <audio_radio_task_project+0x14>')]:
            with self.assertRaises(ValueError):linked_math(raw.replace(old,new))
        with self.assertRaises(ValueError):linked_math(raw+raw)


if __name__=='__main__':unittest.main()
