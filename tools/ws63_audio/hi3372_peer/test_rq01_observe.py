"""Read-only host controls. The simulated G envelope is never a real RQ01 receipt."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import rq01_observe as r

o=r.o
q=r.release
OLD_IDLE='52b3db1c4dd939e631eb756ae2368df6e0dd51b7e42db1852a68985361591b36'
OLD_END='10a2a27dc3af8df94afad0150b168b7db3f61a103b1bc8d6da2379c63331e9f9'
OLD_T='c2792bc5edbf86a5a9a8888e29364e80d7e810c7f5f333423909f4eda6eb6aa2'
SCRIPT='d101802f855f605c489e7db2fc11bd5cc14c13ccab167ce30a08a9eb12fdd9ac'


def save(path,value):
    path.write_text(json.dumps(value,indent=2)+'\n')


class Readout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=r.objects()
        _,cls.image=q.images()
        cls.raw=q.read(r.SOURCE.parent/'observe/23121309.uart.bin',OLD_T)

    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name).resolve()/'ws63-audio'
        self.w=self.root/'hi3372-restart-queue-20261228'
        install=self.root/'synthetic-g'
        self.w.mkdir(parents=True)
        (install/'flash3372').mkdir(parents=True)
        (install/'flash3372/after.bin').write_bytes(self.image)
        for mod,k,v in ((o,'RQ01',self.w),(r,'W',self.w),(r,'INSTALL',install)):
            x=patch.object(mod,k,v)
            x.start()
            self.addCleanup(x.stop)
        script=r.program()
        self.assertEqual(q.sha(script),SCRIPT)
        r.spec().tcl.write_bytes(script)
        save(self.w/'plan.json',dict(test_only=True,trial=self.w.name))
        self.meta=dict(trial=self.w.name,serial=o.g.PROBE,plan_sha256=r.sha(self.w/'plan.json'),
                       tcl_sha256=SCRIPT,hi3372_signed_sha256=q.SIGNED,hi3372_elf_sha256=q.ELF,
                       controller_sha256=r.CONTROLLER,signed=q.SIGNED,previous_sha256=q.prior.FULL,
                       flash_sha256=q.FULL,manifest_sha256=r.RELEASE_MANIFEST)

    def snap(self,stage):
        idle=stage=='idle'
        out=o.outdir(self.w,stage)
        out.mkdir()
        base=o.outdir(r.SOURCE.parent,stage)
        old=json.loads(q.read(base/'result.json',OLD_IDLE if idle else OLD_END))
        for name,(_,_,n) in self.rows.items():
            raw=bytes(n) if name==r.RECORD else q.read(base/(name+'.bin'),old[name+'_sha256'])
            self.assertEqual(len(raw),n,name)
            (out/(name+'.bin')).write_bytes(raw)
        for key,b in r.references().items():
            for kind in ('expected','live'):
                (out/f'{key}-{kind}-code-info.bin').write_bytes(b)
        state='state 1 authenticated 1 allrunning 1 allhalted 0 done'
        records=['mock serial='+r.g.PROBE,'BEFORE='+state]
        sizes=[72,72]+[n for _,_,n in self.rows.values()]
        for n in sizes:
            records.extend([f'dumped {n} bytes in {1 if idle else 2}.000s synthetic','Dump image success!'])
        records+=['AFTER='+state,'PEER_STAGE_OK='+stage]
        (out/'records.log').write_text('\n'.join(records)+'\n')
        op=dict(self.meta,stage=stage,confirmed=False,record_capture_ns=10 if idle else 40)
        if not idle:
            (out/'uart.bin').write_bytes(b'synthetic G observation')
            save(out/'window.json',dict(self.meta,stage='boot',confirmed=True,boot_exit=0,
                pmu_launch_ns=20,window_end_monotonic_ns=30,uart_sha256=r.sha(out/'uart.bin')))
            op.update(failed_window=True,idle_sha256=r.sha(o.outdir(self.w,'idle')/'result.json'),
                      g_window_sha256=r.sha(out/'window.json'),pmu_launch_ns=20,uart_sha256=r.sha(out/'uart.bin'))
        save(out/(stage+'-operation.json'),op)
        hashes=r.raw_witness(self.w,stage)
        self.assertNotIn('record_decode_error',hashes)
        save(out/'result.json',op|hashes|dict(snapshot_exit=0,snapshot_verified=True,confirmed=idle))
        return out

    def test_layout_and_pre_init_only(self):
        self.assertEqual(o.layout(self.w),self.rows)
        self.assertEqual((len(self.rows),sum(row[2] for row in self.rows.values())),(49,13539))
        self.assertEqual(self.rows[r.RECORD],('hi3372_restart_queue',0x6000f7c0,648))
        old=q.read(r.SOURCE,r.TEMPLATE)
        prior={line.split()[0]:int(line.split()[2],16) for line in
               old.decode().split('set objects {\n')[1].split('\n}\n')[0].splitlines()}
        self.assertEqual(sum(self.rows[k][1]!=a for k,a in prior.items()),42)
        self.assertEqual(r.program().split(b'\n}\n',1)[1],old.split(b'\n}\n',1)[1])
        self.assertEqual(o.g_signed(self.w),q.SIGNED)
        self.assertEqual(o.g_image(self.w),self.image)
        for stage in ('idle','boot','retired'):
            # Tcl exits before init, including when stage is named boot.
            self.assertEqual(o.preflight(self.w,stage),f'MEDIA_VALID {stage} 196')
        self.assertRaises(ValueError,r.layout,o.RETAINED)
        for legacy in o.BOOT_PAIR:
            self.assertRaises(ValueError,r.layout,legacy)
        with patch.object(r.review.window,'TCL',r.spec().tcl):
            self.assertRaises(ValueError,r.review.window.layout)
        r.spec().tcl.write_bytes(old)
        self.assertRaises(ValueError,o.layout,self.w)

    def test_sealed_old_records_with_synthetic_absent_queue_keep_the_fault(self):
        self.snap('idle')
        row,data=r.extract(self.w,'idle',self.meta)
        self.assertTrue(row['confirmed'])
        self.assertEqual(len(data),49)
        self.snap('retired')
        row,data=r.extract(self.w,'retired',self.meta)
        self.assertFalse(row['confirmed'])
        self.assertIsNone(row['normal_release'])
        joint=r.combined(data.__getitem__,self.raw)
        queue=joint.pop('restart_queue')
        self.assertEqual(queue['relation'],'unknown')
        self.assertEqual(joint,r.review.combined(data.__getitem__,self.raw))
        self.assertFalse(joint['lifecycle']['g_group_removed'])
        self.assertFalse(joint['lifecycle']['t_normal_exit'])
        self.assertFalse(joint['g']['resources']['member_credit'])
        self.assertFalse(joint['g']['resources']['retired'])
        del data[r.RECORD]
        self.assertRaises(KeyError,r.combined,data.__getitem__,self.raw)

    def test_old_image_mixed_layout_and_shared_files_rejected(self):
        folder=self.snap('idle')
        old=o.outdir(r.SOURCE.parent,'idle')
        path=folder/'acpu-live-code-info.bin'
        actual=path.read_bytes()
        path.write_bytes(r.read(old/path.name))
        self.assertRaises(ValueError,r.raw_witness,self.w,'idle')
        path.write_bytes(actual)
        with patch.object(r,'INSTALL',q.g.INSTALL):
            self.assertRaises(ValueError,r.image)
        path=folder/'restart-queue.bin'
        path.write_bytes(r.queue.HEADER.pack(r.queue.MAGIC,648)+bytes(640))
        self.assertRaises(ValueError,r.raw_witness,self.w,'idle')
        path.write_bytes(bytes(648))
        copy=self.root/'duplicate'
        copy.hardlink_to(path)
        self.assertRaises(ValueError,r.raw_witness,self.w,'idle')
        copy.unlink()
        (folder/'early-owner.bin').write_bytes(b'')
        self.assertRaises(ValueError,r.raw_witness,self.w,'idle')
        (folder/'early-owner.bin').unlink()
        path.unlink()
        self.assertRaises(ValueError,r.raw_witness,self.w,'idle')

    def test_stage_digest_range_and_mixed_receipts(self):
        self.snap('idle')
        out=self.snap('retired')
        for key,value in (('signed',q.g.SIGNED),('hi3372_elf_sha256',r.review.window.G_ELF),
                          ('flash_sha256',q.g.FULL),('tcl_sha256',r.TEMPLATE),('trial',o.RETAINED.name)):
            self.assertRaises(ValueError,r.extract,self.w,'retired',self.meta|{key:value})
        for name in ('restart-queue.bin','owner-paths.bin','media-credit-tail.bin','uart.bin',
                     '../hi3372-boot-records/restart-queue.bin'):
            p=out/name
            original=p.read_bytes()
            p.write_bytes(bytes([original[0]^1])+original[1:])
            self.assertRaises(ValueError,r.extract,self.w,'retired',self.meta)
            p.write_bytes(original)
        p=out/'records.log'
        p.write_bytes(p.read_bytes().replace(b'dumped 648 bytes',b'dumped 644 bytes',1))
        self.assertRaises(ValueError,r.extract,self.w,'retired',self.meta)

    def test_synthetic_nonempty_queue_cannot_turn_fault_into_release(self):
        from test_restart_queue import fixture
        raw,joint=fixture()
        joint['lifecycle']=dict(g_group_removed=False,t_normal_exit=False)
        before=deepcopy(joint)
        with patch.object(r.review,'combined',return_value=joint):
            result=r.combined({r.RECORD:bytes(raw)}.__getitem__,b'')
        diag=result.pop('restart_queue')
        self.assertEqual(diag['relation'],'same_projection')
        self.assertEqual(diag['windows'][1]['classification'],'past_before_earliest_supply')
        self.assertEqual(result,before)
        self.assertEqual(joint,before)

    def test_live_lease_pins_trial_process_and_no_capture(self):
        self.assertRaises(ValueError, o.require_armed, self.w)
        arm=self.w/'observe-attempt'
        arm.mkdir()
        plan=r.sha(self.w/'plan.json')
        for pid,h in ((r.os.getpid()+1,plan),(r.os.getpid(),'0'*64)):
            save(arm/'owner.json',dict(plan=h,pid=pid))
            self.assertRaises(ValueError,o.require_armed,self.w)
        save(arm/'owner.json',dict(plan=plan,pid=r.os.getpid()))
        o.require_armed(self.w)
        (self.w/'passive-transition').mkdir()
        self.assertRaises(ValueError,o.require_armed,self.w)

    def test_legacy_gate_never_calls_rq01(self):
        with patch.object(o,'_rq01',side_effect=AssertionError('crossed gate')):
            self.assertEqual(o.g_signed(o.RETAINED),q.g.SIGNED)
            for arm in o.BOOT_PAIR:
                self.assertEqual(o.g_signed(arm),q.prior.SIGNED)
        self.assertRaises(ValueError,r.extract,self.w,'boot',self.meta)


if __name__=='__main__':
    unittest.main()
