"""Bounded idle-slot scan selection, not a timing or PCM quality verdict."""
from secure_pcm_evidence import _row


def observation(data,revision):
    if type(revision) is not int or revision not in (0,1):raise ValueError('typed core scan revision0/1 required')
    count=data.count(b'[AUDIOPCM] CORE_SCAN ')
    if not revision:return dict(version=0,observation_pass=count==0,full_acceptance=False)
    r=_row(data,'CORE_SCAN','version quantum tx_slots rx_slots irq','PCM')
    valid=bool(r and count==1 and set(r)==set('version quantum tx_slots rx_slots irq scope'.split()) and
        (r['version'],r['quantum'],r['tx_slots'],r['rx_slots'],r['irq'])==(1,4,8,12,0) and r['scope']=='bounded-slot-state-only')
    return dict(version=1,record=r,observation_pass=valid,
        scope='boot selection marker only; no proof of critical-section duration, quality or hardware provenance',full_acceptance=False)


def _bounded_scan(code,count,tx):
    import re
    from wake_budget_evidence import _sites,_reachable
    locks=_sites(code,'lock');unlocks=_sites(code,'unlock')
    quanta=[]
    for a,o,v in code:
        m=re.fullmatch(r'(\w+),(\w+),4',v)
        if o=='addi' and m:quanta.append((a,m[1],m[2]))
    if len(locks)!=1 or len(unlocks)!=1 or len(quanta)!=1:return False
    q,limit,cursor=quanta[0];loads=[a for a,o,v in code if o=='lbu']
    if len(loads)!=1 or not locks[0]<q<loads[0]<unlocks[0]:return False
    def target(v):
        m=re.search(r'([0-9a-f]+) <[^>]+>$',v);return int(m[1],16) if m else None
    inc=[a for a,o,v in code if o=='addi' and v==f'{cursor},{cursor},1']
    group=[(a,target(v)) for a,o,v in code if o=='beq' and v.startswith(f'{cursor},{limit},')]
    size=[(a,target(v)) for a,o,v in code if o=='bnei' and v.startswith(f'{cursor},{count},')]
    entry=[(a,target(v)) for a,o,v in code if o=='bltui' and v.startswith(f'{cursor},{count},')]
    named=[v for _,o,v in code if o in ('jal','jal16','call','tail')]
    key_regs=[v.split(',')[0] for a,o,v in code if o=='mv' and v.endswith(',a2') and a<locks[0]]
    writes=[(a,o,v) for a,o,v in code if o in ('sw','sh','sb')]
    if (len(inc)!=1 or len(group)!=1 or len(size)!=1 or size[0][1]!=loads[0] or
        not loads[0]<inc[0]<group[0][0]<size[0][0]<unlocks[0] or
        not _reachable(code,group[0][1],unlocks[0],{locks[0],loads[0]}) or
        any(o=='jalr' for _,o,_ in code) or len(named)!=2 or
        not any(o=='mv' and v==f'{cursor},a1' and a<locks[0] for a,o,v in code) or
        not any(o=='bltui' and v.startswith(f'{cursor},{count},') and a<locks[0] for a,o,v in code) or
        len(entry)!=1 or not _reachable(code,entry[0][1],locks[0],{unlocks[0],loads[0]}) or
        len(key_regs)!=1 or len(writes)!=1 or writes[0][1:]!=('sw',f'a0,0({key_regs[0]})') or
        not locks[0]<writes[0][0]<loads[0]):
        return False
    definitions=[(a,o,v) for a,o,v in code if v.split(',')[0]==limit and not o.startswith('b')]
    if definitions!=[(q,'addi',f'{limit},{cursor},4')]:return False
    if any(o.startswith('b') and a not in {entry[0][0],group[0][0],size[0][0]} and o!='beqi' for a,o,_ in code):return False
    # The installed compiler uses an unsigned state byte, and masks only the
    # TX state's bit1 to select states1/3. No payload scan is hidden here.
    state=next(v.split(',')[0] for _,o,v in code if o=='lbu')
    if tx and not any(o=='andi' and v==f'{state},{state},253' for _,o,v in code):return False
    if not any(o=='beqi' and v.startswith(f'{state},1,') for _,o,v in code):return False
    return True


def linked(assembly,build):
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites
    layout=image_layout(build);helpers=[]
    for stem in ('core_scan_tx','core_scan_rx'):
        matches=[f['name'] for f in layout['functions'] if re.fullmatch(stem+r'(?:\.constprop\.\d+)?',f['name'])]
        if len(matches)!=1:raise ValueError('one exact bounded core scan FUNC required: '+stem)
        helpers.append(matches[0])
    selected=selected_functions(layout,assembly,helpers+['tx_poll','rx_poll','lock','unlock'])
    code=lambda n:selected[n]['instructions']
    primitive=lambda n,offset:[(o,v) for _,o,v in code(n)]==[('lw',f'a5,{offset}(a0)'),('lw','a0,0(a0)'),('jr','a5')]
    checks=dict(tx_actual_scan=len(_sites(code('tx_poll'),helpers[0]))==1,
        rx_actual_scan=len(_sites(code('rx_poll'),helpers[1]))==1,
        pinned_lock=primitive('lock',12),pinned_unlock=primitive('unlock',16),
        tx_bounded_state_scan=_bounded_scan(code(helpers[0]),8,True),
        rx_bounded_state_scan=_bounded_scan(code(helpers[1]),12,False))
    if not all(checks.values()):raise ValueError('core scan selected ELF witness failed: '+repr(checks))
    return dict(checks=checks,selected=selected,elf_sha256=layout['elf_sha256'],quantum=4,
        scope='selected FUNC/primitive ABI and compiler-specific finite state-loop witnesses; not full CFG/IRQ latency/WCET or PCM acceptance',full_acceptance=False)
