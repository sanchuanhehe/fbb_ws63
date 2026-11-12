"""Pinned local-library instruction counterexamples; never device evidence."""
import contextlib
import hashlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import audit_iob_abi as audit
from prepare_overlay import initial_map_relocation_contract
from channel_map_evidence import initial_map_prepare
from build_audio import initial_map_comparison_link

FUNCTIONS={
 'request':('lm_gle_acb_srv_map.c.obj','lm_gle_req_map_upd_act'),
 'create':('lm_gle_acb_srv_map.c.obj','lm_gle_create_map_srv_fsm'),
 'initial':('lm_gle_acb_srv_map.c.obj','lm_gle_acb_start_init_map'),
 'desc':('lm_gle_acb.c.obj','lm_gle_acb_init_desc'),
 'parameters':('lm_gle_acb.c.obj','lm_gle_acb_init_task_param'),
 'start':('lm_gle_acb.c.obj','lm_gle_acb_start'),
 'master':('lm_gle_acb.c.obj','lm_gle_acb_start_master'),
 'slave':('lm_gle_acb.c.obj','lm_gle_acb_start_slave'),
 'classify':('dm_gle.c.obj','dm_gle_hci_set_chnl_cls_act')}


class InitialMapInstructions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(audit.LIB.read_bytes()).hexdigest()!=audit.PIN:
            raise ValueError('requires pinned SDK library; re-audit instead of skipping')
        cls.parts={}
        with tempfile.TemporaryDirectory() as tmp:
            objects={}
            for name,_ in FUNCTIONS.values():
                if name in objects:continue
                p=Path(tmp)/name;p.write_bytes(subprocess.check_output([audit.TOOL/'riscv32-linux-musl-ar','p',audit.LIB,name]));objects[name]=p
            for key,(obj,fn) in FUNCTIONS.items():
                cls.parts[key]=subprocess.check_output([audit.TOOL/'riscv32-linux-musl-objdump','-dr','--section=.text.'+fn,objects[obj]],text=True)

    def changed(self,key,old,new):
        self.assertIn(old,self.parts[key]);parts=dict(self.parts);parts[key]=parts[key].replace(old,new)
        with self.assertRaises(ValueError):audit.initial_map_contract(parts)

    def test_actual_pinned_objects(self):
        checks=audit.initial_map_contract(self.parts)
        self.assertEqual(len(checks),15);self.assertTrue(all(checks.values()))

    def test_only_the_original_members_single_request_comparison_is_rebound(self):
        rel='RELOCATION RECORDS FOR [.text.lm_gle_req_map_upd_act]:\n00000112 R_RISCV_CALL memcmp\n'
        self.assertEqual(initial_map_relocation_contract(rel)['offset'],0x112)
        changed=rel.replace('memcmp','ws63_initial_map_compare')
        self.assertEqual(initial_map_relocation_contract(changed,'ws63_initial_map_compare')['target'],'ws63_initial_map_compare')
        for bad in (rel+rel,rel.replace('00000112','00000114'),rel.replace('R_RISCV_CALL','R_RISCV_32'),
                    rel.replace('.text.lm_gle_req_map_upd_act','.text.other'),changed,rel+changed):
            with self.subTest(bad=bad),self.assertRaises(ValueError):initial_map_relocation_contract(bad)

    def test_equal_branch_cannot_be_reported_as_unconditional_transition(self):
        self.changed('request','a0,4c <.L52>','a0,11e <.L52>')
        self.changed('request','li\ta5,0','li\ta5,1')
        self.changed('request','R_RISCV_CALL\tlm_chnl_scan_get_gle_chnl_map','R_RISCV_CALL\tunverified_scan')

    def test_same_Host_mask_is_not_a_refresh_trigger(self):
        self.changed('classify','a0,94 <.L45>','a0,68 <.L45>')

    def test_constructor_ownership_and_source_offsets_are_versioned(self):
        self.changed('create','li\ta0,2','li\ta0,0')
        self.changed('create','mv\ta1,s2','mv\ta1,s0')
        self.changed('desc','addi\ta2,s1,50','addi\ta2,s1,48')
        self.changed('desc','addi\ta0,s0,95','addi\ta0,s0,96')

    def test_wire_time_and_local_time_cannot_be_substituted(self):
        self.changed('parameters','lw\ta5,0(s0)','lw\ta5,72(s0)')
        self.changed('parameters','lhu\ta4,76(s0)','lhu\ta4,72(s0)')
        self.changed('slave','sb\ta5,60(a1)','sb\ta5,61(a1)')

    def test_relocations_without_instruction_or_duplicate_body_are_not_evidence(self):
        # A relocation label/data region alone is not a validated call site.
        self.changed('request','auipc\tra,0x0','data\tra,0x0')
        parts=dict(self.parts);parts['desc']+=parts['desc']
        with self.assertRaises(ValueError):audit.initial_map_contract(parts)

    def test_conflicting_modes_reject_before_outputs(self):
        for args in ([],['--rom','unused','--open-map-only'],['--rom','unused','--update-only'],
                     ['--rom','unused','--layout-elf','unused'],['--rom','unused','--clock-only'],
                     ['--rom','unused','--high-rate'],['--rom','unused','--tx-copy-only']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(audit,'ROOT',Path(tmp)), \
                patch('sys.argv',['audit_iob_abi','NEW','--initial-map-only',*args]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:audit.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_bad_rom_or_controller_does_not_create_a_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);rom=root/'rom';rom.write_bytes(b'wrong ROM');out=root/'report'
            with self.assertRaises(ValueError):audit.initial_map_reference(out,rom)
            self.assertFalse(out.exists())
            lib=root/'library';lib.write_bytes(b'wrong library')
            with patch.object(audit,'ROOT',root),patch.object(audit,'LIB',lib), \
                patch('sys.argv',['audit_iob_abi','NEW','--initial-map-only','--rom',str(rom)]):
                with self.assertRaises(RuntimeError):audit.main()
            self.assertFalse((root/'artifacts').exists())


class InitialPreparationEvidence(unittest.TestCase):
    expected={'service_channel_initial_map_version':1}
    identity={'parent':1,'role':0}
    first=[dict(revision=1,effective=1800,old='feffbfffffffffffff3f',new='feffbfffffffffffff3f',approved=1,settled=1)]
    row=b'[AUDIOCTRL] INITIAL_MAP_PREPARE version=1 parent=1 role=0 requests=1 actions=1 comparisons=1 forced=1 forwarded=1 forced_forwarded=1 requested_us=1000 handled_us=1100 send_result=0 native_result=2 enabled=0 requested=1 saturated=0 irq=0\n'
    def test_real_native_forwarding_is_not_ACK_or_event_installation(self):
        self.assertTrue(initial_map_prepare(self.row,self.expected,self.identity,self.first)[0])
        for pin in ([],[dict(self.first[0],approved=0)],[dict(self.first[0],settled=0)],
                    [dict(self.first[0],new='0000bfffffffffffff3f')]):
            self.assertFalse(initial_map_prepare(self.row,self.expected,self.identity,pin)[0])

    def test_refresh_transaction_and_first_media_head_are_distinct(self):
        later=dict(self.first[0],revision=2,effective=2600,new='0000bfffffffffffff3f')
        self.assertTrue(initial_map_prepare(self.row,self.expected,self.identity,[later]+self.first)[0])
        self.assertFalse(initial_map_prepare(self.row,self.expected,self.identity,[later])[0])
        self.assertTrue(initial_map_prepare(self.row,self.expected,self.identity,self.first+self.first)[0])
        self.assertFalse(initial_map_prepare(self.row,self.expected,self.identity,self.first+[dict(self.first[0],effective=1900)])[0])

    def test_missing_malformed_duplicate_context_count_and_clock_fail(self):
        for a,b in ((b'role=0',b'role=1'),(b'parent=1',b'parent=2'),(b'requests=1',b'requests=2'),
                    (b'actions=1',b'actions=0'),(b'forced=1',b'forced=0'),(b' forwarded=1',b' forwarded=0'),
                    (b'send_result=0',b'send_result=-1'),(b'native_result=2',b'native_result=-1'),
                    (b'requested_us=1000',b'requested_us=1200'),(b'saturated=0',b'saturated=1'),
                    (b'irq=0',b'irq=1')):
            with self.subTest(a=a):self.assertFalse(initial_map_prepare(self.row.replace(a,b),self.expected,self.identity,self.first)[0])
        for data in (b'',self.row+self.row):self.assertFalse(initial_map_prepare(data,self.expected,self.identity,self.first)[0])

    def test_native_already_changed_or_T_noop_do_not_claim_forced_coverage(self):
        natural=self.row.replace(b'forced=1',b'forced=0').replace(b'forced_forwarded=1',b'forced_forwarded=0')
        self.assertTrue(initial_map_prepare(natural,self.expected,self.identity,[])[0])
        from channel_map_evidence import INITIAL_PREPARE
        for role in (0,1):
            values={k:0 for k in INITIAL_PREPARE};values.update(version=1,parent=1,role=role)
            row=b'[AUDIOCTRL] INITIAL_MAP_PREPARE '+b' '.join(f'{k}={values[k]}'.encode() for k in INITIAL_PREPARE)+b'\n'
            self.assertTrue(initial_map_prepare(row,self.expected,dict(parent=1,role=role),[])[0])

    def test_typed_declared_semantics_preserve_legacy(self):
        self.assertTrue(initial_map_prepare(b'',{},None,[])[0])
        self.assertFalse(initial_map_prepare(self.row,{},self.identity,self.first)[0])
        for v in (True,2,'1',None):
            self.assertFalse(initial_map_prepare(self.row,{'service_channel_initial_map_version':v},self.identity,self.first)[0])


class LinkedComparison(unittest.TestCase):
    asm='''00100000 <native_lm_gle_req_map_upd_act>:
  100000: 000000ef jal ra,200000 <ws63_initial_map_compare>

00200000 <ws63_initial_map_compare>:
  200000: 000000ef jal ra,300000 <__wrap_memcmp>
  200004: 0000006f j 400000 <ws63_native_llcp_initial_map_compare>

00300000 <__wrap_memcmp>:
  300000: 0000006f j 500000 <memcmp>
  300004: ffff .2byte 0xffff

00400000 <ws63_native_llcp_initial_map_compare>:
  400000: 8082 ret

00500000 <memcmp>:
  500000: 8082 ret
'''
    def test_sdk_trampoline_and_direct_libc_are_both_resolved(self):
        self.assertTrue(initial_map_comparison_link(self.asm)['pass_'])
        self.assertTrue(initial_map_comparison_link(self.asm.replace('ra,300000 <__wrap_memcmp>','ra,500000 <memcmp>'))['pass_'])

    def test_trampoline_data_labels_reentry_or_missing_real_call_fail(self):
        for a,b in (('j 500000 <memcmp>','j 200000 <ws63_initial_map_compare>'),
                    ('000000ef jal ra,300000','000000ef .4byte ra,300000'),
                    ('500000: 8082 ret','500000: 0000006f j 200000 <ws63_initial_map_compare>')):
            bad=self.asm.replace(a,b)
            with self.subTest(a=a):self.assertFalse(initial_map_comparison_link(bad)['pass_'])
        with self.assertRaises(ValueError):initial_map_comparison_link(self.asm.replace('<memcmp>:','<missing>:'))


if __name__=='__main__':unittest.main()
