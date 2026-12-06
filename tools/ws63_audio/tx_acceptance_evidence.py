"""Native acceptance bracket audit; never an air or peer-delivery verdict."""
import re
from secure_pcm_evidence import _row
from pcm_observation_evidence import native_tx_origin_observation
from stack_audit import instructions


def window_rejections(data,generation):
    """Cold native single-PDU guard counters, distinct from final deadline.

    No media/air/resource verdict. Legacy TX_OUTCOME and acceptance readers
    are unchanged; missing/duplicate/saturated evidence cannot pass this read.
    Receipt rejects precede submit_owned and are NOT in target_rejected.
    """
    if type(generation) is not int or not 0<generation<2**32:
        raise ValueError('explicit parent generation required')
    lines=re.findall(rb'^\[AUDIOPCM\] TX_WINDOW_SCOPE ([^\r\n]*)\r?\n',data,re.M)
    fields='version generation receipt before_copy after_copy publication saturated scope irq'.split()
    record=None;shape=False
    if len(lines)==1:
        parts=lines[0].split()
        shape=(len(parts)==len(fields) and
               sorted(x.split(b'=')[0].decode('ascii',errors='replace') for x in parts)==sorted(fields) and
               b'scope=single-PDU-owner-lifetime' in parts)
        record=_row(b'[AUDIOPCM] TX_WINDOW_SCOPE '+lines[0]+b'\n','TX_WINDOW_SCOPE',
                    'version generation receipt before_copy after_copy publication saturated irq','PCM')
    valid=bool(record and all(type(record.get(k)) is int and 0<=record[k]<2**32
                             for k in fields if k!='scope'))
    checks=dict(single_complete_record=len(lines)==1 and data.count(b'[AUDIOPCM] TX_WINDOW_SCOPE ')==1 and shape,valid_counters=valid,
                version=bool(valid and record['version']==1),
                parent=bool(valid and record['generation']==generation),
                task_context=bool(valid and record['irq']==0),
                unsaturated=bool(valid and record['saturated']==0))
    return dict(version=1,scope='native single-PDU entry lifetime; not final deadline or air outcome',
        checks=checks,observation_pass=all(checks.values()),record=record,
        observed_collection_rejections=sum(record[k] for k in ('receipt','before_copy','after_copy','publication'))
            if all(checks.values()) else None,
        full_acceptance=False)


def collection_phase(accepted,group_window,period_us,reference_us):
    """N=1 conditional phase, strict opening and inclusive next threshold.

    Intervals include capture/coarse uncertainty. Never fit an origin or use
    two boards' timestamps. Caller must prove complete SDU/single PDU scope.
    """
    values=(*accepted,*group_window,period_us,reference_us)
    if (len(accepted)!=2 or len(group_window)!=2 or any(type(v) is not int for v in values) or
        not 0<accepted[0]<=accepted[1]<2**64 or not 0<group_window[0]<=group_window[1]<2**64 or
        not 0<period_us<=0xfffff or not 0<=reference_us<=0xffffff):
        raise ValueError('bounded ordered local intervals and explicit periodic reference required')
    opening=[v-reference_us for v in group_window];closing=[v+period_us for v in opening]
    if opening[0]<0 or closing[1]>=2**64:raise ValueError('collection threshold outside local time domain')
    if accepted[1]<=opening[0]:phase='before'
    elif accepted[0]>closing[1]:phase='after'
    elif accepted[0]>opening[1] and accepted[1]<=closing[0]:phase='inside'
    else:phase='ambiguous'
    return dict(phase=phase,opening_window_us=opening,next_opening_window_us=closing,
        accepted_minus_opening_us=[accepted[0]-opening[1],accepted[1]-opening[0]])


def collection_observation(data,generation,stream_generation,epoch,role,wire,pcm_bytes):
    """Reuse actual TX counters/acceptance and fresh RX task-clock captures.

    This does not claim native PDU acceptance always equals SDU acceptance.
    The command wrapper separately pins the audited COMPLETE-SDU caller and
    direct one-PDU copy source. N=F=BN=FT=1 and zero counter origin only.
    """
    from rx_identity_evidence import rx_task_window_observation,conditional_task_window
    from pcm_observation_evidence import native_tx_counter_observation
    acceptance=acceptance_observation(data,generation,stream_generation,pcm_bytes)
    clocks=rx_task_window_observation(data,generation,epoch,role,wire)
    counters=native_tx_counter_observation(data,1,generation,stream_generation)
    bits=int.from_bytes(wire,'little')
    def field(offset,size):return (bits>>offset)&((1<<size)-1)
    first=1-role;period=field(264 if first else 284,20);sdu=field(240 if first else 252,12)
    pdu=field(304 if first else 315,11);group_ticks=field(48,16);instant=field(16,32)
    ref=field(144,24);flush=field(416 if first else 424,8);bn=field(344 if first else 348,4)
    checks=dict(acceptance=acceptance['observation_pass'],owned_clock=clocks['observation_pass'],
        actual_counters=counters['observation_pass'],single_complete_sdu_layout=bool(field(173,1)==1 and
            field(174,2)==0 and period==group_ticks*125 and sdu==pcm_bytes and 0<sdu<=pdu and bn==flush==1),
        exact_join=False,fresh_local_capture=False)
    samples=[]
    if all(checks[k] for k in ('acceptance','owned_clock','actual_counters','single_complete_sdu_layout')):
        rows=re.findall(rb'^\[AUDIOPCM\] TX_STARTUP ([^\r\n]+)\r?$',data,re.M)
        tx=[_row(b'[AUDIOPCM] TX_STARTUP '+r+b'\n','TX_STARTUP',
            'slot parent generation ticket bytes raw packet wire event submitted_us programmed_us returned_us collected_us result irq','PCM') for r in rows]
        joined=len(tx)==4 and all(t is not None for t in tx);fresh=True
        if joined:
            captures=clocks['records']['RX_TASK_CAPTURE']
            for a,t in zip(acceptance['records'],tx):
                joined &= (t['slot']==a['slot'] and t['parent']==generation and t['generation']==stream_generation and
                    t['ticket']==a['ticket'] and t['bytes']==pcm_bytes and t['raw']==1 and t['irq']==0 and
                    t['submitted_us']==a['before_us'] and a['after_us']<=t['programmed_us']<=t['returned_us']<=t['collected_us']<2**64 and
                    0<=t['wire']<t['packet']<2**39 and t['packet']==t['wire']+1 and t['event']==t['wire']%65536)
                # Prefer the latest preceding capture. If none exists, use the
                # earliest following capture; NEVER choose by best phase fit.
                preceding=[c for c in captures if c['after_us']<=a['before_us'] and a['after_us']-c['after_us']<=100000]
                following=[c for c in captures if c['before_us']>=a['after_us'] and c['after_us']-a['before_us']<=100000]
                c=max(preceding,key=lambda x:x['after_us']) if preceding else min(following,key=lambda x:x['before_us']) if following else None
                if c is None:fresh=False;continue
                target=(instant+t['wire']*group_ticks)%2**30
                reference=clocks['records']['RX_TASK_REFERENCE'][c['slot']]
                try:point=conditional_task_window(c,reference,target)
                except ValueError:fresh=False;continue
                window=[point['earliest_us'],point['latest_us']]
                phases={str(r):collection_phase([a['before_us'],a['after_us']],window,period,r) for r in sorted({ref,2500,5000})}
                lower=max(0,window[1]-a['before_us']+1)
                upper=min(0xffffff,window[0]+period-a['after_us'])
                samples.append(dict(ticket=a['ticket'],source_generation=stream_generation,wire=t['wire'],
                    group=t['wire'],counter_origin=0,group_start_tick=target,capture_slot=c['slot'],
                    capture_relation='preceding' if preceding else 'following',
                    group_start_conditional_window_us=window,accepted_window_us=[a['before_us'],a['after_us']],
                    accepted_minus_group_start_us=[a['before_us']-window[1],a['after_us']-window[0]],
                    programmed_minus_group_start_us=[t['programmed_us']-window[1],t['programmed_us']-window[0]],
                    negotiated_reference_us=ref,reference_trials=phases,
                    conditional_reference_interval_us=[lower,upper] if lower<=upper else None))
        checks.update(exact_join=bool(joined),fresh_local_capture=fresh and len(samples)==4)
    return dict(scope='four exact complete-SDU candidate boundaries in an explicitly audited one-PDU path; conditional nominal collection phase, NOT clock calibration/A-R execution/service/AUTO or peer delivery',
        checks=checks,evidence_integrity_pass=all(checks.values()),samples=samples,
        physical_bound_verified=False,execution_authorized=False,full_acceptance=False)


def linked_copy(assembly,*,composition=False):
    """Actual caller->checked copy, linked veneer and word/tail witnesses.

    ROM function bytes/argument flow are separately pinned by audit_iob_abi.
    This is not proof of all libc paths, EM bus latency or RF correctness.
    """
    def unique(prefix):
        rows=re.findall(r'^([0-9a-f]+) <('+re.escape(prefix)+r'(?:\.[A-Za-z0-9_]+)*)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if len(rows)!=1:raise ValueError('missing/ambiguous copy function: '+prefix)
        return rows[0]
    if type(composition) is not bool:raise ValueError('typed composition copy selection required')
    native=unique('ws63_tx_submit_owned');copy=unique('ws63_tx_copy_payload')
    veneer=unique('__wrap_memcpy');libc=unique('memcpy')
    checks={
        'owned_submit_calls_copy':bool(re.search(r'\b(?:jal|jal16|call)\b[^\n]*<'+re.escape(copy[1])+r'>',native[2])),
        'checked_copy_calls_pinned_rom':bool(re.search(r'\b(?:jal|jal16|j|j16|call|tail)\b[^\n]*10aeb4 <memcpy_s>',copy[2])),
        'pinned_veneer':int(veneer[0],16)==0x14ce68,
        'veneer_jumps_to_actual_memcpy':False,
        'word_and_byte_write_paths':all(re.search(r'\b'+op+r'\s',libc[2]) for op in ('lw','sw','lbu','sb'))}
    code=instructions(veneer[2])
    checks['veneer_jumps_to_actual_memcpy']=(len(code)==1 and code[0][1] in ('j','j16','tail') and
        bool(re.fullmatch(r'0*'+format(int(libc[0],16),'x')+r' <memcpy>',code[0][2])))
    if composition:
        composed=unique('ws63_tx_copy_input')
        checks['owned_submit_calls_composed_copy']=bool(re.search(r'\b(?:jal|jal16|call)\b[^\n]*<'+re.escape(composed[1])+r'>',native[2]))
        checks['prefix_and_payload_call_checked_rom']=len(re.findall(r'\b(?:jal|jal16|j|j16|call|tail)\b[^\n]*10aeb4 <memcpy_s>',composed[2]))==2
    if not all(checks.values()):raise ValueError('checked native copy link audit failed: '+repr(checks))
    return dict(scope='actual call/veneer/word-tail witnesses; separate pinned ROM audit required; no bus/latency/RF acceptance',
        checks=checks,copy_function=copy[:2],memcpy_function=libc[:2],full_acceptance=False)


def linked_byte_copy(assembly,symbols):
    """Default byte stores within exact ELF FUNC ranges, not runtime/RF proof."""
    from compiled_evidence import Functions
    f=Functions(assembly,symbols);checks={}
    for name in ('ws63_tx_copy_input','ws63_tx_copy_payload'):
        code=f.code(name,part=True)
        checks[name+':byte_read_write']=all(any(op==kind for _,op,_ in code) for kind in ('lbu','sb'))
        checks[name+':no_checked_call']=not any('<memcpy_s>' in args for _,_,args in code)
    if not all(checks.values()):raise ValueError('default byte copy ELF mismatch: '+repr(checks))
    return dict(scope='exact ELF FUNC byte load/store and no checked-call witnesses; source/layout/runtime proof separate',checks=checks,full_acceptance=False)


def copy_observation(data,generation):
    if type(generation) is not int or not 0<generation<2**32:raise ValueError('explicit native generation required')
    row=_row(data,'TX_COPY_SCOPE','generation checked rejected irq','PCM')
    checks={'owned_checked_scope':bool(row and row['generation']==generation and row['checked']==1 and row['irq']==0 and
        0<=row['rejected']<2**32),'no_copy_rejection':bool(row and row['rejected']==0)}
    return dict(scope='quiet-task checked-copy counter, not ROM correctness/air delivery or timing bound',
        checks=checks,record=row,observation_pass=all(checks.values()),full_acceptance=False)


def _acceptance_branch_order(code, clocks, publication):
    """Direct instruction graph order only; external callees are opaque.

    GCC can place the first clock block after publication in address order.
    Follow local branches/outlines rather than treating layout as execution.
    The three clock call sites and the publication edge were resolved above;
    single-tail clock thunks are atomic here, not counted twice. No claim of
    branch feasibility, loop termination, indirect/ROM or hardware behavior.
    """
    if not code or len(clocks)!=3:return None
    by_address={r[0]:r for r in code}
    following={a:code[i+1][0] if i+1<len(code) else None for i,(a,_,_) in enumerate(code)}
    clock_sites={c['site'] for c in clocks}
    pending=[(code[0][0],(),())];seen=set();witnesses=set();alternate=set()
    def ended(events):
        if publication in events and len(events)!=4:
            raise ValueError('publication path exits without its final clock')
        if len(events)==4:witnesses.add(events)
    try:
        while pending:
            state=pending.pop()
            if state in seen:continue
            if len(seen)>=100000:raise ValueError('acceptance instruction graph limit')
            seen.add(state);address,returns,events=state
            _,op,args=by_address[address]
            # GCC local outlines may use a saved register as their link while
            # making ordinary ABI calls through ra. Only the tracked most
            # recent call can authorize such a return; arbitrary JR is not a
            # return. Reject writes to a live alternate link register.
            live_links={reg for _,reg in returns if reg!='ra'}
            destination=args.split(',',1)[0]
            if destination in live_links and op not in ('sw','sh','sb','sd','fsw','fsd','jr') and not op.startswith('b'):
                raise ValueError('local outline clobbers its tracked link')
            if address in clock_sites or address==publication:
                events=events+(address,)
                shape=tuple('P' if p==publication else 'C' for p in events)
                if shape!=('C','C','P','C')[:len(shape)] or len(shape)>4:
                    raise ValueError('acceptance clock/publication edge order changed')
            nxt=following[address]
            edge=re.search(r'(?:^|,)([0-9a-f]+)\s+<[^>]+>$',args)
            target=int(edge[1],16) if edge else None
            def enqueue(destination,stack=returns):
                if destination is None:raise ValueError('instruction path falls outside function')
                pending.append((destination,stack,events))
            def returned(register='ra'):
                if returns:
                    resume,link=returns[-1]
                    if link!=register:raise ValueError('local outline returns through a different register')
                    enqueue(resume,returns[:-1])
                elif register=='ra':ended(events)
                else:raise ValueError('untracked alternate return')
            if op in ('ret','popret'):returned()
            elif op=='jr':returned(args)
            elif op in ('jal','jal16','call'):
                if target is None:raise ValueError('unresolved direct call')
                if address in clock_sites or target not in by_address:enqueue(nxt)
                else:
                    if len(returns)>=16 or nxt is None:raise ValueError('ambiguous local outline return')
                    link=args.split(',',1)[0] if ',' in args else 'ra'
                    if link!='ra' and not re.fullmatch(r's(?:[0-9]|10|11)',link):raise ValueError('unsupported local link register')
                    if link in live_links:raise ValueError('nested outline overwrites a live link')
                    if link!='ra':alternate.add((address,target,nxt,link))
                    enqueue(target,returns+((nxt,link),))
            elif op in ('j','j16','tail'):
                if target in by_address:enqueue(target)
                elif target is not None:returned()  # local outline's external tail returns to its caller
                else:raise ValueError('unresolved direct jump')
            elif op.startswith('b'):
                if target not in by_address:raise ValueError('unresolved/outside conditional branch')
                enqueue(target);enqueue(nxt)
            elif op=='jalr':raise ValueError('unresolved indirect instruction')
            else:enqueue(nxt)
        if len(witnesses)!=1:return None
        order=next(iter(witnesses))
        if set(order)-{publication}!=clock_sites:return None
        return dict(order=list(order),states=len(seen),external_calls='opaque returning calls preserving ABI saved registers',
            **(dict(alternate_link_calls=[dict(call=a,target=b,resume=c,link=d) for a,b,c,d in sorted(alternate)]) if alternate else {}),
            scope='reachable direct instruction graph; not feasibility, termination, ROM or hardware proof')
    except ValueError:
        return None


def linked_acceptance(assembly,entry='ws63_native_tx_submit_origin'):
    """Ordered actual call/store witnesses, not every CFG/ROM-path proof."""
    def body(name):
        matches=re.findall(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if len(matches)!=1:raise ValueError('missing/ambiguous acceptance function: '+name)
        return matches[0]
    def target(text,prefix):
        refs=re.findall(r'\b(?:jal|jal16|j|j16|call|tail)\b[^\n]*<('+re.escape(prefix)+r'(?:\.[A-Za-z0-9_]+)*)>',text)
        if len(refs)!=1:raise ValueError('missing/ambiguous actual call target: '+prefix)
        return refs[0]
    if entry not in ('ws63_native_tx_submit_origin','ws63_native_tx_submit_window',
                     'ws63_native_tx_submit_input_origin','ws63_native_tx_submit_input_window'):
        raise ValueError('explicit native origin/window/input-origin entry required')
    route=[entry]
    if entry in ('ws63_native_tx_submit_input_origin','ws63_native_tx_submit_input_window'):
        # The BODY/FIFO entry freezes the owned prefix in exactly this helper.
        # Do not search arbitrary callers or fall back to the legacy entry.
        route.append(target(body(entry),'submit_input'))
    native=target(body(route[-1]),'ws63_tx_submit_owned')
    route.append(native)
    caller=body(native);publication=target(caller,'ws63_tx_publish_queued');publish=body(publication)
    code=instructions(caller);by_address={r[0]:r for r in code};clocks=[];points=[]
    for address,op,args in code:
        # A direct call into a SINGLE local tail-jump instruction preserves
        # its link register. Resolve that exact thunk, not arbitrary helper
        # text containing the clock symbol; don't count the thunk as a4th call.
        if op not in ('jal','jal16','call'):continue
        edge=re.search(r'(?:^|,)([0-9a-f]+)\s+<([^>]+)>',args)
        if not edge:continue
        destination=int(edge[1],16);symbol=edge[2]
        if symbol==publication:points.append(address)
        if symbol=='uapi_tcxo_get_us':clocks.append(dict(site=address,thunk=None,target=destination))
        elif destination in by_address:
            _,tail,operand=by_address[destination]
            endpoint=re.fullmatch(r'([0-9a-f]+)\s+<uapi_tcxo_get_us>',operand)
            if tail in ('j','j16','tail') and endpoint:
                clocks.append(dict(site=address,thunk=destination,target=int(endpoint[1],16)))
    stores=re.findall(r'\bsb\s+(\w+),(\d+)\((\w+)\)',publish)
    one=(len(stores)==1 and bool(re.search(r'\bli\s+'+re.escape(stores[0][0])+r',1\b',publish)))
    order=_acceptance_branch_order(code,clocks,points[0]) if len(points)==1 else None
    checks={'normal_origin_wrapper':True,
        'three_clock_calls':len(clocks)==3,'one_publication':len(points)==1,
        'ordered_bracket':bool(order),
        'one_queued_byte_store':one,
        'publication_leaf':not bool(re.search(r'\b(?:jal|jal16|jalr|call)\b',publish))}
    if not all(checks.values()):raise ValueError('native acceptance call/store audit failed: '+repr(checks))
    return dict(scope='actual native submission/publication call and byte-store witnesses only; NOT all CFG paths, clock accuracy, collection assignment or RF outcome',
        checks=checks,entry_route=route,native_function=native,publication_function=publication,
        publication_store=stores[0],clock_witnesses=clocks,publication_site=points[0],bracket_instruction_order=order,full_acceptance=False)


def linked_native_frontier(assembly,*,input_single_lock=False):
    """Selected real task/IRQ-observation call sites, not every CFG/ISR path."""
    bodies={}
    for m in re.finditer(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S):
        bodies.setdefault(m[1],[]).append(m[2])
    def body(prefix):
        names=[n for n in bodies if n==prefix or n.startswith(prefix+'.')]
        if len(names)!=1 or len(bodies[names[0]])!=1:raise ValueError('missing/ambiguous native frontier function '+prefix)
        return instructions(bodies[names[0]][0])
    def sites(code,prefix):
        if prefix=='ws63_tx_attempt_clock':
            from wake_budget_evidence import logical_tail_sites
            return logical_tail_sites(code,prefix)[0]
        return [a for a,op,args in code if op in ('jal','jal16','j','j16','call','tail') and
                re.search(r'<'+re.escape(prefix)+r'(?:\.[A-Za-z0-9_]+)*>$',args)]
    submit=body('ws63_tx_submit_owned');clock=sites(submit,'ws63_tx_attempt_clock')
    irq=sites(submit,'__wrap_osal_irq_lock') or sites(submit,'osal_irq_lock')
    if type(input_single_lock) is not bool:raise ValueError('typed input-lock selection required')
    checks=dict(two_clocks_bracket_irq_call=len(clock)==(3 if input_single_lock else 2) and len(irq)==1 and clock[0]<irq[0]<clock[1],
        owned_starts_exact_scalar_record=bool(sites(submit,'ws63_tx_attempt_start')),
        owned_finishes_scalar_record=bool(sites(submit,'ws63_tx_attempt_finish')),
        extra_clock_reads_tcxo=bool(sites(body('ws63_tx_attempt_clock'),'uapi_tcxo_get_us')),
        finish_reads_tcxo=bool(sites(body('ws63_tx_attempt_finish'),'uapi_tcxo_get_us')),
        start_has_no_clock=not sites(body('ws63_tx_attempt_start'),'uapi_tcxo_get_us'),
        actual_service_reads_owned_attempt=bool(sites(body('ws63_service_timing_submit'),'ws63_native_tx_attempt_read')),
        retirement_report_has_native_outlet=bool(sites(body('service_rejection_point'),'service_native_rejection_point')))
    if not all(checks.values()):raise ValueError('native frontier instruction routes failed: '+repr(checks))
    return dict(scope=linked_native_frontier.__doc__,checks=checks,clock_sites=clock,irq_site=irq,
        full_acceptance=False,clock_accuracy_proven=False,hardware_execution=False)


def acceptance_observation(data,generation,stream_generation,pcm_bytes,*,body_periodic=False):
    # Native BODY extent is distinct from the320B application SDU. Never
    # broaden ordinary size admission merely because a record says323.
    if type(body_periodic) is not bool:raise ValueError('explicit periodic BODY boundary required')
    sizes=(323,) if body_periodic else (320,640,1440)
    if (any(type(v) is not int or not 0<v<2**32 for v in (generation,stream_generation)) or
        type(pcm_bytes) is not int or pcm_bytes not in sizes):
        raise ValueError('explicit native/public generations and selected input extent required')
    origin=native_tx_origin_observation(data,generation)
    scope=_row(data,'TX_ACCEPT_SCOPE','generation expired_before_copy expired_after_copy clock_errors saturated irq','PCM')
    raw=re.findall(rb'^\[AUDIOPCM\] TX_ACCEPT ([^\r\n]+)\r?$',data,re.M)
    rows=[_row(b'[AUDIOPCM] TX_ACCEPT '+r+b'\n','TX_ACCEPT',
        'slot generation source_generation ticket valid copy_begin_us before_us after_us deadline_us bytes irq','PCM') for r in raw]
    checks={'owned_source_origin':origin['observation_pass'],
        'one_owned_scope':bool(scope and scope['generation']==generation and scope['irq']==scope['saturated']==0 and
            all(0<=scope[k]<2**32 for k in ('expired_before_copy','expired_after_copy','clock_errors'))),
        'four_unique_records':len(rows)==data.count(b'[AUDIOPCM] TX_ACCEPT ')==4 and
            all(r is not None for r in rows) and [r['slot'] for r in rows]==list(range(4)),
        'owned_acceptance':False,'clock_and_expiry_order':False,'same_original_timestamps':False}
    samples=[]
    if checks['owned_source_origin'] and checks['four_unique_records']:
        owned=order=same=True
        for r,o in zip(rows,origin['records']['TX_ORIGIN']):
            owned &= (r['generation']==generation and r['source_generation']==o['source_generation']==stream_generation and
                r['ticket']==o['ticket'] and r['valid']==1 and r['bytes']==pcm_bytes and r['irq']==0)
            order &= (0<r['copy_begin_us']<=r['before_us']<=r['after_us']<r['deadline_us']<2**64 and
                o['generated_us']<=r['copy_begin_us'] and r['after_us']<=o['programmed_us'])
            same &= (r['before_us']==o['submitted_us'] and r['deadline_us']==o['deadline_us'])
            samples.append(dict(ticket=r['ticket'],copy_to_publication_lower_us=r['before_us']-r['copy_begin_us'],
                publication_bracket_us=r['after_us']-r['before_us'],
                generated_to_native_acceptance_window_us=[r['before_us']-o['generated_us'],r['after_us']-o['generated_us']]))
        checks.update(owned_acceptance=owned,clock_and_expiry_order=order,same_original_timestamps=same)
    return dict(scope='four exact accepted native PDU brackets and bounded rejection counters; NOT source/public acceptance, SDU collection assignment, air result or peer application delivery',
        observation_pass=all(checks.values()),checks=checks,record=scope,records=rows,samples=samples,
        post_copy_expiry_rejection_observed=bool(scope and scope['expired_after_copy']>0),
        clock_rejection_observed=bool(scope and scope['clock_errors']>0),full_acceptance=False)


def preparation_observation(data,parent,generation,version):
    """Selected->BODY/input exclusion->native, including IRQ/restore wall time."""
    from wake_budget_evidence import rows
    from secure_pcm_evidence import _row
    tag=b'] SERVICE_TX_PREPARE '
    if type(version) is not int or version not in (0,1,2) or any(type(v) is not int or not 0<v<2**32 for v in (parent,generation)):return dict(observation_pass=False,error='typed preparation revision0/1/2 and owners required',full_acceptance=False)
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    result=dict(selected=True,observation_pass=False,records=[],full_acceptance=False,CPU_bound=False)
    try:
        scope=_row(data,'SERVICE_ACCEPT_FRONTIER_SCOPE','parent generation samples','PCM')
        rejected_scope=_row(data,'SERVICE_REJECT_SCOPE','generation source_generation samples','PCM')
        if not scope or not rejected_scope:
            raise ValueError('missing preparation owner scopes')
        if scope['parent']!=parent or scope['generation']!=generation or rejected_scope['generation']!=parent or rejected_scope['source_generation']!=generation:
            raise ValueError('preparation parent/stream mismatch')
        raw=rows(data,'SERVICE_TX_PREPARE','version kind slot parent generation ticket read valid input_enter_us input_exit_us clocks irq')
        count=scope['samples']+rejected_scope['samples']
        if len(raw)!=count or len({(p['kind'],p['slot']) for p in raw})!=len(raw):raise ValueError('missing/duplicate preparation records')
        for kind,amount in ((0,scope['samples']),(1,rejected_scope['samples'])):
            prefix=[p for p in raw if p['kind']==kind]
            if [p['slot'] for p in prefix]!=list(range(amount)):raise ValueError('preparation kind/slot coverage')
            native=rows(data,'SERVICE_ACCEPT_NATIVE' if not kind else 'SERVICE_REJECT_NATIVE','slot generation source_generation ticket valid flags result enter_us locked_us unlock_us')
            header=rows(data,'SERVICE_ACCEPT_FRONTIER' if not kind else 'SERVICE_REJECT_FRONTIER','slot ticket selected_us')
            failure=rows(data,'SERVICE_REJECT','slot generation source_generation ticket stage result finished_us irq') if kind else []
            if len(native)!=amount or len(header)!=amount:raise ValueError('native/header preparation coverage')
            for p,n,h in zip(prefix,native,header):
                if (p['version']!=version or p['clocks']!=2 or p['irq'] or p['parent']!=parent or p['generation']!=generation or
                    not 0<p['ticket']<2**32 or any(q['slot']!=p['slot'] or q['ticket']!=p['ticket'] for q in (n,h)) or
                    n['generation']!=parent or n['source_generation']!=generation or
                    any(q.get('version')!=1 or q.get('irq')!=0 for q in (n,h)) or
                    p['read']!=(n.get('read',0))):raise ValueError('preparation/native identity')
                if version==2 and p.get('scope')!='input-freeze-inside-native-owner':raise ValueError('single-lock preparation scope missing')
                if kind:
                    if len(failure)!=amount:raise ValueError('rejection preparation coverage')
                    f=failure[p['slot']]
                    if f['ticket']!=p['ticket'] or f['slot']!=p['slot'] or f['generation']!=parent or f['source_generation']!=generation or f['irq']!=0:raise ValueError('rejection identity changed')
                    if f['stage']!=3:
                        if p['read']!=-3 or p['valid'] or p['input_enter_us'] or p['input_exit_us']:
                            raise ValueError('pre-native rejection invented preparation')
                        result['records'].append(dict(kind=kind,slot=p['slot'],ticket=p['ticket'],classification='NO_NATIVE_PUBLICATION_CALL'))
                        continue
                if p['read'] or p['valid']!=1 or n['valid']!=1:raise ValueError('missing native preparation witness')
                if not kind and (n['flags']!=15 or n['result']!=0):raise ValueError('accepted preparation result')
                if kind and n['result']!=f['result']:raise ValueError('rejected preparation result')
                clocks=([h['selected_us'],p['input_enter_us'],p['input_exit_us'],n['enter_us'],n['locked_us'],n['unlock_us']] if version==1 else
                    [h['selected_us'],p['input_enter_us'],n['enter_us'],n['locked_us'],p['input_exit_us'],n['unlock_us']])
                if not all(type(x) is int and 0<x<2**64 for x in clocks) or clocks!=sorted(clocks):raise ValueError('preparation clock order')
                if version==1:
                    parts=dict(service_prepare_us=p['input_enter_us']-h['selected_us'],input_check_restore_us=p['input_exit_us']-p['input_enter_us'],handoff_us=n['enter_us']-p['input_exit_us'])
                    end=n['enter_us']
                else:
                    parts=dict(service_prepare_us=p['input_enter_us']-h['selected_us'],input_forward_us=n['enter_us']-p['input_enter_us'],native_lock_wait_us=n['locked_us']-n['enter_us'],input_freeze_us=p['input_exit_us']-n['locked_us'])
                    end=p['input_exit_us']
                    if n['flags']&1 and p['input_exit_us']>n['eligible_us']:raise ValueError('input froze after native eligibility')
                if sum(parts.values())!=end-h['selected_us']:raise ValueError('preparation partition does not balance')
                result['records'].append(dict(kind=kind,slot=p['slot'],ticket=p['ticket'],classification='PREPARATION_OBSERVED',record=p,native=n,
                    selected_us=h['selected_us'],wall_us=parts,selected_to_native_us=n['enter_us']-h['selected_us'],
                    **(dict(version=2,partition_end='input_freeze',selected_to_eligible_us=n['eligible_us']-h['selected_us'] if n['flags']&1 else None) if version==2 else {})))
        if len(result['records'])!=count:raise ValueError('unrecognized preparation kind')
        result['observation_pass']=True
    except (ValueError,KeyError,TypeError) as e:result['error']=str(e)
    return result


def preparation_compiled_valid(proof,version):
    keys=({'two_input_clocks','one_metadata_lock','one_metadata_restore','original_owner_submit','selected_order','cold_report_no_clock'} if version==1 else
        {'one_input_entry_clock','no_metadata_lock','no_metadata_restore','original_owner_submit','one_actual_owner_lock',
         'freeze_after_lock','freeze_no_nested_lock_restore','freeze_no_indirect_alloc_log_queue','cold_report_no_clock'})
    return (type(version) is int and version in (1,2) and isinstance(proof,dict) and
        type(proof.get('version',1)) is int and proof.get('version',1)==version and
        type(proof.get('checks')) is dict and set(proof['checks'])==keys and all(v is True for v in proof['checks'].values()))


def linked_preparation(assembly,build,*,version=1):
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    if type(version) is not int or version not in (1,2):raise ValueError('explicit input preparation version required')
    names=('submit_input','ws63_tx_submit_owned','service_native_prepare_point')+(('ws63_tx_input_freeze',) if version==2 else ())
    selected=selected_functions(image_layout(build),assembly,names)
    code={n:v['instructions'] for n,v in selected.items()}
    from wake_budget_evidence import _reachable, logical_tail_sites
    calls=lambda n,c:logical_tail_sites(code[n],c)[0] if c=='ws63_tx_attempt_clock' else _sites(code[n],c)
    clocks=calls('submit_input','ws63_tx_attempt_clock')
    locks=calls('submit_input','__wrap_osal_irq_lock')+calls('submit_input','osal_irq_lock')
    restores=calls('submit_input','__wrap_osal_irq_restore')+calls('submit_input','osal_irq_restore')
    submits=calls('submit_input','ws63_tx_submit_owned')
    selected_order=False
    if len(clocks)==2 and len(locks)==len(restores)==len(submits)==1:
        path=code['submit_input']
        entry=path[0][0]
        enter,finish=clocks
        lock,restore,submit=locks[0],restores[0],submits[0]
        # A compiler may place the optional input-exit observation after the
        # owner call in address order, with a branch returning to the call.
        # On every owner path require the original entry clock and both
        # metadata lock edges. The sampled exit is reachable only after restore.
        selected_order=(
            _reachable(path,entry,submit,set()) and
            all(not _reachable(path,entry,end,{start}) for start,end in
                ((enter,lock),(lock,restore),(restore,submit),(restore,finish))) and
            _reachable(path,restore,finish,{submit}) and _reachable(path,finish,submit,{lock,restore}))
    checks=dict(two_input_clocks=len(clocks)==2,one_metadata_lock=len(locks)==1,one_metadata_restore=len(restores)==1,
        original_owner_submit=len(submits)==1,
        selected_order=selected_order,
        cold_report_no_clock=not calls('service_native_prepare_point','uapi_tcxo_get_us'))
    if version==2:
        owner_clocks=calls('ws63_tx_submit_owned','ws63_tx_attempt_clock')
        owner_locks=calls('ws63_tx_submit_owned','__wrap_osal_irq_lock')+calls('ws63_tx_submit_owned','osal_irq_lock')
        frozen=calls('ws63_tx_submit_owned','ws63_tx_input_freeze')
        checks=dict(one_input_entry_clock=len(clocks)==1,no_metadata_lock=not locks,no_metadata_restore=not restores,
            original_owner_submit=len(submits)==1,one_actual_owner_lock=len(owner_locks)==1,
            freeze_after_lock=bool(len(frozen)==1 and len(owner_locks)==1 and len(owner_clocks)==3 and
                owner_locks[0]<owner_clocks[1]<frozen[0]<owner_clocks[2]),
            freeze_no_nested_lock_restore=not any(calls('ws63_tx_input_freeze',n) for n in
                ('osal_irq_lock','__wrap_osal_irq_lock','osal_irq_restore','__wrap_osal_irq_restore')),
            freeze_no_indirect_alloc_log_queue=not any((op=='jalr' and '<' not in arg) or
                re.search(r'<[^>]*(?:alloc|printk|fsm_event|EventWrite)[^>]*>',arg) for _,op,arg in code['ws63_tx_input_freeze']),
            cold_report_no_clock=not calls('service_native_prepare_point','uapi_tcxo_get_us'))
    if not preparation_compiled_valid(dict(version=version,checks=checks),version):raise ValueError('input preparation linked clocks/owner failed '+repr(checks))
    return dict(version=version,checks=checks,selected=selected,scope='sized local instruction reachability; ROM, hardware timing and pointer dataflow unobserved',hardware_execution=False,full_acceptance=False)
