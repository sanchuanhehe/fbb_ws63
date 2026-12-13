"""Non-hardware tests. Only the Jim stub is launched. Neither adapter nor serial calls."""
import json,sys,tempfile,subprocess,threading,time,copy,re
from pathlib import Path
import watch as w
if len(sys.argv)!=1 or not sys.dont_write_bytecode or not __debug__:raise SystemExit('use python3 -B')
ROOT=Path(__file__).resolve().parent
T,G=w.T,w.G
plan,prior=w.baseline()
pins=w.load(w.BASE/'periodic-rx-wake-field-20261214/ports.json')
def snapshot(media=None,obs=None):
    def fake(paths):
        lines=[]
        for path in paths:
            pid=media if path in [pins[sn]['uart'] for sn in [T,G]] else (obs if path==pins[T]['usb'] else None)
            if pid:lines.append(f'{path}: {pid}\n')
        return (0 if lines else 1,''.join(lines).encode())
    return w.snapshot_from(lambda:pins,lambda:True,fake)
ok={k:True for k in ['scope_granted','fresh_preflight','quiet','CPU_resumed','zero_writes']}
ok.update({key:{sn:plan['inputs']['inventory']['builds'][board][key] for sn,board in
    [(T,'T301_wake'),(G,'G305')]} for key in ['span','full_sha256']})
def rejects(fn,*args):
    try:fn(*args)
    except (ValueError,OSError):return True
    raise AssertionError('fixture accepted')
def meta(n):
    x=copy.deepcopy(prior)
    x['termination_reason']='observation_active'
    for key in ('reset_events','reset_commands'):x[key]=x[key][:n]
    for key in ('reset_boundaries','reset_offsets'):x[key]={sn:x[key][sn] for sn in (T,G)[:n]}
    return x
def publish(folder,body):
    p=folder/'campaign-progress.json'
    p.write_text(json.dumps(body))
    p.replace(folder/'campaign.json')
def install_archive(folder):
    folder.mkdir()
    for sn in [T,G]:
        (folder/(sn+'.reset.log')).write_bytes((w.OLD/(sn+'.reset.log')).read_bytes())
        n=prior['reset_events'][-1]['uart_after'][sn]
        (folder/(sn+'.uart.bin')).write_bytes((w.OLD/(sn+'.uart.bin')).read_bytes()[:n])
    (folder/'devices.json').write_bytes((w.OLD/'devices.json').read_bytes())
    publish(folder,meta(1))
def read_counts(out):
    raw=(out/'openocd.log').read_text()
    mt=re.search(r'^MOCK_COUNTS (\d+)\|(-?\d+)\|(\d+)\|(\d+)\|(\d+)$',raw,re.M)
    calls,trigger,polls,init,shutdown=map(int,mt.groups())
    obs=w.decode(out)
    assert shutdown==1 and (trigger<0 or trigger==calls)
    if 'WRH_FIRST_NONZERO ' in raw: assert obs['first_nonzero_partial']['after'] is None and not obs['first_nonzero_partial']['complete']
    if 'WRH_STOP' in raw:assert polls<=1 and 'CODE_END=' not in raw
    return dict(calls=calls,trigger=trigger,polls=polls,init=init,completed_samples=len(obs['samples']),
           gap_indices=[r['index'] for r in obs['gaps']],bus_race_gaps=len(obs['parent_rx_batches']['gaps']),
           stopped=next((s.split('|')[1] for s in obs['guard'] if s.startswith('WRH_STOP ')),None),
           first_raw=next((s.split('|')[-1] for s in obs['guard'] if s.startswith('WRH_FIRST_NONZERO ')),None),
           all_samples_observed=obs['all_samples_observed'])
def tcl_tests(tmp,base):
    out={}
    expected=dict(ok=(1716,None),race=(1716,None),wdt=(40,'first_nonzero'),partial=(4,'first_nonzero'),
         noinit=(0,'no_grant'),halted=(0,'cpu_begin'),revoke=(7,'revoked'),dead=(36,'no_grant'),
         rtc=(37,'rtc'),history=(41,'history'),bus=(3,'transport'),fault=(12,'transport'),
         short=(4,'short_read'),nmi=(10,'nmi'))
    for mode,(calls,why) in expected.items():
        folder=tmp/mode
        folder.mkdir()
        cfg=folder/'mock.cfg'
        cfg.write_text((base/'observe.cfg').read_text().replace(str(base),str(folder)))
        fake=subprocess.run(['jimsh',str(ROOT/'mock.tcl'),str(cfg),mode],capture_output=True,check=True)
        (folder/'openocd.log').write_bytes(fake.stdout)
        r=read_counts(folder)
        assert (r['calls'],r['stopped'])==(calls,why),(mode,r)
        assert r['all_samples_observed']==(why is None)
        assert r['bus_race_gaps']==int(mode=='race')
        if mode=='wdt':assert r['completed_samples']==2 and r['first_raw']=='0x00000001 0x00000001'
        if mode=='partial':assert r['completed_samples']==0 and r['first_raw']=='0x00000000 0x00000001'
        out[mode]=r
    return out
def gate_tests(folder):
    m=meta(2)
    assert w.checked_reset(folder,m,prior)==2 and w.checked_reset(folder,meta(1),prior)==1
    bad=[]
    for key,val in [('termination_reason','observation_deadline'),('fault_injection',{}),
                    ('full_window_requested',False),('reset_events',m['reset_events'][::-1])]:
        assert rejects(w.checked_reset,folder,{**m,key:val},prior)
        bad.append(key)
    broken=copy.deepcopy(m);broken['reset_events'][1]['exit']=1
    assert rejects(w.checked_reset,folder,broken,prior);bad.append('reset_exit')
    prev={}
    w.epoch(folder,m,prev)
    for sn,raw,reason in [(T,b'boot.\r\n','autonomous_boot'),(G,b'APP|exception:','exception'),
                          (G,b'[AUDIOCTRL] FAIL where=test','failure'),(T,b'[AUDIOPCM] BOOT ','repeat_pcm')]:
        path=folder/(sn+'.uart.bin')
        good=path.read_bytes()
        path.write_bytes(good+raw)
        assert rejects(w.epoch,folder,m,dict(prev))
        path.write_bytes(good)
        bad.append(reason)
    for i,key in enumerate(('missing_t_uart','foreign_g_uart','extra_t_ocd','foreign_g_ocd','unleased','renumbered')):
        proof=snapshot(123,567)
        if i==0:proof['owners'][pins[T]['uart']]=[]
        elif i==1:proof['owners'][pins[G]['uart']].append(8)
        elif i==2:proof['owners'][pins[T]['usb']].append(8)
        elif i==3:proof['owners'][pins[G]['usb']].append(8)
        elif i==4:proof['exclusive']=False
        else:proof['nodes']={}
        assert rejects(w.require_owner,proof,pins,123,567);bad.append(key)
    assert w.device_owners(['a','b'],0,b'b: 35 19\n')==dict(a=[],b=[19,35])
    for code,line in ((0,b''),(1,b'permission denied\n'),(2,b''),(0,b'a: 0\n'),
                      (0,b'b: 23\n'),(0,b'a: 13\na: 24\n'),(0,b'a: 23c\n'),(0,b'a: 34')):
        assert rejects(w.device_owners,['a'],code,line)

    return bad+['ambiguous_fuser']
class Media:
    def __init__(self,spec):self.pid=811111;self.args=spec['capture']
    def poll(self):return None
class MockJim:
    def __init__(self,cmd,log):
        self.args=cmd
        self.child=subprocess.Popen(['jimsh',str(ROOT/'mock.tcl'),cmd[-1],'pipe'],stdout=log,stderr=subprocess.STDOUT)
        self.pid=self.child.pid
    def poll(self):return self.child.poll()
    def wait(self,timeout):return self.child.wait(timeout=timeout)
def integration(folder,d,spec,mode='wdt'):
    media=Media(spec)
    obs=[]
    def launch(cmd,log):
        assert not obs
        obs.append(MockJim(cmd,log))
        return obs[0]
    def owners():
        if (d/'grant.0').exists() and mode=='owner':
            return snapshot(media.pid,1234567)
        if (d/'grant.0').exists() and mode=='reboot':
            with (folder/(T+'.uart.bin')).open('ab') as f:f.write(b'boot.\r\n')
        return snapshot(media.pid,obs[0].pid if obs and (d/'grant.init').exists() else None)
    second=threading.Timer(.080,publish,args=[folder,meta(2)])
    second.start()
    try:r=w.supervise(d,folder,spec,media,owners,launch)
    finally:second.join()
    assert len(obs)==1 and r.get('observer_exit')==0 and not r['child_unverified'],r
    counts=read_counts(d)
    if mode=='wdt':
        assert not r.get('error') and counts['calls']==40 and counts['completed_samples']==2 and counts['stopped']=='first_nonzero',counts
    else:
        assert r.get('error') and counts['calls']==21 and counts['completed_samples']==1 and counts['stopped']=='revoked',(counts,r)
        assert not (d/'grant.1').exists()
    assert not (d/'grant.3').exists() and (d/'STOP').exists() and media.poll() is None
    assert rejects(w.supervise,d,folder,spec,media,owners,launch)
    return dict(single_attempt=True,media_mock_untouched=True,receipt=counts,
            labels=[json.loads(x)['stage'] for x in (d/'grants.jsonl').read_text().splitlines()])
with tempfile.TemporaryDirectory() as scratch:
    tmp=Path(scratch)
    d=tmp/'observer'
    folder=tmp/'control-archived-fixture'
    spec=w.prepare(d,folder,snapshot(),ok)
    install_archive(folder)
    result=dict(no_hardware=True,source='Sealed reset/UART prefixes and synthetic MMIO data',
                bad_cases=gate_tests(folder),mock=tcl_tests(tmp,d),pipe=integration(folder,d,spec))
    for mode in ('owner','reboot'):
        fresh=tmp/('control-'+mode)
        observer=tmp/('observe-'+mode)
        spec=w.prepare(observer,fresh,snapshot(),ok)
        install_archive(fresh)
        result[mode]=integration(fresh,observer,spec,mode)
    print(json.dumps(result,indent=2,sort_keys=True))
