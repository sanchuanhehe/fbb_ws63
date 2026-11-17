"""Address-resolved bounded submit/SDU-retirement link evidence; no devices."""
import re


def service_tx_submit_link(assembly,callee,*,body_transport=False):
    """Bounded actual public -> owning wrapper -> native direct/tail calls.

    Duplicate static 'submit' names are resolved by instruction TARGET ADDRESS,
    never a union of same-name bodies. Only two named private layers may be
    traversed; unknown/indirect/interior targets cannot establish this witness.
    This is a linked call-site check, not argument/dataflow or runtime proof.
    """
    from stack_audit import instructions
    if type(body_transport) is not bool:raise ValueError('explicit BODY transport link scope required')
    variant=lambda n:re.escape(n)+r'(?:\.(?:constprop|isra|part)\.\d+)*'
    functions={int(m[1],16):(m[2],m[3]) for m in re.finditer(
        r'^([0-9a-f]+) <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)}
    roots=[a for a,(n,_) in functions.items() if n=='ws63_service_channel_submit_origin']
    def calls(address):
        targets=set()
        for _,op,arg in instructions(functions[address][1]):
            if op not in ('jal','jal16','j','j16','call','tail'):continue
            m=re.search(r'\b([0-9a-f]+) <([^>]+)>$',arg)
            if m and int(m[1],16) in functions and functions[int(m[1],16)][0]==m[2]:targets.add(int(m[1],16))
        return targets
    required=('ws63_service_tx_prepare','ws63_service_tx_publish','ws63_service_tx_abort')
    pending=[([roots[0]],None)] if len(roots)==1 else []
    while pending:
        path,owner=pending.pop();current=path[-1];targets=calls(current)
        if all(any(re.fullmatch(variant(n),functions[a][0]) for a in targets) for n in required):owner=current
        for address in sorted(targets):
            name=functions[address][0]
            if re.fullmatch(variant(callee),name) and owner is not None:
                return dict(pass_=True,path=[dict(address=hex(a),name=functions[a][0]) for a in path+[address]],
                    owner=hex(owner),metadata=list(required),scope='named linked calls only; no dataflow/runtime/RF proof')
            allowed=('submit','body_submit','ws63_service_tx_submit_periodic_fifo','submit_periodic') if body_transport else ('submit','submit_native')
            if len(path)<(6 if body_transport else 3) and address not in path and any(re.fullmatch(variant(n),name) for n in allowed):
                pending.append((path+[address],owner))
    return dict(pass_=False,path=[],owner=None,metadata=list(required),scope='missing bounded owning submit path')
