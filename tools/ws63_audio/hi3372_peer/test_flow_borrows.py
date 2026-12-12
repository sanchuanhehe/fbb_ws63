"""Dry-run the optional post-fault ACPU read. No target attached."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SIGNED = '018f6e9ebab3b963e3b0e462510f90a81c07c61c0511956fc4e7b5d766c41c14'
ROWS = {'acpu-live-code-info': (0x7002d100,72), 'bt-live-code-info': (0x7020d100,72),
        'native-member': (0x60006264,68), 'host-paths': (0x6000758c,260),
        'media': (0x6000add8,960), 'media-completions': (0x60008d60,160)}
STUBS = """
proc init {} {puts init}
proc echo {line} {puts $line}
proc hi3372_mcpu_status {} {return {authenticated 1 allrunning 1}}
proc hi3372_mcpu_connect {} {}
proc hi3372_debug_release {} {puts released}
proc shutdown {} {}
proc halt {} {puts halt}
proc hi3372.mcpu {args} {}
proc adapter {args} {}
proc dump_image {file address size} {
    puts "[file tail $file] $address $size"
    set dst [open $file wb]
    puts -nonewline $dst [string repeat x $size]
    close $dst
}
if {[catch {source read_flow_borrows.tcl} message]} {puts stderr $message; exit 1}
"""


@unittest.skipUnless(shutil.which('tclsh'), 'requires Tcl')
class BorrowRead(unittest.TestCase):
    def simulate(self, *, change=None, signed=SIGNED):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base/'read').mkdir()
            for name, (_, length) in ROWS.items():
                (base/(name+'.bin')).write_bytes((b'y' if name==change else b'x')*length)
            return subprocess.run(['tclsh'], cwd=HERE, input=STUBS, text=True, capture_output=True,
                env={**os.environ,'READOUT':str(base/'read'), 'PEER_PROOF':tmp,'PEER_SIGNED_SHA256':signed})

    def test_scope(self):
        r = self.simulate()
        self.assertEqual(r.returncode,0,r.stderr)
        reads = [s for s in r.stdout.splitlines() if '.bin ' in s]
        self.assertEqual(reads,[f'{k}.bin {addr:#x} {n}' for k,(addr,n) in
            {**ROWS,'borrows':(0x60006930,56)}.items()])
        self.assertIn('released',r.stdout)

    def test_wrong_image_before_connect(self):
        r = self.simulate(signed='invalid')
        self.assertNotEqual(r.returncode,0)
        self.assertNotIn('init',r.stdout)

    def test_changed_owner_releases_without_borrow_read(self):
        for k in ROWS:
            with self.subTest(field=k):
                r = self.simulate(change=k)
                self.assertNotEqual(r.returncode,0)
                self.assertIn('released',r.stdout)
                self.assertNotIn('borrows.bin',r.stdout)


class BorrowIdentity(unittest.TestCase):
    def setUp(self):
        import struct
        from host_path_evidence import decode
        from test_host_path_evidence import fixture
        receipt = fixture()
        receipt[4] = 2
        receipt[44:48] = bytes(4)
        receipt[156:] = bytes(104)
        self.owner = decode(receipt)
        self.raw = bytearray(56)
        for direction in range(2):
            base = direction*28
            struct.pack_into('<IHB', self.raw, base, 1, 3, 0)
            struct.pack_into('<BBHH', self.raw, base+8, 0, 8, 0, 0x105)
            struct.pack_into('<IIB', self.raw, base+16, direction, 2, 1)

    def test_distinguish_local_gate_from_removal(self):
        from read_flow_borrows import fault_borrows
        self.assertTrue(fault_borrows(self.raw,self.owner)['both_closed'])
        self.assertFalse(self.owner['confirmed'])
        for pos in (24,52):
            data = self.raw.copy()
            data[pos] = 0
            self.assertFalse(fault_borrows(data,self.owner)['both_closed'])

    def test_crossed_owner_and_unobserved_paths(self):
        from read_flow_borrows import fault_borrows
        for pos in (0,4,6,8,9,10,12,16,20,24,28,32,34,36,37,38,40,44,48,52):
            data = self.raw.copy()
            data[pos] ^= 2
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                fault_borrows(data, self.owner)
        with self.assertRaises(ValueError):
            fault_borrows(self.raw[:-1],self.owner)
        for change in ({'pending':1},{'ready':False},{'retired':True},{'conflicts':1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                fault_borrows(self.raw,dict(self.owner,**change))

    def test_changed_post_snapshot(self):
        from read_flow_borrows import WITNESSES, replay
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            original = t/'observed-3372'
            original.mkdir()
            (t/'records.log').write_text('PEER_BORROWS_OK=1\n')
            (t/'borrows.bin').write_bytes(self.raw)
            for name in WITNESSES:
                for root in (original,t):
                    (root/(name+'.bin')).write_bytes(name.encode())
            self.assertTrue(replay(t,t,self.owner)['both_closed'])
            (t/'media.bin').write_bytes(b'x')
            with self.assertRaises(ValueError):
                replay(t,t,self.owner)
