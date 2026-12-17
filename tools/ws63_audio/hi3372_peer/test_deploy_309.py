"""Offline, simulated deployment and archived empty-window tests; no hardware."""
from contextlib import ExitStack, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from tempfile import TemporaryDirectory
import json
import sys
import unittest
import deploy_309 as d

SOURCE = (d.ART/'hi3372-tx-wire-window-20261213/observe/23121309.uart.bin')
EMPTY = SOURCE.read_bytes() if SOURCE.is_file() else b''
FIELD = d.rf.mapping()[d.SERIAL]['uart']


def put(base, path, data):
    p=base/path
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_bytes(data if isinstance(data,bytes) else json.dumps(data).encode())
    return p


@unittest.skipUnless(SOURCE.is_file() and (d.BUILD/'manifest.json').is_file(), 'requires archived 309 UART and candidate')
class Test(unittest.TestCase):
    def test_images(self):
        a,b=d.images()
        self.assertEqual(len(b),0x196000)
        self.assertEqual(a[d.LENGTH:],b'\xff'*1792)
        self.assertNotEqual(a[:d.LENGTH],b[:d.LENGTH])

    def test_quiet(self):
        self.assertTrue(d.boot_status(EMPTY)['confirmed'])
        self.assertTrue(d.boot_status(EMPTY[EMPTY.find(b'[ACore] sle stop announce'):])['confirmed'])
        for bad in (EMPTY.replace(b'event:5 status:0',b'event:5 status:1'),
                    EMPTY.replace(b'pair_events=0',b'pair_events=1'),
                    EMPTY.replace(b'stage=14',b'stage=4'),
                    EMPTY+b'[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\r\n',
                    EMPTY+b'[AUDIOCTRL] DEVICE_SERVER_REJECT version=1\r\n',EMPTY+EMPTY):
            with self.assertRaises(ValueError):
                d.boot_status(bad)

    def test_sequence(self):
        before,after=d.images()
        commands=[]
        xip=before
        raw_resolve=Path.resolve
        def resolve(p,*a,**k):
            if str(p)==FIELD:return Path('/dev/ttyUSB4')
            if str(p).startswith('/dev/'):raise AssertionError('no device')
            return raw_resolve(p,*a,**k)

        def simulate_ap1(command,*,stdout,stderr,timeout):
            self.assertEqual(command[0],str(d.t.HS/'openocd'))
            out=Path(command[-1]).parent
            self.assertTrue(out.is_relative_to(base))
            tag=[l[5:] for l in Path(command[-1]).read_text().splitlines() if l.startswith('echo PARENT_')]
            self.assertEqual(len(tag),1)
            put(out,'application.bin',xip)
            stdout.write(('CODE_BEGIN=running\nDump image success!\n'+tag[0]+'\nCODE_END=running\n').encode())
            commands.append('read')
            return SimpleNamespace(returncode=0)

        class SimProcess:
            def __init__(self,cmd,*,stdout,stderr):
                nonlocal xip
                self.pid=123
                self.pulse=cmd[0]==str(d.t.HS/'openocd')
                self.log=stdout
                if self.pulse:
                    commands.append('pulse')
                    stdout.write(b'RESET_ASSERTED\n')
                    stdout.flush()
                elif cmd[0]==str(d.FLASHER) and cmd[-1]==str(d.BUILD/d.PKG):
                    commands.append('install')
                    xip=after
                    stdout.write((d.CDC/'flash309/flash.log').read_bytes().replace(
                        d.t.CCM_DUAL_BUILD.encode(),d.BUILD.name.encode()))
                else:
                    raise AssertionError('unapproved subprocess')
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def wait(self):
                if self.pulse:self.log.write(b'RESET_RELEASED\n')
                return 0
            def poll(self):return None

        class SimSession:
            def __init__(self,out,*,coupler_rf):
                self.out=out
                self.mapping=d.rf.mapping()
            def __enter__(self):return self
            def collect(self,seconds):
                if len(self.mapping)!=1 or d.SERIAL not in self.mapping or seconds!=30:
                    raise AssertionError('unexpected UART')
                put(self.out,d.SERIAL+'.uart.bin',EMPTY)
                commands.append('listen')
            def __exit__(self,*args):put(self.out,'timeline.json',[])

        def sim_cli(step):
            with patch.object(sys,'argv',['deploy_309.py',step]),redirect_stdout(StringIO()):
                d.main()
        def expect_failure(step):
            with self.assertRaises((ValueError,FileNotFoundError)):
                sim_cli(step)

        with TemporaryDirectory() as tmp,ExitStack() as stack:
            base=Path(tmp)
            a,b=base/d.G1.name,base/d.G0.name
            stack.enter_context(patch.multiple(d,G1=a,G0=b,G_FULL={a:d.sha(b'g1'),b:d.sha(b'g0')},owner_guard=lambda:None))
            stack.enter_context(patch.object(Path,'resolve',resolve))
            stack.enter_context(patch.object(Path,'is_char_device',lambda p:str(p)=='/dev/ttyUSB4'))
            stack.enter_context(patch.object(d.t,'Session',SimSession))
            stack.enter_context(patch.object(d.subprocess,'Popen',SimProcess))
            stack.enter_context(patch.object(d.subprocess,'run',simulate_ap1))
            for trial,mode in ((a,1),(b,0)):
                proof=dict(ws63_trial=trial.name,integr_chk_ind=mode,rounds=1,retry=0,source_seconds=0,
                    role_order='FangGe G / WS63 23121309 T',parent_protection_version=1,parent_protection_probe_version=1,
                    ws63_readback_sha256=d.AFTER,mode_g_entry_sha256=d.sha(b'g'),mode_t_entry_sha256=d.sha(b't'),
                    mode_t_deploy_sha256=d.sha(d.read(d.HERE/'deploy_309.py')),passive_iq_auxiliary=d.iq.mode_auxiliary())
                put(trial,'plan.json',proof)
            def gate(trial,stage):
                mode=int(trial==a)
                put(trial,'flash3372/after.bin',b'g1' if mode else b'g0')
                put(trial,f'mode-{stage}/result.json',dict(stage=stage,confirmed=True,mode=mode,trial=trial.name,
                    plan_sha256=d.plan(trial),flash_sha256=d.G_FULL[trial]))
            expect_failure('install')
            sim_cli('preimage')
            expect_failure('preimage')
            expect_failure('install')
            gate(a,'idle')
            cfg=a/'preimage309/readback.cfg'
            keep=cfg.read_bytes()
            cfg.write_bytes(keep+b'foreign command\n')
            expect_failure('install')
            cfg.write_bytes(keep)
            orig=a/'preimage309/application.bin'
            orig.write_bytes(after)
            expect_failure('install')
            orig.write_bytes(before)
            sim_cli('install')
            sim_cli('check-g1')
            expect_failure('install')
            expect_failure('reuse')
            gate(b,'idle')
            expect_failure('reuse')
            gate(a,'retired')
            put(a,'mode-retired.json',dict(trial=a.name,plan_sha256=d.plan(a),result_sha256='test'))
            with patch.object(d.iq,'_retired_receipt',lambda trial:d.document(trial/'mode-retired.json')):
                abort=put(b,'mode-abort.json',{})
                expect_failure('reuse')
                abort.unlink()
                sim_cli('reuse')
                sim_cli('check-g0')
                expect_failure('reuse')
            self.assertEqual(commands,['read','pulse','install','listen','read','read'])
            self.assertFalse((b/'flash309').exists())
            self.assertNotEqual(d.document(a/'readback309/result.json')['nonce'],d.document(b/'readback309/result.json')['nonce'])

if __name__=='__main__':
    unittest.main(verbosity=2)
