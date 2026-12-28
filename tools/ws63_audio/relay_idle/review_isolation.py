"""Read archived G305/T301 files only. No imports from the project or operator scripts."""
from pathlib import Path
from hashlib import sha256
import sys,struct,subprocess,json,re
if not __debug__:raise RuntimeError('do not use -O')
A=Path('artifacts/ws63-audio')
def h(x):return sha256(x).hexdigest()
def data(p):
    assert p.is_file() and p.absolute()==p.resolve(),str(p)
    return p.read_bytes()
def load(p):return json.loads(data(p))
def audit(n,sn,raw_expected,owner_paths=False,watch=False):
    p=A/f'relay-due-isolation-{sn}-20261228'
    d=A/f'build-host-relay-due-node{n}-20261217'
    app=A/f'relay-pairs-post-guard-ap1-20261228/{sn}/application.bin'
    meta=load(p/'plan.json'); cfg=data(p/'readback.cfg'); raw=data(p/'probe.log')
    layout=load(p/'layout.json'); prov=layout['provenance'][sn]
    assert h(raw)==raw_expected and h(cfg)==meta['config']==load(p/'before.json')['config']
    assert h(data(p/'layout.json'))==meta['fields']=='5bcec865f559f6a78281cbdb61998f600ba9c2e49ea380ab732c8c713126ec92'
    assert h(data(p/'isolation.py'))==meta['script']=='838df460d66a934d5740c45af9eaff1124ec4a65bcedac6ebca07710f3bd288f'
    assert meta['serial']==sn and raw.count(b'CODE_BEGIN=running')==raw.count(b'CODE_END=running')==1
    lines=raw.decode().splitlines()
    line,=[l for l in lines if l.startswith('ISO_POINT ')]
    own,=[l for l in lines if l.startswith('OWNER_POINT ')]
    assert lines.index(line)+1==lines.index(own)
    prefix,*values=line.split('|');tag,begin,end,*orig=own.split('|')
    assert prefix=='ISO_POINT '+sn+' 0' and tag=='OWNER_POINT '+sn+' 0'
    owner={k:int(v) for k,v in (x.split('=') for x in orig)}
    assert owner==meta['required_prior']
    f=layout['fields']
    keys=sorted(f,key=lambda k:(f[k]['check']!='host',f[k]['address']))
    values=list(map(int,values)); assert len(values)==len(f)==181
    flags=dict(zip(keys,values))
    if watch:
        assert sn=='23121305' and owner_paths
        assert [owner[k] for k in ('cached_pcm_watch','cached_stage','cached_down','cached_connected')]==[1,99,0,0]
        records={k:v for k,v in flags.items() if k.startswith('ssap_bindings_0_')}
        assert {k.removeprefix('ssap_bindings_0_') for k,v in records.items() if v}=={
            'task','watching','watch_generation'}
        assert set(records.values())=={0,1} and records['ssap_bindings_0_link']==0
    bounds=[tuple(map(int,x)) for x in re.findall(r'if \{\$f(\d+) < (\d+) \|\| \$f\1 > (\d+)\} \{set problem 1\}',cfg.decode())]
    assert [i for i,_,_ in bounds]==list(range(181))
    assert list(map(int,re.findall(r'append isolated "\|\$f(\d+)"',cfg.decode())))==list(range(181))
    bad={keys[i]:values[i] for i,lo,hi in bounds if not lo<=values[i]<=hi}
    if n==2:
        assert flags['app_attempt_acquired']&57==57
        assert not flags['svc_channel_native_build_retained'] or flags['svc_channel_native_native_retired']
        assert set(bad)=={'task_work_pending','task_work_callback_active','iob_slots_0_installed'}
        assert lines[lines.index(own)+1:lines.index(own)+3]==['READBACK_FAILED=1','ISO_PUBLIC_MISMATCH']
    else:
        assert set(bad)=={'task_work_pending'}
        assert lines[lines.index(own)+1]=='OWNER_STOP '+sn+' 0'
        ref=load(p/'report.json')
        assert ref['unresolved']==list(bad) and ref['samples'][0]['projected']==flags
    for k,index,addr,offset in [('iob_slots_0_installed',112,0xa31ce2,1),('iob_slots_0_used',111,0xa31ce2,0),('task_work_pending',169,0xa3bca8,0),('task_work_callback_active',171,0xa3bcc0,0)]:
        assert keys[index]==k and f[k]['address']==addr+offset
        block=cfg.decode().split('set v [read_memory '+hex(addr)+' ')[1].split('set v [read_memory ')[0]
        assert 'set f%d [expr {[lindex $v %d] != 0}]'%(index,offset) in block
    stamps=[]; pid=load(p/'after.json')['pid']
    expected_usb='/dev/bus/usb/007/00'+('6' if n==1 else '5')
    assert load(p/'after.json')['status']==0 and pid>0
    for k in ('before','during','after'):
        q=load(p/(k+'.json'));v=q.get('state',q);stamps.append(v['stamp'])
        assert v['live']['exclusive'] and v['live']['nodes'][sn]['usb']==expected_usb
        assert len(v['live']['owners'])==4 and all(holders==([pid] if k=='during' and name==expected_usb else []) for name,holders in v['live']['owners'].items())
        assert v['bridge']=={'/dev/bus/usb/007/003':[],'/dev/bus/usb/007/008':[]}
    prev=meta['reference_ns']; ref=int(meta['reference_end']); hz=flags['boot_hz']
    predecessor=A/('relay-due-g305-discovery-after-20261228' if n==1 else 'relay-due-discovery-ap1-20261228/23121301')
    prevrows=[r for r in data(predecessor/'probe.log').decode().splitlines() if r.startswith('OWNER_POINT ')]
    assert int(prevrows[-1].split('|')[2])==ref
    for j,stage in enumerate(('before','during','after')):
        v=load(predecessor/(stage+'.json'));assert v.get('state',v)['stamp']==prev[j]
    assert flags['boot_count']==flags['boot_ready']==0 and f['boot_count']['check']==f['boot_ready']['check']=='one'
    if n==2:
        uart=data(A/'control-relay-due-g305-20261217-r1/23121301.uart.bin')
        assert h(uart)=='328562c5374d2db4253891bde8a9dfb9bc7e499e44c4d1ffa1bd8d9a265165f6'
        markers=[b'CONNECTION_RETIRED submitted=2 completed=2 rejected=0 pending=0',b'LLCP_END close=0 destroyed=1 queued=0',b'END bound=1 native_disconnect=1 detach_failed=0',b'sle stop announce in',b'sle remove announce in',b'sle adv cbk in, event:5 status:0']
        if owner_paths:
            markers[:0]=[b'PREBIND_RETIRED generation=1 queued=2 delivered=2 discarded=0',
                         b'TM_RETIRED generation=1 queued=47 delivered=47 discarded=0 cancelled=0 rejected=0']
            assert all(uart.count(m)==1 for m in markers[:5])
        cursor=0
        for marker in markers:cursor=uart.index(marker,cursor)+len(marker)
    assert b'if {$busy != 0} {echo "OWNER_STOP ' in cfg and cfg.index(b'if {$busy != 0} {echo "OWNER_STOP ')<cfg.index(b'if {$problem} {error "ISO_PUBLIC_MISMATCH"}')
    assert prev[-1]<stamps[0]<stamps[1]<stamps[2] and stamps[0]>meta['g_observation_ended_ns']
    lo=stamps[0]-prev[-1];hi=stamps[-1]-prev[0];delta=(int(begin)-ref)%2**32
    assert 0<lo<=hi and hi*35000<2**32*10**9
    clock=dict(reference=ref,begin=int(begin),end=int(end),elapsed_ticks=(int(end)-int(begin))%2**32,
               modular_delta=delta,host_ns=[lo,hi],hz=hz,frequency_interval=[(delta-1)*1e9/hi,(delta+1)*1e9/lo])
    for rate in (hz,32768):
        low,high=lo*rate//10**9,(hi*rate+10**9-1)//10**9
        clock[str(rate)]=dict(low=low,high=high,consistent=low<=delta<=high)
        assert (low<=delta<=high)==(rate==hz)
    if n==1:assert load(p/'report.json')['counter']['observed']==delta
    files=['plan.json','layout.json','isolation.py','readback.cfg','probe.log','before.json','during.json','after.json']
    projection={k:flags[k] for k in flags if k.startswith(('task_work_','iob_','ssap_bindings_0_','app_mailbox_','app_bound','app_attempt_acquired','app_fault_control_retired','app_completed_cycles','svc_channel_native_','svc_owner_','boot_','scan_'))}
    return dict(original_reports='G only; T interrupted on first point',files={f:h(data(p/f)) for f in files},
        clock=clock,owner=owner,projected=projection,projection_modes={k:f[k]['check'] for k in projection},
        owner_samples='before/during/after only, one expected observer PID during',violations=bad,firmware=code(d,app,prov,owner_paths,watch))

def code(d,app,prov,owner_paths=False,watch=False):
    elf=data(d/'ws63-audio.elf'); signed=data(d/'ws63-audio-sign.bin'); old=data(app)
    assert [h(i) for i in (elf,signed,old)]==[prov[k] for k in ('elf','signed','application')]
    assert old==signed.ljust(0x3e6000-0x230000,b'\xff') and len(old)==0x3e6000-0x230000
    hdr=struct.unpack_from('<I',elf,28)[0]; stride,n=struct.unpack_from('<HH',elf,42)
    segs=[struct.unpack_from('<8I',elf,hdr+stride*i) for i in range(n)]
    syms=subprocess.check_output(['/usr/bin/readelf','-sW',str(d/'ws63-audio.elf')],text=True)
    symbols={(name,kind):(int(a,16),int(n)) for a,n,kind,name in re.findall(r'^\s*\d+: ([0-9a-f]+)\s+(\d+)\s+(OBJECT|FUNC)\s+\w+\s+\w+\s+\d+\s+(\S+)$',syms,re.M)}
    objects=[('work',(0xa3bc90,216)),('slots',(0xa31970,1888)),('gate',(0xa2b140,64))]
    if owner_paths:
        objects.extend([('host_enter',(0xa2b128,8)),('host_exit',(0xa2b130,8))])
    for name,v in objects:
        assert symbols[name,'OBJECT']==v
    asm=data(d/'linked.asm').decode(errors='replace')
    spans={}
    checks={
        'audio_task':['<ws63_native_work_configure>', '<ws63_native_work_kick_timeout>', '<ws63_native_work_wait>', '<ws63_native_work_stop>'],
        'ws63_audio_control_poll':[',-98','<ws63_native_ssap_poll>'],
        'ws63_native_work_wait':['<LOS_EventRead>'],
        'ws63_native_work_kick_timeout':['<ws63_native_work_kick>'],
        'ws63_native_work_kick':['0xa3bc90',',24(s0)',',160(s0)','<__wrap_fsm_event_func_external>'],
        'execute':['0xa3bc90',',48(s0)','<ws63_audio_nmi_host_enter>','jalr s2','<ws63_audio_nmi_host_exit>',',24(s0)'],
        'evt_task_gle_iob_init_sed':[',883(s0)'],
        'evt_task_gle_iob_destory':['<ws63_native_iob_retire>',',882(s1)'],
        'reap_crypto':['zero,882(s0)','120(s0)'],
        'ws63_native_iob_reap_configured':['<reap_crypto>'],
        'ws63_native_iob_start_configured':[',944','<__wrap_memset>',',882(s6)'],
        'ws63_audio_boot_clock_ready':['0xa2b140',',36(s0)',',44(s0)'],
    }
    if owner_paths:
        checks['ws63_native_work_kick'].extend([',52(s0)',',56(s0)',',188(s0)'])
        checks['execute'].extend([',52(s0)',',60(s0)'])
        checks.update({
            'cancel':[',52(s0)',',64(s0)',',72(s0)',',24(s0)'],
            'ws63_audio_nmi_host_enter':['0xa2b128','lw a4,28(a5)','sw a4,4(a5)'],
            'ws63_audio_nmi_host_exit':['0xa2b130','lw a4,28(a5)','sw a4,4(a5)'],
            'ws63_native_work_stop':[',188(s0)',',24(s0)',',176(s0)'],
            'ws63_native_ssap_watch_quiescent':['<watched_peer>','<task>','<cs_find_tl_by_addr>'],
            'ws63_native_ssap_watch_retire':['<ws63_native_ssap_watch_quiescent>','sb zero,-602(a0)','sw zero,-1676(a0)'],
            'retire_pcm_watch':['<ws63_native_ssap_watch_retire>','sw a0,0(s0)'],
        })
    # DUE G only. Pin the actual instructions for ingress, late binding and generation checks.
    anchors={
        'watched_peer':{'2a0834':'s0,0xa33a00','2a083e':'lbu a5,-602(a5)','2a084a':'lbu a5,-1042(a0)'},
        'watched_ingress':{'2a0a16':'<watched_peer>','2a0a1c':'<task>','2a0a3c':'lbu a5,-601(a4)',
                           '2a0a42':'lw a5,-1676(a4)','2a0a48':'sw s0,-1676(a4)',
                           '2a0a4c':'sh s3,-1668(a4)','2a0a50':'sb s2,-600(a4)'},
        'ws63_native_ssap_watch_peer':{'2a0f0a':'<watched_peer>','2a0f3c':'lw a5,-592(s1)',
            '2a0f40':'beq a5,s3,','2a0f44':'li a0,-7','2a100a':'sw s3,-592(s1)',
            '2a1018':'li a5,1','2a101a':'sh a5,-602(s1)'},
        'ws63_native_ssap_bind':{'2a150a':'<watched_peer>','2a153a':'lw a5,-592(a4)',
            '2a153e':'li s2,-7','2a1540':'bne s9,a5,','2a1544':'lbu a5,-601(a4)'},
        'gle_tm_data_recv':{'2a1234':'<watched_ingress>'},
        '__wrap_ssap_recv_tm_data_cbk':{'2a1bd0':'<watched_ingress>'}
    } if watch else {}
    checks.update({k:list(v.values()) for k,v in anchors.items()})
    for name,terms in checks.items():
        pc,size=symbols[name,'FUNC']
        seg,=[x for x in segs if x[0]==1 and x[2]<=pc<=pc+size<=x[2]+x[4]]
        pos=seg[1]+pc-seg[2];offset=seg[3]+pc-seg[2]-0x230000
        raw=elf[pos:pos+size]
        assert offset>=0 and len(raw)==size and raw==old[offset:offset+size]==signed[offset:offset+size],name
        block=asm.split(f'{pc:08x} <{name}>:\n',1)[1].split('\n\n',1)[0]
        used=0; inst=[]
        for addr,op,ins in re.findall(r'^\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.*)',block,re.M):
            if used==size:break
            b=bytes.fromhex(op)[::-1]
            assert pc+used==int(addr,16) and raw[used:used+len(b)]==b,(name,addr,used)
            used+=len(b);inst.append((addr,' '.join(ins.split())))
        assert used==size,(name,used,size)
        if name in anchors:
            lines=dict(inst)
            for addr,token in anchors[name].items():
                assert token in lines[addr].split(' #')[0],(name,addr)
        for t in terms:assert any(t in i for _,i in inst),(name,t)
        spans[name]=dict(address=hex(pc),bytes=size,instructions=len(inst),sha256=h(raw),
            matched=[addr+' '+i for addr,i in inst if any(t in i for t in terms)])
    return dict(elf=h(elf),signed=h(signed),archived_ap1=h(old),matched=spans,
        byte_count=sum(t['bytes'] for t in spans.values()),instruction_count=sum(t['instructions'] for t in spans.values()))

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--owner-paths',action='store_true',help='also verify archived work and watch retirement paths')
    parser.add_argument('--watch-routing',action='store_true',help='also verify the G305 DUE pre-binding paths')
    args=parser.parse_args()
    extended=args.owner_paths or args.watch_routing
    print(json.dumps(dict(archived_only=True,approval=False,wireless_idle_proven=False,task_progress_proven=False,
       G305=audit(1,'23121305','0447257aed9b8d87ed8dde1c28ea5f87314d34e266ccb4958ce8a6ef6f3a00ea',extended,args.watch_routing),
       T301=audit(2,'23121301','c3258e743fee9409c84544fe71cf132763973a67459fbfaf9d6678a0fc4764f8',extended)),indent=2,sort_keys=True))
