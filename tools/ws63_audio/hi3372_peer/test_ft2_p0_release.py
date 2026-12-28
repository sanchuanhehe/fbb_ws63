"""In-memory FT2/P0 checks. No packer, new package, application write or device."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import ft2_p0_g as op
import ft2_p0_release as r


class Memory:
    def __init__(self,data):
        self.data=data
    def __truediv__(self,name):
        raw=self.data.get(name)
        file=SimpleNamespace(name=name,is_file=lambda:raw is not None,
                             resolve=lambda:file,exists=lambda:raw is not None,
                             stat=lambda:SimpleNamespace(st_size=len(raw)),
                             is_symlink=lambda:False,read_bytes=lambda:raw,
                             read_text=lambda:raw.decode())
        return file
    def iterdir(self):
        return (self/name for name in self.data)


class Pair(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before,cls.after=r.images()
        cls.saved=r.read(r.PRIOR/'verified-pack/install.fwpkg',r.rs.INSTALL)

    def test_actual_full_predecessor(self):
        self.assertEqual((r.RESTORE,r.BEFORE,r.RESTORE_TARGET),(r.rs.INSTALL,r.rs.FULL,'RS01'))
        self.assertNotEqual(r.RESTORE,r.rs.RESTORE)
        self.assertEqual(len(self.before),297*4096)
        self.assertEqual(self.before,r.read(r.PRIOR/'flash3372/after.bin',r.BEFORE))
        self.assertEqual(self.after,r.read(r.BUILD/'bounded/application_signed.bin',r.SIGNED)+self.before[-2160:])
        self.assertEqual(r.sha(self.after),r.FULL)
        r.d.package_image(self.saved,self.before,r.SIZE)
        self.assertRaises(ValueError,r.d.package_image,self.saved,self.after,r.SIZE)
        self.assertRaises(ValueError,r.d.package_image,
                          r.read(r.PRIOR/'verified-pack/restore.fwpkg'),self.before,r.SIZE)
        for key in ('ELF','SIGNED','SEAL','FULL','AUDIT','PRIOR_SEAL'):
            with patch.object(r,key,'0'*64),self.assertRaises(ValueError):
                r.images()

    def test_prepare_inputs_only(self):
        # Stop before the outer SDK tool, inspect the exact old and new inputs.
        out=Path('/tmp')/('absent-ft2-p0-'+r.FULL)
        with patch.object(r.d,'prepare',side_effect=InterruptedError) as prepare:
            with self.assertRaises(InterruptedError):
                r.prepare(None,out)
            prepare.assert_called_once_with(None,out,self.before,self.after,
                r.read(r.BUILD/'bounded/application_signed.bin',r.SIGNED),
                r.read(r.rs.BUILD/'bounded/application_signed.bin',r.rs.SIGNED),self.before)
        env=r.d.prepare.__globals__
        self.assertEqual(env['RESTORE_RELEASES'],{r.SIZE:'RS01'})
        self.assertEqual(env['PARENT_WINDOWS'],{r.SIZE:r.SIZE})
        self.assertFalse(env['LIVE_EXTENSION_WINDOWS'])
        self.assertEqual(r.rs.d.prepare.__globals__['RESTORE_RELEASES'],{r.SIZE:'RQ01'})

    def test_fixture_pair(self):
        # Same archived image in both slots, solely to exercise the packing
        # metadata and outer item checks without manufacturing an image.
        old=r.rs
        items=dict.fromkeys(('install','restore'),dict(fwpkg=r.RESTORE,transferred=r.BEFORE))
        doc=json.loads(r.read(r.PRIOR/'verified-pack/manifest.json'))
        del doc['pending_extension']
        doc.update(items=items,signed_predecessor_sha256=old.SIGNED,predecessor_readback_sha256=r.BEFORE,
                   restore_target='RS01',readback_bytes=r.SIZE)
        sectors=json.loads(r.read(r.PRIOR/'verified-pack/sectors.json'))
        for row in sectors:
            row['before_sha256']=row['after_sha256']
        encode=old.rq._canonical
        pack=Memory({'install.fwpkg':self.saved,'restore.fwpkg':self.saved,
                     'expected-extension.bin':b'','expected-predecessor.bin':self.before,
                     'manifest.json':encode(doc),'sectors.json':encode(sectors)})
        with patch.multiple(r,BUILD=old.BUILD,SIGNED=old.SIGNED,FULL=r.BEFORE,INSTALL=r.RESTORE,
                            images=lambda:(self.before,self.before)):
            report=r.audit(pack)
            self.assertFalse(any(report[k] for k in ('pending_live_extension','physical_receipt','pinned')))
            self.assertEqual(len(r._files(pack,self.before,self.before,pinned=True)),6)
            for name,bad in (('install.fwpkg',self.saved[:-1]+b'!'),
                             ('restore.fwpkg',r.read(r.PRIOR/'verified-pack/restore.fwpkg')),
                             ('expected-extension.bin',bytes(4096)),('expected-predecessor.bin',self.before[:-4096]),
                             ('manifest.json',encode(doc|dict(restore_target='RQ01'))),
                             ('manifest.json',encode(doc|dict(pending_extension={}))),
                             ('manifest.json',encode(doc|dict(signed_predecessor_sha256=old.rq.SIGNED))),
                             ('manifest.json',encode(doc|dict(readback_bytes=old.PREFIX))),
                             ('sectors.json',encode(sectors[:-1])),('extra',b'')):
                with patch.dict(pack.data,{name:bad}),self.assertRaises(ValueError):
                    r.audit(pack)

    def test_lane(self):
        self.assertIs(op._lane._program.__globals__['up'],r.up)
        self.assertIs(op._lane._program.__globals__['d'],op.d)
        self.assertIs(op._lane.install.__globals__['receipt'],op.receipt)
        self.assertIs(op._lane.install.__globals__['release'],r)
        self.assertIs(op._lane._plan.__globals__['fixed'],op.fixed)
        self.assertFalse(op.d.apply.__globals__['LIVE_EXTENSION_WINDOWS'])
        self.assertIs(op.d.apply.__globals__['transmit'],r.d.transmit)
        self.assertIs(op.boot.boot.__globals__['receipt'],r.boot.receipt)
        self.assertEqual(r.up.command(r.START,r.SIZE),r.rs.up.command(r.START,r.SIZE))
        self.assertRaises(ValueError,r.up.command,r.rs.EXTRA,r.PAGE)
        self.assertRaises(ValueError,r.d.download_command,False,r.rs.PREFIX)
        self.assertRaises(ValueError,r.g.up.command,r.START,r.SIZE)
        for action in ('restore','partial','anything'):
            self.assertRaises(ValueError,r.arguments,None,action)
        with patch.object(op,'RELEASE_MANIFEST',None):
            self.assertRaises(ValueError,op.fixed)

    def test_transcript(self):
        # Model only. Replay the saved RS01 whole-span portion from memory,
        # leaving archived bytes intact. The historical extension is forbidden.
        src=r.PRIOR/'flash3372'
        data={n:r.read(src/n) for n in ('tx.uart','rx.uart','before.bin','after.bin','events.jsonl')}
        line=r.g._Replay(src)
        r.rs.up.upload(line,r.rs.EXTRA,r.PAGE)
        data['tx.uart'],data['rx.uart']=line.out.read(),line.inp.read()
        first=b'{"stage": "preimage-confirmed", "sha256": "'+r.rs.BEFORE.encode()+b'"}\n'
        full=data['events.jsonl']
        data['events.jsonl']=first+full.split(b'\n',1)[1]
        args=(Memory(data),data['before.bin'],data['after.bin'])
        self.assertRaises(ValueError,r.transfer,*args)
        with patch.multiple(r,BEFORE=r.rs.BEFORE,FULL=r.rs.FULL):
            pending=r.rs.transfer(src,*args[1:])
            self.assertEqual(r.transfer(*args),pending)
            for name,bad in (('before-extension.bin',b''),('events.jsonl',full),
                             ('rx.uart',data['rx.uart'][:-len(pending)-1]),('tx.uart',data['tx.uart']+b'!'),
                             ('before.bin',data['before.bin'][:-1]),('after.bin',data['after.bin'][:-1])):
                with patch.dict(data,{name:bad}),self.assertRaises(ValueError):
                    r.transfer(*args)


if __name__=='__main__':
    unittest.main()
