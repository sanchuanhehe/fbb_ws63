import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import dedup_builds as d


class Dedupe(unittest.TestCase):
    def test_kernel_layout_and_equal_data_guard(self):
        self.assertEqual((d.HEADER.size,d.INFO.size,d.FIDEDUPERANGE),(24,32,0xc0189436))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);records=[]
            for name in ('a.bin','b.bin'):
                p=root/name;p.write_bytes(b'abcd'*2049)
                records.append(dict(path=name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),stat=d.identity(p.stat())))
            calls=[]
            def ioctl(fd,command,buffer,mutable):
                self.assertEqual(command,d.FIDEDUPERANGE);self.assertTrue(mutable)
                offset,count,dest,reserved,pad=d.HEADER.unpack_from(buffer)
                self.assertEqual((offset,count,dest,reserved,pad),(0,8192,1,0,0))
                target,off,done,status,_=d.INFO.unpack_from(buffer,d.HEADER.size)
                self.assertEqual(os.pread(fd,count,0),os.pread(target,count,off));calls.append(command)
                d.INFO.pack_into(buffer,d.HEADER.size,target,off,count,0,0)
            with patch.object(d.fcntl,'ioctl',side_effect=ioctl):result=d.share(root,*records)
            self.assertEqual(len(calls),1);self.assertEqual(result['kernel_shared_bytes'],8192)
            self.assertTrue(result['bytes_and_identity_unchanged'])
            (root/'b.bin').write_bytes(b'bad!')
            with patch.object(d.fcntl,'ioctl') as call,self.assertRaises(ValueError):d.share(root,*records)
            call.assert_not_called()

    def test_kernel_difference_error_or_zero_progress_never_passes(self):
        for status,done in ((1,0),(-95,0),(0,0),(0,16384)):
            with self.subTest(status=status,done=done),tempfile.TemporaryDirectory() as folder:
                root=Path(folder);records=[]
                for name in ('a','b'):
                    p=root/name;p.write_bytes(b'x'*8192);records.append(dict(path=name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),stat=d.identity(p.stat())))
                def ioctl(fd,command,buffer,mutable):
                    target,off,*_=d.INFO.unpack_from(buffer,d.HEADER.size)
                    d.INFO.pack_into(buffer,d.HEADER.size,target,off,done,status,0)
                with patch.object(d.fcntl,'ioctl',side_effect=ioctl),self.assertRaises(ValueError):d.share(root,*records)
                self.assertEqual((root/'a').read_bytes(),(root/'b').read_bytes())

    def test_only_verified_explicit_builds_and_no_symlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);base=root/'artifacts/ws63-audio'
            for n in (1,2):
                p=base/f'build-iob-fixture-node{n}';p.mkdir(parents=True);(p/'a.bin').write_bytes(b'a'*8192)
                (p/'manifest.json').write_text(json.dumps(dict(files={'a.bin':dict(sha256=hashlib.sha256(b'a'*8192).hexdigest())})))
            manifests,groups=d.candidates(root,['build-iob-fixture-','build-iob-fixture-'],1)
            self.assertEqual(len(manifests),2);self.assertEqual(len(groups),1);self.assertEqual(len(groups[0]),2)
            for prefix in ('*','build-','../','build-iob-fixture-*'):
                with self.assertRaises(ValueError):d.candidates(root,[prefix],1)
            (base/'build-iob-fixture-node2/a.bin').unlink();(base/'build-iob-fixture-node2/a.bin').symlink_to(base/'build-iob-fixture-node1/a.bin')
            with self.assertRaises(ValueError):d.candidates(root,['build-iob-fixture-'],1)

    def test_postcondition_detects_content_corruption(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);records=[]
            for name in ('a','b'):
                p=root/name;p.write_bytes(b'x'*8192);records.append(dict(path=name,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),stat=d.identity(p.stat())))
            def ioctl(fd,command,buffer,mutable):
                target,off,*_=d.INFO.unpack_from(buffer,d.HEADER.size);os.pwrite(target,b'bad!',0)
                d.INFO.pack_into(buffer,d.HEADER.size,target,off,8192,0,0)
            with patch.object(d.fcntl,'ioctl',side_effect=ioctl),self.assertRaises(ValueError):d.share(root,*records)


if __name__=='__main__':unittest.main()
