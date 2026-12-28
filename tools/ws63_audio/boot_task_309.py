"""Offline WS63 node 2 boot/TaskCB evidence. No target transport or acquisition API.

Caller binds the exact signed readback and reset interval, and supplies 88 words
from ONE coherent point. Equal header reads alone do not prove coherence.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import subprocess

from boot_task_roster import BACKGROUND, BT, STRIDE, roster
from compiled_evidence import Functions
from irq_queue_evidence import registration_slot
from periodic_native_snapshot import GDB
from stack_audit import READELF
from startup import isolated_host_binding, linked_boot_tasks

COUNT = 28
OFFSETS = (4, 20, 24)
BACKGROUND_ALL = BACKGROUND | {'wifi_host_task'}
WORKERS = BT | BACKGROUND_ALL | {'schedule_loop','audio_task','bt_acore_task_main'}


@dataclass(frozen=True)
class Profile:
    evidence: dict
    symbols: dict


def _need(ok,reason):
    if not ok:
        raise ValueError(reason)


def _entry(nm,name,types):
    match = re.findall(r'^([0-9a-f]+) ([0-9a-f]+) ['+types+'] '+re.escape(name)+r'$',nm,re.M)
    _need(len(match)==1 and int(match[0][1],16)>0,'expected one sized object: '+name)
    return tuple(int(v,16) for v in match[0])


def _gdb_layout(elf):
    queries = ['sizeof(*g_osTaskCBArray)', *['(unsigned)&((LosTaskCB*)0)->'+name
        for name in ('taskStatus','priority','taskId','taskEntry')], '(unsigned)&g_taskCBArray',
        '(unsigned)&g_osTaskCBArray','(unsigned)&g_taskMaxNum']
    # Local DWARF types and symbol addresses only. No init, target or auto-load.
    gdb = [str(GDB),'-nx','-nh','-batch','-iex','set auto-load off', '-ex','file '+str(elf)]
    result = subprocess.check_output(gdb+[x for q in queries for x in ('-ex','p/x '+q)],
        env={**os.environ,'DEBUGINFOD_URLS':''},text=True,stderr=subprocess.STDOUT)
    return [int(v,0) for v in re.findall(r'^\$\d+ = (0x[0-9a-f]+|\d+)$',result,re.M)]


def linked(build):
    """Recompute both sides' boot tables from their own 309 media ELF."""
    build = Path(build).resolve()
    raw = (build/'manifest.json').read_bytes()
    manifest = json.loads(raw)
    version = manifest.get('sle_only_boot_version',0)
    _need(type(version) is int and version in (0,2) and
          type(manifest['control_node']) is int and manifest['control_node']==2 and
          all(manifest[k] is True for k in ('query_native_open','query_peer_control','query_media')),
          'expected a node-2 media build with normal or v2 isolated startup')

    def checked(name):
        spec=manifest['files'][name]
        data=(build/name).read_bytes()
        _need(len(data)==spec['size'] and sha256(data).hexdigest()==spec['sha256'],'build file identity: '+name)
        return data

    image=checked('ws63-audio.elf')
    signed=checked('ws63-audio-sign.bin')
    elf=build/'ws63-audio.elf'
    nm=checked('symbols.txt').decode()
    _need(nm==subprocess.check_output([GDB.with_name('riscv32-linux-musl-nm'),'-S',elf],text=True),
          'symbol table differs from ELF')
    assembly=checked('linked.asm').decode()
    section_text=subprocess.check_output([READELF,'-SW',elf],text=True)
    boot=linked_boot_tasks(image,section_text,assembly,nm,sle_only=version==2)
    if version==2 or 'boot-tasks-link-audit.json' in manifest['files']:
        _need(json.loads(checked('boot-tasks-link-audit.json'))==boot,'stored boot audit differs')
    else:
        _need(not (build/'boot-tasks-link-audit.json').exists(),'unbound boot audit')
    base,size=_entry(nm,'g_taskCBArray','bB')
    holder,hs=_entry(nm,'g_osTaskCBArray','bB')
    limit,ls=_entry(nm,'g_taskMaxNum','bB')
    _need((size,hs,ls)==((COUNT+1)*STRIDE,4,4) and holder!=limit and
          all(0xa00000<=address<address+length<=0xa80000 and address%4==0
              for address,length in ((base,size),(holder,hs),(limit,ls))) and
          all(not base<=addr<base+size for addr in (holder,limit)),'unexpected TaskCB objects')
    _need(_gdb_layout(elf)==[STRIDE,4,6,20,24,base,holder,limit],'unexpected TaskCB DWARF ABI')
    func=Functions(assembly,nm)
    slot=registration_slot(func.code('dts_osal_gle_isr'),nm)
    irq=dict(stub=_entry(nm,'dts_osal_gle_isr','Tt')[0],slot=slot,
             dispatcher=_entry(nm,'gle_isr','Tt')[0],runtime_verified=False)
    entries={name:_entry(nm,name,'tTwW')[0] for name in sorted(WORKERS)}
    _need(len(set(entries.values()))==len(entries),'aliased worker entries')
    names={}
    for line in nm.splitlines():
        p=line.split()
        if len(p)==4 and p[2] in ('T','t','W','w') and int(p[1],16)>0:
            names.setdefault(int(p[0],16),[]).append(p[3])
    evidence=dict(boot_version=version,manifest_sha256=sha256(raw).hexdigest(),
        signed_sha256=sha256(signed).hexdigest(),elf_sha256=sha256(image).hexdigest(),
        linked_boot=boot,entries=entries,irq=irq,base=base,task_array=holder,task_count=limit)
    return Profile(evidence,names)


def layout(profile):
    """The 88 distinct observations include the same two globals at both ends."""
    p=profile.evidence
    header=[p['task_array'],p['task_count']]
    rows=[p['base']+STRIDE*i+off for i in range(COUNT) for off in OFFSETS]
    return dict(task_array=header[0],task_count=header[1],base=p['base'],count=COUNT,
                stride=STRIDE,offsets=list(OFFSETS),addresses=header+rows+header)


def review(profile,uart,words):
    """One post-reset UART slice and an ordered 352-byte public TaskCB projection."""
    if type(words) is bytes:
        _need(len(words)==352,'expected exactly 352 bytes')
        words=struct.unpack('<88I',words)
    _need(type(words) in (tuple,list) and len(words)==88 and
          all(type(w) is int and 0<=w<=0xffffffff for w in words),'expected exactly 88 uint32 words')
    _need(type(uart) is bytes,'selected UART bytes required')
    p=profile.evidence
    _need(tuple(words[:2])==tuple(words[-2:])==(p['base'],COUNT),'TaskCB header drift or foreign layout')
    # A local indexing buffer for roster(), never represent it as a full SRAM dump.
    rows=bytearray(COUNT*STRIDE)
    for i in range(COUNT):
        meta,tid,entry=words[2+3*i:5+3*i]
        state=meta & 0xffff
        _need(0<state<256 and (state==1 or not state&1),'unknown or mixed unused task state')
        struct.pack_into('<I',rows,i*STRIDE+4,meta)
        struct.pack_into('<II',rows,i*STRIDE+20,tid,entry)
    live=roster(bytes(rows),COUNT,profile.symbols)
    by_entry={k:[r['tid'] for r in live if r['entry']==v] for k,v in p['entries'].items()}
    unresolved=[r['tid'] for r in live if len(r['symbols'])!=1]
    binding=isolated_host_binding(uart,2)
    host=[r for r in live if r['entry']==p['entries']['schedule_loop']]
    known=bool(live) and not unresolved
    seen=sorted(name for name in BACKGROUND_ALL if by_entry[name])
    checks=dict(all_live_entries_known=known,
        common_bt_once=all(len(by_entry[name])==1 for name in BT),
        application_worker_once=len(by_entry['audio_task'])==1,
        host_entry_once=len(host)==1 and host[0]['symbols']==['schedule_loop'],
        host_priority_11=len(host)==1 and host[0]['priority']==11,
        uart_node2_role_t=binding is not None and binding['role']==1,
        uart_host_entry_matches=binding is not None and len(host)==1 and host[0]['tid']==binding['tid'],
        background_snapshot=(not seen if p['boot_version']==2 else
                             all(len(by_entry[name])==1 for name in BACKGROUND)))
    return dict(profile=p,live=live,by_entry=by_entry,unknown_or_aliased_tids=unresolved,
                background_workers=seen,host_binding=binding,checks=checks,
                snapshot_matches=all(checks.values()),words_sha256=sha256(struct.pack('<88I',*words)).hexdigest(),
                full_acceptance=False,
                scope='One selected TaskCB point plus UART Host binding. No proof of absence earlier, '
                      'coherence, installed identity, live IRQ, media results or RF activity.')


def pair_table(a,b):
    """Compare the seven common boot rows by entry symbol, preserving relocation."""
    def rows(p):
        return [(v['name'],v['symbol'],v['priority'],v['stack']) for v in p['linked_boot']['tasks']]
    x,y=a.evidence,b.evidence
    _need((x['boot_version'],y['boot_version'])==(0,2),'ordered normal A and isolated v2 B required')
    checks=dict(shared_tasks=rows(x)[:7]==rows(y) and len(rows(y))==7,
        removed_only_expected=[v[1] for v in rows(x)[7:]]==
            ['wifi_host_task','radar_driver_task','radar_feature_task'],
        shared_initialization=all(p['linked_boot']['checks'][name] is True for p in (x,y)
                                  for name in ('init_dev_addr','cmu_xo_trim_init')),
        retained_roots=y['linked_boot']['checks'].get('background_link_roots') is True,
        unchanged_irq_entry_and_slot=all(x['irq'][k]==y['irq'][k] for k in ('stub','slot')))
    return dict(checks=checks,table_matches=all(checks.values()),
                entry_addresses={name:[x['entries'][name],y['entries'][name]] for name in sorted(WORKERS)},
                irq=[x['irq'],y['irq']],full_acceptance=False,
                scope='Static startup and IRQ stub/slot comparison only. Build and runtime identities are separate.')
