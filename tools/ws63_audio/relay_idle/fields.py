"""DUE lifetime flags only. Field names reproducible using archived ELF, not current SDK."""
from pathlib import Path
from collections import defaultdict
from hashlib import sha256
import json, re, struct, subprocess,sys
A=Path.cwd()/'artifacts/ws63-audio'
G,T='23121305','23121301'
ROOT=Path(__file__).resolve().parent
EXPECTED=['0df103577a488b0bbb7616fd27894e90a007ce550235116ed3e21a72ee2fb840',
          '7a307eb7a18f6940ff9c6e1645b4876fe80f557121b7af759fc33b3122bf1805']
MANIFEST=['d0c8f288c77de1aabca9118886735a5bcdf7f4cac9a95be9c95b0bef9ea5972e',
          'f85a7e3c0261b902c88892d5759778f77f713444edc06ca0cf3e75492df12849']
DUE=A/'relay-due-window-20261217'
TRACE='3a61c51a180ddf7097f0ab4801bcdab5c06e20b1b6e05ed55876f6e827d76d85'
OWNER=A/'relay-due-owner-review-20261228'
PIN='ae7eb4afaf72ee89d3a1dab3de40b9293aa54c1ccb94676d33ea8f92ea5a4a6c'

def need(x,why):
    if not x:raise ValueError(why)
def sha(x):return sha256(x).hexdigest()
def read(p,h=None):
    need(p==p.resolve() and p.is_file(),str(p))
    b=p.read_bytes()
    need(not h or sha(b)==h,str(p))
    return b
def sealed(base,h,name):
    digest,=[v for v,n in (line.split('  ',1) for line in read(base/'SHA256SUMS',h).decode().splitlines())
             if n.removeprefix('./')==name]
    return read(base/name,digest)
def signature(sn):
    i=(G,T).index(sn)
    d=A/f'build-host-relay-due-node{i+1}-20261217'
    m=json.loads(read(d/'manifest.json',MANIFEST[i]))
    need(m['control_node']==i+1 and m['repository']['base_commit']=='636894d0befd8abc8ee067db1c078273a389ca21','release')
    file=lambda n:read(d/n,m['files'][n]['sha256'])
    elf=file('ws63-audio.elf'); image=file('ws63-audio-sign.bin')
    need(sha(elf)==EXPECTED[i] and image.ljust(0x1b6000,b'\xff')==sealed(DUE,TRACE,'board/new/'+sn+'/application.bin'),'old application')
    refs=read(A/'relay-due-failed-scan-review-20261228/scan.json','c5a6dfbec8b1baf6e00c05d4f4a43e8271b720aed51ac044c0587b145e906437')
    expected=json.loads(refs)['boards'][sn]
    need(sha(image)==expected['signed'] and expected['ELF']==sha(elf),'signed reference')
    need(sha(image.ljust(0x1b6000,b'\xff'))==expected['ap1'],'full prior')
    need(read(A/'relay-pairs-post-guard-ap1-20261228'/sn/'application.bin',expected['ap1'])==image.ljust(0x1b6000,b'\xff'),'post-guard readback')
    return d,m,file,elf,image

def requested(sn):
    strict=json.loads(sealed(DUE,TRACE,f'board/exit/{sn}/snapshot.json'))
    need(strict['serial']==sn and strict['quiet'] and strict['resumed'] and strict['image_witness'],'DUE exit')
    names={}
    def put(name,expr,check='zero',size=None):
        need(name not in names and re.fullmatch('[a-z0-9_]+',name),name)
        need(re.fullmatch(r"(?:'[a-z0-9_]+\.c'::)?[a-z0-9_.\[\]]+",expr),expr)
        names[name]=dict(expr=expr,check=check,size=size)
    def fields(unit,prefix,items,check='zero'):
        for k in items.split():
            tag=prefix+'_'+re.sub(r'[^a-z0-9]+','_',k).strip('_')
            put(tag,"'"+unit+".c'::"+k,check)
    # Re-evaluate selected original quiet predicates and both sources. Never dump a parent object.
    for tag in ('tx_active tx_preparing tx_reserved_pd tx_reserved_buf rx_link0 rx_link1 rx_used rx_borrowed '
                'channel_ready channel_closing channel_working channel_tx_open periodic_initialized '
                'retired_used retired_dropped source_owner_active source_owner_busy source_owner_result '
                'source_slot_borrows source_account_pending source_relay_lease source_relay_running '
                'source_relay_accounted host_timer_active host_timer_armed host_timer_fault source_timer_active '
                'source_timer_armed source_timer_fault').split():
        put(tag,strict['expressions'][tag])
    fields('audio_control','app','mailbox.found')
    fields('audio_control','app','mailbox.seek_stopped','stop')
    fields('audio_control','app','bound attempt_acquired fault_control_retired','history')
    fields('audio_pcm_endpoint','app','completed_cycles','history')
    put('boot_hz',"'ws63_boot_gate.c'::gate.clock_hz",'history')
    put('boot_count',"'ws63_boot_gate.c'::gate.clock_count",'one')
    put('boot_ready',"'ws63_boot_gate.c'::gate.ready",'one')
    fields('ws63_native_work','task','work.have_tid','one')
    fields('ws63_native_work','task','work.host_tid','host')
    fields('ws63_native_work','task','work.pending work.callback_active work.producing')
    fields('ws63_native_ssap','ssap','polling tm_context_fault')
    fields('ws63_native_ssap','ssap','stats.prebind_queued stats.prebind_delivered stats.prebind_discarded','history')
    for i in range(2):
        route=f'bindings[{i}].'
        fields('ws63_native_ssap','ssap',' '.join(route+k for k in
               ('used','deferred','count','native_pending','link','core.active','core.polling','core.pending','ingress_error')))
        fields('ws63_native_ssap','ssap',route+'watching','watch')
        fields('ws63_native_ssap','ssap',' '.join(route+k for k in ('watch_closing','watch_lcid_known','watch_generation','detach_requested')),'history')
        fields('ws63_native_ssap','ssap',route+'task','worker_or_zero')
        fields('ws63_native_llcp','llcp',f'links[{i}].active')
        fields('ws63_native_iob_config','iob',f'schedule_leases[{i}].held')
        # These are public *IOB* ownership bits, never parent cryptographic storage.
        fields('ws63_native_iob_config','iob',f'slots[{i}].used slots[{i}].installed slots[{i}].crypto_owned')
    fields('ws63_native_llcp','llcp','polling')
    fields('ws63_native_iob_config','iob','pending')
    fields('audio_service_properties','props','properties.active properties.polling properties.count properties.reading connections.count properties.connected')
    fields('audio_service_properties','props','properties.generation properties.bound','history')
    fields('audio_service_session','svc','channel.busy channel.native.polling channel.rx.busy channel.bound '
           'channel.native.owned channel.rx_epoch_active channel.rx.stats.used '
           'owner.active owner.dispatching owner.queued owner.inflight owner.associated owner.streaming')
    fields('audio_service_session','svc','channel.open_control_held channel.rx_drain_held '
           'channel.tx_sdus.entry[0].state channel.tx_sdus.entry[1].state')
    fields('audio_service_session','svc','channel.native.build.retained channel.native.native_retired channel.generation owner.generation','history')
    fields('audio_service_session','svc','channel.task','worker_or_zero')
    fields('ws63_native_tx','tx','path.stats.queued path.stats.inflight path.stats.completed path.drain_held')
    for i in range(2):
        fields('ws63_native_tx','tx',f'path.slots[{i}].node path.slots[{i}].buffer path.slots[{i}].state')
    fields('ws63_native_connection','conn','registered','seven')
    for kind in ('stats','service_stats','security_stats','parameter_stats'):
        fields('ws63_native_connection','conn',kind+'.pending '+kind+'.faults')
    fields('ws63_native_connection','conn','stats.producer_tid','worker_or_zero')
    fields('ws63_native_hci_owner','hci','stats.pending stats.faults clear_level')
    fields('ws63_native_hci_owner','hci','stats.owner_tid','worker_or_zero')
    fields('ws63_native_hci_timer','tm','timer_stats.pending timer_stats.failures')
    fields('ws63_native_hci_timer','tm','timer_stats.owner_tid','worker_or_zero')
    fields('ws63_native_hci_rx','rx','context_fault stats.pending parameter_queue_stats.pending')
    fields('ws63_native_hci_rx','rx','stats.consumer_tid parameter_queue_stats.consumer_tid','worker_or_zero')
    fields('ws63_native_hci_rx','rx','closing','array_zero8')
    fields('ws63_native_hci_rx','rx','epochs','no_exhaustion32')
    for i in range(20):fields('ws63_native_hci_rx','rx',f'packets[{i}].used')
    return names,strict

def dwarf(sn):
    d,m,file,elf,image=signature(sn)
    symbols=file('symbols.txt').decode()
    need(b'#define WS63_TX_CREDITS 2u' in file('source/platform/ws63_native_tx.h'),'TX credits')
    fields,strict=requested(sn)
    args=['/usr/bin/gdb','-nx','-nh','-batch','-quiet','-iex','set auto-load off','-iex','set debuginfod enabled off',
          '-iex','set may-call-functions off','-se',str(d/'ws63-audio.elf')]
    for k,row in fields.items():
        expr=row['expr']
        args+=['-ex',f'printf "{k} %u %u\\n",(unsigned)&{expr},(unsigned)sizeof({expr})']
    r=subprocess.run(args,text=True,capture_output=True)
    found={k:(int(p),int(n)) for k,p,n in re.findall(r'^(\w+) (\d+) (\d+)$',r.stdout,re.M)}
    if set(found)!=set(fields) or r.returncode or r.stderr:
        print('missing',sorted(set(fields)-set(found)),r.stderr[:450],file=sys.stderr)
        raise ValueError('DWARF')
    index=defaultdict(list)
    for lo,size,key in re.findall(r'(?m)^([0-9a-f]+) ([0-9a-f]+) [bBdD] (\w+)$',symbols):
        index[key].append((int(lo,16),int(size,16)))
    for k,(p,n) in found.items():
        row=fields[k]; expr=row['expr']
        parent=re.split('[.\\[]',expr.split('::')[-1])[0]
        candidates=index[parent]
        match=[(lo,size) for lo,size in candidates if lo<=p and p+n<=lo+size]
        need(len(match)==1,(k,expr,hex(p),n,candidates))
        if k in strict['layout']:
            need(strict['values'][k]==0,(k,'prior'))
            need(strict['layout'][k]=={'address':p,'size':n},(k,'historic'))
        need(n in (1,2,4) or (k,n) in (('rx_closing',32),('rx_epochs',128)),(k,p,n))
        row.update(address=p,size=n,object=parent,extent=match[0])
    # These list headers and callback slots are present by name in archived linked.asm and symbols.txt.
    def block(k, parent, lo, length, offset, size, check):
        need(index[parent]==[(lo,length)] and 0<=offset and offset+size<=length,parent)
        fields[k]=dict(expr=parent+'+'+str(offset),check=check,size=size,address=lo+offset,object=parent,extent=(lo,length))
    block('scan_active','g_btsrv_sle_discovery_scan_manager',0xa58380,36,32,1,'zero')
    block('scan_callback','g_btsrv_sle_dd_cbks',0xa58358,40,28,4,'stop_callback')
    block('result_callback','g_btsrv_sle_dd_cbks',0xa58358,40,32,4,'result_callback')
    block('sle_enabled','g_sle_enable',0xa583b1,1,0,1,'two')
    block('tl_empty','g_ssap_tl_list',0xa58300,8,0,8,'empty_pair')
    block('conn_empty','g_sle_conn_list',0xa58350,8,0,8,'empty_pair')
    block('cs_registered','g_cs_module_list',0xa58154,8,0,8,'nonempty_pair')
    need(re.search('^002549e2 00000020 t seek_stopped$',symbols,re.M) and
         re.search('^00255366 0000006e t found$',symbols,re.M),'callbacks')
    need(fields['app_mailbox_seek_stopped']['address']==0xa16128 and fields['app_mailbox_seek_stopped']['size']==4,'stop')
    need([fields[k]['address'] for k in ('boot_hz','boot_count','boot_ready')]==
         [0xa2b164,0xa2b16c,0xa2b178], 'calibrated counter fields')
    occupied=set()
    for key,r in fields.items():
        chunk=set(range(r['address'],r['address']+r['size']))
        need(not occupied.intersection(chunk) and 0xa00000<=min(chunk)<=max(chunk)<0xa60000,(key,'range'))
        occupied.update(chunk)
        need(r['address']%min(r['size'],4)==0,(key,'alignment'))
    return fields

def provenance(sn):
    d,m,file,elf,image=signature(sn)
    symbols=file('symbols.txt').decode()
    asm=file('linked.asm').decode()
    ph=struct.unpack_from('<I',elf,28)[0]
    stride,count=struct.unpack_from('<HH',elf,42)
    segs=[struct.unpack_from('<8I',elf,ph+j*stride) for j in range(count)]
    checks={
        'app_main': ('<uapi_systick_get_count>', '<uapi_tcxo_get_us>', '<__wrap___divdf3>',
                     '<systick_clock_set>', 'mv a0,s0', '<ws63_audio_boot_clock_ready>'),
        'ws63_audio_boot_clock_ready': ('mv s1,a0','0xa2b140','lw a5,44(s0)',
                                        'sw a5,44(s0)','sw s1,36(s0)'),
        'ws63_native_ssap_watch_quiescent': ('0xa39690','0xa39724','<watched_peer>','<task>','li a0,1','<cs_find_tl_by_addr>'),
        'ssaps_init': ('li a5,1','sb a5,12(sp)','l.li a5,0xa58300','sw a5,24(sp)','addi a0,sp,12','<cs_module_reg>'),
        'cs_module_reg': ('li a0,20','<_list_node_new>','li a3,20','<memcpy_s>','0xa58154','<list_add_tail>'),
        'cs_module_get': ('0xa58154','lw a5,0(a5)','lbu a4,0(a5)','beq a4,a0,'),
        'cs_protocol_tl_get': ('<cs_module_get>','lw a0,12(a0)'),
        'cs_find_tl_by_addr': ('<cs_protocol_tl_get>','lw s0,0(a0)','beqz s0,'),
        'gle_ssap_delete_tl_link_by_addr': ('0xa58300','lw s0,0(s2)','<list_remove_at>'),
        'get_conn_node_list': ('0xa58350','lw a0,0(a5)'),
        'list_add_tail': ('lw a5,4(a0)','sw a1,0(a0)','sw a1,4(a0)')}
    proofs={}
    for name,patterns in checks.items():
        (addr,length),=re.findall(rf'^([0-9a-f]+) ([0-9a-f]+) [tT] {name}$',symbols,re.M)
        pc,n=int(addr,16),int(length,16)
        seg,=[s for s in segs if s[0]==1 and s[2]<=pc and pc+n<=s[2]+s[4]]
        start=seg[1]+pc-seg[2]; off=seg[3]+pc-seg[2]-0x230000
        raw=elf[start:start+n]
        need(off>=0 and len(raw)==n and raw==image[off:off+n],(name,'signed'))
        block=asm.split(addr+' <'+name+'>:\n',1)[1].split('\n\n',1)[0]
        anchors=[]
        used=0
        for addrhex,op,text in re.findall(r'^\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.*)',block,re.M):
            if used==n:break
            data=bytes.fromhex(op)[::-1]
            need(pc+used==int(addrhex,16) and raw[used:used+len(data)]==data,name)
            ins=' '.join(text.split())
            if len(anchors)<len(patterns) and patterns[len(anchors)] in ins:
                anchors.append({'pc':'0x'+addrhex,'instruction':ins})
            used+=len(data)
        need(used==n and len(anchors)==len(patterns),(name,used,n,anchors))
        proofs[name]=dict(pc=hex(pc),length=n,sha256=sha(raw),anchors=anchors)
    return dict(elf=sha(elf),signed=sha(image),application=sha(image.ljust(0x1b6000,b'\xff')),
                manifest=MANIFEST[(G,T).index(sn)],proofs=proofs)

if __name__=='__main__':
    records={sn:dwarf(sn) for sn in (G,T)}
    need(records[G]==records[T],'different boards')
    print(json.dumps(dict(provenance={sn:provenance(sn) for sn in (G,T)},fields=records[G]),indent=2))
