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

    def test_wrong_rom_fails_closed_without_output_directory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);rom=p/'bad.bin';rom.write_bytes(b'not the pinned ROM')
            with patch.object(audit_iob_abi,'ROOT',p),patch('sys.argv',['audit_iob_abi','NEW','--clock-only','--rom',str(rom)]):
                with self.assertRaisesRegex(RuntimeError,'ROM size/hash'):audit_iob_abi.main()
            self.assertEqual(list(p.iterdir()),[rom])


if __name__=='__main__':unittest.main()
