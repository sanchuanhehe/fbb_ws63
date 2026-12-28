"""Host-only, no SDK operation. No real serial/session/subprocess in simulated cases."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
import unittest

sys.dont_write_bytecode=True
import deploy_309_public as p

HERE=Path(__file__).resolve().parent
if p.SELF!=HERE/'deploy_309_public.py' or HERE!=p.PEER:
    raise ValueError('expected repository operator')
d=p.d
OLD_BOOT=p.read(p.OLD/'boot309/23121309.uart.bin')
MOCK_BOOT=OLD_BOOT.replace(p.KAT,p.KAT+b'\r\n'+p.LONG)


class Public(unittest.TestCase):
    def test_unfrozen(self):
        with patch.object(p,'FROZEN',None),patch.object(p,'prior',side_effect=AssertionError('no predecessor IO')):
            for step in ('plan','preimage','install','check'):
                self.assertRaisesRegex(ValueError,'not frozen',p.execute,step)
        with patch.object(p,'SELF',HERE/'draft'):
            self.assertRaisesRegex(ValueError,'reviewed installation',p.physical_gate,{},'')
        for name,pin in p.HS_PINS.items():
            d.read(d.t.HS/name,pin)

    def test_profile(self):
        old=d.document(p.STOCK.build/'manifest.json')
        command=d.document(p.STOCK.build/'driver-command.json')
        driver=deepcopy(command)
        driver['argv'][2]=p.BUILD.name
        manifest=dict(old,driver_command=driver,vendor_receipt_long_version=1)
        p.profile(manifest,driver,old,command)
        for change in ({'vendor_receipt_long_version':True},{'query_native_auth':False},
                       {'vendor_ac2_version':2},{'vendor_parent_iv_version':1},{'pcm_sdu_bytes':321}):
            with self.subTest(changed=tuple(change)),self.assertRaises(ValueError):
                p.profile(dict(manifest,**change),driver,old,command)
        bad=deepcopy(driver);bad['argv'].append('--vendor-ac1')
        self.assertRaises(ValueError,p.profile,manifest,bad,old,command)

    def test_frozen_identity(self):
        old=d.document(p.STOCK.build/'manifest.json')
        driver=d.document(p.STOCK.build/'driver-command.json')
        driver['argv'][2]=p.BUILD.name
        manifest=dict(old,driver_command=driver,vendor_receipt_long_version=1,files={})
        with tempfile.TemporaryDirectory() as tmp,patch.object(p,'BUILD',Path(tmp)/p.BUILD.name):
            p.BUILD.mkdir()
            def changed(name,data):
                (p.BUILD/name).write_bytes(data)
                manifest['files'][name]=dict(size=len(data),sha256=p.sha(data))
                (p.BUILD/'manifest.json').write_bytes(p.canonical(manifest))
            changed('driver-command.json',p.canonical(driver))
            changed('query-responder-link-audit.json',p.canonical({'test':True}))
            changed('ws63-audio.elf',p.KAT+p.LONG)
            sign=b'B'*(p.STOCK.length+64)
            pkg=b'P'*31940+sign+b'F'*16
            changed(d.APP,sign)
            changed(d.PKG,pkg)
            identity=p.execute('identity')
            with patch.object(p,'FROZEN',identity['identity_sha256']):
                result=p.execute('plan')
                self.assertEqual(result['candidate']['full'],p.sha(sign.ljust(p.SPAN,b'\xff')))
                self.assertEqual(result['candidate']['pad'],p.SPAN-len(sign))
                (p.BUILD/d.PKG).write_bytes(pkg[:-1]+b'X')
                self.assertRaisesRegex(ValueError,'manifest mismatch',p.execute,'plan')
                changed(d.PKG,pkg[:-1]+b'X')
                self.assertRaisesRegex(ValueError,'candidate changed',p.execute,'plan')
                changed(d.PKG,b'X'+pkg[:-1])
                self.assertRaisesRegex(ValueError,'package',p.execute,'identity')
                changed(d.PKG,pkg)
                changed('ws63-audio.elf',p.KAT)
                self.assertRaisesRegex(ValueError,'public test',p.execute,'identity')
                changed('ws63-audio.elf',p.KAT+p.LONG)
                changed('query-responder-link-audit.json',p.canonical({'test':False}))
                self.assertRaisesRegex(ValueError,'link audit',p.execute,'identity')
                changed('query-responder-link-audit.json',p.canonical({'test':True}))
                changed(d.APP,b'B'*(p.SPAN+1))
                self.assertRaisesRegex(ValueError,'span',p.execute,'identity')

    def test_boot(self):
        self.assertTrue(p.kat(MOCK_BOOT)['cleared'])
        p.cold_gate(OLD_BOOT)
        for wrong in (OLD_BOOT,MOCK_BOOT.replace(p.KAT,b''),MOCK_BOOT+p.LONG+b'\r\n',
                      MOCK_BOOT.replace(b'body_sha=1',b'body_sha=0'),
                      MOCK_BOOT.replace(b'cleared=1',b'cleared=0'),
                      MOCK_BOOT.replace(b'tag=1',b'tag=0'),MOCK_BOOT+MOCK_BOOT,
                      MOCK_BOOT.replace(b'event:4 status:0',b'event:4 status:2'),
                      MOCK_BOOT.replace(b'event:5 status:0',b'event:5 status:2'),
                      MOCK_BOOT.replace(b'[ACore] sle adv cbk in, event:4 status:0',b''),
                      MOCK_BOOT.replace(b'[ACore] sle adv cbk in, event:5 status:0',b''),
                      MOCK_BOOT.replace(p.KAT+b'\r\n'+p.LONG,p.LONG+b'\r\n'+p.KAT),
                      MOCK_BOOT.replace(b'stage=14',b'stage=4'),
                      MOCK_BOOT+b'[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\r\n',
                      MOCK_BOOT+b'[AUDIOCTRL] RF_RECEIPTS version=1 ready=1 irq=0\r\n'):
            self.assertRaises(ValueError,p.kat,wrong)

    def test_prior_requires_real_failure_and_quarantine(self):
        w=p.parked.RECEIPT
        proof=json.loads(p.read(w.out/'isolation.json',p.PRIOR_EXIT))
        for change in ({'normal_release':True},{'media_pass':True},{'quarantine':False},
                       {'objects':45},{'code_witnesses':1},{'t_cancelled_ticket':98},
                       {'t_public_balanced':True},{'t_accounted':True},{'snapshot_verified':False}):
            with self.subTest(change=tuple(change)),patch.object(p.parked,'verify',return_value=dict(proof,**change)), \
                 patch.object(d,'verify_ap1',side_effect=AssertionError('unexpected previous trial read')):
                self.assertRaises(ValueError,p.prior)

    def test_ap1_proof(self):
        old=b'A'*p.STOCK.length+b'\xff'*(p.SPAN-p.STOCK.length)
        binding='0'*64
        nonce='1'*32
        tag=p.marker(True,binding,nonce)
        log=('CODE_BEGIN=running\nDump image success!\n'+tag+'\nCODE_END=running\n').encode()
        with patch.object(p,'BEFORE',p.sha(old)):
            def proof(data=old,trace=log,rc=0):
                return p.ap1_record(True,binding,nonce,old,data,trace,rc,{})
            self.assertTrue(proof()['cpu_running_before_and_after'])
            for wrong in (log.replace(b'BEGIN=running',b'BEGIN=halted'),log.replace(b'END=running',b'END=halted'),
                          log+log,log+b'READBACK_FAILED=1\n',log.replace(b'PREIMAGE_',b'')):
                self.assertFalse(proof(trace=wrong)['cpu_running_before_and_after'])
            self.assertFalse(proof(rc=1)['cpu_running_before_and_after'])
            self.assertFalse(proof(old[:-1]+b'!')['erased_pad'])
            self.assertFalse(proof(old[:-1])['whole_range_matches'])
            self.assertFalse(proof(b'!'+old[1:])['same_signed_image'])

    def sequence(self,boot=MOCK_BOOT,stale=False,released=True,post_bad=False):
        calls=[]
        old=b'A'*p.STOCK.length+b'\xff'*(p.SPAN-p.STOCK.length)
        sign=b'B'*(p.STOCK.length+64)
        new=sign.ljust(p.SPAN,b'\xff')
        info=dict(build=p.BUILD.name,signed=p.sha(sign),full=p.sha(new),length=len(sign),
                  package='2'*64,application_range=p.SCOPE)
        expected=p.sha(p.canonical(info))
        mapdata=d.rf.mapping()
        field=mapdata[p.SERIAL]['uart']
        original=Path.resolve

        def resolve(path,*args,**kwargs):
            if str(path)==field:
                return Path('/dev/ttyUSB99')
            if str(path).startswith('/dev/'):
                raise AssertionError('device path touched')
            return original(path,*args,**kwargs)

        def record(path,value):
            path.write_bytes(p.canonical(value))

        def simulated_ap1(argv,*,stdout,stderr,timeout):
            pre=not calls
            self.assertEqual(argv,p.command(pre))
            out=p.apdir(pre)
            tag,=[line[5:] for line in (out/'readback.cfg').read_text().splitlines()
                  if line.startswith('echo PUBLIC_LONG_')]
            data=old if pre else new
            if (pre and stale) or (not pre and post_bad):
                data=data[:-1]+b'\0'
            (out/'application.bin').write_bytes(data)
            stdout.write(('CODE_BEGIN=running\nDump image success!\n'+tag+'\nCODE_END=running\n').encode())
            calls.append('pre' if pre else 'post')
            return SimpleNamespace(returncode=0)

        class Child:
            def __init__(self,cmd,*,stdout,stderr):
                self.pulse=cmd[0]==str(d.t.HS/'openocd')
                self.pid=999
                self.log=stdout
                if self.pulse:
                    calls.append('reset')
                    self.log.write(b'RESET_ASSERTED\n');self.log.flush()
                elif cmd[0]==str(d.FLASHER) and cmd[-1]==str(p.BUILD/d.PKG) and cmd[2]=='/dev/ttyUSB99':
                    calls.append('flash')
                    self.log.write(b'CRC verification passed\nFound 2 partition(s)\n'+
                                   f'ws63-audio-sign.bin @ 0x00230000 ({len(sign)} bytes)\n'.encode()+
                                   b'Flashing completed successfully!\n')
                else:
                    raise AssertionError('other process')
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def poll(self):return None
            def wait(self):
                if self.pulse and released:self.log.write(b'RESET_RELEASED\n')
                return 0

        class Passive:
            def __init__(self,out,*,coupler_rf):
                if not coupler_rf:raise AssertionError('wrong mapping')
                self.out=out
                self.mapping=d.rf.mapping(out)
            def __enter__(self):
                if self.mapping!={p.SERIAL:mapdata[p.SERIAL]}:raise AssertionError('other UART')
                return self
            def __exit__(self,*args):
                record(self.out/'timeline.json',[])
            def collect(self,seconds):
                if seconds!=30.0:raise AssertionError('wrong window')
                calls.append('listen')
                (self.out/'23121309.uart.bin').write_bytes(boot)

        # Keep all mocked evidence outside the repository and never access a device.
        with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
            base=Path(tmp)/p.TRIAL.name
            base.mkdir()
            stack.enter_context(patch.multiple(p,TRIAL=base,FROZEN=expected,BEFORE=p.sha(old),
                prior=lambda:old,candidate=lambda:(info,new),PEER=HERE,pin_tools=lambda:None))
            stack.enter_context(patch.object(Path,'resolve',resolve))
            stack.enter_context(patch.object(Path,'is_char_device',lambda path:str(path)=='/dev/ttyUSB99'))
            stack.enter_context(patch.object(p.subprocess,'run',simulated_ap1))
            stack.enter_context(patch.object(p.subprocess,'Popen',Child))
            stack.enter_context(patch.object(d.t,'Session',Passive))
            owner=stack.enter_context(patch.object(d,'owner_guard'))
            plan=p.execute('plan')
            record(base/'plan.json',dict(plan,fangge_actions=1))
            self.assertRaises(ValueError,p.execute,'preimage')
            self.assertEqual(calls,[])
            record(base/'plan.json',plan)
            self.assertRaisesRegex(ValueError,'missing or redirected',p.execute,'install')
            self.assertEqual(calls,[])
            if stale:
                self.assertRaises(ValueError,p.execute,'preimage')
                self.assertRaises(ValueError,p.execute,'install')
                self.assertEqual(calls,['pre'])
                return
            self.assertTrue(p.execute('preimage')['whole_range_matches'])
            self.assertRaises(ValueError,p.execute,'preimage')
            if boot==MOCK_BOOT and released and not post_bad:
                result=p.execute('install')
                self.assertTrue(result['complete_readback'])
                self.assertEqual(result,p.execute('check'))
                self.assertEqual(owner.call_count,5)
            else:
                self.assertRaises(ValueError,p.execute,'install')
            self.assertRaises(ValueError,p.execute,'install')
            self.assertRaises(ValueError,p.execute,'preimage')
            seen=['pre','reset','flash','listen']
            if released and b'[AUDIOCTRL] CONNECTION ' not in boot:
                seen.append('post')
                self.assertTrue((base/'readback309/result.json').is_file())
            self.assertEqual(calls,seen)

    def test_sequence(self):self.sequence()
    def test_stale_preimage(self):self.sequence(stale=True)
    def test_changed_postimage(self):self.sequence(post_bad=True)
    def test_single_failure_keeps_readback(self):self.sequence(OLD_BOOT)
    def test_early_negative_uses_readback_without_media_or_retry(self):
        prefix=OLD_BOOT.split(p.KAT)[0]+p.KAT+b'\r\n'
        failed=prefix+p.LONG.replace(b'frame_sha=1',b'frame_sha=0').replace(b'passed=1',b'passed=0')+b'\r\n'
        self.assertTrue(p.boot_record(failed)['stopped_before_control'])
        self.assertRaises(ValueError,p.kat,failed)
        self.sequence(failed)
        for bad in (prefix, failed+failed, failed+b'[ACore] unknown', failed+b'[AUDIOCTRL] CONNECTION x',
                    failed.replace(b'cleared=1',b'cleared=0'),failed.replace(b'frame_sha=0',b'frame_sha=1')):
            self.assertRaises(ValueError,p.boot_record,bad)
    def test_missing_reset_release(self):self.sequence(released=False)
    def test_connection_blocks_ap1(self):
        self.sequence(MOCK_BOOT+b'[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\r\n')


if __name__=='__main__':
    unittest.main(verbosity=2)
