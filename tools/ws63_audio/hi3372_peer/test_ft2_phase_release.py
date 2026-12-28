"""Closed P0 and PHASE SDK artifacts only. No probe, serial, PMU, SDK build or operator."""
import importlib.util
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import FunctionType, SimpleNamespace
import unittest
from unittest.mock import patch

import ft2_phase_observe as o
from ft2_phase_observe import release as r,deploy as g
import test_ft2_p0_observe as prior
import test_ft2_sync64 as vectors


class Phase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before,cls.after=r.images()
        cls.rows=o.objects()
        cls.script=o.program()

    def test_parent(self):
        self.assertEqual(len(r.predecessor_files()),33)
        self.assertEqual((r.START,r.SIZE,r.START+r.SIZE),(0x2d000,297*4096,0x156000))
        self.assertEqual((r.sha(self.before),r.sha(self.after)),(r.p0.FULL,r.FULL))
        self.assertEqual(self.before[-400:],self.after[-400:])
        self.assertEqual(r.RESTORE,r.p0.INSTALL)
        pack=r.read(r.PRIOR/'verified-pack/install.fwpkg',r.RESTORE)
        r.d.package_image(pack,self.before,r.SIZE)
        for data in (self.before[:-1],self.before+bytes(4096),self.after):
            self.assertRaises(ValueError,r.d.package_image,pack,data,r.SIZE)
        self.assertRaises(ValueError,r.arguments,r.PRIOR/'verified-pack','restore')
        self.assertRaises(ValueError,r._files,r.PRIOR/'verified-pack',self.before,self.after,pinned=True)
        self.assertEqual(r.up.upload.__globals__['REGIONS'],{'whole':(r.START,r.SIZE)})
        self.assertEqual(r.d.transmit.__globals__['APPLICATION_WINDOWS'],(r.SIZE,))
        self.assertEqual(g.d.apply.__globals__['LIVE_EXTENSION_WINDOWS'],())
        self.assertEqual(g.d.apply.__globals__['PARENT_WINDOWS'],{r.SIZE:r.SIZE})
        self.assertEqual(g._lane._program.__globals__['SIZE'],r.SIZE)
        self.assertIs(g.boot.boot.__globals__['receipt'],r.boot.receipt)
        self.assertIs(r.transfer.__globals__['d'],r.d)
        self.assertIs(r.transfer.__globals__['up'],r.up)

    def test_order_no_retry(self):
        # Substitute in-memory sinks and inert sentinels for both writes and the line.
        fn=g.d.apply
        def send(*args,**kwargs):
            calls.append('send')
        apply=FunctionType(fn.__code__,fn.__globals__|dict(transmit=send,package_image=lambda *a:None),
                           fn.__name__,fn.__defaults__)
        for bad in ('whole','final',None):
            with self.subTest(stage=bad),TemporaryDirectory(dir='/tmp') as tmp:
                calls=[]
                def upload(line,addr,n):
                    self.assertEqual((addr,n),(r.START,r.SIZE))
                    stage='final' if 'send' in calls else 'whole'
                    calls.append(stage)
                    v=self.after if stage=='final' else self.before
                    return v[:-1]+bytes([v[-1]^1]) if bad==stage else v
                args=SimpleNamespace(rx=b'',tx=b''),upload,'install',self.before,self.after,b'DUMMY',Path(tmp)/'mock'
                if bad:self.assertRaises(ValueError,apply,*args,window=r.SIZE)
                else:self.assertEqual(apply(*args,window=r.SIZE),self.after)
                self.assertEqual(calls,['whole'] if bad=='whole' else ['whole','send','final'])

    def test_only_new_extent(self):
        self.assertEqual((len(self.rows),sum(z for _,_,z in self.rows.values())),(53,14331))
        self.assertEqual(self.rows[o.PHASE],('hi3372_first_phase',0x6000c5d0,536))
        self.assertEqual(list(o._template()[1].items())[:-1],list(o.base._template()[1].items()))
        self.assertEqual(self.script.split(b'\n}\n',1)[1],o.read(o.SOURCE).split(b'\n}\n',1)[1])
        self.assertEqual(o.o.profile(o.W).tcl,o.spec().tcl)
        self.assertEqual(o.base.o.profile(o.base.W).tcl,o.SOURCE)
        self.assertRaises(ValueError,o.layout,o.base.W)
        tab='\n'.join(f' {i}: {a:08x} {n} OBJECT LOCAL DEFAULT 15 {sym}'
                      for i,(sym,a,n) in enumerate(self.rows.values(),1))
        link=o.media.get(o.BUILD/'dispatch-link.json')
        self.assertEqual(o._resolve(tab,link),self.rows)
        last=tab.splitlines()[-1]
        for s in (tab+'\n'+last,tab.replace(last,''),tab.replace('536 OBJECT','535 OBJECT'),
                  tab.replace('96 OBJECT','95 OBJECT')):
            self.assertRaises(ValueError,o._resolve,s,link)
        for a in (0x6000c5d4,0x60020000,self.rows[o.SED][1]):
            link['native_layout']['hi3372_first_phase']['address']=hex(a)
            self.assertRaises(ValueError,o._resolve,tab.replace('6000c5d0',f'{a:08x}'),link)

    def evidence_fixture(self):
        # Only the archived public control records, with synthetic PHY and PH01.
        folder=o.media.outdir(o.base.W,'retired')
        old=o.o.get(folder/'result.json')
        data={k:r.read(folder/(k+'.bin'),old[k+'_sha256']) for k in
              ('native-controller','native-member','native-member-hci','connection',o.EVENTS)}
        t=vectors.F2P2()
        t.setUp()
        t.raw[4]=t.install[12]=1
        data.update({o.SED:t.raw,'install-check':t.install,'member-samples':t.samples})
        return data

    def test_fault_header_and_sync_version(self):
        data=self.evidence_fixture()
        self.assertIsNone(o.first_phase(bytes(536))['captured'])
        for status in range(1,7):
            data[o.PHASE]=o.HEADER.pack(0x31304850,1,status,16,1000,1,162,2,0)+bytes(504)
            row=o.evidence(data)
            self.assertEqual(row['first_phase']['captured'],status==5)
            self.assertEqual(row['sed']['version'],2)
            self.assertIsNone(row['sed']['sync64_matches_pid'])
            self.assertFalse(row['sed']['complete'])
            self.assertTrue(all(row[k] is None for k in ('normal_release','media_pass','rf','t_reception')))
        self.assertRaises(ValueError,o.evidence,data|{o.EVENTS:bytes(96)})
        data[o.SED][3]=0x31
        self.assertRaises(ValueError,o.evidence,data)
        self.assertRaises(ValueError,o.first_phase,bytes(535))
        for i in (0,4,8,12,24,26,28,30):
            bad=bytearray(data[o.PHASE])
            bad[i]^=128
            self.assertRaises(ValueError,o.first_phase,bad)

    def fixture(self):
        root=Path(self.enterContext(TemporaryDirectory(dir='/tmp')))/'ws63-audio'
        w=root/o.W.name
        w.mkdir(parents=True)
        build=root/r.BUILD.name/'bounded'
        build.mkdir(parents=True)
        (build/'application_signed.bin').write_bytes(self.after[:-400])
        flash=root/o.INSTALL.name/'flash3372'
        flash.mkdir(parents=True)
        (flash/'before.bin').write_bytes(self.before)
        (flash/'after.bin').write_bytes(self.after)
        for mod,k,v in ((o.media,'ART',root),(r,'ROOT',flash.parent),(r,'W',w),(r,'BUILD',build.parent)):
            self.enterContext(patch.object(mod,k,v))
        spec=importlib.util.spec_from_file_location('_synthetic_ph01',o.__file__)
        x=importlib.util.module_from_spec(spec)
        self.enterContext(patch.dict(sys.modules,{spec.name:x}))
        spec.loader.exec_module(x)
        self.enterContext(patch.object(x,'objects',return_value=self.rows))
        self.x=x
        x.spec().tcl.write_bytes(self.script)
        x.o.once(w/'plan.json',dict(synthetic=True))
        self.info=dict(trial=w.name,serial=x.g.PROBE,plan_sha256=x.sha(w/'plan.json'),
            tcl_sha256=x.PROFILE,hi3372_signed_sha256=r.SIGNED,hi3372_elf_sha256=r.ELF,
            controller_sha256=x.CONTROLLER,signed=r.SIGNED,previous_sha256=r.BEFORE,
            flash_sha256=r.FULL,manifest_sha256=g.RELEASE_MANIFEST)
        return x

    def test_fault_and_release_proof(self):
        x=self.fixture()
        idle=prior.Observer.snap(self,'idle')
        # Use the old snapshot generator only for the envelope. Its RS01
        # nonzero ISC1 with absent F2P2 must fail before supplying our fixture.
        witness=x.raw_witness
        def stamp(w,stage):
            self.assertEqual(witness(w,stage)['record_decode_error'],'missing F2P2 companion')
            payload=self.evidence_fixture()
            payload[o.PHASE]=o.HEADER.pack(0x31304850,1,6,16,1000,1,162,2,0)+bytes(504)
            for k,v in payload.items():
                (x.o.outdir(w,stage)/(k+'.bin')).write_bytes(v)
            return witness(w,stage)
        with patch.object(x,'raw_witness',stamp):
            prior.Observer.snap(self,'retired',failed=True)
        row,data=x.extract(x.W,'retired',self.info|dict(failed_window=True))
        self.assertEqual(len(data),53)
        self.assertFalse(x.evidence(data)['first_phase']['captured'])
        self.assertFalse(row['confirmed'])
        self.assertIsNone(row['normal_release'])
        log=idle/'records.log'
        raw=log.read_bytes()
        for bad in (raw.replace(b'AFTER=',b'MISSING='),raw+b'PMU=bad\n',
                    raw.replace(b'dumped 536 ',b'dumped 535 ')):
            log.write_bytes(bad)
            self.assertRaises(ValueError,x.raw_witness,x.W,'idle')
        log.write_bytes(raw)
        for name in ('first-phase','acpu-live-code-info','bt-live-code-info'):
            path=idle/(name+'.bin')
            old=path.read_bytes()
            path.write_bytes(bytes([old[0]^1])+old[1:])
            self.assertRaises(ValueError,x.raw_witness,x.W,'idle')
            path.write_bytes(old)
        (idle/'alias').hardlink_to(idle/'first-phase.bin')
        self.assertRaises(ValueError,x.raw_witness,x.W,'idle')


if __name__=='__main__':unittest.main()
