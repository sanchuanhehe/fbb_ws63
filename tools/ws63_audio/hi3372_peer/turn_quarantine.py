"""Offline eligibility evidence only for TURN/WDT 309. No device or authorization API."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

ROOT=Path.cwd()
ART=ROOT/'artifacts/ws63-audio'
PEER=ROOT/'tools/ws63_audio/hi3372_peer'
TRIAL=ART/'hi3372-turn-20261228'
RESULT=ART/'hi3372-turn-result-20261228'
INIT=ART/'hi3372-turn-init-309-20261228'
BUILD=ART/'build-fangge-media-309-turn-20261228'
FLASH='6be38e34cbadb0a47924524791ff1a7c773a88adb1b8b81d8a3215a70ce6be33'
GUARD='58e9dce6acdcabb759fc66b079306c60a89388c53f163f690e313331a0f2b328'
def need(b,s):
    if not b: raise ValueError(s)
def sha(b):
    return sha256(b).hexdigest()
def raw(f,digest):
    need(f.resolve()==f and f.is_file(),str(f))
    b=f.read_bytes()
    need(sha(b)==digest,f.name)
    return b
def fields(item,**expected):
    for k,v in expected.items():need(type(item.get(k))==type(v) and item[k]==v,k)
raw(PEER/'turn_idle.py','7c1f47b2f9f047fc3fef80ebcd27f041d69d021ef8177c89e8f5620d4ffe3977')
raw(PEER/'deploy_309.py','895291af8591d495eec6a949b2894aa83ebdefd34b98565f8a4ce26a93b1bb6e')
sys.path.insert(0,str(PEER))
import turn_idle as old
import deploy_309 as boot
need(old.OUT==INIT and old.SELF==PEER/'turn_idle.py' and Path(boot.__file__)==PEER/'deploy_309.py','wrong code')
W=old.W
D=old.D

def older():
    """Bind selected retained public results only; this is not a replacement decoder."""
    index=raw(RESULT/'SHA256SUMS','828a01dce83c115b6e01f4499faafa2a0b387efcece50e733f914894e691d8a5')
    def record(k):
        digest,=re.findall(r'^([a-f0-9]{64})  \./'+re.escape(k)+'$',index.decode(),re.M)
        return json.loads(raw(RESULT/k,digest))
    g=record('g-proof.json')
    a=record('bound/ledger.json')
    ins=json.loads(raw(TRIAL/'installed.json','c7f8ae2ba5022af3c2ede9e6afb04712c32d2cef45cb33852044b6389fb4d9c0'))
    fields(ins,serial='23121309',trial=TRIAL.name,expected_readback=FLASH,guard_sha256=GUARD,
           application_scope=[0x230000,0x3ca000],read_scope=[0x230000,0x3cb000],complete_readback=True)
    for x in (a,g):fields(x,failed_window=True,media_pass=False,normal_release=False,reusable=False)
    fields(g,g_parent_down=True,objects=50,receipt=sha((TRIAL/'observed-3372/result.json').read_bytes()))
    fields(a,trial=TRIAL.name,t_channel_retired=True,plan_sha256=sha((TRIAL/'plan.json').read_bytes()))
    fields(a['g_resources'],credit_16=True,down_matches_baseline=True,host_paths_removed=True,release_reply=True,retired=True)
    fields(a['g_credit'],accepted=600,applied=600,returns=600,balanced=True,global_credit_restored=True)
    fields(a['t_credit'],valid=1,submitted=600,programmed=600,collected=600,returned=600,queued=0,inflight=0,free=2)
    u=raw(TRIAL/'observe/23121309.uart.bin',g['trace']['t_full_sha256'])
    fields(g['trace'],boots=2,prefix_len=186074,prefix_sha256=a['t_prefix'])
    fields(a,t_sha256=sha(u))
    need(sha(u[:186074])==a['t_prefix'] and u.count(b'APP|Reboot core:2 cause 0x2008boot.')==1,'prefix')
    ref=raw(TRIAL/'boot309/23121309.uart.bin',ins['boot']['uart_sha256'])
    need(boot.boot_status(ref)==ins['boot'],'installation boot')
    tail=u[u.rindex(b'[AUDIOPCM] BOOT '):]
    try:boot.boot_status(tail)
    except ValueError as e:need(str(e)=='stop/remove/timeout','unexpected original failure')
    else:raise ValueError('second boot is not an installation receipt')
    return dict(first_boot_channel_retired=True,first_t_credit=a['t_credit']['free'],first_g_credit=16,
                g_down=True,first_t_returned=600,first_g_member_returns=600,
                first_missing=a['omitted_fields'],original_install_boot=True,
                after_wdt_boot_status=False,after_wdt_abort='stop/remove/timeout',new_boot_uart_last_adv_event=3)

def progress(r,q):
    """Strict, supplementary identity on the frozen failure; never accept a new sample."""
    fields(r,**old.FLAGS,disposition='needs_review',unresolved=['Host publication/retirement'],
           observations=2,serial='23121309',watch_retired=False,watch_held_observed=True,
           watch_bits=[[1,0,1],[1,0,1]],controller_tables_empty=True)
    need(len(r['points'])==2 and len(q)==260,'scope')
    eq=[k for k,v in q.items() if v['condition'] not in ('ordered','progress','watch_class')]
    need(len(eq)==245,'boolean coverage')
    a,b=r['points']
    def view(p):
        need(p.keys()==q.keys() and all(p[k] is True for k in eq),'unconfirmed state')
        need(all(type(v)==int for k,v in p.items() if k not in eq),'non-integral')
        need(tuple(p[k] for k in old.WATCH)==(1,0,1),'retained watch')
        pub,post,done,cancel=(p[W+x] for x in ('publication','stats.posted','stats.executed','stats.cancelled'))
        need(0<done<=post==pub<0xffffffff and cancel==0,'serial')
        return dict(publication=pub,posted=post,executed=done,cancelled=cancel,
                    delta=post-done,owner_last_us=p[D+'last_us'])
    p0,p1=view(a),view(b)
    need(p0['delta']==1 and p1['delta']==0 and p1['executed']>p0['posted'],'no subsequent return')
    need(old.assess(q,[a,b])['unresolved']==['Host publication/retirement'],'additional discrepancy')
    need(all(a[k]==b[k] for k in a if k not in old.DYNAMIC),'changed static state')
    for k in old.DYNAMIC:need(b[k]>a[k],'missing progress')
    need(p1['executed']-p0['executed']==p1['posted']-p0['posted']+1,'count conservation')
    return dict(points=[p0,p1],field_count=len(q),true_comparisons_per_point=len(eq),
                equalities_by_group=dict(Counter(q[k]['group'] for k in eq)),
                subsequent_publications=p1['posted']-p0['posted'],subsequent_completions=p1['executed']-p0['executed'],
                elapsed_owner_last_us=p1['owner_last_us']-p0['owner_last_us'],
                p0_publication_crossed_at_p1=True,
                p0_callback_inflight_unknown=True,queue_empty_now_unknown=True)

# Cross-check the actual XIP bytes against this build's ELF, linked.asm, signed
# image and original whole AP1 app read. No RAM dump or indirect ring dereference.
ANCHORS={
 'audio_task':{'25eb7c':'a0,0x25482c','25eb82':'<ws63_native_work_configure>',
               '25ebac':'<ws63_native_work_kick>','25ebb0':'<ws63_native_work_wait>',
               '25ebb6':'beqz a0,25ebac','25ebb8':'beqi a0,-8,25ebac','25ebc4':'<ws63_native_work_stop>'},
 'ws63_native_work_configure':{'293d30':'s0,0xa33bf4','293d4c':'sw s2,0(s0)'},
 'ws63_native_work_kick':{'293d80':'a5,0xa33bf4','293d9e':'lw a4,24(a5)','293da0':'beqz a4,293dae',
        '293db0':'beqi a3,-1','293db6':'bnei s1,-1','293dcc':'sw s1,48(a5)',
        '293dce':'sw s2,24(a5)','293dd4':'sw a3,52(a5)','293ddc':'a2,0x293bbe',
        '293de2':'a1,0x293af6','293dea':'<__wrap_fsm_event_func_external>'},
 'execute':{'293afc':'s0,0xa33bf4','293b06':'lw a5,48(s0)','293b0c':'bne s1,a5',
            '293b10':'lw a5,24(s0)','293b24':'sw a5,68(s0)','293b5c':'sw a5,60(s0)',
            '293b70':'li s1,0','293b7e':'jalr s2','293b80':'<__wrap_osal_irq_lock>',
            '293b86':'sw s1,24(s0)','293b8a':'addi a5,a5,1','293b8c':'sw a5,56(s0)'},
 'cancel':{'293bcc':'lw a4,48(a5)','293bd4':'lw a4,24(a5)','293be6':'sw a4,60(a5)'},
 'ws63_native_work_wait':{'293cd4':'<LOS_EventRead>'},
 'ws63_audio_control_poll':{'2549c2':'s1,0xa14688','2549e2':'lhu s6,48(s1)',
        '254ad4':'<device_server_unused_watch_ready>','254ada':'254c14','254c14':'mv a0,s6',
        '254c16':'<retire_prehost_control>'},
 'retire_prehost_control':{'2541c2':'mv s3,a0','254212':'mv a0,s3',
        '25421a':'<audio_service_properties_retire_unbound>','254276':'bnez a0','254278':'<retire_pcm_watch>'},
 'audio_service_properties_retire_unbound':{'26df8e':'<retire_never_connected>'},
 'retire_never_connected':{'26da72':'lui a5,0x10','26da74':'addi a5,a5,-1','26da78':'li s1,-7','26da7a':'bne a0,a5'},
 'retire_pcm_watch':{'253fba':'<ws63_native_ssap_watch_retire>'},
 'ws63_native_ssap_watch_quiescent':{'29096e':'<watched_peer>','290982':'<task>',
         '290986':'lbu a5,-1666(s0)','29098c':'lbu a5,-604(s0)','290994':'li a0,1','290996':'<cs_find_tl_by_addr>'},
 'ws63_native_ssap_watch_retire':{'2909a6':'<ws63_native_ssap_watch_quiescent>',
        '2909b6':'sb zero,-602(a0)','2909ba':'sw zero,-1676(a0)'},
 'watched_ingress':{'2902c2':'<watched_peer>','2902c8':'<task>','2902e8':'lbu a5,-601(a4)',
        '2902f4':'sw s0,-1676(a4)','2902f8':'sh s3,-1668(a4)'},
 'ssaps_init':{'3847d2':'li a5,1','3847d4':'sb a5,12(sp)','3847e8':'a5,0xa54e70',
        '3847ee':'sw a5,24(sp)','3847f0':'addi a0,sp,12','3847fa':'<cs_module_reg>'},
 'cs_module_reg':{'379d9a':'li a3,20','379da0':'<memcpy_s>','379da6':'a0,0xa54cc4'},
 'cs_module_get':{'379db4':'a5,0xa54cc4','379dc4':'beq a4,a0'},
 'cs_protocol_tl_get':{'379dfa':'<cs_module_get>','379dfe':'lw a0,12(a0)'},
 'cs_find_tl_by_addr':{'37a3d0':'<cs_protocol_tl_get>','37a3da':'lw s0,0(a0)'},
 'gle_device_link_get_by_rmt_addr':{'37d88e':'a5,0xa54dc4','37d894':'lw s0,0(a5)'},
}

def linked(q):
    elf=raw(BUILD/'ws63-audio.elf','9b362010d67b06ad87e37f0adc359a5f45f3baa20b0568432552cd3fa8d84ec8')
    app=raw(BUILD/'ws63-audio-sign.bin','2cce4e8707a1b44b91ccf87239e4fee27c6a6e96b36df0eb7ec935f2f8b68961')
    ap=raw(TRIAL/'readback309/application.bin',FLASH)
    need(len(ap)==0x19b000 and ap[:0x19a000]==app.ljust(0x19a000,b'\xff') and sha(ap[-4096:])==GUARD,'guard')
    asm=raw(BUILD/'linked.asm','12e3498ef2cee099f47ac46c1b15152ab07bcbadc22c2cca3f1c6a865bda44b1').decode(errors='replace')
    sym=raw(BUILD/'symbols.txt','e782218d8017e39dcae1ba538eee19b6ec83657ca20a5d6550909262d4ccdc5f').decode()
    hdr,=struct.unpack_from('<I',elf,28)
    step,n=struct.unpack_from('<HH',elf,42)
    segments=[struct.unpack_from('<8I',elf,hdr+i*step) for i in range(n)]
    out={}
    for fn,tests in ANCHORS.items():
        (pc,size),=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [tT] '+fn+'$',sym,re.M)
        block=asm.split(f'{pc} <{fn}>:\n',1)[1].split('\n\n',1)[0]
        pc,size=int(pc,16),int(size,16)
        seg,=[s for s in segments if s[0]==1 and s[2]<=pc<=pc+size<=s[2]+s[4]]
        pos=seg[1]+pc-seg[2]
        offset=seg[3]+pc-seg[2]-0x230000
        body=elf[pos:pos+size]
        need(offset>=0 and len(body)==size and body==ap[offset:offset+size]==app[offset:offset+size],fn)
        used=0
        lines={}
        for addr,op,ins in re.findall(r'^\s*([a-f0-9]+):\t([a-f0-9 ]+)\t(.*)',block,re.M):
            if used==size:break
            b=bytes.fromhex(op)[::-1]
            need(pc+used==int(addr,16) and b==body[used:used+len(b)],fn+' '+addr)
            lines[addr]=' '.join(ins.split());used+=len(b)
        need(used==size,fn+' size')
        for pos,operand in tests.items():need(operand in lines[pos],fn+' '+pos)
        out[fn]=dict(size=used,sha256=sha(body),instructions=len(lines),address=hex(pc))
    for name,address in (('audio_control.mailbox.conn_id',0xa14688+48),
                         ('sdk.g_ssap_tl_list_head_null',0xa54e70),('sdk.gle_link_managet_list_head_null',0xa54dc4)):
        fields(q[name],address=address,condition=0)
    for name,offset in zip(['pending','publication','stats.posted','stats.executed','stats.cancelled','stats.context_errors'],
                            [24,48,52,56,60,68]):fields(q[W+name],address=0xa33bf4+offset,size=4)
    cfg=(INIT/'readback.cfg').read_text()
    matches=[cfg.index(f'ti_read {addr} 32 {count}') for addr,count in
           [('0xa33c0c',1),('0xa33c38',1),('0xa33c24',4)]]
    need(sorted(matches)==matches,'split reads')
    return dict(count=len(out),total_bytes=sum(v['size'] for v in out.values()),spans=out)

def review():
    original=json.loads(raw(INIT/'result.json','f0f67f49d24edeb8f84725c221d9fb3aadfd312f3e846b623786de5c6cb246df'))
    actual=old.check()
    need(actual==original,'original guard')
    layout=json.loads(raw(INIT/'layout.json',old.LAYOUT))
    return dict(original_disposition=original['disposition'],original_unresolved=original['unresolved'],
                prior=older(),watch_registered=True,watch_retired=False,
                progress=progress(original,layout),linked=linked(layout),
                static_scope='Historical evidence only. One retained watch and a live Host loop. No new device state.',
                offline_assessment='eligible_for_separate_fault_isolation_review_only',
                outstanding=['exclusive fresh ownership and G silence','no newer activity or changes since the observations',
                    'two matching full preimages and rollback record','frozen candidate, permitted extent and guard',
                    'new isolated boot receipt including real prebind retirement before any media'],
                **old.FLAGS)
if __name__=='__main__':
    need(len(sys.argv)==1,'no arguments')
    print(json.dumps(review(),sort_keys=True,indent=2,ensure_ascii=False))
