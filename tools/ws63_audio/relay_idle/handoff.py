"""Import only. Normal WS63 BODY handoff, no device work on import/plan/review.
Operations on explicit frozen, unconsumed windows only. No reinstall or restore entry.
"""
import binascii
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import time
from types import ModuleType

ROOT=Path.cwd()
A=ROOT/'artifacts/ws63-audio'
F=ROOT/'tools/ws63_audio'
SELF=Path(__file__).absolute()
SOURCE=hashlib.sha256(SELF.read_bytes()).hexdigest()
BASE,OLD,UP=0x230000,0x3e6000,0x3e7000  # DUE template / previous handoff ceiling
LIMIT=0x470000  # partition 32, exclusive
PAIR=('23121301','23121305')
IDLE='907c88c07b499f32f46bedc7df65a00d62385860ba89a8ae267da3d3cdebc836'
RESET={'23121301':'88ad7ab8183ed76bbc752fbd80ebebf35f4beac889540dcb0c14d7c334393d6b',
       '23121305':'6440619a865ffe96893ee2a0f22de68b3ce0ae1d2f4d4b2e69112f00be6701dd'}
APP='ws63-audio-sign.bin'
ELF='ws63-audio.elf'
PKG='ws63-audio-app.fwpkg'
FLASH='5b814cd713ae097add71ec473cef9f0aa188e296e6cc5e8270ae91fad47727e9'
LOADER_TOOL='27d051eeefca072824837f659b84486fae336161c4ed003efc0c3f1e24c906be'

def need(ok,why):
    if not ok:raise ValueError(why)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def digest(x):
    return sha(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii'))

def _dir(name):
    need(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{1,115}',name) and (A/name).resolve()==A/name,'artifact name')
    return A/name

def _roles(g):
    need(type(g) is str and g in PAIR,'pair')
    return g,PAIR[1-PAIR.index(g)]

def _aligned(end):
    return type(end) is int and BASE<end<=LIMIT and not end%4096

def _end(n,frozen):
    need(type(n) is int and 0<n<=LIMIT-BASE,'signed length outside application')
    end=BASE+((n+4095)&~4095)
    need(_aligned(frozen) and end==frozen,'explicit, exact per-SN sector end required')
    return end

def _span(q,end):
    need(_aligned(end),'unsupported end')
    q.END=end
    q.SIZE=end-BASE
    q.solo.END=end
    q.PRE.update(application=(BASE,q.SIZE),tail=(end-4096,4096))
    q.POST.update(application=q.PRE['application'])

def _pre_span(q,end,previous,span):
    # PRE reads the complete rollback range and independently rereads every
    # added or retained page in the same history-bracketed batch.
    need(_aligned(end) and _aligned(previous) and span==max(end,previous),
         'complete per-device read and rollback range')
    _span(q,span)
    if end!=previous:q.PRE['tail']=(min(end,previous),abs(end-previous))

def _operator(p):
    # A private, checked copy per call. Existing modules, files and defaults are untouched.
    f=F/'relay_idle/campaign.py'
    need(f.resolve()==f and sha(f.read_bytes())==IDLE,'operator drift')
    c=ModuleType('pinned_idle')
    c.__file__=str(f)
    raw=f.read_bytes()
    need(sha(raw)==IDLE,'operator changed')
    exec(compile(raw,str(f),'exec'),vars(c))
    q=c.q
    c.PAIR=q.solo.PAIR=_roles(p['g'])
    for ns in (c,c.t,c.g,c.r,c.g.s,c.m,q):ns.G,ns.T=c.PAIR
    q.R,q.TRIAL=_dir(p['window']),_dir(p['trial'])
    need(q.R!=q.TRIAL,'window reused')
    q.S=q.R/'board'
    q.M=q.S/'handoff'
    q.solo.WINDOW=q.R.name
    q.SITE=c.SITE='normal-isolated-no-activity-'+q.R.name
    c.LIVE=p['tools']
    c.RESET=RESET[c.G]
    c.EXPECTED=p['expected']
    c.m.PROFILE=digest(p)
    return c

def _index(q,root,seal):
    # Do not reinterpret unlisted live files as part of a sealed predecessor.
    need(re.fullmatch('[a-f0-9]{64}',seal),'seal required')
    entries={}
    for line in q.read(root/'SHA256SUMS',seal).decode('utf8').splitlines():
        code,relative=line.split('  ',1)
        rel=Path(relative)
        path=root/rel
        need(re.fullmatch('[a-f0-9]{64}',code) and not rel.is_absolute() and '..' not in rel.parts and
             path.resolve()==path and path not in entries,'invalid seal entry')
        entries[path]=code
    return entries

def _get(q,index,path):
    need(path in index,'not sealed '+str(path))
    return q.read(path,index[path])

def _sdk(c,p):
    q=c.q
    root=_dir(p['sdk'])
    index=_index(q,root,p['sdk_sha'])
    ck,st=root/'check.json',root/'stack.json'
    rows,stack=[q.decode(_get(q,index,f)) for f in (ck,st)]
    need(len(rows)==2 and stack['check_sha256']==index[ck] and
         all(stack[k] is False for k in ('approval','prior_only','peak_proven')),'SDK check scope')
    refs=_roles(p.get('sdk_g',c.G))
    inventory=c._inputs()
    c.r.POLICIES={name:inventory[name+'.py'] for name in c.r.POLICIES}
    c.r._policies()
    if str(F) not in sys.path:sys.path.insert(0,str(F))
    pins={}
    for i,sn in enumerate(c.PAIR):
        row=rows[i]
        side=stack['GT'[i]+refs[i][-3:]]
        rec=row['candidate']
        h=rec['digests']
        expected=p['nodes'][i]
        build=_dir(expected['build'])
        need(set(h)=={APP,ELF,PKG,'manifest.json'} and side['board']==int(refs[i]) and not side['manual_review'] and not row['manual_review'] and
             row['deployed'] is False and rec['base']==p['base'] and build.name==rec['build'] and
             h[APP]==expected['signed'] and h[ELF]==expected['elf'],'SDK identity')
        manifest=q.decode(q.read(build/'manifest.json',h['manifest.json']))
        need(manifest['repository']['base_commit']==p['base'] and manifest['control_node']==i+1 and
             manifest['pcm_client_radio_role']==0 and manifest['pcm_body_psk4m_version']==1 and
             manifest['pcm_secure_experiment'] is True,'protected client G / server T')
        for name,v in manifest['files'].items():
            item=build/name
            need(item.resolve().is_relative_to(build),'outside build')
            q.read(item,v['sha256'])
        for k in (APP,ELF,PKG):need(h[k]==manifest['files'][k]['sha256'],'file identity')
        img=q.read(build/APP,h[APP])
        end=_end(len(img),p['ends'][sn])
        _span(q,end)
        q.read(build/'loaderboot.bin',q.LOADER)
        package=c.m._pack(build/PKG,build/'loaderboot.bin',build/APP)
        full=sha(img.ljust(q.SIZE,b'\xff'))
        need(rec['sector_end']==hex(end) and rec['app_bytes']==len(img) and row['expected_full']==full and
             row['expected_ff_tail']==q.SIZE-len(img) and img.count(q.solo.MARK)==1 and
             package['package_sha']==h[PKG] and package['payload_sha']==h[APP] and package['loader_sha']==q.LOADER,
             'sector or package drift')
        elf,wall=c._wall().record_range(build)
        need(elf==h[ELF] and wall[1]==508,'ELF wall geometry')
        pins[sn]=dict(sdk=p['sdk_sha'],build=build.name,files=h,full=full,end=end,wall=list(wall),
                      retained_tools=c._compact({f.name:sha(q.read(f)) for f in (build/'tools').glob('*.py')
                                                if not f.name.startswith('test_')}))
    need(pins[c.G]['full']!=pins[c.T]['full'] and pins[c.G]['retained_tools']==pins[c.T]['retained_tools'],
         'same firmware or mixed SDK tools')
    c.N={sn:A/pin['build'] for sn,pin in pins.items()}
    q.solo.SIGNED={sn:pin['files'][APP] for sn,pin in pins.items()}
    return pins

def _snapshot(c,sn,pin,folder,receipt,*,record=False):
    q=c.q
    p=q.load(folder/'snapshot.json')
    c.r._clean(p,sn)
    # maintenance_ready._script template with only candidate image and layout substituted.
    old=q.due('ready/'+sn+'/snapshot.tcl').decode('ascii').splitlines()
    i,j,k=map(old.index,['proc snapshot_check_image {address expected} {','set snapshot_halt_requested 1','} result]'])
    img=q.read(A/pin['build']/APP,pin['files'][APP])
    rows=[f'echo SNAPSHOT_{name}=[read_memory {v["address"]} 8 {v["size"]}]' for name,v in p['layout'].items()]
    script='\n'.join(old[:i]+q.snap.image_witness_commands(q.snap.image_witnesses(img))+old[j:j+4]+rows+old[k:])+'\n'
    need(script.encode()==q.read(folder/'snapshot.tcl'),'unexpected snapshot script')
    if record:c.save(folder/'quiet.json',dict(serial=sn,quiet=True,live_image=True,sha256=sha(q.read(folder/'snapshot.json'))))
    return q._quiet(sn,pin,folder,receipt)

# Only the prior reviewed pair operator may be replayed here. In particular,
# this is never a fallback from a failed pair() and never runs the campaign.
RESERVE_OPERATOR='51fca2328f1eec1a2fa49dbb942e8073e954cac1a24eb33ae45f0b45000bc263'
TURN_OPERATOR='b84cb580d16cb5250f35784da2c6254a3392883e10eb07e4daa6ea7471af7d07'
DYNAMIC_OPERATOR='1e037ec517d407f505561789aa42c0b2e89117f234ddce4b6481962c7136434d'
RENEW_READY_OPERATOR='34ca1f6d04fc0c5eea25a2b3fb6e446f771becc8295026a7bde311e9b92de7c2'
RENEW_OPERATORS=(RENEW_READY_OPERATOR,)
POST_G_ROOT=('SHA256SUMS','t-peer-before.json','t-peer-after.json','t-ready-intent.json','t-ready-return.json')
POST_READY_BOARD=('renew','paired-intent.json','admit','admit-history','used','campaign.log',
                  'campaign-pid.json','campaign-process.json','terminal.json','exit','post',
                  'final.json','review.json')
PREHOST='retired-before-PCM'
def _prehost_rows(data,role,observe):
    """No media, no LLCP ownership. T may have briefly entered CONNECTED."""
    x=observe(data)
    conditions=x['checks']
    if role==0:
        need(x['local_cleanup_observation_pass'],'G did not retire before connection')
    else:
        need(role==1 and all(conditions[k] for k in ('notification_quiet','prewatch_quiet','tm_quiet',
             'hci_quiet','command_quiet','timer_quiet','no_pcm_or_auth','failure_preserved_before_retire','no_exception')),'T obligations outstanding')
    conn=(b'65535',b'0')[role]
    failure=b'[AUDIOCTRL] FAIL where=prehost_parent_down code=0xfffffffd stage='+str(4+role).encode()
    down=b'[AUDIOCTRL] CONNECTION id='+conn+b' state=2 reason='+(b'0',b'28')[role]+b' irq=0'
    done=b'[AUDIOCTRL] PARTIAL_CONTROL_RETIRED generation=1 conn='+conn+b' acquired=0 pcm_attached=0 irq=0'
    lines=data.splitlines()
    need(data.endswith(b'\n') and data.count(b'[AUDIOCTRL] CONNECTION ')==1+role and
         data.count(b'[AUDIOCTRL] FAIL ')==lines.count(failure)==lines.count(down)==lines.count(done)==1 and
         max(lines.index(down),lines.index(failure))<lines.index(done) and
         not any(k in data for k in (b'Exception',b'PANIC',b'SP error!',b'FAIL_CLEANUP',b'LLCP_BEGIN',
                b'SERVICE_CHANNEL_',b'[AUDIOPCM] END ',b'PCM_CONFIG_',b'RECOVERY_',b'[AUDIOCTRL] END ')),
         'not a prehost disconnect with independent local retirement')
    if role:
        up=b'[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0'
        need(lines.count(up)==1 and lines.index(up)<lines.index(down),'T connection sequence')
    need(data.count(b'[AUDIOCTRL] SECURITY_HCI_RETIRED version=2 generation=1 classes=4 command_pending=0 '
                    b'timer_pending=0 command_faults=0 timer_faults=0 scope=boot-security-classes-not-controller-fence irq=0')==1 and
         not any(x in data.split(done)[1] for x in (b'[AUDIO',b'boot.',b'[acore] sle ')),'controller still active')
    return dict(scope=PREHOST,stage=role+4,acquired=0,pcm_attached=0,retired_control=True,media_pass=False)

def _prehost_terminal(c):
    """A recorded early failure is eligible for resource readback only."""
    q=c.q
    c._inventory(q.TRIAL,c.LIVE)
    if str(c.TOOLS) not in sys.path:sys.path.insert(0,str(c.TOOLS))
    from prehost_failure_evidence import observe,parent_entry_prefix
    from secure_pcm_evidence import campaign_boot_epoch
    meta=q.TRIAL/'campaign.json'
    m=q.load(meta)
    result=q.load(q.TRIAL/'control-result.json')
    need(m['termination_reason']=='observation_deadline' and 'error' not in m and
         m['full_window_requested'] is True and m['requested_seconds_after_resets']==60 and
         m['observed_seconds_after_resets']>=60 and m['periodic_body_capture_version']==1 and
         m['periodic_body_fault_capture_version']==0 and 'fault_injection' not in m and
         m['reset_boundary_version']==1 and c._compact(m['reset_commands'])==c.RESET and
         [e['serial'] for e in m['reset_events']]==[c.T,c.G] and c._compact(m['expected_boards'])==c.EXPECTED and
         c._compact(m['periodic_observer_tools'])==c.LIVE and q.load(q.TRIAL/'timeline.json')==[] and
         q.load(q.TRIAL/'devices.json')==q.load(q.ROOT/'tools/iso_probe/devices.json') and
         result['periodic_chain_observed'] is result['periodic_restart_lifecycle_observed'] is
         result['full_acceptance'] is result['pass'] is False,'wrong prehost campaign')
    a,b=m['reset_events']
    need(0<=a['started_s']<a['finished_s']<=b['started_s']<b['finished_s'],'reset chronology')
    terminal={}
    for i,sn in enumerate(c.PAIR):
        uart=q.TRIAL/(sn+'.uart.bin')
        data,epoch=campaign_boot_epoch(uart,meta,i)
        board=result['boards'][sn]
        need(epoch['has_failure_or_exception'] and epoch['reset_offset']==0 and
             parent_entry_prefix(data)['complete'] and board['observation_pass'] is False and board['selection']==epoch,'unbound prehost boot')
        terminal[sn]=dict(epoch,**_prehost_rows(data,i,observe))
    return terminal

def _archived_terminal(c,index,prehost=False):
    # Old review helpers remain pinned to the archived observer suite. Never mix
    # current policies into an earlier wire or evidence schema.
    q=c.q
    inventory=c._inventory(q.TRIAL,c.LIVE)
    for name,code in inventory.items():
        need(index.get(q.TRIAL/name)==code,'archive observer missing')
    keys={Path(k).stem for k in inventory}
    saved={key:sys.modules.pop(key) for key in keys if key in sys.modules}
    original=list(sys.path)
    try:
        sys.path.insert(0,str(q.TRIAL))
        q.HERE=q.TRIAL/'relay_idle'
        c.TOOLS=q.TRIAL
        c.r.POLICIES={name:inventory[name+'.py'] for name in c.r.POLICIES}
        return _prehost_terminal(c) if prehost else c._terminal(q.TRIAL)
    finally:
        sys.path[:]=original
        for k in keys:sys.modules.pop(k,None)
        sys.modules.update(saved)
        q.HERE=F/'relay_idle'
        c.TOOLS=F

def _prior(p):
    c=_operator(p)
    q=c.q
    index=_index(q,q.R,p['window_sha'])
    trace=_index(q,q.TRIAL,p['trial_sha'])
    def old(name):return q.decode(_get(q,index,q.S/name))
    intent,final,terminal=[old(n+'.json') for n in ('paired-intent','final','terminal')]
    request=intent['request']
    event=old('campaign-process.json')
    need(c.digest(request)==intent['reviewed']==old('used')['plan']==final['reviewed'] and
         final['complete'] is final['quiet'] is True and final['exit']==event['exit'] in (0,1) and
         final['terminal']==c.digest(terminal) and
         final['result']==sha(_get(q,trace,q.TRIAL/'control-result.json')),'prior receipt')
    has_renew_g='renew_g' in request
    need(has_renew_g==(q.S/'renew_g/verified.json' in index),'prior renew_g mismatch')
    if has_renew_g:
        for name in ('expired-g.SHA256SUMS','origin.json','verified.json'):
            _get(q,index,q.S/'renew_g'/name)
        for sn in c.PAIR:
            _get(q,index,q.S/'old'/sn/'partition.bin')
            for name in ('readback.cfg','before.json','during.json','after.json','process.json','openocd.log',
                         'history.bin','partition.bin','application.bin','tail.bin','history_end.bin'):
                _get(q,index,q.S/'renew_g/old'/sn/name)
        for name in ('application.bin','tail.bin','history.bin'):
            _get(q,index,q.S/'old'/c.T/name)
        g_done=q.decode(_get(q,index,q.S/'handoff'/(c.G+'-done.json')))
        rg=_renew_g(c,request['plan'],g_done)
        need(request['renew_g']==rg and request['ready']['origin']==rg['origin'] and
             request['ready']['after']>rg['after'],'prior renew_g drift')
    has_renew='renew' in request
    need(has_renew==(q.S/'renew/verified.json' in index),'prior renew mismatch')
    if has_renew:
        for name in ('expired-ready.SHA256SUMS','origin.json','verified.json'):
            _get(q,index,q.S/'renew'/name)
        for sn in c.PAIR:
            _get(q,index,q.S/'old'/sn/'partition.bin')
            for name in ('readback.cfg','before.json','during.json','after.json','process.json','openocd.log',
                         'history.bin','partition.bin','application.bin','tail.bin','history_end.bin'):
                _get(q,index,q.S/'renew/old'/sn/name)
        renew=_renew(c,request['plan'],request['ready'])
        need(request['renew']==renew and (request['origin'],request['after'])==(renew['origin'],renew['after']),
             'prior renew drift')
    else:
        ready_origin=(request['ready']['origin'],request['ready']['after']) if 'origin' in request['ready'] else (
            q.decode(_get(q,index,q.S/'quarantine/preimages.json'))['owner']['stamp'],request['ready']['t_ready']['end_ns'])
        need((request['origin'],request['after'])==ready_origin,'prior handoff origin')
    pins=request['plan']['boards']
    c.N={sn:A/pins[sn]['build'] for sn in c.PAIR}
    q.solo.SIGNED={sn:pins[sn]['files'][APP] for sn in c.PAIR}
    need(event['argv']==request['plan']['command']==c._argv(),'prior command')
    for name in ('campaign.json','timeline.json','devices.json',*(s+'.uart.bin' for s in c.PAIR)):
        _get(q,trace,q.TRIAL/name)
    prehost=final.get('prehost') is True
    if prehost:
        need(event['exit']==1 and final['full_acceptance'] is False,'prehost is a failure')
        for sn in c.PAIR:_get(q,trace,q.TRIAL/(sn+'.reset.log'))
    need(_archived_terminal(c,trace,prehost)==terminal,'prior terminal')
    previous={}
    for sn in c.PAIR:
        pin=pins[sn]
        build=_dir(pin['build'])
        need(q.load(build/'manifest.json')['control_node']==c.PAIR.index(sn)+1,'prior node')
        for name in ('manifest.json',APP,ELF,PKG):q.read(build/name,pin['files'][name])
        for sub,names in [('new',('verify.json','history.bin','application.bin','solo.uart.bin','solo-window.json',
                                 'process.json','flash-process.json')),('flash',('metadata.json',)),
                          ('exit',('snapshot.json','snapshot.tcl','quiet.json','gdb-layout.txt','openocd.log')),
                          ('post',('history.bin','result.json'))]:
            for name in names:_get(q,index,q.S/sub/sn/name)
        folder=q.S/'exit'/sn
        receipt=q.S/'flash'/sn/'metadata.json'
        current=q.S/'new'/sn/'application.bin'
        _span(q,_end(len(q.read(build/APP)),BASE+current.stat().st_size))
        choices=[q.S/name for name in ('quarantine','handoff') if q.S/name/(sn+'.json') in index]
        need(len(choices)==1,'prior installation receipt tree')
        q.M=choices[0]
        marker=q.decode(_get(q,index,q.M/(sn+'.json')))
        q.SITE=marker['site']
        c.m.PROFILE=marker['profile']
        single=old('new/'+sn+'/preflight.json')
        need(single['plan']['candidate']==pin and single['plan']['serial']==single['action']==sn,
             'predecessor board identity')
        c.g._review(single)
        after=q.load(q.S/'post'/sn/'result.json')
        anchor=q.read(q.S/'post'/sn/'history.bin')
        need(len(anchor)==4 and int.from_bytes(anchor,'little')==after['history'] and
             after['quiet'] is after['workers_balanced'] is after['source_quiet'] is True and
             after['snapshot']==final['snapshots'][sn] and after['uart_sha']==terminal[sn]['uart_sha256'] and
             _snapshot(c,sn,pin,folder,receipt)==final['snapshots'][sn],'prior handoff')
        span=request['plan'].get('spans',{}).get(sn,q.END)
        need(_aligned(span) and span>=q.END,'historical read extent')
        if 'spans' in request['plan']:
            plan=request['plan']
            previous_end=plan['prior_rows'][sn]['end']
            need(_aligned(previous_end) and plan['ends'][sn]==q.END and span==max(q.END,previous_end),
                 'historical image/rollback extent')
        extra=None
        if span>q.END:
            extra=q.S/'unchanged'/'old'/sn/'tail.bin'
            tail=_get(q,index,extra)
            need(len(tail)==span-q.END and sha(tail)==request['plan']['origin_images'][sn]['tail.bin'],
                 'historical untouched suffix')
        previous[sn]=dict(pin=pin,receipt=str(receipt),folder=str(folder),image=str(current),history=after['history'],
                          end=span,extra=str(extra) if extra else None,extra_sha=sha(tail) if extra else None,
                          snapshot=final['snapshots'][sn])
    return previous

def _prior_image(old,end,extra):
    need(_aligned(BASE+len(old)) and _aligned(end),'prior geometry')
    need(BASE+len(old)<=end,'readback must include full predecessor')
    need(len(extra)==end-BASE-len(old) and extra==b'\xff'*len(extra),'unknown prior sector')
    return old+extra

def _extension(backups,sn,previous,span):
    # maintenance._backups already verified both complete device-specific
    # archives. Only the new interval may supply previously unseen bytes.
    need(sn in PAIR and _aligned(previous) and _aligned(span) and previous<=span,'backup range')
    if previous==span:return b''
    with (ROOT/backups[sn]['path']).open('rb') as stream:
        stream.seek(previous-0x200000)
        return stream.read(span-previous)

def _restore_bytes(template,loader,prior):
    # Two-entry package, original application.bin name, same loader, data index and header flags.
    h=bytearray(template[:116])
    need(len(template)==116+len(loader)+16+(OLD-BASE)+16 and template[116:116+len(loader)]==loader
         and template[116+len(loader):132+len(loader)]==bytes(16) and template[-16:]==bytes(16)
         and _aligned(BASE+len(prior)),'recovery template')
    signature,crc,count,size=struct.unpack_from('<IHHI',h)
    need(signature==0xefbeaddf and count==2 and size==len(template) and
         crc==binascii.crc_hqx(h[6:],0),'recovery header')
    for i,(name,pos,n,base,span) in enumerate([(b'loaderboot.bin',116,len(loader),0,0x200000),
                          (b'application.bin',132+len(loader),OLD-BASE,BASE,OLD-BASE)]):
        need(struct.unpack_from('<32sIIIII',h,12+52*i)==(name.ljust(32,b'\0'),pos,n,base,span,i),'recovery table')
    struct.pack_into('<I',h,8,148+len(loader)+len(prior))
    for offset in (100,108):struct.pack_into('<I',h,offset,len(prior))
    struct.pack_into('<H',h,4,binascii.crc_hqx(h[6:],0))
    return bytes(h)+loader+bytes(16)+prior+bytes(16)

def _offline_record(q,p):
    offline=A/p['offline']
    need(offline.is_relative_to(A) and offline.resolve()==offline and '..' not in offline.parts and
         re.fullmatch('[a-f0-9]{64}',p['offline_sha']),'frozen offline path')
    return q.read(offline/'campaign.json',p['offline_sha'])

def _prepare_inputs(p):
    c=_operator(p)
    q,m=c.q,c.m
    need({q.R,q.TRIAL}.isdisjoint({_dir(p['prior'][k]) for k in ('window','trial')}),'not a fresh window')
    q.read(ROOT/'tools/iso_probe/serial_flash.py',FLASH)
    q.read(A/'host-tools-20261120-r1/hisiflash',LOADER_TOOL)
    m._drivers()
    m._backups()
    prev=_prior(p['prior'])
    pins=_sdk(c,p)
    need(set(p['ends'])==set(p['spans'])==set(c.PAIR),'physical extents')
    need(sha(q.read(SELF))==SOURCE,'operator changed after import')
    spec={**p,'operator':SOURCE,'installations':pins,'prior_rows':prev,
          'reset_order':[c.T,c.G],'command':c._argv(),'reset':c.RESET,'boards':pins,
          'retries':0,'ttl_ns':c.TTL,'origin_images':{},'batches':{},'install':{}}
    # Both records must have been generated by the same frozen dry configuration.
    raw=_offline_record(q,p)
    dry=q.decode(raw)
    need(set(dry['expected_boards'])==set(c.PAIR) and c._compact(dry['expected_boards'])==c.EXPECTED and c._compact(dry['periodic_observer_tools'])==c.LIVE
         and not dry['reset_commands'] and not dry['reset_events'] and dry['periodic_body_capture_version']==1 and
         dry['full_window_requested'] is True and dry['requested_seconds_after_resets']==60 and
         'fault_injection' not in dry,'offline identity')
    images={}
    backups=q.decode(q.read(F/'configs/pcm-source-preclaim-trace.json',m.BACKUPS))['original_backups']
    for i,sn in enumerate(c.PAIR):
        pin=pins[sn];end=pin['end']
        _span(q,end)
        board=dry['expected_boards'][sn]
        need(board['node']==i+1 and board['build_manifest_sha256']==pin['files']['manifest.json'],'offline role')
        data=prev[sn]
        prior=q.read(Path(data['image']),data['pin']['full'])
        if data['extra']:prior+=q.read(Path(data['extra']),data['extra_sha'])
        need(BASE+len(prior)==data['end'],'predecessor length')
        span=p['spans'][sn]
        # Preserve the pinned partition-32 check including all other entries.
        block=q.history(sn,'partition.bin')
        _span(q,OLD)
        m._partition(block)
        need(BASE==0x200000+0x30000 and LIMIT==BASE+0x240000,'application bounds')
        _pre_span(q,end,data['end'],span)
        img=_prior_image(prior,span,_extension(backups,sn,data['end'],span))
        history=data['history'].to_bytes(4,'little')
        images[sn]={'history.bin':history,'history_end.bin':history,'partition.bin':block,
                    'application.bin':img,'tail.bin':img[-q.PRE['tail'][1]:]}
        spec['origin_images'][sn]={k:sha(b) for k,b in images[sn].items()}
        argv,cfg=q._batch(sn,q.S/'old'/sn,q.PRE)
        spec['batches'][sn]=dict(argv=argv,config=sha(cfg),serial=sn)
        _span(q,end)
        spec['install'][sn]=c.g._plan(spec,sn)
    # PRE compares every byte with this serial's completed predecessor, not the DUE images.
    q.history=lambda serial,name:images[serial][name]
    return c,spec

def plan(profile):
    """Pure file-side plan. Uses llvm-nm for checked symbols only."""
    return _prepare_inputs(profile)[1]

def _arm(p,reviewed,isolated):
    need(SELF==F/'relay_idle/handoff.py' and SELF.resolve()==SELF and isolated is True,
         'live entries require reviewed installation and continuous physical isolation')
    c,spec=_prepare_inputs(p)
    need(reviewed==digest(spec),'wrong plan')
    return c,spec

def _installed_observer(spec):
    # Verify the installed ELF and prior roles. Today's receipt belongs
    # exclusively to the new window, never the sealed predecessor.
    old=_operator({**spec['prior'],'window':spec['window']})
    old.q.solo.SIGNED={s:spec['prior_rows'][s]['pin']['files'][APP] for s in old.PAIR}
    return old

def _pre(c,spec,fd=None):
    q,m=c.q,c.m
    state=m._state(fd) if fd is not None else None
    old=_installed_observer(spec)
    if state:
        q.R.mkdir(mode=0o700)
        for path in (q.S,q.M,q.S/'before-quiet',q.S/'old',q.S/'restore'):path.mkdir(mode=0o700)
        c.save(q.M/'plan.json',spec)
        c.save(q.M/'origin.json',state(c.G))
    need(q.load(q.M/'plan.json')==spec,'plan modified')
    first=q.load(q.M/'origin.json')['stamp']
    last=first
    rec={}
    for sn in c.PAIR:
        pin=spec['prior_rows'][sn]
        _pre_span(q,spec['ends'][sn],pin['end'],spec['spans'][sn])
        pre=q.S/'before-quiet'/sn
        prior=Path(pin['folder'])
        receipt=Path(pin['receipt'])
        if state:
            c._live(first+c.TTL,last,state(sn)['stamp'])
            q.snap.capture(sn,A/pin['pin']['build'],pre,receipt,False,**c.r.FLAGS)
            state(sn)
        old_hash=_snapshot(old,sn,pin['pin'],pre,receipt,record=bool(state))
        earlier,later=[q.load(r/'snapshot.json') for r in (prior,pre)]
        need(all(earlier[k]==later[k] for k in ('values','arrays','layout','expressions')),'retired state changed')
        folder=q.S/'old'/sn
        if state:m._observe(sn,folder,q.PRE,last,spec['batches'][sn],state)
        ap=q._ap1(sn,folder,last)
        last=ap['end_ns']
        # Compare the entire independent suffix, including every newly exposed sector.
        image=folder/'application.bin'
        raw=q.read(image,spec['origin_images'][sn]['application.bin'])
        need(len(raw)==q.SIZE and raw[-q.PRE['tail'][1]:]==q.read(folder/'tail.bin') and
             q.read(folder/'history.bin')==q.read(folder/'history_end.bin'),'tail or generation')
        loader=c.N[sn]/'loaderboot.bin'
        package=q.S/'restore'/sn/'restore.fwpkg'
        data=_restore_bytes(q.due('restore/'+sn+'/restore.fwpkg'),q.read(loader,q.LOADER),raw)
        if state:
            package.parent.mkdir(mode=0o700)
            m._write(package,data)
        need(q.read(package)==data,'restore drift')
        rollback=m._pack(package,loader,image)
        need(rollback['payload_sha']==sha(raw) and rollback['end']==q.END and
             rollback['loader_sha']==q.LOADER,'rollback not exact')
        rec[sn]=dict(quiet=old_hash,ap1=ap,recovery=rollback)
    proof=dict(plan=digest(spec),origin=first,after=last,boards=rec)
    if state:
        state(c.T)
        c.save(q.S/'recovery.json',proof)
    need(q.load(q.S/'recovery.json')==proof,'changed preimage or recovery evidence')
    return proof

def prepare(profile,reviewed,*,isolated):
    """A single predecessor comparison per board and both local restoration packages."""
    c,spec=_arm(profile,reviewed,isolated)
    with c.m._lock() as fd:
        need(not os.path.lexists(c.q.R),'preparation consumed')
        return _pre(c,spec,fd)

def _guard(c,spec,sn,after,state):
    # A shrinking install must preserve the entire previously witnessed suffix.
    span,end=spec['spans'][sn],spec['ends'][sn]
    need(_aligned(span) and _aligned(end) and span>=end,'preservation range')
    if span==end:return after
    observer=_operator(spec)
    q=observer.q
    q.S=c.q.S/'unchanged'
    q.PRE={'history':q.PRE['history'],'tail':(end,span-end),'history_end':q.PRE['history_end']}
    history=q.read(c.g._out(sn)/'history.bin')
    tail=q.read(c.q.S/'old'/sn/'tail.bin',spec['origin_images'][sn]['tail.bin'])
    need(len(tail)==span-end,'preserved suffix length')
    q.history=lambda serial,name:{'history.bin':history,'history_end.bin':history,'tail.bin':tail}[name]
    folder=q.S/'old'/sn
    if state:
        folder.parent.mkdir(parents=True,exist_ok=True)
        argv,cfg=q._batch(sn,folder,q.PRE)
        observer.m._observe(sn,folder,q.PRE,after,dict(serial=sn,argv=argv,config=sha(cfg)),state)
    return q._ap1(sn,folder,after)['end_ns']

def _stage(c,spec,prior,sn,fd=None):
    q,m,g=c.q,c.m,c.g
    state=m._state(fd) if fd is not None else None
    _span(q,spec['ends'][sn])
    p=g._plan(spec,sn)
    need(p==spec['install'][sn],'loader or range drift')
    request=dict(plan=p,action=sn,profile=m.PROFILE,preceding=digest(prior),
                 origin=prior['origin'],after=prior['after'])
    out=g._out(sn)
    mark=q.M/(sn+'.json')
    ready=q.S/'ready'/sn
    if state:
        import serial
        tty=g._tty_state(fd,sn)
        need(not any(os.path.lexists(v) for v in (mark,out,ready,g._flash(sn),c.r._intent(sn))),
             'install already attempted')
        m._drivers()
        begin=state(sn)
        c._live(prior['origin']+c.TTL,prior['after'],begin['stamp'])
        c.save(mark,dict(action=sn,owner=begin,profile=m.PROFILE,site=q.SITE,preceding=request['preceding']))
        out.mkdir(mode=0o700,parents=True)
        def check():
            if sn==c.T:
                need(_stage_g(c,spec,_pre(c,spec))==prior,'G changed')
                _span(q,spec['ends'][sn])
                c.save(c.t._marker('before'),dict(owner=state(c.G),peer=digest(prior)))
            m._drivers()
            for k,h in p['candidate']['files'].items():q.read(c.N[sn]/k,h)
            q.read(A/'host-tools-20261120-r1/hisiflash',LOADER_TOOL)
            q.read(ROOT/'tools/iso_probe/serial_flash.py',FLASH)
            c.save(out/'before.json',state(sn))
        g._send(request,check,tty)
        g._listen(p,serial,tty)
        c.save(out/'after.json',state(sn))
        _,last=g._transfer(request)
        g._post(p,last,state)
        c.save(out/'verify.json',g._verify(p['candidate'],sn))
    transfer=g._review(request)
    end=_guard(c,spec,sn,transfer['end_ns'],state)
    if state:
        if sn==c.T:c.save(c.t._marker('after'),dict(owner=state(c.G),peer=digest(prior)))
        start=state(sn)
        c.save(c.r._intent(sn),dict(transfer=digest(transfer),owner=start))
        ready.parent.mkdir(mode=0o700,exist_ok=True)
        m._drivers()
        try:q.snap.capture(sn,c.N[sn],ready,g._flash(sn)/'metadata.json',False,**c.r.FLAGS)
        finally:c.save(c.r._mark(sn,'return'),state(sn))
    quiet=_snapshot(c,sn,p['candidate'],ready,g._flash(sn)/'metadata.json',record=bool(state))
    before=q.load(c.r._intent(sn))
    after=q.load(c.r._mark(sn,'return'))['stamp']
    need(before['transfer']==digest(transfer) and end<before['owner']['stamp']<after,'ready chronology')
    if sn==c.T:
        stamps=[]
        for edge in ('before','after'):
            witness=q.load(c.t._marker(edge))
            need(witness['peer']==digest(prior),'G proof mismatch')
            stamps.append(witness['owner']['stamp'])
        need(prior['after']<stamps[0]<q.load(out/'loader.json')['start_ns']<
             end<stamps[1]<before['owner']['stamp'],'G exclusion chronology')
    proof=dict(origin=prior['origin'],after=after,serial=sn,prior=digest(prior),transfer=transfer,quiet=quiet)
    if state:c.save(q.M/(sn+'-done.json'),proof)
    need(q.load(q.M/(sn+'-done.json'))==proof,'changed handoff')
    return proof

def _g_seal_bytes(q,root,t_sn):
    rows=[]
    for p in root.rglob('*'):
        need(not p.is_symlink(),'symlink in window')
        if not p.is_file():continue
        rel=p.relative_to(root)
        if rel.parts in tuple((k,) for k in POST_G_ROOT):continue
        if len(rel.parts)>=2 and rel.parts[0]=='board':
            if rel.parts[1] in POST_READY_BOARD+('renew_g',):continue
            if len(rel.parts)>=3 and rel.parts[1]=='handoff' and rel.parts[2] in (t_sn+'.json',t_sn+'-done.json'):
                continue
            if len(rel.parts)>=3 and rel.parts[1] in ('flash','new','ready') and rel.parts[2]==t_sn:
                continue
            if len(rel.parts)>=4 and rel.parts[:3]==('board','unchanged','old') and rel.parts[3]==t_sn:
                continue
        rows.append((rel.as_posix(),p))
    rows.sort(key=lambda item:'./'+item[0])
    need(bool(rows),'empty G-installed window')
    return ''.join(f'{sha(q.read(p))}  ./{rel}\n' for rel,p in rows).encode('ascii')

def _renew_g(c,spec,g_proof,g_seal=None,fd=None):
    """Revalidate an expired G-installed window via fresh AP1 reads on G (new) and T (old)."""
    q,m=c.q,c.m
    state=m._state(fd) if fd is not None else None
    root=q.S/'renew_g'
    if state:
        need(type(g_seal) is str and re.fullmatch('[a-f0-9]{64}',g_seal) and
             not os.path.lexists(root) and not os.path.lexists(q.R/'SHA256SUMS') and
             not any(os.path.lexists(v) for v in (q.M/(c.T+'.json'),q.M/(c.T+'-done.json'),
                 c.g._out(c.T),q.S/'ready'/c.T,c.g._flash(c.T),c.r._intent(c.T),
                 c.r._mark(c.T,'return'),c.t._marker('before'),c.t._marker('after'))),
             'renew_g state or T already attempted')
        manifest=_g_seal_bytes(q,q.R,c.T)
        need(sha(manifest)==g_seal,'expired G seal mismatch')
        first=state(c.G)
        need(type(first['stamp']) is int and first['stamp']>=g_proof['origin']+c.TTL and
             first['stamp']>g_proof['after'],'G window not expired')
        root.mkdir(mode=0o700)
        (root/'old').mkdir(mode=0o700)
        m._write(root/'expired-g.SHA256SUMS',manifest)
        c.save(root/'origin.json',first)
    sealed_manifest=q.read(root/'expired-g.SHA256SUMS')
    if g_seal is not None:need(sha(sealed_manifest)==g_seal,'G seal drift')
    need(_g_seal_bytes(q,q.R,c.T)==sealed_manifest,'pre-renew_g files changed')
    origin_rec=q.load(root/'origin.json')
    q.w.d.helpers()[0].compare(origin_rec['live'],origin_rec['topology'],origin_rec['bridge'])
    first_ns=origin_rec['stamp']
    need(type(first_ns) is int and first_ns>=g_proof['origin']+c.TTL and
         first_ns>g_proof['after'],'renew_g chronology')
    last=first_ns
    observer=_operator(spec)
    oq=observer.q
    oq.S=root
    rec={}
    for sn in c.PAIR:
        if sn==c.G:
            pin=spec['boards'][sn]
            end=pin['end']
            _span(oq,end)
            app_bytes=q.read(q.S/'new'/sn/'application.bin',pin['full'])
            hist_bytes=q.read(q.S/'new'/sn/'history.bin')
            part_bytes=q.read(q.S/'old'/sn/'partition.bin',spec['origin_images'][sn]['partition.bin'])
            tail_bytes=app_bytes[-4096:]
            need(len(app_bytes)==end-BASE and len(hist_bytes)==4 and len(part_bytes)==256,'installed G baseline')
            full_sha=pin['full']
        else:
            _pre_span(oq,spec['ends'][sn],spec['prior_rows'][sn]['end'],spec['spans'][sn])
            app_bytes=q.read(q.S/'old'/sn/'application.bin',spec['origin_images'][sn]['application.bin'])
            tail_bytes=q.read(q.S/'old'/sn/'tail.bin',spec['origin_images'][sn]['tail.bin'])
            hist_bytes=q.read(q.S/'old'/sn/'history.bin',spec['origin_images'][sn]['history.bin'])
            part_bytes=q.read(q.S/'old'/sn/'partition.bin',spec['origin_images'][sn]['partition.bin'])
            need(len(app_bytes)==oq.SIZE and len(tail_bytes)==oq.PRE['tail'][1] and
                 len(hist_bytes)==4 and len(part_bytes)==256,'uninstalled T baseline')
            full_sha=spec['origin_images'][sn]['application.bin']
        expected={'history.bin':hist_bytes,'partition.bin':part_bytes,'application.bin':app_bytes,
                  'tail.bin':tail_bytes,'history_end.bin':hist_bytes}
        def _expect(serial,name,sn=sn,expected=expected):
            need(serial==sn,'renew_g serial')
            return expected[name]
        oq.history=_expect
        folder=oq.S/'old'/sn
        argv,cfg=oq._batch(sn,folder,oq.PRE)
        batch=dict(serial=sn,argv=argv,config=sha(cfg))
        if state:
            c._live(first_ns+c.TTL,last,state(sn)['stamp'])
            observer.m._observe(sn,folder,oq.PRE,last,batch,state)
        ap=oq._ap1(sn,folder,last)
        last=ap['end_ns']
        rec[sn]=dict(ap1=ap,full=full_sha,history=int.from_bytes(hist_bytes,'little'))
    need(last-first_ns<c.TTL,'renew_g readback exceeded TTL')
    saved_op=SOURCE if state else q.load(root/'verified.json')['operator']
    need(saved_op==SOURCE or saved_op in RENEW_OPERATORS,'unsupported renew_g operator')
    proof=dict(operator=saved_op,plan=digest(spec),g_seal=sha(sealed_manifest),
               prior_origin=g_proof['origin'],prior_after=g_proof['after'],
               origin=first_ns,after=last,boards=rec)
    if state:
        state(c.T)
        c.save(root/'verified.json',proof)
    need(q.load(root/'verified.json')==proof,'changed renew_g evidence')
    return proof

def _stage_g(c,spec,pre_proof):
    g_proof=_stage(c,spec,pre_proof,c.G)
    if not os.path.lexists(c.q.S/'renew_g'):return g_proof
    rg=_renew_g(c,spec,g_proof)
    return dict(g_proof,renew_g=rg,origin=rg['origin'],after=rg['after'])

def renew_install_g(profile,reviewed,g_seal,*,isolated):
    """Fresh AP1 revalidation of an expired G-installed window before installing T."""
    need(SELF==F/'relay_idle/handoff.py' and SELF.resolve()==SELF and isolated is True and
         sha(SELF.read_bytes())==SOURCE,'live entries require reviewed installation and continuous physical isolation')
    c,spec=_prior_spec(profile)
    need(reviewed==digest(spec),'wrong plan')
    with c.m._lock() as fd:
        c._unused()
        g_proof=_stage(c,spec,_pre(c,spec),c.G)
        return _renew_g(c,spec,g_proof,g_seal,fd)

def install(profile,reviewed,sn,*,isolated):
    """One named board. No fall-through to the next board or the paired reset."""
    if os.path.lexists(_dir(profile['window'])/'board/renew_g'):
        need(SELF==F/'relay_idle/handoff.py' and SELF.resolve()==SELF and isolated is True and
             sha(SELF.read_bytes())==SOURCE,'live entries require reviewed installation and continuous physical isolation')
        c,spec=_prior_spec(profile)
        need(sn==c.T and reviewed==digest(spec),'wrong plan or board')
    else:
        c,spec=_arm(profile,reviewed,isolated)
    need(sn in c.PAIR,'board')
    with c.m._lock() as fd:
        c._unused()
        proof=_pre(c,spec)
        if sn==c.T:
            proof=_stage_g(c,spec,proof)
            if 'renew_g' in proof:need(proof['renew_g']['operator']==SOURCE,'stale renew_g operator')
        else:need(not os.path.lexists(c.q.S/'new'),'not first')
        return _stage(c,spec,proof,sn,fd)

def _handoff(c,spec):
    proof=_stage_g(c,spec,_pre(c,spec))
    extra={'renew_g':proof['renew_g']} if 'renew_g' in proof else {}
    proof=_stage(c,spec,proof,c.T)
    return dict(plan=spec,ready=proof,binding=c._binding(),origin=proof['origin'],after=proof['after'],**extra)

def _ready_seal_bytes(q,root):
    rows=[]
    for p in root.rglob('*'):
        need(not p.is_symlink(),'symlink in window')
        if not p.is_file():continue
        rel=p.relative_to(root)
        if rel.parts==('SHA256SUMS',) or (len(rel.parts)>=2 and rel.parts[0]=='board' and rel.parts[1] in POST_READY_BOARD):
            continue
        rows.append((rel.as_posix(),p))
    rows.sort(key=lambda item:'./'+item[0])
    need(bool(rows),'empty ready window')
    return ''.join(f'{sha(q.read(p))}  ./{rel}\n' for rel,p in rows).encode('ascii')

def _renew(c,spec,ready_proof,ready_seal=None,fd=None):
    """Revalidate an expired ready-only window via fresh full AP1 reads on both boards."""
    q,m=c.q,c.m
    state=m._state(fd) if fd is not None else None
    root=q.S/'renew'
    if state:
        need(type(ready_seal) is str and re.fullmatch('[a-f0-9]{64}',ready_seal) and
             not os.path.lexists(root) and not os.path.lexists(q.R/'SHA256SUMS'),'renew state or seal')
        manifest=_ready_seal_bytes(q,q.R)
        need(sha(manifest)==ready_seal,'expired ready seal mismatch')
        first=state(c.G)
        need(type(first['stamp']) is int and first['stamp']>=ready_proof['origin']+c.TTL and
             first['stamp']>ready_proof['after'],'ready window not expired')
        root.mkdir(mode=0o700)
        (root/'old').mkdir(mode=0o700)
        m._write(root/'expired-ready.SHA256SUMS',manifest)
        c.save(root/'origin.json',first)
    sealed_manifest=q.read(root/'expired-ready.SHA256SUMS')
    if ready_seal is not None:need(sha(sealed_manifest)==ready_seal,'ready seal drift')
    need(_ready_seal_bytes(q,q.R)==sealed_manifest,'pre-renewal files changed')
    origin_rec=q.load(root/'origin.json')
    q.w.d.helpers()[0].compare(origin_rec['live'],origin_rec['topology'],origin_rec['bridge'])
    first_ns=origin_rec['stamp']
    need(type(first_ns) is int and first_ns>=ready_proof['origin']+c.TTL and
         first_ns>ready_proof['after'],'renew chronology')
    last=first_ns
    observer=_operator(spec)
    oq=observer.q
    oq.S=root
    rec={}
    for sn in c.PAIR:
        pin=spec['boards'][sn]
        end=pin['end']
        _span(oq,end)
        installed_app=q.read(q.S/'new'/sn/'application.bin',pin['full'])
        installed_hist=q.read(q.S/'new'/sn/'history.bin')
        part_block=q.read(q.S/'old'/sn/'partition.bin',spec['origin_images'][sn]['partition.bin'])
        need(len(installed_app)==end-BASE and len(installed_hist)==4 and len(part_block)==256,
             'installed baseline')
        expected={'history.bin':installed_hist,'partition.bin':part_block,'application.bin':installed_app,
                  'tail.bin':installed_app[-4096:],'history_end.bin':installed_hist}
        def _expect(serial,name,sn=sn,expected=expected):
            need(serial==sn,'renew serial')
            return expected[name]
        oq.history=_expect
        folder=oq.S/'old'/sn
        argv,cfg=oq._batch(sn,folder,oq.PRE)
        batch=dict(serial=sn,argv=argv,config=sha(cfg))
        if state:
            c._live(first_ns+c.TTL,last,state(sn)['stamp'])
            observer.m._observe(sn,folder,oq.PRE,last,batch,state)
        ap=oq._ap1(sn,folder,last)
        last=ap['end_ns']
        rec[sn]=dict(ap1=ap,full=pin['full'],history=int.from_bytes(installed_hist,'little'))
    need(last-first_ns<c.TTL,'renew readback exceeded TTL')
    saved_op=SOURCE if state else q.load(root/'verified.json')['operator']
    need(saved_op==SOURCE or saved_op in RENEW_OPERATORS,'unsupported renew operator')
    proof=dict(operator=saved_op,plan=digest(spec),ready_seal=sha(sealed_manifest),
               prior_origin=ready_proof['origin'],prior_after=ready_proof['after'],
               origin=first_ns,after=last,boards=rec)
    if state:
        state(c.T)
        c.save(root/'verified.json',proof)
    need(q.load(root/'verified.json')==proof,'changed renew evidence')
    return proof

def _active_handoff(c,spec):
    base=_handoff(c,spec)
    if not os.path.lexists(c.q.S/'renew'):return base
    renew=_renew(c,spec,base['ready'])
    return dict(base,renew=renew,origin=renew['origin'],after=renew['after'])

def renew_ready(profile,reviewed,ready_seal,*,isolated):
    """Fresh AP1 revalidation of an expired ready-only window without reflashing."""
    need(SELF==F/'relay_idle/handoff.py' and SELF.resolve()==SELF and isolated is True and
         sha(SELF.read_bytes())==SOURCE,'live entries require reviewed installation and continuous physical isolation')
    c,spec=_prior_spec(profile)
    need(reviewed==digest(spec),'wrong plan')
    with c.m._lock() as fd:
        c._unused()
        base=_handoff(c,spec)
        return _renew(c,spec,base['ready'],ready_seal,fd)

def pair(profile,reviewed,*,isolated):
    """Single control_campaign with complete 60s window, zero retry."""
    if any(os.path.lexists(_dir(profile['window'])/('board/'+k)) for k in ('renew','renew_g')):
        need(SELF==F/'relay_idle/handoff.py' and SELF.resolve()==SELF and isolated is True and
             sha(SELF.read_bytes())==SOURCE,'live entries require reviewed installation and continuous physical isolation')
        c,spec=_prior_spec(profile)
        need(reviewed==digest(spec),'wrong plan')
    else:
        c,spec=_arm(profile,reviewed,isolated)
    q=c.q
    with c.m._lock() as fd:
        c._unused()
        request=_active_handoff(c,spec)
        if 'renew' in request:need(request['renew']['operator']==SOURCE,'stale renew operator')
        elif 'renew_g' in request:need(request['renew_g']['operator']==SOURCE,'stale renew_g operator')
        state=c.m._state(fd)
        first=state(c.G)
        c._live(request['origin']+c.TTL,request['after'],first['stamp'])
        c.save(q.S/'paired-intent.json',dict(reviewed=c.digest(request),request=request,site=c.SITE,owner=first))
        for name in ('admit','admit-history'):(q.S/name).mkdir(mode=0o700)
        rows=[]
        for sn in c.PAIR:
            rec=c.g._flash(sn)/'metadata.json'
            rows.append(dict(serial=sn,build=c.N[sn],flash_record=rec))
            folder=q.S/'admit'/sn
            state(sn)
            q.snap.capture(**rows[-1],out=folder,periodic=False,**c.r.FLAGS)
            state(sn)
            _snapshot(c,sn,spec['boards'][sn],folder,rec,record=True)
            x,y=[q.load(q.S/k/sn/'snapshot.json') for k in ('ready','admit')]
            need(all(x[k]==y[k] for k in ('values','arrays','layout','expressions')),'post-solo state changed')
            short=c._short(sn,'admit-history',state)
            need(sha(short['history'])==request['binding'][sn]['history'],'unexpected boot')
        code=c._window(request,state)
        terminal=c._terminal(q.TRIAL)
        return _readback(c,spec,state,request,terminal,rows,code)

def _readback(c,spec,state,request,terminal,rows,code,*,prehost=False):
    q=c.q
    c.save(q.S/'terminal.json',terminal)
    c.m._drivers()
    state(c.G)
    resources=q.snap.capture_pair_resources(rows,q.S/'exit',**c.r.FLAGS)
    state(c.T)
    need(resources['completed'] and resources['CPU_resumed'] and resources['resources_quiet'],'nonquiet')
    (q.S/'post').mkdir(mode=0o700)
    snapshots={}
    for sn in c.PAIR:
        pin=spec['boards'][sn]
        folder=q.S/'exit'/sn
        snapshots[sn]=_snapshot(c,sn,pin,folder,c.g._flash(sn)/'metadata.json',record=True)
        c.WALL=tuple(pin['wall'])
        post=c._short(sn,'post',state)
        snap=q.load(folder/'snapshot.json')
        v=snap['values']
        row=dict(uart_sha=terminal[sn]['uart_sha256'],snapshot=snapshots[sn],quiet=snap['quiet'],
                 history=int.from_bytes(post['history'],'little'),range=list(c.WALL),elf=snap['ELF_sha256'],
                 credits=v['frozen_credits'],retired_used=v['retired_used'],retired_dropped=v['retired_dropped'],
                 workers_balanced=not v['worker_pending'] and not v['worker_faults'] and
                     v['worker_allocated']==v['worker_freed']==v['worker_deleted']+v['worker_already_gone'],
                 source_quiet=all(snap['source_'+k]['quiet'] for k in ('slot','account','relay','timer')))
        try:row['observation']=c._wall().decode(post['first'],post['repeat'])
        except ValueError as error:row['read_issue']=str(error)
        c.save(q.S/'post'/sn/'result.json',row)
    result=q.TRIAL/'control-result.json'
    final=dict(reviewed=c.digest(request),exit=code,owners=state(c.T),complete=True,quiet=True,
               result=sha(q.read(result)) if result.is_file() else None,snapshots=snapshots,
               terminal=c.digest(terminal),full_acceptance=False)
    if prehost:final['prehost']=True
    c.save(q.S/'final.json',final)
    return final

def _prior_spec(profile):
    """Reconstruct already consumed operations only. Never passed to an installer."""
    c,spec=_prepare_inputs(profile)
    saved=c.q.load(c.q.M/'plan.json')
    if saved['operator'] not in (SOURCE,DYNAMIC_OPERATOR,RENEW_READY_OPERATOR):
        need(saved['operator'] in (RESERVE_OPERATOR,TURN_OPERATOR) and
             all(spec[k][sn] in (OLD,UP) for sn in PAIR for k in ('ends','spans')),
             'unsupported prior operator or geometry')
    spec['operator']=saved['operator']
    need(spec==saved,'consumed plan mismatch')
    return c,spec

@contextmanager
def _exit_lock(q):
    """Lock the same directory as maintenance._lock, only after a finished trial."""
    need(q.ROOT==Path.cwd() and q.ROOT.name=='fbb_ws63' and sys.flags.isolated and
         sys.dont_write_bytecode and __debug__ and
         not any(k in os.environ for k in ('WS63_DEVICES','OPENOCD_SCRIPTS','LD_PRELOAD',
                                          'LD_LIBRARY_PATH','BASH_ENV','ENV')),'exit environment')
    need(all(p.resolve()==p and p.is_dir() for p in (q.A,q.R,q.TRIAL,q.S)) and
         (q.S/'campaign-process.json').is_file() and (q.TRIAL/'control-result.json').is_file() and
         shutil.disk_usage(q.A).free>1024**3,'missing terminal campaign or space')
    fd=os.open(q.A,os.O_DIRECTORY|os.O_RDONLY|os.O_NOFOLLOW)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield fd
    finally:
        os.close(fd)

def prehost_readback(profile,reviewed,*,isolated=False):
    """Default verifies the failed window offline. Explicit isolation permits
    only the usual exit snapshots, no reset, transfer, or control transaction."""
    c,spec=_prior_spec(profile)
    q=c.q
    need(digest(spec)==reviewed,'wrong consumed plan')
    request=_active_handoff(c,spec)
    intent=q.load(q.S/'paired-intent.json')
    run=q.load(q.S/'campaign-process.json')
    need(intent['site']==c.SITE and request==intent['request'] and
         c.digest(request)==intent['reviewed']==q.load(q.S/'used')['plan'] and
         run['argv']==c._argv() and run['exit']==1 and
         q.load(q.S/'campaign-pid.json')=={k:run[k] for k in ('argv','start_ns','pid')},'failed run identity')
    terminal=_prehost_terminal(c)
    if isolated is False:return terminal
    need(isolated is True and SELF==F/'relay_idle/handoff.py' and SELF.resolve()==SELF and
         sha(q.read(SELF))==SOURCE,'live exit location and isolation')
    with _exit_lock(q) as fd:
        c.m._drivers()
        state=c.m._state(fd)
        for sn in c.PAIR:c._live(request['origin']+c.TTL,run['end_ns'],state(sn)['stamp'])
        need(terminal==_prehost_terminal(c) and not any((q.S/name).exists() for name in
             ('final.json','terminal.json','exit','post')),'changed run or consumed exit')
        rows=[dict(serial=sn,build=c.N[sn],flash_record=c.g._flash(sn)/'metadata.json') for sn in c.PAIR]
        return _readback(c,spec,state,request,terminal,rows,1,prehost=True)

def review(profile):
    """Offline recheck. No transfer, snapshot, media approval or retries."""
    c,spec=_prior_spec(profile)
    q=c.q
    request=_active_handoff(c,spec)
    intent=q.load(q.S/'paired-intent.json')
    final=q.load(q.S/'final.json')
    launched=q.load(q.S/'campaign-process.json')
    c._inventory(q.TRIAL,c.LIVE)
    need(request==intent['request'] and c.digest(request)==intent['reviewed']==q.load(q.S/'used')['plan']==final['reviewed']
         and intent['site']==c.SITE and q.load(q.S/'campaign-pid.json')=={k:launched[k] for k in ('argv','start_ns','pid')}
         and launched['argv']==c._argv() and launched['exit']==final['exit'] in (0,1)
         and final['complete'] is final['quiet'] is True and final['result']==sha(q.read(q.TRIAL/'control-result.json')),
         'campaign identity')
    prehost=final.get('prehost') is True
    epochs=_prehost_terminal(c) if prehost else c._terminal(q.TRIAL)
    need(epochs==q.load(q.S/'terminal.json') and c.digest(epochs)==final['terminal'],'terminal drift')
    for sn in c.PAIR:
        need(_snapshot(c,sn,spec['boards'][sn],q.S/'exit'/sn,c.g._flash(sn)/'metadata.json')==final['snapshots'][sn],
             'retirement changed')
    if prehost:
        need(launched['exit']==1 and final['full_acceptance'] is False,'media never started')
        return dict(scope=PREHOST,control_failed=True,pcm_started=False,terminal=epochs,full_acceptance=False)
    return c._projection()
