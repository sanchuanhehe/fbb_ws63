"""Pure fixtures and immutable, previously sealed artifacts. No device entry."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
def guard(name,args):
    if name=='subprocess.Popen':
        if Path(args[0]).name!='llvm-nm' or len(args[1])!=3 or args[1][1]!='-S':
            raise AssertionError('no live subprocess')
    if name in ('os.system','socket.connect','socket.bind'):raise AssertionError('not offline')
    if name=='open' and type(args[0]) is str and args[0].startswith(('/dev/tty','/dev/bus','/sys/','/proc/')):
        raise AssertionError('no live access')
if __name__=='__main__':
    sys.addaudithook(guard)
sys.path.insert(0,str(Path(__file__).resolve().parent))
import handoff as h
sys.path.insert(0,str(h.F/'relay_idle'))
import test_solo

def fixture(g='23121301'):
    sdk=h.A/'relay-idle-sdk-20261228'
    ck=json.loads((sdk/'check.json').read_text())
    nodes=[dict(build=x['candidate']['build'],signed=x['candidate']['digests'][h.APP],
                elf=x['candidate']['digests'][h.ELF]) for x in ck]
    now=h.digest({p.name:h.sha(p.read_bytes()) for p in h.F.glob('*.py') if not p.name.startswith('test_')})
    return dict(window='relay-fake-window',trial='control-fake',g=g,tools=now,
         expected='0'*64,sdk=sdk.name,sdk_g='23121305',sdk_sha='88f13fddacb52329358aff26a17ba709dc1f0fcb9faaaa746930310ffcea016f',
         base=ck[0]['candidate']['base'],nodes=nodes,ends={s:h.OLD for s in h.PAIR})

def predecessor():
    return dict(window='relay-idle-window-20261229',trial='control-relay-idle-g305-20261229-r1',
                g='23121305',tools='59f577797d61a8f9b92154bbfc20c11645deb56fb711481c42e6f9b15ba40f70',
                expected='ac8fac6ca09f9f429b65ed554ec37301333bbe79bbba6f38682b421905d81775',
                window_sha='4b6cf34ca4db164cf400bb098cef0a9d89f686333e45507a8f0026de87b99e2f',
                trial_sha='d8f4ceeea813c978b7bd9862acba46fae0fdc86558e260f42722db19d193f18b')

class Host(unittest.TestCase):
    def test_prehost_exit_is_not_media_or_general_failure_admission(self):
        trial=h.A/'control-relay-reserve-g301-20261229-r1'
        if not trial.is_dir():self.skipTest('requires the recorded failed pair')
        sys.path.insert(0,str(h.F))
        from prehost_failure_evidence import observe
        from secure_pcm_evidence import campaign_boot_epoch,campaign_child_epoch
        for i,sn in enumerate(h.PAIR):
            args=(trial/(sn+'.uart.bin'),trial/'campaign.json',i)
            data,_=campaign_boot_epoch(*args)
            self.assertRaises(ValueError,campaign_child_epoch,*args)
            self.assertIs(h._prehost_rows(data,i,observe)['media_pass'],False)
            self.assertRaises(ValueError,h._prehost_rows,data,1-i,observe)
            for bad in (data.replace(b'acquired=0 pcm_attached',b'acquired=1 pcm_attached'),
                        data.replace(b'command_pending=0',b'command_pending=1'),
                        data.replace(b'pending=0',b'pending=1'),
                        data+b'[AUDIOCTRL] UPDATE\n',data+b'PANIC\n',data[:-1]):
                self.assertRaises(ValueError,h._prehost_rows,bad,i,observe)

    def test_installed_receipt_belongs_only_to_current_window(self):
        prior=predecessor()
        with tempfile.TemporaryDirectory() as root,patch.object(h,'A',Path(root)):
            spec=dict(window='active',prior=prior,prior_rows={s:{'pin':{'files':{h.APP:s}}} for s in h.PAIR})
            obs=h._installed_observer(spec)
            self.assertEqual(obs.G,prior['g'])
            self.assertEqual(obs.q.solo.SIGNED,{s:s for s in h.PAIR})
            new=h.A/spec['window']/'board/before-quiet'/obs.G/'quiet.json'
            new.parent.mkdir(parents=True)
            obs.save(new,{'scope':'test'})
            self.assertEqual(obs.q.load(new),{'scope':'test'})
            self.assertRaises(FileExistsError,obs.save,new,{})
            self.assertRaises(ValueError,obs.save,h.A/prior['window']/'quiet.json',{})

    def test_private_instances_and_swap(self):
        a,b=[h._operator(fixture(s)) for s in h.PAIR]
        self.assertIsNot(a.q,b.q)
        for c in (a,b):
            self.assertEqual(c.PAIR,c.q.solo.PAIR)
            self.assertEqual(c.g._out(c.T),c.q.S/'new'/c.T)
            self.assertEqual(c.RESET,h.RESET[c.G])
            p=dict(installations={sn:dict(build=f'build-fake-{n}') for n,sn in enumerate(c.PAIR,1)})
            c.N={sn:h.A/pin['build'] for sn,pin in p['installations'].items()}
            self.assertEqual(c._argv()[c._argv().index('--client-serial')+1],c.G)
            for n,sn in enumerate(c.PAIR,1):
                entry=c.g._plan(p,sn)
                self.assertEqual(entry['argv'][2:4],[sn,str(c.N[sn])])
                self.assertIn('adapter serial '+sn,' '.join(entry['reset']))
                self.assertEqual(entry['serial'],sn)
                self.assertEqual(entry['candidate']['build'],f'build-fake-{n}')
                self.assertEqual(c.q.PRE['application'],(h.BASE,h.OLD-h.BASE))
        self.assertEqual(a.G,b.T)
        self.assertRaises(ValueError,h._roles,'23121309')
    def test_real_archived_binaries(self):
        for g in h.PAIR:
            p=fixture(g)
            c=h._operator(p)
            pins=h._sdk(c,p)
            for i,sn in enumerate(c.PAIR):
                self.assertEqual(pins[sn]['wall'],[0xa39f58,508])
                self.assertEqual(pins[sn]['files'][h.APP],p['nodes'][i]['signed'])
                self.assertEqual(pins[sn]['full'][:8],('da9d7ef5','632e3bc9')[i])
        for name in ('signed','elf'):
            p=fixture()
            p['nodes'][0][name]='0'*64
            self.assertRaises(ValueError,h._sdk,h._operator(p),p)
        for field,val in [('sdk_sha','0'*64),('tools','0'*64),('base','f'*40),('ends',{s:h.UP for s in h.PAIR})]:
            p=fixture();p[field]=val
            self.assertRaises(ValueError,h._sdk,h._operator(p),p)
    def test_geometry(self):
        a,b=h.OLD-h.BASE,h.UP-h.BASE
        for length in (a-4095,a,a+1,b):
            end=h.OLD if length<=a else h.UP
            self.assertEqual(h._end(length,end),end)
            self.assertRaises(ValueError,h._end,length,h.UP if end==h.OLD else h.OLD)
        for length in (a-4096,b+1):self.assertRaises(ValueError,h._end,length,h.UP)
        self.assertRaises(ValueError,h._prior_image,bytes(a),h.UP,b'')
        self.assertRaises(ValueError,h._prior_image,bytes(a),h.UP,bytes(4096))
        self.assertRaises(ValueError,h._prior_image,bytes(b),h.OLD,b'')
        self.assertEqual(len(h._prior_image(bytes(a),h.UP,b'\xff'*4096)),b)
        c=h._operator(fixture())
        h._span(c.q,h.UP)
        self.assertEqual(c.q.PRE['tail'],(h.OLD,4096))
        self.assertEqual(c.q.POST['application'],(h.BASE,b))
        self.assertEqual(c.q.solo.END,h.UP)
        for n in (b+1,b+3*4096,h.LIMIT-h.BASE):
            end=h.BASE+4096*((n+4095)//4096)
            self.assertEqual(h._end(n,end),end)
        for bad in (0,True,h.LIMIT-h.BASE+1):self.assertRaises(ValueError,h._end,bad,h.LIMIT)
        for bad in (h.BASE,h.UP+1,h.LIMIT+4096,float(h.UP)):
            self.assertRaises(ValueError,h._span,c.q,bad)
    def test_dynamic_suffix(self):
        c=h._operator(fixture())
        start=h.UP
        prior=bytes(start-h.BASE)
        with tempfile.TemporaryDirectory() as d,patch.object(h,'ROOT',Path(d)):
            backups={sn:{'path':sn} for sn in c.PAIR}
            for i,sn in enumerate(c.PAIR):
                length=(3+i)*4096
                end=start+length
                h._pre_span(c.q,end,start,end)
                self.assertEqual(c.q.PRE['application'],(h.BASE,end-h.BASE))
                self.assertEqual(c.q.PRE['tail'],(start,length))
                _,cfg=c.q._batch(sn,c.q.S/'old'/sn,c.q.PRE)
                self.assertEqual(cfg.count(b'ws63_ap1_dump'),5)
                self.assertIn(('tail.bin} %s %s\n'%(hex(start),hex(length))).encode(),cfg)
                self.assertEqual(c.q.POST['application'],(h.BASE,end-h.BASE))
                self.assertRaises(ValueError,h._pre_span,c.q,end,start,end+4096)
                self.assertRaises(ValueError,h._pre_span,c.q,end,start,end-4096)
                # Poison the preceding sector and the byte just beyond the new end.
                archive=h.ROOT/sn
                suffix=b'\xff'*length
                def image():
                    return h._prior_image(prior,end,h._extension(backups,sn,start,end))
                with archive.open('wb') as out:
                    out.seek(start-0x200000)
                    out.write(suffix+b'X')
                self.assertEqual(image(),prior+suffix)
                with archive.open('r+b') as out:
                    out.seek(start-0x200000+4096)
                    out.write(b'X')
                self.assertRaises(ValueError,image)
                with archive.open('r+b') as out:
                    out.seek(start-0x200000)
                    out.write(suffix)
                    out.truncate(end-0x200000-1)
                self.assertRaises(ValueError,image)
                h._pre_span(c.q,start,end,end)
                self.assertEqual(c.q.PRE['tail'],(start,length))
                self.assertEqual(h._extension(backups,sn,end,end),b'')
    def test_packages_dynamic_sizes(self):
        p=fixture()
        c=h._operator(p)
        for sn in c.PAIR:
            template=c.q.due('restore/'+sn+'/restore.fwpkg')
            loader=(h.A/p['nodes'][0]['build']/'loaderboot.bin')
            old=template[-(h.OLD-h.BASE)-16:-16]
            self.assertEqual(template,h._restore_bytes(template,loader.read_bytes(),old))
            for end in (h.OLD,h.UP,h.UP+3*4096,h.LIMIT):
                h._span(c.q,end)
                new=old+b'\xff'*(end-h.OLD)
                blob=h._restore_bytes(template,loader.read_bytes(),new)
                with tempfile.TemporaryDirectory() as f:
                    app=Path(f)/'application.bin';app.write_bytes(new)
                    pkg=Path(f)/'restore.fwpkg';pkg.write_bytes(blob)
                    row=c.m._pack(pkg,loader,app)
                    self.assertEqual((row['end'],row['payload_sha']),(end,h.sha(new)))
                    pkg.write_bytes(blob[:-17]+bytes([blob[-17]^1])+blob[-16:])
                    self.assertRaises(ValueError,c.m._pack,pkg,loader,app)
            for n in (len(old)+1,h.LIMIT-h.BASE+4096):
                self.assertRaises(ValueError,h._restore_bytes,template,loader.read_bytes(),bytes(n))
            for i in (0,6,112,117,-1):
                damaged=bytearray(template);damaged[i]^=1
                self.assertRaises(ValueError,h._restore_bytes,bytes(damaged),loader.read_bytes(),old)
    def test_solo_both_directions(self):
        for g in h.PAIR:
            c=h._operator(fixture(g))
            for i,sn in enumerate(c.PAIR):
                data=test_solo.transcript(test_solo.solo.PAIR[i])
                window=test_solo.timing(sn,data)
                result=c.g._isolated(sn,data,test_solo.PIN,window)
                self.assertEqual(result['phases'],[4,12] if i==0 else [4,6,12])
                self.assertTrue(result['deadline_failure'])
                for bad in [data.replace(b'phase=12',b'phase=11'),data.replace(b'watch=0',b'watch=1'),
                            data+b'[AUDIOCTRL] BOUND x\n',test_solo.transcript(test_solo.solo.PAIR[1-i])]:
                    self.assertRaises(ValueError,c.g._isolated,sn,bad,test_solo.PIN,test_solo.timing(sn,bad))
                window['reads'].pop()
                self.assertRaises(ValueError,c.g._isolated,sn,data,test_solo.PIN,window)
    def test_preserved_sector_after_shrink(self):
        for span in (h.UP,h.UP+8192):self._shrink(span)
    def _shrink(self,span):
        # Read-only mock of the AP1 replay interface, not a capture.
        p=fixture()
        c=h._operator(p)
        sn=c.G
        p.update(spans=dict(p['ends']),origin_images={sn:{'tail.bin':h.sha(bytes(4096))}})
        self.assertEqual(h._guard(c,p,sn,20,None),20)
        p['spans'][sn]=span
        preserved=bytes(4096)+b'x'*(span-h.UP)
        p['origin_images'][sn]['tail.bin']=h.sha(preserved)
        with tempfile.TemporaryDirectory() as root:
            c.q.S=Path(root)
            old=c.q.S/'old'/sn;new=c.q.S/'new'/sn
            old.mkdir(parents=True);new.mkdir(parents=True)
            (old/'tail.bin').write_bytes(preserved)
            (new/'history.bin').write_bytes(bytes(4))
            other=h._operator(p)
            def fake(serial,where,stamp):
                self.assertEqual(serial,sn)
                self.assertEqual(other.q.PRE,dict(history=(0x400000a0,4),tail=(h.OLD,len(preserved)),history_end=(0x400000a0,4)))
                self.assertEqual(other.q.history(serial,'tail.bin'),preserved)
                self.assertEqual(where,c.q.S/'unchanged'/'old'/sn)
                return dict(end_ns=stamp+1)
            other.q._ap1=fake
            with patch.object(h,'_operator',return_value=other):
                self.assertEqual(h._guard(c,p,sn,20,None),21)
                i=len(preserved)//2
                (old/'tail.bin').write_bytes(preserved[:i]+b'y'+preserved[i+1:])
                self.assertRaises(ValueError,h._guard,c,p,sn,20,None)
    def test_readback_bound_to_each_signed_image(self):
        c=h._operator(fixture())
        with tempfile.TemporaryDirectory() as d:
            c.q.A=Path(d)
            c.q.S=Path(d)/'board'
            for i,sn in enumerate(c.PAIR):
                end=(h.UP+3*4096,h.LIMIT)[i]
                app=b'x'*(end-h.BASE-17)
                raw=app+b'\xff'*17
                h._span(c.q,h._end(len(app),end))
                c.q.solo.SIGNED[sn]=h.sha(app)
                out=c.g._out(sn)
                for folder in (out,c.g._flash(sn),c.q.A/sn):folder.mkdir(parents=True)
                (c.g._flash(sn)/'metadata.json').write_bytes(b'{}')
                (c.q.A/sn/h.APP).write_bytes(app)
                for key in ('history.bin','solo.uart.bin','solo-window.json'):(out/key).write_bytes(b'')
                for data,expected in ((raw,True),(raw[:-1],False),(raw[:-1]+b'X',False),
                        (raw[:h.UP-h.BASE]+b'Y'+raw[h.UP-h.BASE+1:],False)):
                    (out/'application.bin').write_bytes(data)
                    proof=c.g._verify(dict(build=sn),sn)
                    self.assertEqual(proof['range'],[h.BASE,end])
                    self.assertIs(proof['all_bytes'],expected)
    def test_legacy_geometry_replay_only(self):
        c=h._operator(fixture())
        a={s:h.UP for s in h.PAIR}
        for old in (h.TURN_OPERATOR,h.RESERVE_OPERATOR):
            def replay(end):
                spec=dict(operator=h.SOURCE,ends={s:end for s in h.PAIR},spans={s:end for s in h.PAIR})
                with patch.object(h,'_prepare_inputs',return_value=(c,spec)), \
                     patch.object(c.q,'load',return_value=dict(spec,operator=old)):
                    return h._prior_spec({})[1]
            self.assertEqual(replay(h.UP),dict(operator=old,ends=a,spans=a))
            self.assertRaises(ValueError,replay,h.UP+4096)
        wide={s:h.UP+3*4096 for s in h.PAIR}
        spec=dict(operator=h.SOURCE,ends=wide,spans=wide)
        with patch.object(h,'_prepare_inputs',return_value=(c,spec)), \
             patch.object(c.q,'load',return_value=dict(spec,operator=h.DYNAMIC_OPERATOR)):
            self.assertEqual(h._prior_spec({})[1],dict(operator=h.DYNAMIC_OPERATOR,ends=wide,spans=wide))
    def test_renew_ready_requires_expiry_seal_and_matching_ap1(self):
        p=fixture()
        c=h._operator(p)
        end=h.UP+4096
        part=bytes(range(256))
        apps={sn:bytes([i+1])*(end-h.BASE-4096)+b'\xff'*4096 for i,sn in enumerate(c.PAIR)}
        hists={sn:(31+i).to_bytes(4,'little') for i,sn in enumerate(c.PAIR)}
        spec={**p,'ends':{s:end for s in c.PAIR},'spans':{s:end for s in c.PAIR},
              'boards':{sn:dict(end=end,full=h.sha(apps[sn])) for sn in c.PAIR},
              'origin_images':{sn:{'partition.bin':h.sha(part)} for sn in c.PAIR}}
        ready_proof=dict(origin=1000,after=2000)
        owner_sample=c.q.load(h.A/'relay-rejoin-g301-20261229/board/handoff/origin.json')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/p['window']
            c.q.R=root;c.q.S=root/'board'
            for sn in c.PAIR:
                new=c.q.S/'new'/sn;old=c.q.S/'old'/sn
                new.mkdir(parents=True);old.mkdir(parents=True)
                (new/'application.bin').write_bytes(apps[sn])
                (new/'history.bin').write_bytes(hists[sn])
                (old/'partition.bin').write_bytes(part)
            seal_bytes=h._ready_seal_bytes(c.q,root)
            seal=h.sha(seal_bytes)
            orig_op=h._operator
            def make_obs(profile_arg):
                obs=orig_op(p)
                obs.q.R=root
                def fake_observe(sn,folder,ranges,previous,expected,state):
                    folder.mkdir(parents=True)
                    (folder/'application.bin').write_bytes(apps[sn])
                    (folder/'tail.bin').write_bytes(apps[sn][-4096:])
                    (folder/'partition.bin').write_bytes(part)
                    (folder/'history.bin').write_bytes(hists[sn])
                    (folder/'history_end.bin').write_bytes(hists[sn])
                    (folder/'readback.cfg').write_bytes(b'cfg')
                def fake_ap1(sn,folder,last):
                    for k,(_,sz) in obs.q.PRE.items():
                        b=(folder/(k+'.bin')).read_bytes()
                        h.need(len(b)==sz and b==obs.q.history(sn,k+'.bin'),'AP1 '+k)
                    return dict(end_ns=last+100,stamps=[last+10,last+50,last+100],sha256='a'*64)
                obs.m._observe=fake_observe
                obs.q._ap1=fake_ap1
                return obs
            # Reject when window has not expired yet or seal mismatches.
            def state_at(base_ns):
                stamps=iter([base_ns,base_ns+10,base_ns+200,base_ns+400])
                return lambda sn,pid=None:dict(owner_sample,stamp=next(stamps))
            c.m._state=lambda fd:state_at(1000+c.TTL-1)
            self.assertRaises(ValueError,h._renew,c,spec,ready_proof,seal,fd=1)
            c.m._state=lambda fd:state_at(1000+c.TTL)
            self.assertRaises(ValueError,h._renew,c,spec,ready_proof,'0'*64,fd=1)
            with patch.object(h,'_operator',side_effect=make_obs):
                c.m._state=lambda fd:state_at(1000+c.TTL)
                proof=h._renew(c,spec,ready_proof,seal,fd=1)
                self.assertEqual(proof['ready_seal'],seal)
                self.assertEqual(proof['origin'],1000+c.TTL)
                # Offline replay succeeds and ignores post-ready files/SHA256SUMS.
                (c.q.S/'paired-intent.json').write_bytes(b'{}')
                (root/'SHA256SUMS').write_bytes(b'ignore\n')
                self.assertEqual(h._renew(c,spec,ready_proof),proof)
                # Tampering with pre-renewal ready files or overnight reset history fails.
                (root/'extra.txt').write_bytes(b'x')
                self.assertRaises(ValueError,h._renew,c,spec,ready_proof)
                (root/'extra.txt').unlink()
                (c.q.S/'renew/old'/c.G/'history.bin').write_bytes((99).to_bytes(4,'little'))
                self.assertRaises(ValueError,h._renew,c,spec,ready_proof)
    def test_renew_install_g_requires_expiry_seal_and_matching_g_t_ap1(self):
        p=fixture()
        c=h._operator(p)
        end=h.UP+4096
        span=end+4096
        part=bytes(range(256))
        g_app=b'\x11'*(end-h.BASE-4096)+b'\xff'*4096
        t_old=b'\x22'*(span-h.BASE-8192)+b'\xff'*8192
        g_hist=(41).to_bytes(4,'little')
        t_hist=(27).to_bytes(4,'little')
        spec={**p,'ends':{s:end for s in c.PAIR},'spans':{c.G:span,c.T:span},
              'prior_rows':{c.G:dict(end=span),c.T:dict(end=span)},
              'boards':{c.G:dict(end=end,full=h.sha(g_app)),c.T:dict(end=end,full='b'*64)},
              'origin_images':{c.G:{'partition.bin':h.sha(part)},
                               c.T:{'partition.bin':h.sha(part),'application.bin':h.sha(t_old),
                                    'tail.bin':h.sha(t_old[-(span-end):]),'history.bin':h.sha(t_hist)}}}
        g_proof=dict(origin=1000,after=2000)
        owner_sample=c.q.load(h.A/'relay-rejoin-g301-20261229/board/handoff/origin.json')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/p['window']
            c.q.R=root;c.q.S=root/'board';c.q.M=c.q.S/'handoff'
            new_g=c.q.S/'new'/c.G;old_g=c.q.S/'old'/c.G;old_t=c.q.S/'old'/c.T
            for folder in (new_g,old_g,old_t,c.q.M):folder.mkdir(parents=True)
            (new_g/'application.bin').write_bytes(g_app)
            (new_g/'history.bin').write_bytes(g_hist)
            (old_g/'partition.bin').write_bytes(part)
            (old_t/'partition.bin').write_bytes(part)
            (old_t/'application.bin').write_bytes(t_old)
            (old_t/'tail.bin').write_bytes(t_old[-(span-end):])
            (old_t/'history.bin').write_bytes(t_hist)
            seal=h.sha(h._g_seal_bytes(c.q,root,c.T))
            orig_op=h._operator
            def make_obs(profile_arg):
                obs=orig_op(p)
                obs.q.R=root
                def fake_observe(sn,folder,ranges,previous,expected,state):
                    folder.mkdir(parents=True)
                    app=g_app if sn==c.G else t_old
                    hist=g_hist if sn==c.G else t_hist
                    tail=g_app[-4096:] if sn==c.G else t_old[-(span-end):]
                    (folder/'application.bin').write_bytes(app)
                    (folder/'tail.bin').write_bytes(tail)
                    (folder/'partition.bin').write_bytes(part)
                    (folder/'history.bin').write_bytes(hist)
                    (folder/'history_end.bin').write_bytes(hist)
                    (folder/'readback.cfg').write_bytes(b'cfg')
                def fake_ap1(sn,folder,last):
                    for k,(_,sz) in obs.q.PRE.items():
                        b=(folder/(k+'.bin')).read_bytes()
                        h.need(len(b)==sz and b==obs.q.history(sn,k+'.bin'),'AP1 '+k)
                    return dict(end_ns=last+100,stamps=[last+10,last+50,last+100],sha256='a'*64)
                obs.m._observe=fake_observe
                obs.q._ap1=fake_ap1
                return obs
            def state_at(base_ns):
                stamps=iter([base_ns,base_ns+10,base_ns+200,base_ns+400])
                return lambda sn,pid=None:dict(owner_sample,stamp=next(stamps))
            c.m._state=lambda fd:state_at(1000+c.TTL-1)
            self.assertRaises(ValueError,h._renew_g,c,spec,g_proof,seal,fd=1)
            with patch.object(h,'_operator',side_effect=make_obs):
                c.m._state=lambda fd:state_at(1000+c.TTL)
                proof=h._renew_g(c,spec,g_proof,seal,fd=1)
                self.assertEqual(proof['g_seal'],seal)
                self.assertEqual(proof['origin'],1000+c.TTL)
                # Post-T installation and paired files are ignored on offline replay.
                (c.q.M/(c.T+'-done.json')).write_bytes(b'{}')
                (c.q.S/'new'/c.T).mkdir(parents=True)
                (c.q.S/'new'/c.T/'verify.json').write_bytes(b'{}')
                (root/'t-ready-intent.json').write_bytes(b'{}')
                (root/'SHA256SUMS').write_bytes(b'ignore\n')
                self.assertEqual(h._renew_g(c,spec,g_proof),proof)
                (c.q.S/'renew_g/old'/c.T/'history.bin').write_bytes((99).to_bytes(4,'little'))
                self.assertRaises(ValueError,h._renew_g,c,spec,g_proof)
    def test_preexisting_elf_resource_proof(self):
        c=h._operator(fixture('23121305'))
        for sn in c.PAIR:
            r=c.q.decode(c.q.due('ready/'+sn+'/snapshot.json'))
            b=Path(r['build'])
            pin=dict(build=b.name,files={h.APP:h.sha((b/h.APP).read_bytes()),h.ELF:r['ELF_sha256']})
            c.q.solo.SIGNED[sn]=pin['files'][h.APP]
            path=h.A/'relay-due-window-20261217/board/ready'/sn
            self.assertEqual(h._snapshot(c,sn,pin,path,Path(r['flash_record'])),h.sha((path/'snapshot.json').read_bytes()))
            self.assertRaises(ValueError,h._snapshot,c,sn,pin,path,Path('/tmp/wrong'))
    def test_immutable_archive(self):
        q=h._operator(fixture()).q
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'app';src.write_bytes(b'ok')
            line=h.sha(b'ok')+'  ./app\n'
            for body in (line*2,line.replace('./app','../app')):
                (root/'SHA256SUMS').write_text(body)
                self.assertRaises(ValueError,h._index,q,root,h.sha(body.encode()))
            (root/'SHA256SUMS').write_text(line)
            idx=h._index(q,root,h.sha(line.encode()))
            self.assertEqual(h._get(q,idx,src),b'ok')
            src.write_bytes(b'wrong')
            self.assertRaises(ValueError,h._get,q,idx,src)
    def test_archived_handoff_with_new_policy(self):
        pins=h._prior(predecessor())
        c=h._operator(predecessor())
        for sn,p in pins.items():
            self.assertEqual((p['history'],p['end']),(24,h.OLD))
            proof=c.q._ap1(sn,c.q.S/'new'/sn/'read',0,True)
            self.assertGreater(proof['end_ns'],0)
        self.assertRaises(ValueError,h._prior,dict(predecessor(),trial_sha='0'*64))
        self.assertRaises(ValueError,h._prior,dict(predecessor(),g='23121301'))
    def test_full_plan_fixture(self):
        # Use the real sealed predecessor and previously built ELFs. No access
        # to a physical board or to the unrelated contents of the 4 MiB backups.
        op=h._operator
        def offline(p):
            c=op(p)
            c.m._backups=lambda:None
            return c
        for sn in h.PAIR:
            with tempfile.TemporaryDirectory() as root:
                p=fixture(sn)
                c=op(p)
                participants={s:dict(node=i+1,build_manifest_sha256=h.sha((h.A/p['nodes'][i]['build']/'manifest.json').read_bytes()))
                              for i,s in enumerate(c.PAIR)}
                dry=dict(reset_commands=[],reset_events=[],expected_boards=participants,
                         periodic_observer_tools=c._inputs(),periodic_body_capture_version=1,
                         full_window_requested=True,requested_seconds_after_resets=60)
                data=json.dumps(dry).encode()
                (Path(root)/'campaign.json').write_bytes(data)
                p.update(prior=predecessor(),offline='dry-test',offline_sha=h.sha(data),
                         spans=dict(p['ends']),expected=h.digest(participants))
                with patch.object(h,'_operator',side_effect=offline),patch.object(h,'_offline_record',side_effect=lambda q,p:q.read(Path(root)/'campaign.json',p['offline_sha'])):
                    c,spec=h._prepare_inputs(p)
                    self.assertEqual(spec,json.loads(json.dumps(spec)))
                    self.assertEqual(spec['reset_order'],list(reversed(c.PAIR)))
                    for board in c.PAIR:
                        self.assertEqual(spec['origin_images'][board]['application.bin'],spec['prior_rows'][board]['pin']['full'])
                        self.assertEqual(spec['install'][board],c.g._plan(spec,board))
                    wrong=copy.deepcopy(p);wrong['spans'][sn]=h.UP
                    self.assertRaises(ValueError,h.plan,wrong)
    def test_no_entry_from_tmp(self):
        self.assertRaises(ValueError,h._arm,{},None,False)
        if h.SELF.is_relative_to('/tmp'):
            self.assertRaises(ValueError,h._arm,{},None,True)
        self.assertRaises(ValueError,h._dir,'../ignored')
        self.assertRaises(ValueError,h._dir,'/tmp')
        c=h._operator(fixture())
        for stamp in [100,200,201]:self.assertRaises(ValueError,c._live,200,100,stamp)
        c._live(200,100,101)

if __name__=='__main__':unittest.main(verbosity=2)
