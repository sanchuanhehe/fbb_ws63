"""Host-only TURN tests. Unexecutable byte labels and temporary fixtures only."""
from pathlib import Path
from types import SimpleNamespace
import json
import sys
import tempfile
import unittest
from unittest.mock import patch


def offline(event,args):
    if event.startswith(('subprocess.', 'socket.', 'os.system', 'os.exec', 'os.posix_spawn')):
        raise AssertionError('offline only')
    if event=='open' and str(args[0]).startswith(('/dev/', '/sys/', '/proc/')):
        raise AssertionError('no device access')


if __name__=='__main__':
    sys.addaudithook(offline)
sys.path[:0]=[str(Path(__file__).resolve().parent),str(Path.cwd()/'tools/ws63_audio/hi3372_peer')]
import turn_install as t


class Turn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=t.previous()
        cls.exclude=t.hist.previous_markers(t.ART)
        cls.app=b'Z'*(t.hist.OLD_N+2600)
        cls.after=t.hist.expected(cls.app,cls.before)
        cls.rq=t.ART/'hi3372-restart-queue-20261228'
        cls.old_boot=t.sha((cls.rq/'t-plan.json').read_bytes())
        cls.ref=json.loads(t.read(t.shared.BUILD/'manifest.json',t.shared.MANIFEST))

    def test_archive_and_operators(self):
        self.assertEqual(t.sha(self.before),t.BEFORE)
        self.assertEqual(t.old.verify_timing_operators(),t.sha(t.read(t.d.HERE/'deploy_309.py')))
        for name,h in t.TOOLS.items():
            t.read(t.d.HERE/name,h)
        self.assertEqual(len(self.exclude),4)

    def test_unbound(self):
        with patch.object(t,'SOURCE',''):
            self.assertRaises(ValueError,t.plan)
        with patch.object(t,'SELF',Path('/tmp/never-a-live-operator.py')):
            self.assertRaises(ValueError,t._context)

    def test_separate_release_identity(self):
        pins=dict(SOURCE='1'*40,MANIFEST='2'*64,ELF='3'*64,IMAGE=t.sha(self.app),PACKAGE='4'*64,
                  LENGTH=len(self.app),AFTER=t.sha(self.after[:t.SPAN]),WHOLE=t.sha(self.after))
        facts=dict(source=pins['SOURCE'],manifest=pins['MANIFEST'],elf=pins['ELF'],signed=pins['IMAGE'],
                   package=pins['PACKAGE'],length=pins['LENGTH'],application=pins['AFTER'],
                   expected_readback=pins['WHOLE'])
        with patch.multiple(t,**pins),patch.object(t,'_candidate',return_value=(facts,self.after)):
            plan=t.plan()
            self.assertEqual((plan['pre_reads'],plan['installs'],plan['retries']),(2,1,0))
            self.assertEqual(plan['restore_prefix_sha256'],t.hist.RS)
            self.assertFalse(plan['automatic_restore'])
            self.assertTrue(plan['prior_normal_release'])
            with patch.object(t,'IMAGE','5'*64):
                self.assertRaises(ValueError,t.plan)
            with patch.object(t,'LENGTH',t.SPAN+1):
                self.assertRaises(ValueError,t.plan)

    def test_config(self):
        driver=dict(self.ref['driver_command'])
        argv=driver['argv']
        driver['argv']=argv[:2]+[t.BUILD.name]+argv[3:]+['--vendor-turn']
        m=dict(self.ref,driver_command=driver,vendor_turn_version=1)
        audit=json.loads((t.shared.BUILD/'query-responder-link-audit.json').read_bytes())
        t._config(m,driver,audit)
        for changed in [dict(m,pcm_period_us=5000),dict(m,vendor_turn_version=True),
                        dict(m,query_restart_frames=[300]),dict(m,extra=True)]:
            self.assertRaises(ValueError,t._config,changed,driver,audit)
        self.assertRaises(ValueError,t._config,m,self.ref['driver_command'],audit)
        self.assertRaises(ValueError,t._config,m,driver,dict(audit,extra=False))
        audit.pop(next(iter(audit)))
        self.assertRaises(ValueError,t._config,m,driver,audit)

    def test_old_isolated_boot(self):
        boot=t.old.verify_boot(self.old_boot,t=SimpleNamespace(TRIAL=self.rq))
        self.assertIs(boot['confirmed'],True)
        uart=(self.rq/'boot309/23121309.uart.bin').read_bytes()
        t.window.marker(uart)
        self.assertRaises(ValueError,t.d.boot_status,uart+b'[AUDIOCTRL] CONNECTION x\n')
        with self.assertRaises((ValueError,RuntimeError)):
            t.window.marker(uart.replace(b'QUERY_RESTART version=1 ',b'NO_QUERY '))

    def fixture(self):
        # No old trial is writable. Fake receipts live only in a temporary test directory.
        tmp=tempfile.TemporaryDirectory(dir='/tmp',prefix='turn-evidence-test-')
        self.addCleanup(tmp.cleanup)
        w=Path(tmp.name)
        fake=dict(synthetic=True,serial=t.SERIAL,trial=w.name)
        mods=patch.multiple(t,TRIAL=w,LENGTH=len(self.app),AFTER=t.sha(self.after[:t.SPAN]),
                            WHOLE=t.sha(self.after),IMAGE=t.sha(self.app))
        mods.start()
        self.addCleanup(mods.stop)
        p=SimpleNamespace(plan=fake,before=self.before,after=self.after,TRIAL=w,BUILD=t.BUILD,exclude=self.exclude)
        t.once(w/'t-plan.json',fake)
        self.w,self.p,self.bound=w,p,t.binding(p)
        t._stage(())

    def point(self,i,n=None):
        n=n or str(i)*32
        tag,cmd,cfg=t._batch(i,self.bound,n)
        self.assertEqual(cfg.count(b' 0x230000 0x19b000\n'),1)
        self.assertNotIn(b' 0x19a000',cfg)
        o=self.w/t.STEPS[i]
        o.mkdir()
        # Only render the existing text template into the temporary directory.
        actual=t.d.t.ap1_read_command(t.SERIAL,{'application':(t.SCOPE[0],t.TOTAL)},o,
                                      read_commands=('echo '+tag,))
        self.assertEqual((cmd,cfg),(actual,(o/'readback.cfg').read_bytes()))
        t.once(o/'command.json',cmd)
        (o/'application.bin').write_bytes(self.before if i<2 else self.after)
        (o/'openocd.log').write_text('SYNTHETIC TEST ONLY\nCODE_BEGIN=running\n'
            f'dumped 1683456 bytes in 1s (synthetic)\nDump image success!\n{tag}\n'
            'CODE_END=running\nshutdown command invoked\n')
        t.once(o/'result.json',t._proof(self.p,i,self.bound,n,0))
        return t._receipt(self.p,i,self.bound)

    def prepare(self):
        self.fixture()
        self.point(0)
        t._stage(t.STEPS[:1])
        self.point(1)
        t._stage(t.STEPS[:2])
        rec=t._rollback(self.p,self.bound,save=True)
        t._stage((*t.STEPS[:2],'rollback309'))
        self.assertEqual(rec,t._rollback(self.p,self.bound))
        return rec

    def test_fresh_markers(self):
        self.fixture()
        self.point(0)
        self.point(1,'0'*32)
        self.assertRaises(ValueError,t._pre,self.p,self.bound)
        self.assertRaises(ValueError,self.point,2,sorted(self.exclude)[0])

    def test_trace_and_scope(self):
        self.prepare()
        self.point(2)
        f=self.w/'readback309/openocd.log'
        raw=f.read_bytes()
        for old,new in [(b'1683456',b'1679360'),(b'CODE_END=running',b'CODE_END=halted'),
                        (b'TURN_2',b'RETAIN_2'),(b'TURN_2',b'TURN_1'),
                        (self.bound.encode(),t.hist.COLD.encode()),
                        (b'CODE_BEGIN=',b'Error: bad\nCODE_BEGIN='),
                        (b'CODE_BEGIN=',b'READBACK_FAILED=1\nCODE_BEGIN='),
                        (b'Dump image success!',b'Dump image success!\nDump image success!')]:
            f.write_bytes(raw.replace(old,new))
            self.assertRaises(ValueError,t._proof,self.p,2,self.bound,'2'*32,0)
        f.write_bytes(raw)
        for rc in (False,1):
            self.assertRaises(ValueError,t._proof,self.p,2,self.bound,'2'*32,rc)

    def test_changed_bytes(self):
        self.prepare()
        self.point(2)
        for i,name in enumerate(t.STEPS):
            f=self.w/name/'application.bin'
            raw=f.read_bytes()
            for address in (0,t.hist.OLD_SPAN,t.SPAN-1,t.SPAN,t.TOTAL-1):
                with f.open('r+b') as fp:
                    fp.seek(address)
                    fp.write(bytes([raw[address]^1]))
                self.assertRaises(ValueError,t._receipt,self.p,i,self.bound)
                f.write_bytes(raw)
            f.write_bytes(raw[:-4096])
            self.assertRaises(ValueError,t._receipt,self.p,i,self.bound)
            f.write_bytes(raw)
        self.assertRaises(ValueError,t.hist.expected,self.app,self.before[:t.SPAN]+b'\xff'*4096)

    def test_rollback_material(self):
        rec=self.prepare()
        r=self.w/'rollback309'
        self.assertFalse(rec['automatic_restore'])
        self.assertEqual((r/'application.bin').read_bytes()+(r/'guard.bin').read_bytes(),self.before)
        self.assertEqual(t.sha((r/'application.bin').read_bytes()),t.hist.RS)
        self.assertRaises(FileExistsError,t._rollback,self.p,self.bound,save=True)
        self.assertRaises(ValueError,t._stage,())
        self.point(2)
        self.assertEqual(t._receipt(self.p,2,self.bound)['guard_page'],t.GUARD)
        self.assertRaises(ValueError,t._stage,(*t.STEPS[:2],'rollback309'))
        for item in ('application.bin','guard.bin','result.json'):
            f=r/item
            raw=f.read_bytes()
            f.write_bytes(raw[:-1])
            self.assertRaises(ValueError,t._rollback,self.p,self.bound)
            f.write_bytes(raw)

    def test_changed_command_or_readback(self):
        self.prepare()
        self.point(2)
        for i,name in enumerate(t.STEPS):
            for key in ('command.json','readback.cfg','application.bin','openocd.log','result.json'):
                f=self.w/name/key
                raw=f.read_bytes()
                f.write_bytes(raw[:-2])
                self.assertRaises(ValueError,t._receipt,self.p,i,self.bound)
                f.write_bytes(raw)
        (self.w/'confirm309/foreign').touch()
        self.assertRaises(ValueError,t._pre,self.p,self.bound)

    def test_missing_or_redirected(self):
        self.fixture()
        self.point(0)
        with self.assertRaises((ValueError,FileNotFoundError)):
            t._rollback(self.p,self.bound,save=True)
        self.assertFalse((self.w/'rollback309').exists())
        (self.w/t.STEPS[1]).symlink_to(self.w/t.STEPS[0],target_is_directory=True)
        self.assertRaises(ValueError,t._stage,t.STEPS[:2])
        self.assertRaises(ValueError,t._files,t.STEPS[1])

    def test_synthetic_receipt_replay(self):
        # In-memory image-size labels, a historical cold boot and simulated terminal text.
        # No firmware written to disk. The unbound profile is replaced only for this test.
        self.prepare()
        w=self.w
        boot=w/'boot309'
        boot.mkdir()
        for key in sorted(t.FILES['boot309']-{'result.json'}):
            (boot/key).write_bytes((self.rq/'boot309'/key).read_bytes())
        status=t.d.boot_status((boot/'23121309.uart.bin').read_bytes())
        t.once(boot/'result.json',dict(status,plan_sha256=self.bound))
        out=w/'flash309'
        out.mkdir()
        t.once(out/'devices.json',t.d.rf.mapping())
        (out/'reset.log').write_bytes(b'SYNTHETIC\nRESET_ASSERTED\nRESET_RELEASED\n')
        (out/'flash.log').write_bytes(b'SYNTHETIC\nCRC verification passed\nFound 2 partition(s)\n'
            b'loaderboot.bin @ 0x00000000 (31808 bytes) (LoaderBoot)\n'+
            f'ws63-audio-sign.bin @ 0x00230000 ({len(self.app)} bytes)\n'.encode()+
            b'Flashing completed successfully!\n')
        fw=b'#'*31940+self.app+b'#'*16
        original=t.read
        def reader(path,digest=None):
            if path in (t.BUILD/t.d.APP,t.BUILD/t.d.PKG):
                raw=self.app if path.name==t.d.APP else fw
                self.assertEqual(t.sha(raw),digest)
                return raw
            return original(path,digest)
        port=json.loads((self.rq/'flash309/metadata.json').read_bytes())['flash'][2]
        with patch.object(t,'read',reader), patch.object(t,'PACKAGE',t.sha(fw)), \
                patch.object(t,'profile',return_value=self.p):
            meta=t.transfer(self.p,self.bound,port)
            self.assertEqual(meta['application_end'],0x3ca000)
            self.assertEqual(meta['read_scope'],[0x230000,0x3cb000])
            self.assertRaises(ValueError,t.transfer,self.p,self.bound,'invalid-port')
            t.once(out/'metadata.json',dict(meta,phase='finished',terminal=True,reset_exit=0,flash_exit=0))
            self.point(2)
            result=t.verified(self.p,self.bound)
            self.assertEqual(len(result['evidence_sha256']),26)
            t.once(w/'installed.json',result)
            self.assertEqual(result,t.verified_install())
            (w/'observe').mkdir()
            self.assertEqual(result,t.verified_install())
            with (out/'flash.log').open('ab') as log:
                log.write(b'added after seal\n')
            self.assertRaises(ValueError,t.verified_install)

    def test_preserve_receipt_after_media(self):
        self.prepare()
        self.point(2)
        # Check the evidence set only. Placeholder contents cannot prove an install.
        for name in ('boot309','flash309'):
            (self.w/name).mkdir()
            for item in t.FILES[name]:
                (self.w/name/item).touch()
        (self.w/'installed.json').touch()
        paths=t.evidence_files()
        self.assertEqual(len(paths),28)
        self.assertEqual({p.relative_to(self.w).parts[0] for p in paths},t.INSTALL_FILES)
        (self.w/'observe').mkdir()
        self.assertEqual(paths,t.evidence_files())
        self.assertRaises(ValueError,t._stage,tuple(t.INSTALL_FILES-{'t-plan.json'}))
        (self.w/'flash309/reset.log').unlink()
        self.assertRaises(ValueError,t.evidence_files)


if __name__=='__main__':
    unittest.main(verbosity=2)
