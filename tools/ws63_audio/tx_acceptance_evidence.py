"""Native acceptance bracket audit; never an air or peer-delivery verdict."""
import re
from secure_pcm_evidence import _row
from pcm_observation_evidence import native_tx_origin_observation
from stack_audit import instructions


def linked_copy(assembly):
    """Actual caller->checked copy, linked veneer and word/tail witnesses.

    ROM function bytes/argument flow are separately pinned by audit_iob_abi.
    This is not proof of all libc paths, EM bus latency or RF correctness.
    """
    def unique(prefix):
        rows=re.findall(r'^([0-9a-f]+) <('+re.escape(prefix)+r'(?:\.[A-Za-z0-9_]+)*)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if len(rows)!=1:raise ValueError('missing/ambiguous copy function: '+prefix)
        return rows[0]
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
    if not all(checks.values()):raise ValueError('checked native copy link audit failed: '+repr(checks))
    return dict(scope='actual call/veneer/word-tail witnesses; separate pinned ROM audit required; no bus/latency/RF acceptance',
        checks=checks,copy_function=copy[:2],memcpy_function=libc[:2],full_acceptance=False)


def copy_observation(data,generation):
    if type(generation) is not int or not 0<generation<2**32:raise ValueError('explicit native generation required')
    row=_row(data,'TX_COPY_SCOPE','generation checked rejected irq','PCM')
    checks={'owned_checked_scope':bool(row and row['generation']==generation and row['checked']==1 and row['irq']==0 and
        0<=row['rejected']<2**32),'no_copy_rejection':bool(row and row['rejected']==0)}
    return dict(scope='quiet-task checked-copy counter, not ROM correctness/air delivery or timing bound',
        checks=checks,record=row,observation_pass=all(checks.values()),full_acceptance=False)


def linked_acceptance(assembly):
    """Ordered actual call/store witnesses, not every CFG/ROM-path proof."""
    def body(name):
        matches=re.findall(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if len(matches)!=1:raise ValueError('missing/ambiguous acceptance function: '+name)
        return matches[0]
    def target(text,prefix):
        refs=re.findall(r'\b(?:jal|jal16|j|j16|call|tail)\b[^\n]*<('+re.escape(prefix)+r'(?:\.[A-Za-z0-9_]+)*)>',text)
        if len(refs)!=1:raise ValueError('missing/ambiguous actual call target: '+prefix)
        return refs[0]
    native=target(body('ws63_native_tx_submit_origin'),'ws63_tx_submit_owned')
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
    checks={'normal_origin_wrapper':True,
        'three_clock_calls':len(clocks)==3,'one_publication':len(points)==1,
        'ordered_bracket':bool(len(clocks)==3 and len(points)==1 and clocks[0]['site']<clocks[1]['site']<points[0]<clocks[2]['site']),
        'one_queued_byte_store':one,
        'publication_leaf':not bool(re.search(r'\b(?:jal|jal16|jalr|call)\b',publish))}
    if not all(checks.values()):raise ValueError('native acceptance call/store audit failed: '+repr(checks))
    return dict(scope='actual native submission/publication call and byte-store witnesses only; NOT all CFG paths, clock accuracy, collection assignment or RF outcome',
        checks=checks,native_function=native,publication_function=publication,
        publication_store=stores[0],clock_witnesses=clocks,publication_site=points[0],full_acceptance=False)


def acceptance_observation(data,generation,stream_generation,pcm_bytes):
    if (any(type(v) is not int or not 0<v<2**32 for v in (generation,stream_generation)) or
        type(pcm_bytes) is not int or pcm_bytes not in (320,640,1440)):
        raise ValueError('explicit native/public generations and supported PCM test size required')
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
