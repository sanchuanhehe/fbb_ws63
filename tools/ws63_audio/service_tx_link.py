"""Address-resolved bounded submit/SDU-retirement link evidence; no devices."""
import re
from bisect import bisect_left


def _graph(assembly,symbols=None):
    from stack_audit import instructions
    if symbols is not None:
        from compiled_evidence import Functions
        sized=Functions(assembly,symbols)
        addresses=[x[0] for x in sized.insns]
        functions={start:(name,sized.insns[bisect_left(addresses,start):bisect_left(addresses,start+size)])
                   for start,size,name in sized.symbols if size}
    else:
        functions={int(m[1],16):(m[2],instructions(m[3])) for m in re.finditer(
            r'^([0-9a-f]+) <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)}
    return functions


def _calls(functions,address):
    targets=set()
    for _,op,arg in functions[address][1]:
        if op not in ('jal','jal16','j','j16','call','tail'):continue
        m=re.search(r'\b([0-9a-f]+) <([^>]+)>$',arg)
        if m and int(m[1],16) in functions and functions[int(m[1],16)][0]==m[2]:targets.add(int(m[1],16))
    return targets


def _path(functions,root,callee,allowed,limit,metadata):
    variant=lambda n:re.escape(n)+r'(?:\.(?:constprop|isra|part)\.\d+)*'
    roots=[a for a,(n,_) in functions.items() if n==root]
    required=('ws63_service_tx_prepare','ws63_service_tx_publish','ws63_service_tx_abort') if metadata else ()
    pending=[([roots[0]],None)] if len(roots)==1 else []
    while pending:
        path,owner=pending.pop();current=path[-1];targets=_calls(functions,current)
        if all(any(re.fullmatch(variant(n),functions[a][0]) for a in targets) for n in required):owner=current
        for address in sorted(targets):
            name=functions[address][0]
            if re.fullmatch(variant(callee),name) and owner is not None:
                return dict(pass_=True,path=[dict(address=hex(a),name=functions[a][0]) for a in path+[address]],
                    owner=hex(owner),metadata=list(required),scope='named linked calls only; no dataflow/runtime/RF proof')
            if len(path)<limit and address not in path and any(re.fullmatch(variant(n),name) for n in allowed):
                pending.append((path+[address],owner))
    return dict(pass_=False,path=[],owner=None,metadata=list(required),scope='missing bounded owning submit path')


def service_tx_submit_link(assembly,callee,*,body_transport=False,body_periodic=False,symbols=None,media_update=False,direct_shape=False,prepared_view=False,prepared_plan=False):
    """Address-resolved private paths. The periodic bridge is NOT all-direct.

    Its bounded synchronous callback is separately witnessed by its installation
    literal, exact sized callback/bridge sites and metadata-owner path. No claim
    is made that this proves arbitrary indirect targets or argument dataflow.
    """
    if (any(type(v) is not bool for v in (body_transport,body_periodic,media_update,direct_shape,prepared_view,prepared_plan))
            or prepared_view and not body_periodic or prepared_plan and not prepared_view):
        raise ValueError('explicit BODY selections required')
    functions=_graph(assembly,symbols)
    if not body_periodic:
        return _path(functions,'ws63_service_channel_submit_origin',callee,
            ('submit','body_submit','ws63_service_tx_submit_periodic_fifo','submit_periodic','submit_plan') if body_transport else ('submit','submit_native'),
            7 if body_transport else 3,True)
    if not body_transport or callee!='ws63_native_tx_submit_input_window' or symbols is None:
        raise ValueError('periodic BODY requires exact symbols and bounded input target')
    from compiled_evidence import Functions,edge
    sized=Functions(assembly,symbols)
    outer=_path(functions,'ws63_service_channel_submit_origin','ws63_service_timing_submit_periodic',
        ('submit','body_submit','ws63_service_update_submit_periodic') if media_update else ('submit','body_submit'),5 if media_update else 4,False)
    view_submit='ws63_service_tx_submit_periodic_view' if prepared_view else 'ws63_service_tx_submit_periodic'
    publisher_edges=('ws63_service_tx_submit_periodic_prepared','submit_plan') if prepared_plan else (view_submit,'submit_periodic')
    publisher=_path(functions,'publish_body_sdu',callee,publisher_edges,4,True)
    bridge=sized.code('ws63_service_timing_submit_periodic')
    checks=dict(outer_path=outer['pass_'],publisher_path=publisher['pass_'],
        same_timing_owner=edge(bridge,'ws63_service_timing_submit'),
        publisher_installation_literal=sized.pointer(bridge,'publish_body_sdu',None),
        bounded_borrow_dispatch=edge(sized.code('ws63_service_timing_submit'),'publish_periodic'),
        indirect_dispatch_present=any(op=='jalr' for _,op,_ in sized.code('publish_periodic')))
    if prepared_plan:
        calls=lambda target:[addr for addr,op,arg in bridge if edge(((addr,op,arg),),target)]
        prepare,capture=(calls(name) for name in ('ws63_service_tx_prepare_periodic_view','ws63_service_timing_submit'))
        checks['preparation_precedes_timing_call']=len(prepare)==len(capture)==1 and prepare[0]<capture[0]
        checks['prepared_publisher_entry']=edge(sized.code('publish_body_sdu'),publisher_edges[0])
    if media_update:checks.update(
        accepted_axis=edge(sized.code('ws63_service_update_submit_periodic'),'ws63_native_iob_update_timeline'),
        cutover_bridge=edge(sized.code('ws63_service_update_submit_periodic'),'ws63_service_timing_submit_periodic_cutover'),
        same_BODY_bridge=edge(sized.code('ws63_service_timing_submit_periodic_cutover'),'ws63_service_timing_submit_periodic'),
        immutable_shape=edge(sized.code('cutover_shape'),'audio_iob_wire_establish_phase_match' if direct_shape else 'audio_iob_update_phase_match'))
    return dict(pass_=all(checks.values()),path=outer['path'],owner=publisher['owner'],
        metadata=publisher['metadata'],publisher_path=publisher['path'],checks=checks,
        indirect_dispatch=True,full_acceptance=False,
        scope='split sized direct paths plus synchronous callback installation literal; not full indirect/dataflow/runtime/RF proof')
