"""Synthetic symbols and packet headers, archived records, only pre-init Tcl. No probe."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import restart_slots_observe as r
from media_observe import once, sha

o,release=r.o,r.release


class Readout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=r.old.objects() | {r.RECORD:('hi3372_restart_slots',0x6001ffc0,64)}
        cls.symbols='\n'.join(f' {i}: {a:08x} {n} OBJECT LOCAL DEFAULT 7 {sym}'
                              for i,(sym,a,n) in enumerate(cls.rows.values(),1))

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()/'ws63-audio'
        self.w=self.root/'hi3372-restart-slots-20261228'
        build=self.root/'fake-build'
        install=self.root/'fake-p2'
        self.w.mkdir(parents=True)
        (install/'flash3372').mkdir(parents=True)
        build.mkdir()
        elf=build/'application.elf'
        elf.write_bytes(b'SYNTHETIC ONLY: not an ELF')
        self.link=dict(elf_sha256=sha(elf),native_layout={
            s:dict(address=hex(a),size=n) for s,a,n in self.rows.values()})
        once(build/'dispatch-link.json',self.link)
        # No valid image. Exercise only the exact 72 B code witness projection.
        data=bytearray(release.SIZE)
        data[r.g.CODE_INFO]=b'\x2d\x2d\x0f\x4b'+b'X'*68
        signed=build/'application_signed.bin'
        signed.write_bytes(data[:-32])
        full=install/'flash3372/after.bin'
        full.write_bytes(data)
        for mod,k,v in ((o,'RS01',self.w),(r,'W',self.w),(release,'W',self.w),(r,'INSTALL',install),
                        (r,'BUILD',build),(release,'ELF',sha(elf)),(release,'FULL',sha(full)),
                        (release,'SIGNED',sha(signed)),(release,'AUDIT',sha(build/'dispatch-link.json')),
                        (r.deploy,'RELEASE_MANIFEST','a'*64)):
            self.enterContext(patch.object(mod,k,v))
        self.enterContext(patch.object(r.subprocess,'check_output',return_value=self.symbols))
        self.script=r.program()
        r.spec().tcl.write_bytes(self.script)
        once(self.w/'plan.json',dict(trial=self.w.name,synthetic=True))
        self.info=dict(trial=self.w.name,serial=r.g.PROBE,plan_sha256=sha(self.w/'plan.json'),
                       tcl_sha256=sha(r.spec().tcl),hi3372_signed_sha256=release.SIGNED,
                       hi3372_elf_sha256=release.ELF,controller_sha256=r.CONTROLLER,signed=release.SIGNED,
                       previous_sha256=release.BEFORE,flash_sha256=release.FULL,extension_sha256=release.EXT,
                       predecessor_readback_sha256=release.rq.FULL,manifest_sha256=r.deploy.RELEASE_MANIFEST)

    def snap(self,stage,slots=bytes(64)):
        idle=stage=='idle'
        out=o.outdir(self.w,stage)
        out.mkdir()
        prior=o.outdir(r.old.W,stage)
        old=o.get(prior/'result.json')
        for name,(_,_,n) in self.rows.items():
            b=slots if name==r.RECORD else release.read(prior/(name+'.bin'),old[name+'_sha256'])
            self.assertEqual(len(b),n)
            (out/(name+'.bin')).write_bytes(b)
        for key,b in r.references().items():
            for k in ('expected','live'):
                (out/f'{key}-{k}-code-info.bin').write_bytes(b)
        state='DMSTATUS 0x00000c82 authenticated 1 allrunning 1 allhalted 0 ok'
        trace=['mock serial='+r.g.PROBE,'BEFORE='+state]
        for z in [72,72]+[n for _,_,n in self.rows.values()]:
            trace.extend([f'dumped {z} bytes in {1 if idle else 2}.0s synthetic','Dump image success!'])
        trace+=['AFTER='+state,'PEER_STAGE_OK='+stage]
        (out/'records.log').write_text('\n'.join(trace)+'\n')
        op=dict(self.info,stage=stage,confirmed=False,record_capture_ns=10 if idle else 40)
        if not idle:
            (out/'uart.bin').write_bytes(b'SYNTHETIC')
            once(out/'window.json',dict(self.info,stage='boot',confirmed=True,boot_exit=0,
                pmu_launch_ns=20,window_end_monotonic_ns=30,uart_sha256=sha(out/'uart.bin')))
            op.update(failed_window=True,idle_sha256=sha(o.outdir(self.w,'idle')/'result.json'),
                      g_window_sha256=sha(out/'window.json'),pmu_launch_ns=20,uart_sha256=sha(out/'uart.bin'))
        once(out/(stage+'-operation.json'),op)
        hashes=r.raw_witness(self.w,stage)
        self.assertNotIn('record_decode_error',hashes)
        once(out/'result.json',op|hashes|dict(snapshot_exit=0,snapshot_verified=True,confirmed=idle))
        return out

    def test_exact_route_and_preinit(self):
        self.assertEqual(o.layout(self.w),self.rows)
        self.assertEqual(len(self.rows),50)
        self.assertEqual(sum(z for _,_,z in self.rows.values()),13603)
        self.assertEqual(self.script.split(b'\n}\n',1)[1],r.read(r.SOURCE).split(b'\n}\n',1)[1])
        for stage in ('idle','boot','retired'):
            self.assertEqual(o.preflight(self.w,stage),f'MEDIA_VALID {stage} 200')
        with patch.object(o,'_rs01',side_effect=AssertionError('wrong dispatch')):
            self.assertEqual(o.g_signed(o.RQ01),r.old.release.SIGNED)
            self.assertEqual(o.profile(o.RQ01).tcl,r.SOURCE)
        for wrong in (o.RQ01,o.RETAINED,*o.BOOT_PAIR):
            self.assertRaises(ValueError,r.layout,wrong)
        r.spec().tcl.write_bytes(r.read(r.SOURCE))
        self.assertRaises(ValueError,o.layout,self.w)

    def test_unbound_or_mixed_elf(self):
        tail=self.symbols.splitlines()[-1]
        for symbol in (self.symbols+'\n'+tail,self.symbols.replace(tail,''),
                       self.symbols.replace(tail,tail.replace('64 OBJECT','63 OBJECT')),
                       self.symbols.replace(tail,tail.replace('6001ffc0','6001ffc1'))):
            self.assertRaises(ValueError,r._resolve,symbol,self.link)
        sym,a,_=self.rows['restart-queue']
        self.link['native_layout']['hi3372_restart_slots']['address']=hex(a)
        self.assertRaises(ValueError,r._resolve,self.symbols,self.link)
        self.assertRaises(ValueError,r._resolve,self.symbols.replace('6001ffc0',f'{a:x}'),self.link)
        with patch.object(release,'ELF',None):
            self.assertRaises(ValueError,r.program)

    def test_retired_zero_does_not_rewrite_the_fault(self):
        self.snap('idle')
        self.assertTrue(r.extract(self.w,'idle',self.info)[0]['confirmed'])
        out=self.snap('retired')
        row,data=r.extract(self.w,'retired',self.info)
        self.assertFalse(row['confirmed'])
        self.assertIsNone(row['normal_release'])
        self.assertEqual(len(data),50)
        self.assertIsNone(r.slots(data[r.RECORD]))
        for field in ('extension_sha256','predecessor_readback_sha256','manifest_sha256','flash_sha256'):
            self.assertRaises(ValueError,r.extract,self.w,'retired',self.info|{field:'f'*64})
        path=out/'restart-slots.bin'
        path.write_bytes(r.SLOTS.pack(r.MAGIC,3,*[0]*14))
        self.assertRaises(ValueError,r.extract,self.w,'retired',self.info)

    def test_stage_and_header(self):
        raw=r.SLOTS.pack(r.MAGIC,1,374,100,200,1,0xa2,400,1,2,3,4,0,300,5,6)
        x=r.slots(raw)
        self.assertEqual((x['newbase'],x['begin_us'],x['member'],x['starts'],x['ends']),(374,100,0xa2,5,6))
        for status in (2,3,4,5,6):
            data=r.SLOTS.pack(r.MAGIC,status,*[0]*14)
            self.assertEqual(r.slots(data)['status'],status)
        for bad in (raw[1:],bytes(65),bytes(4)+raw[4:],raw[:4]+b'\x07'+raw[5:]):
            self.assertRaises(ValueError,r.slots,bad)
        self.assertRaises(ValueError,self.snap,'idle',raw)

    def test_live_code_alias_and_lease(self):
        out=self.snap('idle')
        (self.root/'alias').hardlink_to(out/'restart-slots.bin')
        self.assertRaises(ValueError,r.raw_witness,self.w,'idle')
        (self.root/'alias').unlink()
        (out/'acpu-live-code-info.bin').write_bytes(bytes(72))
        self.assertRaises(ValueError,r.raw_witness,self.w,'idle')
        self.assertRaises(ValueError,o.require_armed,self.w)
        arm=self.w/'observe-attempt'
        arm.mkdir()
        once(arm/'owner.json',dict(pid=r.old.os.getpid(),plan=sha(self.w/'plan.json')))
        o.require_armed(self.w)
        (self.w/'observe-exits.json').touch()
        self.assertRaises(ValueError,o.require_armed,self.w)


if __name__=='__main__':
    unittest.main()
