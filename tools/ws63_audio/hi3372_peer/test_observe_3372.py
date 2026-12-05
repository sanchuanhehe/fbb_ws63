import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import observe_3372 as o


class NativeConnectionWindow(unittest.TestCase):
    def test_marker_identity_and_monotonic_bound(self):
        marker = dict(serial='23121309', text='[ACore] sle start announce in, adv_id:1', receipt_monotonic_ns=10)
        o.accept_marker(marker, 8, 15)
        for changed, armed, seen in [(marker, 11, 15), (marker, 8, 9), (marker, 8, 500000011),
                                     (dict(marker, serial='23121301'), 8, 15),
                                     (dict(marker, text='finished'), 8, 15)]:
            with self.assertRaises(ValueError):
                o.accept_marker(changed, armed, seen)

    def test_preflight_checks_stored_readback_bytes(self):
        data = bytes(1142976) + bytes([255]) * 3904
        full = hashlib.sha256(data).hexdigest()
        signed = hashlib.sha256(data[:1142976]).hexdigest()
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'FULL', full), patch.object(o, 'SIGNED', signed):
            path = Path(tmp)
            record = dict(sha256=full, length=len(data), matches_expected=True,
                          signed_acpu_body_and_header_match=True, sector_tail_matches_original=True,
                          loop_resumed_after_each_read=True)
            (path/'result.json').write_text(json.dumps(record))
            for offset in range(0, len(data), 65536):
                (path/f'acpu-{offset:06x}.bin').write_bytes(data[offset:offset+65536])
            o.installed(path)
            (path/'acpu-110000.bin').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                o.installed(path)
