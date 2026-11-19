import unittest
from audit_radio_math import linked_math,linked_periodic_math,selected_abi,abi_source,ROOT,REFERENCE,COMPONENT


class RadioMathAudit(unittest.TestCase):
    def test_selected_abi_rejects_current_identity_extension_and_checks_frozen_family(self):
        import subprocess
        import re
        from pathlib import Path
        names=subprocess.check_output(['git','ls-tree','-r','--name-only',REFERENCE,'--',COMPONENT+'/include',COMPONENT+'/core'],cwd=ROOT,text=True).splitlines()
        original={n:subprocess.check_output(['git','show',REFERENCE+':'+n],cwd=ROOT,text=True) for n in names if n.endswith('.h')}
        current={str(p.relative_to(ROOT)):p.read_text() for folder in ('include','core') for p in (ROOT/COMPONENT/folder).glob('*.h')}
        # New identity geometry is NOT reference-compatible merely because it
        # may fit old padding. Production cross-calls must still fail closed.
        with self.assertRaisesRegex(ValueError,'math ABI changed.*audio_iob_periodic_identity'):
            selected_abi(original,current)
        # The rest exercises the historical ABI oracle on an explicit TEST
        # fixture, not a rewritten source tree or a current equivalence claim.
        key=COMPONENT+'/core/audio_iob_plan.h'
        declaration=r'typedef\s+struct(?:\s+\w+)?\s*\{[^{}]*\}\s*audio_iob_periodic_identity\s*;'
        old=re.findall(declaration,original[key],re.S);self.assertEqual(len(old),1)
        current=dict(current);current[key],count=re.subn(declaration,lambda _:old[0],current[key],flags=re.S)
        self.assertEqual(count,1)
        contract=selected_abi(original,current)
        generated=abi_source(contract)
        self.assertEqual(generated.count('offsetof('),90)
        self.assertEqual(generated.count('_Alignof('),9)
        bad_contract=dict(contract,declarations=dict(contract['declarations']))
        bad_contract['declarations']['audio_radio_instant']='uint32_t coarse[2]; uint16_t fine_us;'
        with self.assertRaises(ValueError):abi_source(bad_contract)
        # Unrelated public extensions are outside this selected math claim.
        added=dict(current);public=COMPONENT+'/include/ws63_audio.h';added[public]+='\ntypedef struct { unsigned unrelated; } new_public_extension;\n'
        self.assertEqual(selected_abi(original,current),selected_abi(original,added))
        changes=[('core/audio_radio_time.h','uint32_t coarse;','uint64_t coarse;'),
            ('core/audio_radio_time.h','0x3fffffff','0x1fffffff'),
            ('core/audio_iob_collect.h','uint32_t setup_us','uint64_t setup_us'),
            ('include/ws63_audio.h','AUDIO_E_ARGUMENT = -1','AUDIO_E_ARGUMENT = -2')]
        for name,before,after in changes:
            key=COMPONENT+'/'+name;self.assertIn(before,current[key]);bad=dict(current);bad[key]=bad[key].replace(before,after)
            with self.assertRaises(ValueError):selected_abi(original,bad)
        bad=dict(current);bad[public]+='\ntypedef struct { uint32_t coarse; uint16_t fine_us; } audio_radio_instant;\n'
        with self.assertRaises(ValueError):selected_abi(original,bad)

    def test_named_struct_tag_does_not_hide_selected_member_changes(self):
        import subprocess
        names=subprocess.check_output(['git','ls-tree','-r','--name-only',REFERENCE,'--',COMPONENT+'/include',COMPONENT+'/core'],cwd=ROOT,text=True).splitlines()
        original={n:subprocess.check_output(['git','show',REFERENCE+':'+n],cwd=ROOT,text=True) for n in names if n.endswith('.h')}
        key=COMPONENT+'/core/audio_iob_plan.h';named=dict(original)
        named[key]=named[key].replace('typedef struct {\n    uint64_t counter,sdu,group;',
            'typedef struct audio_iob_periodic_identity {\n    uint64_t counter,sdu,group;')
        self.assertNotEqual(named[key],original[key])
        self.assertEqual(selected_abi(original,original),selected_abi(original,named))
        named[key]=named[key].replace('uint8_t ordinal,sdu_in_group,fragment;',
            'uint8_t ordinal,sdu_in_group,fragment,sdus_per_group,pdus_per_sdu;')
        with self.assertRaisesRegex(ValueError,'math ABI changed.*audio_iob_periodic_identity'):
            selected_abi(original,named)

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
        moved=self.assembly().replace('audio_iob_collect_at','audio_iob_collect_at_origin')
        self.assertTrue(all(linked_math(moved,radio_anchor=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_math(moved)
        with self.assertRaises(ValueError):linked_math(self.assembly(),radio_anchor=True)
        with self.assertRaises(ValueError):linked_math(moved,radio_anchor=1)

    def test_callee_presence_or_unrelated_zero_is_not_enough(self):
        raw=self.assembly()
        for old,new in [(' 100: 00008067 ret',' 100: 000000ef jal ra,900 <__divdi3>'),
            (' 200: 00008067 ret',' 200: 000000ef jal ra,910 <__moddi3>'),('4(s1)','8(s1)'),
            ('beqz a5','bnez a5'),('li a1,0','li a1,1'),('j 314','j 310'),('mv s1,a6','mv s1,a5'),
            ('mul a0,a0,a5','j 314 <audio_radio_task_project+0x14>')]:
            with self.assertRaises(ValueError):linked_math(raw.replace(old,new))
        with self.assertRaises(ValueError):linked_math(raw+raw)

    def test_shared_sample_worker_requires_actual_selected_edges(self):
        raw=self.assembly().replace('audio_radio_task_project','task_project')
        raw=raw.replace(' 200: 00008067 ret',' 200: 000000ef jal ra,600 <audio_radio_task_project3>')
        raw=raw.replace(' 300: 00000000 mv s1,a6',' 2fc: 000000ef jal ra,100 <audio_radio_unproject>\n 300: 00000000 mv s1,a6')
        raw+='''00000500 <audio_radio_task_project>:
 500: 000000ef jal ra,300 <task_project>
00000600 <audio_radio_task_project3>:
 600: 000000ef jal ra,300 <task_project>
'''
        self.assertTrue(all(linked_math(raw,shared_projection=True)['checks'].values()))
        with self.assertRaises(ValueError):linked_math(raw)
        with self.assertRaises(ValueError):linked_math(raw,shared_projection=1)
        for old,new in [(' 200: 000000ef jal ra,600',' 200: 00000000 jalr ra,600'),
            (' 2fc: 000000ef jal ra,100',' 2fc: 00000000 jalr ra,100'),
            (' 500: 000000ef jal ra,300',' 500: 00000000 jalr ra,300'),
            (' 600: 000000ef jal ra,300',' 600: 00000000 jalr ra,300')]:
            with self.assertRaises(ValueError):linked_math(raw.replace(old,new),shared_projection=True)

    def test_bn1_selected_cfg_and_full_width_fallback_arguments(self):
        from pathlib import Path
        from unittest.mock import patch
        code=[(100,'addi','a2,sp,12'),(104,'jal','ra,400 <audio_iob_periodic_measure>'),
            (108,'lbu','s8,30(sp)'),(112,'beqi','s8,1,8c <fast>'),
            (116,'mv','a2,s8'),(118,'li','a3,0'),(120,'mv','a1,s6'),(124,'jal16','500 <__wrap___umoddi3>'),
            (128,'mv','a0,s5'),(130,'mv','a1,s6'),(132,'mv','a2,s8'),(134,'li','a3,0'),
            (138,'jal16','600 <__wrap___udivdi3>'),(140,'li','s0,125'),
            (144,'divu','a5,a3,s0'),(148,'remu','a3,a3,s0'),(152,'ret','')]
        def audit(value,radio_anchor=False,clone='receive_identity'):
            functions={'audio_iob_periodic_identify':dict(instructions=value),
                'receive_identity':dict(instructions=[(200,'jal','ra,64 <audio_iob_periodic_identify>')])}
            if radio_anchor:
                functions['audio_iob_periodic_identify_at']=functions.pop('audio_iob_periodic_identify')
                functions['receive_identity']['instructions']=[(200,'jal','ra,64 <audio_iob_periodic_identify_at>')]
            if clone!='receive_identity':functions[clone]=functions.pop('receive_identity')
            layout={'functions':[{'name':n} for n in functions]}
            with patch('kernel_context_evidence.image_layout',return_value=layout),patch('kernel_context_evidence.selected_functions',return_value=functions):
                return linked_periodic_math('',Path('/unused'),radio_anchor=radio_anchor)
        self.assertTrue(all(audit(code)['checks'].values()))
        self.assertFalse(audit(code)['full_acceptance'])
        self.assertTrue(all(audit(code,True)['checks'].values()))
        self.assertTrue(all(audit(code,True,'receive_identity.isra.2.constprop.16')['checks'].values()))
        with self.assertRaises(ValueError):audit(code,True,'receive_identity_unrelated')
        outlined=[x for x in code if x[0] not in (116,118,120,128,130,132,134)]
        outlined += [(116,'jal','ra,c8 <audio_iob_periodic_identify_at+0x64>'),
            (128,'jal','ra,c8 <audio_iob_periodic_identify_at+0x64>'),
            (200,'mv','a2,s8'),(204,'li','a3,0'),(208,'mv','a0,s5'),(212,'mv','a1,s6'),(216,'ret','')]
        outlined=sorted(outlined)
        self.assertTrue(all(audit(outlined,True)['checks'].values()))
        for replacement in ((116,'jalr','ra,c8 <fake>'),(200,'mv','a2,s7'),(204,'li','a3,1'),
            (208,'sw','a0,0(sp)'),(212,'mv','a2,s6'),(216,'j','8c <fake>')):
            with self.assertRaises(ValueError):audit([replacement if x[0]==replacement[0] else x for x in outlined],True)

        replacements=[(108,'lbu','s8,31(sp)'),(112,'bnei','s8,1,8c <fast>'),
            (112,'beqi','s8,1,7c <bad>'),(116,'mv','a2,s7'),(134,'li','a3,1'),(140,'li','s0,126')]
        for replacement in replacements:
            bad=[replacement if ins[0]==replacement[0] else ins for ins in code]
            with self.assertRaises(ValueError):audit(bad)
            with self.assertRaises(ValueError):audit(bad,True)
        for extra in ((110,'li','s8,2'),(142,'slli','s0,s0,1'),(146,'jal','ra,600 <__wrap___udivdi3>'),(98,'ret','')):
            with self.assertRaises(ValueError):audit(sorted(code+[extra]))


if __name__=='__main__':unittest.main()
