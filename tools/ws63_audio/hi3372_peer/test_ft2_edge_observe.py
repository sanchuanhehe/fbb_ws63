"""Closed PH01/P0 inputs, temporary synthetic envelopes and the pinned EDGE build only."""
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ft2_edge_observe as o
from ft2_edge_observe import release as r, deploy as g, base as ph
import test_ft2_p0_observe as fixtures


def probe(n=1,a=6,b=0):
    return o.HEADER.pack(0x32305352,n,a,b,0)+bytes(240)


class Edge(unittest.TestCase):
    def test_sealed_parent_and_pack(self):
        self.assertEqual(len(r.predecessor_files()),33)
        before=r.baseline()
        self.assertEqual((r.sha(before),r.RESTORE),(ph.release.FULL,ph.release.INSTALL))
        self.assertEqual(r.bind.receipt(ph.deploy,r.PRIOR_PLAN,True),ph.deploy.receipt(r.PRIOR_PLAN))
        # Replay the same packaging bindings on the real, already sealed P0→PH01 pair.
        old=SimpleNamespace(**vars(ph.release),LENGTH=ph.release.manifest()['restart_slots']['signed_bytes'])
        api=r.bind.packaging(old,old.p0)
        self.assertEqual(api.check(old.PACK),old.check(old.PACK))
        self.assertEqual(api.arguments(old.PACK,'install')['installed'],before)
        self.assertRaises(ValueError,api.arguments,old.PACK,'restore')
        self.assertRaises(ValueError,api._files,old.p0.PACK,*api.images(),pinned=True)
        self.assertEqual(r.up.upload.__globals__['REGIONS'],{'whole':(r.START,r.SIZE)})
        self.assertEqual(g.d.apply.__globals__['LIVE_EXTENSION_WINDOWS'],())
        self.assertEqual(g.d.apply.__globals__['PARENT_WINDOWS'],{r.SIZE:r.SIZE})
        self.assertIs(g._lane._program.__globals__['_context'],g._context)
        self.assertIs(g._lane._program.__globals__['receipt'],g.receipt)
        self.assertIs(g.boot.boot.__globals__['receipt'],r.boot.receipt)
        self.assertRaises(ValueError,g._context)

    def test_release(self):
        if r.SEAL is None:
            for fn in (r.images,r.manifest,o.program,g.fixed):
                self.assertRaises(ValueError,fn)
            return
        before,after=r.images()
        self.assertEqual((len(before),len(after)),(297*4096,297*4096))
        self.assertEqual(after,r.read(o.BUILD/'application_signed.bin',r.SIGNED)+before[r.LENGTH:])
        self.assertEqual(len(o.objects()),54)
        self.assertEqual(r.sha(o.program()),o.PROFILE)
        self.assertRaises(ValueError,r.arguments,ph.deploy.PACK,'install')
        if r.PACK.is_dir():
            self.assertEqual(r.check(r.PACK)['files']['manifest.json'],g.RELEASE_MANIFEST)
            self.assertEqual(r.read(r.PACK/'restore.fwpkg'),r.read(ph.deploy.PACK/'install.fwpkg'))
            self.assertRaises(ValueError,r.arguments,r.PACK,'restore')

    def test_header(self):
        self.assertFalse(o.restart_probe(bytes(248))['observed'])
        for n,a,b in [(1,1,0),(1,2,0),(1,6,0),(2,7,1),(2,7,6)]:
            self.assertEqual(o.restart_probe(probe(n,a,b))['reasons'],[a,b][:n])
        for bad in (bytes(247),bytes(249),probe(0),probe(3),probe(1,7),probe(1,8),probe(1,1,2),
                    probe(2,1,1),probe(2,7,0),probe(2,7,7),probe()[:-1]+b'x',
                    b'x'+probe()[1:],probe()[:7]+b'x'+probe()[8:]):
            self.assertRaises(ValueError,o.restart_probe,bad)

    def synthetic(self):
        # Use PH01 public extents plus a synthetic free interval and a distinct, archived application.
        root=Path(self.enterContext(TemporaryDirectory(dir='/tmp')))/'ws63-audio'
        trial=root/o.W.name
        trial.mkdir(parents=True)
        build=root/r.BUILD.name/'bounded'
        build.mkdir(parents=True)
        flash=root/o.INSTALL.name/'flash3372'
        flash.mkdir(parents=True)
        app=r.read(ph.base.BUILD/'application_signed.bin',ph.base.release.SIGNED)
        prior=r.read(ph.INSTALL/'flash3372/after.bin',r.BEFORE)
        (build/'application_signed.bin').write_bytes(app)
        (flash/'before.bin').write_bytes(prior)
        (flash/'after.bin').write_bytes(app+prior[len(app):])
        for mod,key,val in ((o.media,'ART',root),(r,'ROOT',flash.parent),(r,'BUILD',build.parent),
                (r,'SIGNED',r.sha(app)),(r,'ELF',r.sha(b'synthetic')),(r,'LENGTH',len(app)),
                (r,'W',trial),(r,'FULL',r.sha((flash/'after.bin').read_bytes())),(g,'RELEASE_MANIFEST','a'*64)):
            self.enterContext(patch.object(mod,key,val))
        spec=importlib.util.spec_from_file_location('_synthetic_edge',o.__file__)
        x=importlib.util.module_from_spec(spec)
        self.enterContext(patch.dict(sys.modules,{spec.name:x}))
        spec.loader.exec_module(x)
        rows=ph.objects()
        addr=next(a for a in range(0x60000000,0x60020000-248,8)
                  if all(b+n<=a or a+248<=b for _,b,n in rows.values()))
        rows[x.PROBE]=('hi3372_restart_probe',addr,248)
        self.tab='\n'.join(f' {i}: {a:08x} {n} OBJECT LOCAL DEFAULT 15 {sym}'
                           for i,(sym,a,n) in enumerate(rows.values(),1))
        self.link=json.loads(r.read(ph.BUILD/'dispatch-link.json',ph.release.AUDIT))
        self.link['elf_sha256']=r.ELF
        self.link['native_layout']['hi3372_restart_probe']=dict(address=hex(addr),size=248)
        self.rows=x._resolve(self.tab,self.link)
        self.assertEqual(self.rows,rows)
        script=x._program(rows)
        self.assertEqual(script.split(b'\n}\n',1)[1],o.read(o.SOURCE).split(b'\n}\n',1)[1])
        x.PROFILE=r.sha(script)
        x._bound=r.bind.observer(x)
        x.layout,x.extract=x._bound.layout,x._bound.extract
        x.objects=lambda:rows
        x.spec().tcl.write_bytes(script)
        x.o.once(trial/'plan.json',dict(trial=trial.name,synthetic=True))
        self.info=dict(trial=trial.name,serial=x.g.PROBE,plan_sha256=x.sha(trial/'plan.json'),
            tcl_sha256=x.PROFILE,hi3372_signed_sha256=r.SIGNED,hi3372_elf_sha256=r.ELF,
            controller_sha256=x.CONTROLLER,signed=r.SIGNED,previous_sha256=r.BEFORE,
            flash_sha256=r.FULL,manifest_sha256=g.RELEASE_MANIFEST)
        self.x=x
        return x

    def test_allowlist(self):
        x=self.synthetic()
        self.assertEqual((len(self.rows),sum(z for _,_,z in self.rows.values())),(54,14579))
        self.assertEqual(list(x._template()[1].items())[:-1],list(ph._template()[1].items()))
        self.assertRaises(ValueError,x.layout,ph.W)
        last=self.tab.splitlines()[-1]
        for bad in (self.tab+'\n'+last,self.tab.replace(last,''),self.tab.replace('248 OBJECT','247 OBJECT'),
                    self.tab.replace('536 OBJECT','535 OBJECT'),self.tab.replace('96 OBJECT','95 OBJECT')):
            self.assertRaises(ValueError,x._resolve,bad,self.link)
        name,orig,n=self.rows[x.PROBE]
        for addr in (orig+4,0x60020000,self.rows[x.PHASE][1]):
            self.link['native_layout'][name]['address']=hex(addr)
            self.assertRaises(ValueError,x._resolve,self.tab.replace(f'{orig:08x}',f'{addr:08x}'),self.link)
        del self.link['native_layout'][name]
        self.assertRaises(ValueError,x._resolve,self.tab,self.link)

    def test_failed_snapshot(self):
        x=self.synthetic()
        idle=fixtures.Observer.snap(self,'idle')
        raw=idle/'restart-probe.bin'
        raw.write_bytes(probe())
        self.assertRaises(ValueError,x.raw_witness,x.W,'idle')
        raw.write_bytes(bytes(248))
        original=x.raw_witness
        def populate(w,stage):
            out=x.o.outdir(w,stage)
            prior=x.o.outdir(ph.W,stage)
            hashes=x.o.get(prior/'result.json')
            for name in ph._template()[1]:
                (out/(name+'.bin')).write_bytes(r.read(prior/(name+'.bin'),hashes[name+'_sha256']))
            (out/'restart-probe.bin').write_bytes(probe())
            return original(w,stage)
        with patch.object(x,'raw_witness',populate):
            out=fixtures.Observer.snap(self,'retired',failed=True)
        row,data=x.extract(x.W,'retired',self.info|dict(failed_window=True))
        self.assertFalse(row['confirmed'])
        self.assertEqual(len(data),54)
        local=x.evidence(data)
        self.assertEqual(local['restart_probe']['reasons'],[6])
        self.assertEqual(local['sed']['version'],2)
        self.assertTrue(all(local[k] is None for k in ('rf','normal_release','media_pass','t_reception')))
        for key in (o.RECORD,o.EVENTS,o.PHASE):
            self.assertRaises(ValueError,x.evidence,data|{key:bytes(len(data[key]))})
        log=out/'records.log'
        saved=log.read_bytes()
        for bad in (saved.replace(b'AFTER=',b'MISSING='),saved+b'PMU=bad\n',saved.replace(b'dumped 248 ',b'dumped 247 ')):
            log.write_bytes(bad)
            self.assertRaises(ValueError,x.raw_witness,x.W,'retired')
        log.write_bytes(saved)
        for name in ('acpu-live-code-info','bt-live-code-info'):
            file=out/(name+'.bin')
            data=file.read_bytes()
            file.write_bytes(bytes([data[0]^1])+data[1:])
            self.assertRaises(ValueError,x.raw_witness,x.W,'retired')
            file.write_bytes(data)
        (out/'alias').hardlink_to(out/'restart-probe.bin')
        self.assertRaises(ValueError,x.raw_witness,x.W,'retired')


if __name__=='__main__':unittest.main()
