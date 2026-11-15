"""Actual pinned member extraction plus counterexamples; no device access."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from audit_iob_abi import iob_tx_buffer_contract
from prepare_overlay import LIB, PIN, TOOL


class IobTxBufferContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if hashlib.sha256(LIB.read_bytes()).hexdigest() != PIN:
            raise RuntimeError('Controller identity changed')
        with tempfile.TemporaryDirectory(prefix='ws63-tx-contract-') as tmp:
            obj = Path(tmp)/'iob.o'
            obj.write_bytes(subprocess.check_output([
                str(TOOL/'riscv32-linux-musl-ar'), 'p', str(LIB), 'evt_task_gle_iob.c.obj']))
            cls.sections = [subprocess.check_output([
                str(TOOL/'riscv32-linux-musl-objdump'), '-dr', '-j', '.text.'+name, str(obj)
            ], text=True) for name in ('evt_task_gle_iob_fill_txpd',
                'evt_task_gle_iob_prog_hci_data', 'evt_task_gle_iob_tx_node_alloc',
                'evt_task_gle_iob_prog_tx_node')]

    def test_original_sections_are_only_software_evidence(self):
        r = iob_tx_buffer_contract(*self.sections)
        self.assertTrue(all(r['checks'].values()))
        for name in ('header_owner_proven', 'physical_fetch_mechanism_proven', 'hardware_validation'):
            self.assertIs(r[name], False)

    def test_address_length_mic_flags_and_publication_changes_fail_closed(self):
        for part, before, after in (
            (0, 'a5,4(a5)', 'a5,2(a5)'), (0, 'a5,4(s0)', 'a5,6(s0)'),
            (0, 's2,4(s1)', 's2,6(s1)'), (0, 's2,s2,4', 's2,s2,2'),
            (0, 's2,s2,2047', 's2,s2,1023'), (0, 'a5,8(s1)', 'a5,12(s1)'),
            (0, 'a5,168(s4)', 'a5,164(s4)'),
            (1, 'a2,22(s1)', 'a2,24(s1)'), (1, 'a5,28(s1)', 'a5,24(s1)'),
            (1, 'a5,a5,6', 'a5,a5,2'), (2, 's2,4(a5)', 's2,6(a5)'),
            (3, 'R_RISCV_CALL\tevt_task_gle_iob_fill_txpd', 'R_RISCV_CALL\twrong_constructor')):
            with self.subTest(part=part, before=before):
                rows = self.sections.copy()
                self.assertIn(before, rows[part])
                rows[part] = rows[part].replace(before, after, 1)
                with self.assertRaises(ValueError):iob_tx_buffer_contract(*rows)

    def test_an_extra_payload_writer_or_call_cannot_silently_pass(self):
        for extra in ('\n b6: 00051023 sb zero,0(a0)\n',
                      '\n b6: R_RISCV_CALL invented_header_writer\n'):
            rows = self.sections.copy();rows[0] += extra
            with self.assertRaises(ValueError):iob_tx_buffer_contract(*rows)

    def test_sections_cannot_be_swapped_or_missing(self):
        for index in range(4):
            rows = self.sections.copy();rows[index] = ''
            with self.subTest(index=index), self.assertRaises(ValueError):iob_tx_buffer_contract(*rows)


if __name__ == '__main__':unittest.main()
