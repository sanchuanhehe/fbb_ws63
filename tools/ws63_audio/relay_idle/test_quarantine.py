"""Offline-only. Real historical bytes, synthetic operator receipts. No SDK or target."""
import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.append(str(Path.cwd()/'tools/ws63_audio/relay_idle'))
import quarantine as q
from test_solo import transcript

G,T = q.solo.PAIR
NS = 10**9


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = q.plan()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir='/tmp')
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.mem = {}
        def insert(obj, **args):
            ctx = patch.multiple(obj,**args)
            ctx.start()
            self.addCleanup(ctx.stop)
        original = q.read
        def reader(path,digest=None):
            if path not in self.mem:
                return original(path,digest)
            data = self.mem[path]
            q.need(not digest or digest==q.sha(data),'fixture digest')
            return data
        insert(q, read=reader, plan=lambda:copy.deepcopy(self.plan), TRIAL=root/'used-media', R=root, S=root/'board', M=root/'board/quarantine')
        insert(q.solo, read=reader, WINDOW=str(root))
        self.put(q.M/'plan.json',self.plan)
        self.clock = q._prior(self.plan)['end_ns'] + NS

    def put(self,p,x):
        # Only names live in the temporary directory. Never write any image or package.
        self.assertTrue(p.is_relative_to(q.R))
        p.parent.mkdir(parents=True,exist_ok=True)
        p.touch()
        self.mem[p]=x if type(x) is bytes else q.js(x)

    def mutate(self,p,x,check):
        original=self.mem[p]
        try:
            self.put(p,x)
            with self.assertRaises((ValueError,KeyError,FileNotFoundError)):
                check()
        finally:
            self.mem[p]=original

    def review(self,step):
        request = q.preflight(step)
        sn = T if step==T else G
        state = q.load(q.w.outdir(sn)/'before.json')['state']
        state['stamp']=self.clock
        return dict(action=step,profile=request['profile'],preceding=request['preceding'],site=q.SITE,owner=state)

    def consume(self,step):
        record=self.review(step)
        result=q.before_install(step,record)
        self.assertFalse(result['install_authorized'])
        self.put(q.M/(step+'.json'),record)
        self.clock+=NS
        with self.assertRaises(ValueError):
            q.before_install(step,record)

    def ap1(self,sn,stage):
        post=stage=='new'
        p=q.S/stage/sn
        if post:p=p/'read'
        cmd,cfg=q._batch(sn,p,q.POST if post else q.PRE)
        self.put(p/'readback.cfg',cfg)
        self.put(p/'openocd.log',q.due(f'new/{sn}/read/openocd.log') if post else q.history(sn,'openocd.log'))
        for k in q.POST if post else q.PRE:
            x=q.history(sn,k+'.bin')
            if post and k=='application':
                x=q.read(q.A/self.plan['installations'][sn]['build']/'ws63-audio-sign.bin').ljust(q.SIZE,b'\xff')
            self.put(p/(k+'.bin'),x)
        a,b,c=[q.load(q.w.outdir(sn)/(k+'.json')) for k in ('before','during','after')]
        a['argv']=cmd
        a['config']=q.sha(cfg)
        a['state']['stamp']=self.clock
        b['stamp']=self.clock+10*NS
        c['state']['stamp']=self.clock+110*NS
        for name,item in zip(('before','during','after'),(a,b,c)):
            self.put(p/(name+'.json'),item)
        self.put(p/'process.json',dict(serial=sn,argv=cmd,start_ns=self.clock+1,end_ns=self.clock+109*NS,exit=0))
        self.clock+=111*NS

    def restores(self):
        self.consume('preimages')
        for sn in (G,T):self.ap1(sn,'old')
        q.preimages()
        for sn in (G,T):
            old=q.due('restore/'+sn+'/restore.fwpkg')
            self.put(q.S/'restore'/sn/'restore.fwpkg',old[:-q.SIZE-16]+q.history(sn,'application.bin')+bytes(16))
        self.put(q.S/'recovery.json',{s:self.plan['installations'][s]['rollback'] for s in (G,T)})
        q.recovery()

    def install(self,sn):
        self.consume(sn)
        pin=q._candidate(self.plan,sn)
        build=q.A/pin['build']
        out,flash=q.S/'new'/sn,q.S/'flash'/sn
        meta=q.decode(q.due('flash/'+sn+'/metadata.json'))
        meta.update(image_sha256=q.solo.SIGNED[sn],package_sha256=pin['files']['ws63-audio-app.fwpkg'])
        meta['flash'][-1]=str(build/'ws63-audio-app.fwpkg')
        self.put(flash/'metadata.json',meta)
        self.put(flash/'reset.log',b'RESET_ASSERTED\nRESET_RELEASED\n')
        self.put(flash/'flash.log',b'Flashing completed successfully!\n')
        f=q.decode(q.due('new/'+sn+'/flash-process.json'))
        f['argv'][3:5]=[str(build),str(flash)]
        f.update(start_ns=self.clock,end_ns=self.clock+95*NS)
        self.put(out/'flash-process.json',f)
        self.clock+=96*NS
        data=transcript(sn)
        reads=[[i*250000000,(i+1)*250000000,len(data) if i==248 else 0] for i in range(336)]
        self.put(out/'solo.uart.bin',data)
        self.put(out/'solo-window.json',q.solo.record(sn,data,pin,self.clock,reads))
        self.clock+=85*NS
        self.ap1(sn,'new')
        for name in ('application.bin','history.bin','process.json'):
            self.put(out/name,q.read(out/'read'/name))
        image=q.read(build/'ws63-audio-sign.bin')
        self.put(out/'verify.json',dict(signed=True,all_bytes=True,tail=True,actual=pin['full'],expected=pin['full'],
            length=q.SIZE,range=[q.BASE,q.END],app=q.sha(image),signed_length=len(image),
            receipt=q.sha(q.read(flash/'metadata.json')),boot_sha=q.sha(data),
            history=int.from_bytes(q.read(out/'history.bin'),'little'),window_sha=q.sha(q.read(out/'solo-window.json'))))
        snap=q.decode(q.due('ready/'+sn+'/snapshot.json'))
        snap.update(build=str(build),flash_record=str(flash/'metadata.json'),ELF_sha256=pin['files']['ws63-audio.elf'])
        saved=q.due('ready/'+sn+'/openocd.log').decode('ascii')
        for item in snap['image_witness']['records']:
            off=item['address']-q.BASE
            old=' '.join(hex(v) for v in bytes.fromhex(item['actual']))
            new=' '.join(hex(v) for v in image[off:off+32])
            saved=saved.replace(old,new)
        snap['command'][-1]=str(q.S/'ready'/sn/'snapshot.tcl')
        snap['image_witness']=q.snap.image_witness_result(saved,q.snap.image_witnesses(image))
        self.put(q.S/'ready'/sn/'openocd.log',saved.encode())
        self.put(q.S/'ready'/sn/'gdb-layout.txt',q.due('ready/'+sn+'/gdb-layout.txt'))
        self.put(q.S/'ready'/sn/'snapshot.json',snap)
        self.put(q.S/'ready'/sn/'quiet.json',dict(serial=sn,quiet=True,live_image=True,sha256=q.digest(snap)))

    def test_frozen_failure_and_scope(self):
        self.assertFalse(self.plan['due_safe'])
        self.assertFalse(self.plan['due_watch_retired'])
        self.assertEqual(self.plan['prior']['boards'][T]['last_observed_gap'],1)
        for sn in (G,T):
            with self.assertRaises(ValueError):
                q.solo.inspect(sn,q.due(f'new/{sn}/solo.uart.bin'))
        self.mutate(q.M/'plan.json',dict(self.plan,reset_authorized=True),lambda:q.preflight('preimages'))

    def test_no_site_wrong_board_occupied_and_stale(self):
        r=self.review('preimages')
        bad=copy.deepcopy(r)
        bad['owner']['bridge']['/dev/bus/usb/007/008']=[333]
        wrong=copy.deepcopy(r)
        wrong['owner']['live']['nodes'][T]['topology']='7-1.4'
        for item in (dict(r,site=''),dict(r,action=T),dict(r,preceding='0'*64),bad,wrong,
                     dict(r,owner=dict(r['owner'],stamp=1))):
            with self.assertRaises(ValueError):q.before_install('preimages',item)

    def test_preimages_and_process(self):
        self.restores()
        p=q.S/'old'/T
        for k in q.PRE:
            val=q.read(p/(k+'.bin'))
            self.mutate(p/(k+'.bin'),val[:-1]+bytes([val[-1]^1]),q.preimages)
        self.mutate(p/'readback.cfg',q.read(q.PREVIOUS/'board'/'old'/T/'readback.cfg'),q.preimages)
        self.mutate(p/'openocd.log',b'Error : interrupted\n'+q.read(p/'openocd.log'),q.preimages)
        self.mutate(p/'during.json',q.load(q.S/'old'/G/'during.json'),q.preimages)
        for extra in (dict(exit=False),dict(serial=G),dict(start_ns=0)):
            self.mutate(p/'process.json',dict(q.load(p/'process.json'),**extra),q.preimages)
        self.mutate(q.S/'restore'/G/'restore.fwpkg',q.read(q.S/'restore'/T/'restore.fwpkg'),q.recovery)

    def test_expired_owner_and_missing_current_read_are_rejected(self):
        archived=self.plan['prior']['expired']
        self.assertEqual(archived['reads_per_board'],2)
        self.assertFalse(archived['old_approval_reused'] or archived['gap_continuity_proven'])
        previous=q.load(q.PREVIOUS/'board/quarantine/preimages.json')
        with self.assertRaises(ValueError):q.before_install('preimages',previous)
        self.consume('preimages')
        self.ap1(G,'old')
        with self.assertRaises((ValueError,FileNotFoundError)):q.preimages()
        self.clock+=3600*NS
        self.ap1(T,'old')
        with self.assertRaisesRegex(ValueError,'stale readback'):q.preimages()

    def test_sequential_review(self):
        self.restores()
        with self.assertRaises(ValueError):q.preflight(T)
        r=self.review(G)
        with self.assertRaises(ValueError):
            q.before_install(G,dict(r,owner=dict(r['owner'],stamp=self.clock+3600*NS)))
        self.install(G)
        self.install(T)
        result=q.installed()
        self.assertFalse(result['media_authorized'])
        for sn in (G,T):
            row=result['receipts'][sn]['solo']
            self.assertTrue(row['deadline_failure'])
            self.assertEqual(row['observed_ns'],84*NS)
            self.assertGreater(row['tail_reads'],0)

    def test_boot_control_legacy_and_interrupted_entries(self):
        for name in ('before-quiet','used','campaign-process.json','old','confirm','new','flash','ready'):
            marker=q.S/name
            marker.touch()
            with self.assertRaises(ValueError):q.preflight('preimages')
            marker.unlink()
        q.TRIAL.touch()
        with self.assertRaises(ValueError):q.preflight('preimages')

    def test_first_board_cannot_be_replayed_as_second(self):
        self.restores()
        self.install(G)
        rec=self.review(T)
        for damaged in (dict(rec,site=''),dict(rec,action=G),dict(rec,profile='1'*64),
                        q.load(q.M/(G+'.json'))):
            with self.assertRaises(ValueError):q.before_install(T,damaged)
        f=q.S/'ready'/G/'openocd.log'
        raw=q.read(f)
        for old,new in ((b'IMAGE_WITNESS_0x230128=',b'IMAGE_WITNESS_0x230128=0 '),
                        (b'SNAPSHOT_RESUMED=running',b'SNAPSHOT_RESUMED=halted'),
                        (b'SNAPSHOT_worker_pending=0x0',b'SNAPSHOT_worker_pending=0x1')):
            self.assertIn(old,raw)
            self.mutate(f,raw.replace(old,new),lambda:q.before_install(T,rec))
        self.mutate(q.S/'flash'/G/'flash.log',b'Flashing completed successfully! changed',
                    lambda:q.before_install(T,rec))

    def test_archived_raw_witness_is_hex_not_hash(self):
        for s in (G,T):
            r=q.decode(q.due('ready/'+s+'/snapshot.json'))
            witnesses=q.snap.image_witnesses(q.history(s,'application.bin'))
            text=q.due('ready/'+s+'/openocd.log').decode('ascii')
            self.assertEqual(r['image_witness'],q.snap.image_witness_result(text,witnesses))
            self.assertTrue(r['image_witness']['matches'])

    def test_old_receipt_late_truncated_busy_or_misbound_blocks_t(self):
        self.restores()
        self.install(G)
        p=q.S/'new'/G
        review=lambda:q.preflight(T)
        raw=q.read(p/'solo.uart.bin')
        for change in (raw[:-1],raw+b'[AUDIOCTRL] CONNECTION late\n',raw.replace(b'phase=12',b'phase=11')):
            self.mutate(p/'solo.uart.bin',change,review)
        window=q.load(p/'solo-window.json')
        self.mutate(p/'solo-window.json',dict(window,reads=window['reads'][:-1]),review)
        self.mutate(p/'flash-process.json',dict(q.load(p/'flash-process.json'),end_ns=window['start_ns']+1),review)
        self.mutate(p/'flash-process.json',q.decode(q.due('new/'+G+'/flash-process.json')),review)
        self.mutate(p/'read'/'application.bin',q.history(G,'application.bin'),review)
        self.mutate(q.S/'flash'/G/'reset.log',b'RESET_RELEASED\nRESET_ASSERTED\n',review)
        f=q.S/'ready'/G
        self.mutate(f/'quiet.json',dict(q.load(f/'quiet.json'),quiet=False),review)
        r=q.load(f/'snapshot.json')
        r['values']['worker_pending']=1
        self.put(f/'snapshot.json',r)
        self.put(f/'quiet.json',dict(q.load(f/'quiet.json'),sha256=q.digest(r)))
        with self.assertRaises(ValueError):review()


if __name__=='__main__':
    unittest.main()
