"""Finite, default-OFF publication IRQ bracket; never a WCET/airtime/peer proof."""
from secure_pcm_evidence import _row


def observation(data,parent,version=0):
    if type(version) is not int or version not in (0,1):raise ValueError('typed atomic publication version0/1 required')
    marker=b'[AUDIOPCM] PUBLISH_ATOMIC_SCOPE '
    if not version:return dict(selected=False,observation_pass=marker not in data,full_acceptance=False)
    fields='version parent calls over_gate invalid maximum_us begin_us end_us generation ticket result gate_us payload fragments irq'
    r=_row(data,'PUBLISH_ATOMIC_SCOPE',fields,'PCM')
    checks=dict(unique=data.count(marker)==1,owner=False,finite_gate=False,maximum_identity=False)
    if r and all(type(r[k]) is int for k in fields.split()):
        checks['owner']=r['version']==1 and r['parent']==parent and r['irq']==0 and r.get('scope')=='capacity-to-metadata-return-bracket-not-WCET' and r['payload']==320 and r['fragments']==1 and r['gate_us']==400
        checks['finite_gate']=0<r['calls']<2**32 and r['over_gate']==r['invalid']==0 and 0<=r['maximum_us']<=400
        checks['maximum_identity']=0<r['begin_us']<=r['end_us']<2**64 and r['end_us']-r['begin_us']==r['maximum_us'] and 0<r['generation']<=2 and 0<r['ticket']<2**32 and -15<=r['result']<=0
    return dict(selected=True,checks=checks,record=r,observation_pass=all(checks.values()),scope='Finite inner bracket, excluding outer lock/restore and TCXO endpoint overhead. No IRQ/ROM WCET, CPU bound, RF or delivery success claim.',full_acceptance=False)


def linked(assembly,build):
    import re
    from kernel_context_evidence import selected_functions,image_layout
    from relay_budget_evidence import _sites
    names=('submit_periodic','ws63_native_tx_capacity_get','submit_input','ws63_tx_submit_owned','ws63_tx_copy_input',
        'ws63_service_tx_prepare','ws63_service_tx_publish','ws63_service_tx_abort',
        'osal_irq_lock','osal_irq_restore',
        'gle_sm_link_is_authenticated','gle_sm_link_is_encrypted','gle_dm_secu_link_find_by_handle')
    layout=image_layout(build);actual=[]
    for n in names:
        choices=[f['name'] for f in layout['functions'] if f['name']==n or f['name'].startswith(n+'.constprop.')]
        if len(choices)!=1:raise ValueError('one sized publication function required: '+n)
        actual.append(choices[0])
    chosen={n:v for n,v in zip(names,selected_functions(layout,assembly,actual).values())};b={n:v['instructions'] for n,v in chosen.items()}
    sites=lambda n,t:_sites(b[n],t)
    checks=dict(one_outer_lock=len(sites(names[0],'__wrap_osal_irq_lock'))==1,one_outer_restore=len(sites(names[0],'__wrap_osal_irq_restore'))==1,
        actual_capacity=bool(sites(names[0],names[1])),before_native_lease=bool(sites(names[0],names[5])),
        commit_or_abort=bool(sites(names[0],names[6]) and sites(names[0],names[7])),
        bounded_native_input=bool(sites(names[0],'ws63_native_tx_submit_input_window')),
        actual_final_owner=bool(sites(names[2],names[3])),final_native_copy=bool(sites(names[3],names[4])),
        no_direct_blocking_clock_alloc_log=not any(re.search(r'<[^>]*(?:printk|alloc|clock_latch|task_clock|LOS_Event|delay)[^>]*>',a) for n in names for _,op,a in b[n] if op in ('jal','jal16','call','j','j16','tail')))
    checks.update(actual_kernel_lock=len(sites('osal_irq_lock','ArchIntLock'))==1,
        actual_kernel_restore=len(sites('osal_irq_restore','ArchIntRestore'))==1,
        security_queries_do_not_unlock=not any(op in ('jalr','csrw','csrs','csrc','csrsi','csrci') or
            re.search(r'<[^>]*(?:irq|IntUnlock|Event|delay|alloc)[^>]*>',arg) for n in names[-3:] for _,op,arg in b[n]))
    # NOTYPE architecture labels have no ELF FUNC size. Accept only these two
    # complete fixed instruction stubs, including their terminal RET. No data
    # scan, arbitrary function extent or inferred list traversal bound.
    from stack_audit import instructions
    code=instructions(assembly);syms={}
    for line in (build/'symbols.txt').read_text().splitlines():
        p=line.split()
        if p and p[-1] in ('ArchIntLock','ArchIntRestore','__wrap_osal_irq_lock','__wrap_osal_irq_restore'):
            if p[-1] in syms:raise ValueError('ambiguous architecture label')
            syms[p[-1]]=int(p[0],16)
    architecture={}
    for n,size,expected in (('ArchIntLock',12,[('csrr','a0,mstatus'),('li','t0,8'),('csrc','mstatus,t0'),('ret','')]),
            ('ArchIntRestore',6,[('csrw','mstatus,a0'),('ret','')]),
            ('__wrap_osal_irq_lock',4,[('j16',f"{chosen['osal_irq_lock']['address']:x} <osal_irq_lock>")]),
            ('__wrap_osal_irq_restore',4,[('j16',f"{chosen['osal_irq_restore']['address']:x} <osal_irq_restore>")])):
        if n not in syms:raise ValueError('missing architecture IRQ label')
        stub=[p for p in code if syms[n]<=p[0]<syms[n]+size];architecture[n]=stub
        checks[n+'_exact_fixed_stub']=[(op,arg) for _,op,arg in stub]==expected
    if not all(checks.values()):raise ValueError('publication link witnesses: '+repr(checks))
    return dict(checks=checks,selected=chosen,architecture_fixed_stubs=architecture,scope='Exact ELF FUNC call witnesses only; branch ordering/outer restore exercised by actual C tests. Existing Controller/libc/crypto ABI audits still required. Not complete ROM/IRQ WCET.',full_acceptance=False)
