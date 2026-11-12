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


if __name__=='__main__':unittest.main()
