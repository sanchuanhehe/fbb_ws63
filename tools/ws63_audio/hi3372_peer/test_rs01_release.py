"""Only a simulated UART and invalid stand-in image. No SDK, hardware, operator or legitimate candidate."""
import binascii
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import rs01_release as s
from test_loader_upload import FakeLine

ROOT=Path(__file__).resolve().parent
SHA=s.sha
def changed(raw,index):
    b=bytearray(raw); b[index]^=1
    return bytes(b)

def synthetic_pkg(img):
    # The archived OEM loader item is public. The data item is either an invalid test
    # pattern or a saved predecessor. This is a shape fixture, never a packing recipe.
    src=s.read(s.PRIOR/'verified-pack/install.fwpkg',s.rq.INSTALL)
    table=12+s.g.d.ITEM.size
    end=table+s.g.d.ITEM.size
    name,off,n,addr,_,kind=s.g.d.ITEM.unpack_from(src,table)
    buf=bytearray(src[:off]+img+src[off+n:])
    s.g.d.ITEM.pack_into(buf,table,name,off,len(img),addr,len(img),kind)
    struct.pack_into('<I',buf,8,len(buf))
    struct.pack_into('<H',buf,4,binascii.crc_hqx(buf[6:end],0))
    return bytes(buf)


def ack(result=0x5a):
    a=s.g.up.ACK+bytes((result,0xa5))
    return a+struct.pack('<H',binascii.crc_hqx(a,0))


def export(payload):
    return ack()+bytes(FakeLine(payload).stream)+ack()


class Tape:
    ack=s.g.up.Line.ack
    def __init__(self,extension,before,after,fault=None):
        self.tx=bytearray(); self.rx=bytearray(); self.count=0
        self.commands=[]
        d2=ack()+b'C\x06C'+b'\x06'*(s.SIZE//1024)+b'\x06\x06C\x06'+ack()
        if fault=='refused':d2=ack(0xa5)
        if fault=='bad_ack':d2=d2[:42]+b'\x15'
        self.stream=io.BytesIO(export(extension)+export(before)+d2+export(after))
    def take(self,n,seconds=3):
        if seconds==0.1:raise TimeoutError
        data=self.stream.read(n)
        if len(data)!=n:raise ValueError('short response')
        self.rx.extend(data)
        return data
    def send(self,data):
        if data[:4]==b'\xef\xbe\xad\xde':
            self.commands.append(data)
            self.count+=int(data[6]==0xd2)
        self.tx.extend(data)


class Release(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before=s.baseline()
        cls.ext=cls.before[s.PREFIX:]
        cls.image=b'INVALID MODEL IMAGE'+b'\x33'*(s.PREFIX+176-len(b'INVALID MODEL IMAGE'))
        cls.after=cls.image+cls.before[len(cls.image):]
        cls.pkg=synthetic_pkg(cls.after)
        cls.restore=synthetic_pkg(cls.before)
        # Only this model invokes the unchanged old apply() against the tape.
        cls.model=s._profile(s.g.d,s.DOWN_SRC,('package_image','download_command','transmit','apply'),
               APPLICATION_WINDOWS=(s.SIZE,),LIVE_EXTENSION_WINDOWS=(s.SIZE,),PARENT_WINDOWS={s.SIZE:s.PREFIX})

    def setUp(self):
        td=tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(td.cleanup)
        self.dir=Path(td.name)
        self.proof=self.dir/'simulated'
        self.fake=self.dir/'simulated-sdk-archive'
        (self.fake/'bounded').mkdir(parents=True)
        (self.fake/'bounded/application_signed.bin').write_bytes(self.image)

    def test_real_baseline_and_closed_identity(self):
        self.assertEqual((len(self.before),SHA(self.before)),(1216512,s.BEFORE))
        self.assertEqual(SHA(self.before[:-4096]),s.rq.FULL)
        self.assertEqual(self.ext,b'\xff'*s.PAGE)
        self.assertEqual(SHA(self.ext),s.EXT)
        self.assertEqual(s.EXTRA,0x155000)
        self.assertEqual(s.START+s.SIZE,0x156000)
        for value in (None,'x','1'*63,'2'*65):
            with self.assertRaises(ValueError):s._pin(value)
        with patch.object(s,'SEAL',None),self.assertRaises(ValueError):s.images()
        for action in ('restore','partial','bad'):
            with self.assertRaises(ValueError):s.arguments(self.dir,action)

    def test_isolated_candidate_metadata_and_geometry(self):
        # Invalid stand-ins test 296/297/298 boundaries, independent of OEM format checks.
        # No valid image is created or written. The real verifier runs on the old signed RQ01 in baseline().
        def fit(n,problem=None):
            candidate=self.image[:n].ljust(n,b'X')
            stub={'application_signed.bin':candidate,'application.bin':candidate[768:],
                  'application.map':b'invalid map','application.elf':b'invalid ELF'}
            m=json.loads(s.read(s.rq.BUILD/'bounded/manifest.json'))
            m['output']={k:SHA(v) for k,v in stub.items()}
            m['media_restart'].update(version=2,tx_psn_base=[0,None])
            m['restart_slots']=dict(version=1,bytes=64,window=2,psn_base='runtime',diagnostic_only=True,
                    partition_start=s.START,partition_bytes=s.span.PARTITION_SIZE,signed_bytes=n,sector_bytes=4096,
                    sectors=297,tail_bytes=s.SIZE-n)
            sizes=dict(restart_slots=64,restart_queue=648,tx_handoff=400,tx_dispatch=336)
            if problem=='layout':sizes['restart_slots']=63
            if problem=='identity':m['media_restart']['tx_psn_base']=[0,300]
            if problem=='controller':m['sdk']['interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin']='bad'
            link=s.rq._canonical(dict(elf_sha256=m['output']['application.elf'],
                       native_layout={'hi3372_'+k:dict(size=size) for k,size in sizes.items()}))
            m['tx_dispatch']['link_sha256']=SHA(link)
            stub.update({'manifest.json':s.rq._canonical(m),'dispatch-link.json':link})
            files={'bounded/'+k:v for k,v in stub.items()}
            files['second-audit.json']=link if problem!='audit' else link+b' '
            for k,raw in files.items():(self.fake/k).write_bytes(raw)
            seal=''.join(f'{SHA(v)}  ./{n}\n' for n,v in files.items()).encode()
            (self.fake/'SHA256SUMS').write_bytes(seal)
            if problem=='seal':(self.fake/'bounded/application.map').write_bytes(b'changed')
            after=candidate+self.before[n:]
            if problem=='tail':after=changed(after,-1)
            with patch.multiple(s,BUILD=self.fake,SIGNED=SHA(candidate),AUDIT=SHA(link),
                                ELF=m['output']['application.elf'],SEAL=SHA(seal)), \
                 patch.object(s,'baseline',return_value=self.before), \
                 patch.object(s.span,'images',return_value=(bytes(s.SIZE),after)):
                return s.images()
        for n in (s.PREFIX+16,s.SIZE):
            self.assertEqual(len(fit(n)[1]),s.SIZE)
        for n in (s.PREFIX,s.SIZE+16):
            with self.subTest(n=n),self.assertRaises(ValueError):fit(n)
        for problem in ('layout','identity','controller','audit','seal','tail'):
            with self.subTest(problem=problem),self.assertRaises(ValueError):fit(s.PREFIX+16,problem)

    def test_profiles_are_disjoint(self):
        self.assertNotIn(s.SIZE,s.g.up.APPLICATION_WINDOWS)
        for addr,n in ((s.EXTRA,s.PAGE),(s.START,s.SIZE)):
            with self.assertRaises(ValueError):s.g.up.command(addr,n)
            self.assertEqual(struct.unpack_from('<II',s.up.command(addr,n),8),(n,0x70000000+addr))
        for addr,n in ((s.EXTRA,s.PAGE-1),(s.EXTRA-1,s.PAGE),(0x670000,s.PAGE),(s.START,s.PREFIX)):
            with self.assertRaises(ValueError):s.up.command(addr,n)
        for n in (s.PREFIX,s.SIZE-1,s.SIZE+4096):
            with self.assertRaises(ValueError):s.d.download_command(False,n)
        with self.assertRaises(ValueError):s.g.d.download_command(False,s.SIZE)
        with self.assertRaises(ValueError):s.d.download_command(True,s.SIZE)
        with self.assertRaises(ValueError):s.d.package_image(self.pkg,self.before,s.SIZE)
        with self.assertRaises(ValueError):s.d.package_image(changed(self.pkg,130),self.after,s.SIZE)

    def operate(self,problem=None):
        extra,before,after=self.ext,self.before,self.after
        if problem=='extra':extra=changed(extra,-1)
        if problem=='first':before=changed(before,0)
        if problem=='pre_tail':before=changed(before,-1)
        if problem=='boundary':before=changed(before,s.PREFIX)
        if problem=='final':after=changed(after,0)
        if problem=='tail':after=changed(after,-1)
        self.line=Tape(extra,before,after,problem)
        return self.model.apply(self.line,s.up.upload,'install',self.before,self.after,self.pkg,self.proof,
                                partial=None,window=s.SIZE)

    def test_entire_b4_d2_b4_replay(self):
        self.assertEqual(self.operate(),self.after)
        self.assertEqual(self.line.count,1)
        whole=s.up.command(s.START,s.SIZE)
        self.assertEqual(self.line.commands,[s.up.command(s.EXTRA,s.PAGE),whole,s.d.download_command(False,s.SIZE),whole])
        with patch.object(s,'FULL',SHA(self.after)):
            self.assertEqual(s.transfer(self.proof,self.before,self.after),b'')
            for name,where in [('before-extension.bin',0),('before.bin',s.PREFIX),
                               ('after.bin',-1),('events.jsonl',1),('rx.uart',5100),('tx.uart',1220)]:
                path=self.proof/name; actual=path.read_bytes()
                with self.subTest(name=name),self.assertRaises((ValueError,KeyError)):
                    path.write_bytes(changed(actual,where))
                    s.transfer(self.proof,self.before,self.after)
                path.write_bytes(actual)
            tx=self.proof/'tx.uart'
            with tx.open('ab') as f:f.write(s.d.download_command(False,s.SIZE))
            with self.assertRaises(ValueError):s.transfer(self.proof,self.before,self.after)

    def test_failures_stop_without_retry(self):
        for i,fault in enumerate(('extra','first','boundary','pre_tail','refused','bad_ack','final','tail')):
            self.proof=self.dir/str(i)
            with self.subTest(fault=fault),self.assertRaises(ValueError):
                self.operate(fault)
            self.assertEqual(self.line.count,int(i>=4))
            events=(self.proof/'events.jsonl').read_text()
            self.assertTrue('stopped' in events and 'readback-confirmed' not in events)

    def test_manifest_pair_and_pending_evidence(self):
        pair=self.dir/'pair'; pair.mkdir()
        files={'install.fwpkg':self.pkg,'restore.fwpkg':self.restore,'expected-predecessor.bin':self.before,
               'expected-extension.bin':self.ext}
        manifest=dict(start=0x2d000,end=0x156000,xip=0x7002d000,tail=4096-176,
            loader_sha256=s.g.d.LOADER,signed_candidate_sha256=SHA(self.image),
            items=dict(install=dict(fwpkg=SHA(self.pkg),transferred=SHA(self.after)),
                       restore=dict(fwpkg=SHA(self.restore),transferred=SHA(self.before))),
            signed_predecessor_sha256=s.rq.SIGNED,predecessor_readback_sha256=s.rq.FULL,
            restore_target='RQ01',offline_only=False,readback_bytes=len(self.before)-4096,
            pending_extension=dict(offset=0x155000,size=4096,expected_sha256=SHA(self.ext)))
        pages=[dict(offset=0x2d000+i,before_sha256=SHA(self.before[i:i+4096]),
                    after_sha256=SHA(self.after[i:i+4096])) for i in range(0,len(self.before),4096)]
        files.update({'manifest.json':s.rq._canonical(manifest),'sectors.json':s.rq._canonical(pages)})
        for name,data in files.items():(pair/name).write_bytes(data)
        with patch.multiple(s,BUILD=self.fake,SIGNED=SHA(self.image),FULL=SHA(self.after),
                            INSTALL=SHA(self.pkg),RESTORE=SHA(self.restore)), \
             patch.object(s,'images',return_value=(self.before,self.after)):
            self.assertFalse(s.check(pair)['physical_receipt'])
            self.assertEqual(s.arguments(pair,'install'),dict(action='install',original=self.before,
                 installed=self.after,pkg=self.pkg,partial=None,window=s.SIZE))
            for name,data in files.items():
                with self.subTest(name=name),self.assertRaises(ValueError):
                    (pair/name).write_bytes(changed(data,-1))
                    s.check(pair)
                (pair/name).write_bytes(data)
            for key in ('INSTALL','RESTORE','FULL','SIGNED'):
                with patch.object(s,key,None),self.assertRaises(ValueError):s.check(pair)
            for change in ({'readback_bytes':s.SIZE},{'pending_extension':{}},{'restore_target':'MEMBER_EVENTS'}):
                (pair/'manifest.json').write_bytes(s.rq._canonical(manifest|change))
                with self.assertRaises(ValueError):s.check(pair)
if __name__=='__main__':
    unittest.main()
