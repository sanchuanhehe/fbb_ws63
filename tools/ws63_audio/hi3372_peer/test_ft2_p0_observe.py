"""Offline only. Real pinned ELF and archive. No probe, PMU, serial or board execution."""
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

import ft2_p0_observe as r
import test_ft2_read as fixtures


class Observer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=r.objects()
        cls.script=r.program()
        cls.tab='\n'.join(f' {i}: {a:08x} {n} OBJECT LOCAL DEFAULT 15 {sym}'
                           for i,(sym,a,n) in enumerate(cls.rows.values(),1))

    def test_exact_build(self):
        self.assertEqual((len(self.rows),sum(n for _,_,n in self.rows.values())),(52,13795))
        self.assertEqual(self.rows[r.EVENTS],('hi3372_ft2_events',0x60008eb0,96))
        self.assertEqual(self.rows[r.SED],('hi3372_ft2_sed',0x60007d28,96))
        self.assertEqual(self.script.split(b'\n}\n',1)[1],r.read(r.SOURCE).split(b'\n}\n',1)[1])
        self.assertEqual(r.media.profile(r.rs.W).tcl,r.SOURCE)
        self.assertEqual(r.o.profile(r.W).tcl,r.spec().tcl)
        self.assertRaises(ValueError,r.layout,r.rs.W)
        self.assertRaises(ValueError,r.layout,r.rs.old.W)

    def test_elf_guard(self):
        link=r.media.get(r.BUILD/'dispatch-link.json')
        self.assertEqual(r._resolve(self.tab,link),self.rows)
        last=self.tab.splitlines()[-1]
        for bad in (self.tab+'\n'+last,self.tab.replace(last,''),self.tab.replace(last,last.replace('96 OBJECT','95 OBJECT')),
                    self.tab.replace('60007d28','6001ffa1'),self.tab.replace('60007d28','60008eb0')):
            self.assertRaises(ValueError,r._resolve,bad,link)
        link['native_layout']['hi3372_ft2_sed']['address']='0x60008eb0'
        self.assertRaises(ValueError,r._resolve,self.tab,link)
        self.assertRaises(ValueError,r._resolve,self.tab.replace('60007d28','60008eb0'),link)
        del link['native_layout']['hi3372_ft2_sed']
        self.assertRaises(ValueError,r._resolve,self.tab,link)

    def test_local_only(self):
        # Build synthetic payload fields in memory. Prior raw records are immutable.
        old=r.media.outdir(r.rs.W,'retired')
        data={name:r.read(old/(name+'.bin')) for name in
              ('native-controller','native-member','connection','native-member-hci')}
        events=bytearray(fixtures.Fields().inputs(0)[0])
        struct.pack_into('<I',events,4,1)
        data[r.EVENTS]=events
        ctl=data['native-controller']
        wire=bytes.fromhex(r.g.native_controller_record(ctl)['set_wire'])
        self.assertEqual(ctl.count(wire),3)
        data['native-controller']=ctl.replace(wire,r.decoder.profile(0))
        trace=bytearray(data['native-member-hci'])
        for i,item in enumerate(r.g.native_member_hci_record(trace)['entries']):
            if item['stage']=='retire' and item['opcode'] in (0xa80f,0xa812):
                pos=20+40*(item['opcode']==0xa812)
                trace[46+20*i:54+20*i]=events[pos:pos+8]
        data['native-member-hci']=trace
        sed=bytearray(r.decoder.HEADER.pack(0x31503246,1,1,162,8,15,15,15)+bytes(80))
        a,b=bytearray(256),bytearray(320)
        struct.pack_into('<8I',a,0,0x31435349,1,256,1,1,162,4,0)
        for i,count in enumerate((0,0,1,32)):
            event=17*i+38
            struct.pack_into('<I8H',sed,16+20*i,event,*([0x4101,0x5a,0x4000,0x800]*2))
            struct.pack_into('<QQIII26xBB',a,32+56*i,10*i+1,10*i+2,count,event,event,1,0)
            struct.pack_into('<I',b,80*i,event)
        data.update({r.SED:sed,'install-check':a,'member-samples':b})
        report=r.evidence(data)
        self.assertTrue(report['dli']['pair_fields_match'] and report['host']['host_callbacks_matched'])
        self.assertTrue(report['sed']['complete'] and report['sed']['ft2_fields_at_all_points'])
        self.assertFalse(report['sed']['txpd_observed'])
        self.assertTrue(all(report[k] is None for k in ('normal_release','media_pass','t_reception','rf')))
        for blob,i in ((events,4),(events,8),(events,10),(sed,4),(sed,12),(sed,21)):
            blob[i]^=128
            self.assertRaises(ValueError,r.evidence,data)
            blob[i]^=128
        events[14]=1
        self.assertFalse(r.evidence(data)['dli']['pair_fields_match'])
        self.assertRaises(ValueError,r.evidence,data|{r.EVENTS:bytes(96)})
        b[80]^=1
        self.assertIsNone(r.evidence(data)['sed']['ft2_fields_at_all_points'])

    def fixture(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()/'ws63-audio'
        w=root/r.W.name
        w.mkdir(parents=True)
        build=root/r.release.BUILD.name/'bounded'
        build.mkdir(parents=True)
        install=root/r.INSTALL.name
        (install/'flash3372').mkdir(parents=True)
        app=r.read(r.BUILD/'application_signed.bin')
        (build/'application_signed.bin').write_bytes(app)
        prior=r.release.read(r.rs.INSTALL/'flash3372/after.bin',r.release.BEFORE)
        (install/'flash3372/after.bin').write_bytes(app+prior[len(app):])
        # Only a synthetic BT container with an archived 72-byte public witness.
        code=r.read(r.media.outdir(r.rs.W,'idle')/'bt-expected-code-info.bin')
        stub=root/'fake-controller'
        stub.write_bytes(bytes(r.g.CODE_INFO.start)+code)
        digest=r.sha(stub)
        for mod,k,v in ((r.media,'ART',root),(r.release,'ROOT',install),(r.release,'BUILD',build.parent),
                        (r.release,'W',w),(r.deploy,'RELEASE_MANIFEST','b'*64),(r.g,'BMIC_CONTROLLER',stub),
                        (r.g,'HI3372_CONTROLLER_PIN',digest),(r.rs,'CONTROLLER',digest),
                        (r.rs.old,'CONTROLLER',digest)):
            self.enterContext(patch.object(mod,k,v))
        spec=importlib.util.spec_from_file_location('_synthetic_ft2_p0_observe',r.__file__)
        fx=importlib.util.module_from_spec(spec)
        self.enterContext(patch.dict(sys.modules,{spec.name:fx}))
        spec.loader.exec_module(fx)
        self.enterContext(patch.object(fx,'objects',return_value=self.rows))
        self.x=fx
        fx.spec().tcl.write_bytes(self.script)
        fx.o.once(w/'plan.json',dict(trial=w.name,synthetic=True))
        self.info=dict(trial=w.name,serial=fx.g.PROBE,plan_sha256=fx.sha(w/'plan.json'),
            tcl_sha256=fx.PROFILE,hi3372_signed_sha256=fx.release.SIGNED,hi3372_elf_sha256=fx.release.ELF,
            controller_sha256=fx.CONTROLLER,signed=fx.release.SIGNED,previous_sha256=fx.release.BEFORE,
            flash_sha256=fx.release.FULL,manifest_sha256=fx.deploy.RELEASE_MANIFEST)

    def snap(self,stage,failed=False,stale=False):
        x=self.x
        idle=stage=='idle'
        out=x.o.outdir(x.W,stage)
        out.mkdir()
        prior=x.media.outdir(x.rs.W,stage)
        old=x.o.get(prior/'result.json')
        for name,(_,_,n) in self.rows.items():
            blob=bytes(n) if name in x.EXTRA else x.release.read(prior/(name+'.bin'),old[name+'_sha256'])
            if stale and name==x.SED:blob=b'\x01'+blob[1:]
            (out/(name+'.bin')).write_bytes(blob)
        for core,value in x.references().items():
            for kind in ('expected','live'):
                (out/f'{core}-{kind}-code-info.bin').write_bytes(value)
        state='DMSTATUS 0x00000c82 authenticated 1 allrunning 1 allhalted 0 ok'
        trace=['mock serial='+x.g.PROBE,'BEFORE='+state]
        for size in [72,72]+[n for _,_,n in self.rows.values()]:
            trace.extend([f'dumped {size} bytes in {1 if idle else 2}.0s synthetic','Dump image success!'])
        trace+=['AFTER='+state,'PEER_STAGE_OK='+stage]
        (out/'records.log').write_text('\n'.join(trace)+'\n')
        op=dict(self.info,stage=stage,confirmed=False,record_capture_ns=10 if idle else 40)
        if not idle:
            (out/'uart.bin').write_bytes(b'SYNTHETIC')
            x.o.once(out/'window.json',dict(self.info,stage='boot',confirmed=True,boot_exit=0,
                pmu_launch_ns=20,window_end_monotonic_ns=30,uart_sha256=x.sha(out/'uart.bin')))
            op.update(idle_sha256=x.sha(x.o.outdir(x.W,'idle')/'result.json'),
                      g_window_sha256=x.sha(out/'window.json'),pmu_launch_ns=20,uart_sha256=x.sha(out/'uart.bin'))
            op.update(dict(failed_window=True) if failed else dict(t_quiet='connected_then_disconnected'))
        x.o.once(out/(stage+'-operation.json'),op)
        hashes=x.raw_witness(x.W,stage)
        self.assertNotIn('record_decode_error',hashes)
        x.o.once(out/'result.json',op|hashes|dict(snapshot_exit=0,snapshot_verified=True,confirmed=not failed))
        return out

    def test_preinit_and_alias(self):
        self.fixture()
        x=self.x
        for stage in ('idle','boot','retired'):
            self.assertEqual(x.o.preflight(x.W,stage),f'MEDIA_VALID {stage} 208')
        folder=self.snap('idle')
        self.assertTrue(x.extract(x.W,'idle',self.info)[0]['confirmed'])
        alias=x.W/'alias'
        alias.hardlink_to(folder/'ft2-sed.bin')
        self.assertRaises(ValueError,x.raw_witness,x.W,'idle')
        alias.unlink()
        extra=folder/'unexpected.bin'
        extra.write_bytes(b'')
        self.assertRaises(ValueError,x.raw_witness,x.W,'idle')
        extra.unlink()
        (folder/'acpu-live-code-info.bin').write_bytes(bytes(72))
        self.assertRaises(ValueError,x.raw_witness,x.W,'idle')

    def test_stale_idle(self):
        self.fixture()
        self.assertRaises(ValueError,self.snap,'idle',False,True)

    def test_fault_preserved(self):
        self.fixture()
        x=self.x
        self.snap('idle')
        folder=self.snap('retired',True)
        proof=self.info|dict(failed_window=True)
        row,data=x.extract(x.W,'retired',proof)
        self.assertEqual(len(data),52)
        self.assertFalse(row['confirmed'])
        self.assertIsNone(row['normal_release'])
        self.assertIsNone(x.evidence(data)['dli']['pair_fields_match'])
        for field in ('previous_sha256','manifest_sha256','hi3372_elf_sha256','plan_sha256'):
            self.assertRaises(ValueError,x.extract,x.W,'retired',proof|{field:'e'*64})
        (folder/'ft2-events.bin').write_bytes(bytes(95))
        self.assertRaises(ValueError,x.extract,x.W,'retired',proof)

    def test_g_read_does_not_certify_delivery(self):
        self.fixture()
        x=self.x
        self.snap('idle')
        self.snap('retired')
        row,data=x.extract(x.W,'retired',self.info|dict(t_quiet='connected_then_disconnected'))
        self.assertTrue(row['confirmed'] and row['g_parent_down'])
        self.assertIsNone(row['normal_release'])
        self.assertIsNone(row['media_pass'])
        self.assertIsNone(x.evidence(data)['t_reception'])


if __name__=='__main__':
    unittest.main()
