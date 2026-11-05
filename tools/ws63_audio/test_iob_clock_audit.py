"""Audit mode input fences; actual pinned-ROM extraction is separate evidence."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import audit_iob_abi


class ClockAuditInputs(unittest.TestCase):
    def test_mode_conflicts_are_rejected_before_creating_outputs(self):
        for args in (['--clock-only'],['--clock-only','--rom','unused','--high-rate'],
                     ['--clock-only','--rom','unused','--layout-elf','unused']):
            with tempfile.TemporaryDirectory() as d,patch.object(audit_iob_abi,'ROOT',Path(d)), \
                 patch('sys.argv',['audit_iob_abi','NEW',*args]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:audit_iob_abi.main()
                self.assertEqual(e.exception.code,2);self.assertEqual(list(Path(d).iterdir()),[])

    def test_native_clock_requires_separate_post_ready_read(self):
        raw=' 13657e: 573d li a4,-17\n 136580: cae7c79b andshf a5,a5,a4,ror,5\n 136596: 50072703 lw a4,1280(a4)\n 13659a: fe074ae3 bltz a4,0x13658e\n 13659e: 439c lw a5,0(a5)\n 1365a2: caa7c51b andshf a0,a5,a0,ror,5\n'
        r=audit_iob_abi.clock_readout_contract(raw)
        self.assertEqual(r['post_ready_read'],0x13659e);self.assertFalse(r['full_acceptance'])
        for a,b in [('13659e:','136590:'),('lw a5,0(a5)','lw a5,4(a5)'),('a0,a5,a0','a0,a4,a0'),('0x13658e','0x13659e'),('0x13658e','0x13658e0'),('li a4,-17','li a4,-25')]:
            with self.assertRaises(ValueError):audit_iob_abi.clock_readout_contract(raw.replace(a,b))

    def test_wrong_rom_fails_closed_without_output_directory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);rom=p/'bad.bin';rom.write_bytes(b'not the pinned ROM')
            with patch.object(audit_iob_abi,'ROOT',p),patch('sys.argv',['audit_iob_abi','NEW','--clock-only','--rom',str(rom)]):
                with self.assertRaisesRegex(RuntimeError,'ROM size/hash'):audit_iob_abi.main()
            self.assertEqual(list(p.iterdir()),[rom])


if __name__=='__main__':unittest.main()
