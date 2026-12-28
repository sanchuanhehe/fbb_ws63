"""Offline mutations only. Synthetic transcripts live in TemporaryDirectory."""
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import boot_ab_restore as r

g = r.g


def segments(path):
    """Find the exact B4/D2 boundaries in a prior successful installation."""
    line = g._Replay(path)
    def position():
        g.need(not line.pending, 'partial P2 frame')
        return line.out.tell(), line.inp.tell()
    g.need(g.up.upload(line,0x154000,4096)==g.read(path/'before-extension.bin'), 'tail')
    g.need(g.up.upload(line,g.d.START,g.SIZE)==g.read(path/'before.bin'), 'before')
    start = position()
    after = g.read(path/'after.bin')
    g.d.transmit(line,after,lambda *a,**kw: None,window=g.SIZE)
    final = position()
    g.need(g.up.upload(line,g.d.START,g.SIZE)==after, 'after')
    stop = position()
    line.finish()
    return start,final,stop


class RestoreChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='synthetic-boot-ab-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.out = self.base/'g-restore'
        # Block any accidental use of a serial port, shell entry point or probe.
        for mod in (g.handshake,g.rom,g.up):
            guard = patch.object(mod,'p2_port',side_effect=AssertionError('unexpected port'))
            guard.start()
            self.addCleanup(guard.stop)
        for ctx in (patch('subprocess.Popen',side_effect=AssertionError('unexpected command')),
                    patch.object(r,'BASE',self.base),patch.object(r,'INSTALL',self.out),
                    patch.object(Path,'cwd',return_value=r.ROOT)):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.armed = self.base/'armed.sha256'
        self.armed.write_bytes(b'isolated fixture, no hardware\n')
        self.marker = (r.sha(self.armed.read_bytes())+'\n').encode()

    def make_ram(self):
        self.out.mkdir()
        (self.out/'g-action-used').write_bytes(self.marker)
        shutil.copytree(g.INSTALL/'ram-loader',self.out/'ram-loader')

    def make_proof(self):
        # One full B4 of the current image, then the previous D2 and final B4.
        self.make_ram()
        current, target = g.INSTALL/'flash3372', g.BEFORE.parent
        proof = self.out/'flash3372'
        proof.mkdir()
        _,x,y = segments(current)
        z,_,_ = segments(target)
        for i,name in enumerate(('tx.uart','rx.uart')):
            (proof/name).write_bytes(g.read(current/name)[x[i]:y[i]]+g.read(target/name)[z[i]:])
        shutil.copyfile(current/'after.bin',proof/'before.bin')
        shutil.copyfile(target/'after.bin',proof/'after.bin')
        events = g.read(target/'events.jsonl').splitlines()
        events[0] = json.dumps(dict(stage='preimage-confirmed',sha256=r.PREVIOUS)).encode()
        (proof/'events.jsonl').write_bytes(b'\n'.join(events)+b'\n')
        boot = shutil.copytree(target.parent/'first-boot',self.out/'first-boot')
        res = boot/'result.json'
        res.write_text(json.dumps(json.loads(res.read_bytes())|dict(receipt=str(proof))))
        for name in ('owners-3372.log','owners-before-g.log','owners-after-g.log'):
            shutil.copyfile(g.INSTALL/name,self.out/name)
        return proof

    def reject(self, path, wrong, call):
        saved = path.read_bytes()
        with self.subTest(path=path.name):
            try:
                path.write_bytes(wrong)
                with self.assertRaises(ValueError):
                    call()
            finally:
                path.write_bytes(saved)

    def test_preflight_single_use_and_old_package(self):
        info = r.preflight()
        self.assertEqual((info['previous_sha256'],info['flash_sha256']),(g.FULL,g.PREVIOUS))
        self.assertEqual(g.read(r.PACK/'restore.fwpkg',r.RESTORE),
                         g.read(r.ART/'hi3372-member-loader-check-20261228/verified-pack/install.fwpkg'))
        with patch.object(Path,'cwd',return_value=self.base), self.assertRaises(ValueError):
            r.preflight()
        self.reject(self.armed,b'',r.preflight)
        other = self.base/'wrong'
        other.mkdir()
        shutil.copyfile(r.PACK/'install.fwpkg',other/'restore.fwpkg')
        with patch.object(r,'PACK',other), self.assertRaises(ValueError):
            r.artifacts()
        with patch.object(r,'SEAL','0'*64), self.assertRaises(ValueError):
            r.artifacts()
        self.out.symlink_to(self.base/'missing')
        with self.assertRaises(ValueError):
            r.preflight()
        self.out.unlink()
        self.out.mkdir()
        with self.assertRaises(ValueError):
            r.preflight()

    def test_ram_one_request_and_gate(self):
        self.make_ram()
        self.assertEqual(r.ram()['ram_loader'],g.d.LOADER)
        self.reject(self.armed,b'other',r.ram)
        self.reject(self.out/'g-action-used',b'',r.ram)
        pmu = self.out/'ram-loader/pmu.log'
        self.reject(pmu,pmu.read_bytes()+b'\nrequest_sent 1\n',r.ram)
        for path in (self.out/'flash3372', self.out/'first-boot', self.out/'installed',
                     self.out/'flash3372.log', self.base/'media-abort.json'):
            path.touch()
            with self.assertRaises(ValueError):
                r.ram()
            path.unlink()

    def test_restore_full_b4_d2_b4(self):
        proof = self.make_proof()
        check = lambda: r._transfer(proof)
        self.assertEqual(check()[0],g.read(g.BEFORE,r.FULL))
        for name,pos in (('before.bin',-1),('after.bin',0),('after.bin',-1),('tx.uart',0),
                         ('tx.uart',-1),('rx.uart',1024),('rx.uart',-4096)):
            path = proof/name
            wrong = bytearray(path.read_bytes())
            wrong[pos] ^= 1
            self.reject(path,wrong,check)
        log = proof/'events.jsonl'
        rows = log.read_bytes().splitlines()
        self.reject(log,b'\n'.join(rows+rows[-1:]),check)
        rows[0] = json.dumps(json.loads(rows[0])|dict(extension_bytes=4096)).encode()
        self.reject(log,b'\n'.join(rows),check)
        (proof/'before-extension.bin').touch()
        with self.assertRaises(ValueError):
            check()

    def test_one_session_and_complete(self):
        self.make_proof()
        self.assertEqual(r.complete()['signed'],r.SIGNED)
        with self.assertRaises(ValueError):
            r.receipt()
        done = self.out/'installed'
        done.write_bytes(self.marker)
        self.assertEqual(r.receipt()['flash_sha256'],r.FULL)
        self.reject(done,b'other',r.receipt)
        self.reject(self.out/'owners-after-g.log',b'other',r.complete)
        boot = self.out/'first-boot'
        result = boot/'result.json'
        for bad in [dict(receipt='other'),dict(same_session_install_readback=False),
                    dict(expected_sha256=g.FULL),dict(reads=[])]:
            self.reject(result,json.dumps(json.loads(result.read_bytes())|bad).encode(),r.complete)
        self.reject(boot/'tx.bin',g.boot.RESET*2,r.complete)
        (boot/'live-before-boot.bin').touch()
        with self.assertRaises(ValueError):
            r.complete()

    def test_strict_single_script_statically(self):
        script = Path(r.__file__).with_suffix('.sh').read_text()
        steps = ('flock -n 7','sha256sum --quiet --strict','boot_ab.py" before-restore',
                 'boot_ab_restore.py" preflight','mkdir -- "$t"','>"$t/g-action-used"',
                 'rom_loader.py"','hi3372_chip_reset run','boot_ab_restore.py" ram',
                 'apply restore "$pack/restore.fwpkg"','--predecessor-readback "$before"',
                 '--boot-out "$t/first-boot"','boot_ab_restore.py" complete','>"$t/installed"')
        positions = [script.index(step) for step in steps]
        self.assertEqual(positions,sorted(positions))
        for step in steps:
            self.assertEqual(script.count(step),1)
        for word in ('--verified-partial','apply install','--at-reset','scratch','boot restore',
                     'boot install','--extension-readback','--offline-only'):
            self.assertNotIn(word,script)


if __name__ == '__main__':
    unittest.main()
