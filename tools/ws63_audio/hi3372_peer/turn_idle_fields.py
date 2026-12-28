"""Offline only. Static TURN 309 archive plus address+size inspection; no targets, I/O or commands for a probe."""
from pathlib import Path
import hashlib,json,re,subprocess
ROOT=Path.cwd()
art=ROOT/'artifacts/ws63-audio'
run=art/'hi3372-turn-20261228'
b=art/'build-fangge-media-309-turn-20261228'
def require(ok,msg):
    if not ok:raise ValueError(msg)
def checked(p,h):
    require(p.resolve()==p and p.is_file(),str(p))
    body=p.read_bytes()
    require(hashlib.sha256(body).hexdigest()==h,str(p))
    return body
def archive():
    obs=json.loads(checked(run/'observe/result.json','570624332caaf5507485e3e376e24ecfad202a142a56b9e0b59f47c1eaf2ef68'))
    require(obs['serial']=='23121309' and obs['failed']=='Board fault on 23121309; no host reset requested','trial')
    old=json.loads(checked(run/'boot309/result.json','682910207c435c110ce140b676d29f2d786c24a76f97234dc36ba056ecff7eb6'))
    require(old['uart_sha256']=='53eaf9ba61ec32414dc2be68fe84152dee62dd9c63f3276994cfb0654884ddb0','boot')
    ref=checked(run/'boot309/23121309.uart.bin',old['uart_sha256'])
    raw=checked(run/'observe/23121309.uart.bin','25ca81bb1533a541663f4be988ec84d5ea4e576d57efe09bc2c2237825fcdbae')
    m=json.loads(checked(b/'manifest.json','fbbf9af5b760ffa1262ba5da84bae0868dc4b4da5b33a93a2c19cbfac4932402'))
    require(m['files']['ws63-audio.elf']['sha256']=='9b362010d67b06ad87e37f0adc359a5f45f3baa20b0568432552cd3fa8d84ec8','ELF')
    checked(b/'ws63-audio.elf',m['files']['ws63-audio.elf']['sha256'])
    checked(b/'linked.asm','12e3498ef2cee099f47ac46c1b15152ab07bcbadc22c2cca3f1c6a865bda44b1')
    require(obs['image']==m['files']['ws63-audio-sign.bin']['sha256'],'signed app')
    receipt=json.loads(checked(run/'readback309/result.json','3d75ec4da9000e47fb808c29c701e8c3e1a308ebecbca022fdb2bef7f3a8e085'))
    require(receipt['sha256_read']==obs['readback_sha256'] and receipt['observed_running'] and receipt['whole_range_matches'],'AP1')
    require(receipt['scope']==[0x230000,0x3cb000] and receipt['serial']=='23121309','AP1 scope')
    require(m['vendor_turn_version']==1 and m['control_node']==2,'build profile')
    ins=json.loads(checked(run/'installed.json','c7f8ae2ba5022af3c2ede9e6afb04712c32d2cef45cb33852044b6389fb4d9c0'))
    require(ins['complete_readback'] and ins['serial']==obs['serial'] and ins['trial']==run.name and ins['build']==b.name and
            ins['elf']==m['files']['ws63-audio.elf']['sha256'] and ins['signed']==obs['image'] and ins['read_scope']==receipt['scope'] and
            ins['expected_readback']==receipt['sha256_read'] and ins['t_result_sha256']==obs['installation_receipt'],'installation binding')
    checked(b/'ws63-audio-sign.bin',ins['signed'])
    checked(run/'plan.json',obs['plan_sha256'])
    require(json.loads(checked(run/'observe-exits.json','f79ffea52278e1b77f764524d84b92e3e146d864d9de10231d5e7c7c3c8d1604'))=={'ws63':None,'fangge':0},'unexpected exit')
    for rel in ('app/audio_control.c','app/audio_entry.c','app/audio_service_properties.c','platform/ws63_native_ssap.c',
                'core/audio_discovery.c','platform/ws63_device_discovery.c','platform/ws63_native_work.c','platform/ws63_native_llcp.c',
                'platform/ws63_native_connection.c','platform/ws63_native_hci_rx.c','platform/ws63_boot_gate.c','include/ws63_audio.h'):
        checked(b/'source'/rel,m['files']['source/'+rel]['sha256'])
    lines=raw.split(b'\n')
    boots=[i for i,line in enumerate(lines,1) if line.startswith(b'[AUDIOPCM] BOOT ')]
    require(boots==[25,1304],'PCM boots')
    tail=b'\n'.join(lines[boots[-1]-1:])
    def timing(x):
        line,=re.findall(rb'(?m)^\[AUDIO\] STARTUP pcm_startup=ready-gate result=0 .*',x)
        return {k.decode():int(v) for k,v in re.findall(rb'([a-z_]+)=([0-9]+)',line) if k not in (b'result',b'irq')}
    def events(x):return [tuple(map(int,a)) for a in re.findall(rb'sle adv cbk in, event:(\d+) status:(\d+)',x)]
    require(events(ref)==[(i,0) for i in range(6)] and b'device_server_parent_timeout code=0xfffffff8 stage=14' in ref,'reference')
    require(events(tail)==[(i,0) for i in range(4)] and b'PREBIND_WATCH generation=1' in tail and b'host_tid=15' in tail,'tail')
    require(all(k not in tail for k in (b'sle stop announce',b'sle remove announce',b'QUERY_RESPONDER_END',b'PARTIAL_CONTROL_RETIRED',b'device_server_parent_timeout')),'unexpected end')
    gate=timing(tail)
    require(gate!=timing(ref) and gate!=timing(raw[:raw.index(tail)]),'ambiguous')
    return dict(boot=gate,boot_ref=timing(ref),boot_pre_fault=timing(raw[:raw.index(tail)]),pcm_boot_lines=boots,actual_post_boot_adv=events(tail),install_ref_adv=events(ref),trial_failed=True,quiet_proven=False,may_restart=False)
# Only named fields with a direct consumer in this TURN image. A historical
# zero bitmap for another firmware is never an address source.
def request(gate):
    q={}
    def fields(group,unit,exprs,value=0):
        for x in exprs.split():
            name=unit+'.'+x
            require(name not in q,name)
            q[name]=dict(group=group,expr="'"+unit+".c'::"+x,condition=value)
    def ctrl(x,v=0):fields('parent','audio_control',x,v)
    def disc(x,v=0):fields('adv','ws63_device_discovery',' '.join('discovery.'+k for k in x.split()),v)
    def work(x,v=0):fields('host','ws63_native_work',' '.join('work.'+k for k in x.split()),v)
    def s(unit,x,v=0):fields('resources',unit,x,v)
    for k,v in gate.items():fields('boot','ws63_boot_gate','gate.'+k,v)
    fields('boot','ws63_boot_gate','gate.armed gate.ready',1)
    fields('boot','ws63_boot_gate','gate.fault')
    ctrl('stage',99)
    ctrl('deadline','ordered')
    ctrl('parent_entry.used parent_entry.invalid parent_entry.omitted parent_entry.zero_clock')
    ctrl('mailbox.enable device_server.phase responder.reported',1)
    ctrl('mailbox.enable_status mailbox.conn_id mailbox.connected mailbox.down bound attempt_acquired pcm_attached device_server.seen device_server.down device_server.error device_server_reject.seen responder.paired responder.authenticated responder.queries responder.foreign responder.invalid responder_mtu.events')
    fields('watch','audio_control','pcm_watch fault_control_retired','watch_class')
    disc('initialized normal_server start_published owner.generation owner.mode owner.handle owner.starts owner.enabled owner.stops owner.disabled owner.removes owner.removed',1)
    disc('owner.phase',5)
    disc('owner.run_us',15000000)
    disc('task',15)
    disc('busy used configure_api last_api control_drops invalid connections owner.terminated owner.native_status owner.fault owner.pending owner.taken owner.accepted owner.cancelled owner.saturated owner.stale owner.foreign')
    disc('owner.began_us owner.active_us owner.stop_us owner.stopped_us owner.removed_us owner.done_us','ordered')
    disc('owner.last_us','progress')
    fields('props','audio_service_properties','properties.generation properties.active properties.bound properties.connected properties.polling properties.count properties.reading connections.count')
    fields('watch','ws63_native_ssap','polling tm_context_fault stats.prebind_queued stats.prebind_delivered stats.prebind_discarded')
    for i in range(2):
        name='bindings[%d].'%i
        fields('watch','ws63_native_ssap',' '.join(name+k for k in 'used deferred count native_pending link watch_lcid_known watch_closing ingress_error core.active core.pending core.polling'.split()))
        fields('watch','ws63_native_ssap',name+'watching','watch_class' if i==0 else 0)
        fields('watch','ws63_native_ssap',name+'watch_generation',1 if i==0 else 0)
        fields('watch','ws63_native_ssap',name+'task',15 if i==0 else 0)
        s('ws63_native_llcp','links[%d].active'%i)
        s('ws63_native_iob','links[%d].active'%i)
        s('ws63_native_iob_config',f'schedule_leases[{i}].held slots[{i}].used slots[{i}].installed')
        s('ws63_native_tx',f'path.slots[{i}].state path.slots[{i}].buffer path.slots[{i}].node')
    s('ws63_native_llcp','polling')
    s('ws63_native_iob_config','pending')
    s('ws63_native_iob','custody.used custody.borrowed')
    s('ws63_native_tx','path.active path.preparing path.stats.reserved_buffers path.stats.reserved_txpd path.stats.queued path.stats.inflight path.drain_held')
    s('ws63_vendor_turn','owner in_walk in_dispatch evidence.count evidence.installation evidence.errors')
    s('audio_service_session','channel.busy channel.ready channel.closing channel.working channel.tx_open channel.bound channel.rx.initialized channel.native.polling channel.native.owned channel.open_control_held channel.rx_drain_held owner.active owner.dispatching owner.queued owner.inflight owner.associated owner.streaming')
    s('audio_pcm_endpoint','completed_cycles endpoint.parent_generation endpoint.session endpoint.source_run.generation endpoint.pending endpoint.callback_depth retired_reports.used retired_reports.dropped')
    s('ws63_platform','instance.stats.tx_used instance.stats.rx_used')
    s('ws63_native_connection','registered',7)
    for table in ['stats','parameter_stats','service_stats','security_stats']:
        s('ws63_native_connection',table+'.pending '+table+'.faults')
    s('ws63_native_connection','stats.submitted stats.completed stats.rejected')
    s('ws63_native_hci_owner','stats.pending stats.faults clear_level')
    s('ws63_native_hci_timer','timer_stats.pending timer_stats.failures')
    s('ws63_native_hci_rx','context_fault stats.pending parameter_queue_stats.pending')
    s('ws63_native_deadline','deadline.stats.active deadline.stats.armed deadline.fault')
    work('enabled have_tid',1)
    work('host_tid',15)
    work('pending stats.context_errors')
    work('stats.posted stats.executed publication stats.cancelled','progress')
    fields('host','ws63_native_hci_rx','stats.consumer_tid parameter_queue_stats.consumer_tid','worker_or_zero')
    fields('host','ws63_native_connection','stats.producer_tid','worker_or_zero')
    fields('host','ws63_native_hci_owner','stats.owner_tid','worker_or_zero')
    fields('host','ws63_native_hci_timer','timer_stats.owner_tid','worker_or_zero')
    for i in range(20):s('ws63_native_hci_rx',f'packets[{i}].used')
    fields('hci','ws63_native_hci_rx','closing','all_zero8')
    fields('hci','ws63_native_hci_rx','epochs','no_exhaustion32')
    return q
def layout(q):
    elf=b/'ws63-audio.elf'
    symbols=checked(b/'symbols.txt','e782218d8017e39dcae1ba538eee19b6ec83657ca20a5d6550909262d4ccdc5f').decode()
    args=['/usr/bin/gdb','-nx','-nh','-batch','-quiet','-iex','set auto-load off','-iex','set debuginfod enabled off','-iex','set may-call-functions off','-se',str(elf)]
    for i,row in enumerate(q.values()):
        x=row['expr']
        require(re.fullmatch(r"'[a-z0-9_]+\.c'::[a-z0-9_.\[\]]+",x),x)
        args+=['-ex',f'printf "Q{i} %u %u\\n",(unsigned)&{x},(unsigned)sizeof({x})']
    r=subprocess.run(args,text=True,capture_output=True,timeout=12,stdin=subprocess.DEVNULL,
                     env={'PATH':'/usr/bin:/bin','DEBUGINFOD_URLS':'','LC_ALL':'C','HOME':'/nonexistent'})
    seen={int(i):(int(a),int(n)) for i,a,n in re.findall(r'^Q(\d+) (\d+) (\d+)$',r.stdout,re.M)}
    missing=[name for i,name in enumerate(q) if i not in seen]
    require(not r.returncode and not missing and not r.stderr,(missing,r.stderr[:1000]))
    blobs={}
    for v,l,k in re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [bBdD] (\w+)$',symbols,re.M):
        blobs.setdefault(k,[]).append((int(v,16),int(l,16)))
    for i,row in enumerate(q.values()):
        lo,n=seen[i]
        obj=re.split(r'[.\[]',row['expr'].split('::')[1])[0]
        v,=[(a,l) for a,l in blobs.get(obj,[]) if a<=lo and lo+n<=a+l]
        row.update(address=lo,size=n,object=obj,extent=v)
    def sdk(tag,sym,base,length,off,size,value):
        require(blobs[sym]==[(base,length)] and off+size<=length,sym)
        q['sdk.'+tag]=dict(group='sdk',expr=f'{sym}+{off}',address=base+off,size=size,object=sym,extent=(base,length),condition=value)
    # 0x38ae78..98 removes the list node and decrements the count before
    # the remove notification. +32 belongs to scanning, not announcing.
    manager='g_btsrv_sle_discovery_scan_manager'
    sdk('adv_count',manager,0xa54ef0,36,0,1,0)
    sdk('adv_head_null',manager,0xa54ef0,36,4,4,0)
    sdk('adv_tail_null',manager,0xa54ef0,36,8,4,0)
    sdk('scan_active',manager,0xa54ef0,36,32,1,0)
    sdk('sle_enabled','g_sle_enable',0xa54f21,1,0,1,2)
    # 0x35b994 / 0x35b9fc call 0x3480e6 then 0x35b4c8 before completing
    # removal. Compare complete arrays to zero in situ; never follow a pointer.
    for k,base,words in [('g_evt_task_env',0xa541e4,16),('g_lm_gle_adv_desc',0xa5427c,8)]:
        sdk(k+'_null',k,base,words*4,0,words*4,'all_zero32')
    for k,a in [('g_evt_task_env_gle_initiate',0xa54248),('g_evt_task_env_gle_scan',0xa5424c),('g_lm_gle_initiate_desc',0xa542dc),('g_lm_gle_scan_desc',0xa542e0)]:
        sdk(k+'_null',k,a,4,0,4,0)
    # 0x37d88c uses gle_link_managet_list. 0x360ab6 checks gfsm_list
    # before an unrelated indirect ring, whose contents are NOT requested.
    for o,a in [('gle_link_managet_list',0xa54dc4),('gfsm_list',0xa545d0),('g_sle_conn_list',0xa54ec0),('g_ssap_tl_list',0xa54e70)]:
        sdk(o+'_head_null',o,a,8,0,4,0)
        sdk(o+'_tail_null',o,a,8,4,4,0)
    for cb,off,pc in [('announce_on',8,0x27bf2c),('announce_off',12,0x27bf20),('announce_removed',20,0x27bf14)]:
        require(re.search(rf'^{pc:08x} 0000000c t {cb}$',symbols,re.M),cb)
        sdk(cb+'_same','g_btsrv_sle_dd_cbks',0xa54ec8,40,off,4,pc)
    taken=set()
    for name,x in q.items():
        a,n=x['address'],x['size']
        require(0xa00000<=a and a+n<=0xa60000 and (n in (1,2,4,8) or (x['condition'],n) in {('all_zero8',32),('no_exhaustion32',128),('all_zero32',64),('all_zero32',32)}) and a%min(n,4)==0,(name,a,n))
        span=set(range(a,a+n))
        require(not taken.intersection(span),name)
        taken.update(span)
        x['address_hex']=hex(a)
        x['width_bits']=8 if x['condition']=='all_zero8' else 8*min(n,4)
        x['sampling']='aggregate/equality only' if x['condition'] in ('all_zero8','all_zero32','no_exhaustion32','worker_or_zero') else 'public numeric'
        if n==8:x['sampling']='u32 high/low/high, reject rollover or a torn pair'
        if type(x['condition']) is int:x['sampling']='equality only'
    return q

def public():
    static=archive()
    fields=layout(request(static['boot']))
    return static,fields
