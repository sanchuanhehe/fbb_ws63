"""Offline order checks, including the exact legacy preflight collision."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import member_idle as m


class MemberIdle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for i, name in enumerate(('readback309/result.json', 'g-action-used', 'flash3372/before.bin',
                                  'flash3372/after.bin', 'installed'), 1):
            p = self.root/name
            p.parent.mkdir(exist_ok=True)
            p.touch()
            os.utime(p, (i, i))

    def test_prior_read(self):
        with self.assertRaisesRegex(ValueError, 'existing readback309'):
            m.o.absent(self.root, 'readback309')
        m.check_order(self.root)

    def test_wrong_order(self):
        os.utime(self.root/'readback309/result.json', (3, 3))
        with self.assertRaisesRegex(ValueError, 'must precede'):
            m.check_order(self.root)

    def test_shared(self):
        os.link(self.root/'installed', self.root/'copy')
        with self.assertRaises(ValueError):
            m.check_order(self.root)

    def test_check_only(self):
        with patch.object(m, 'before', return_value={}), patch.object(m.o, 'snapshot') as probe:
            self.assertFalse(m.run(False)['probe_used'])
            probe.assert_not_called()

    def test_no_probe_on_install_failure(self):
        with patch.object(m, 'before', side_effect=ValueError), patch.object(m.o, 'snapshot') as probe:
            with self.assertRaises(ValueError):
                m.run(True)
            probe.assert_not_called()
