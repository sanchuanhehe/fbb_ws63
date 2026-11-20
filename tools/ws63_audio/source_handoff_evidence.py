"""Cold existing-slot handoff ledger; no media, time-bound or RF pass."""
from secure_pcm_evidence import _row


def internal_observation(data,parent,version=0):
    if type(version) is not int or version not in (0,1):raise ValueError('typed internal handoff revision0/1 required')
    marker=b'[AUDIOPCM] INTERNAL_HANDOFF_POLICY '
    if not version:return dict(selected=False,observation_pass=marker not in data,full_acceptance=False)
    policy=_row(data,'INTERNAL_HANDOFF_POLICY','version parent own_reason urgent_mask allowed_due irq','PCM')
    due=_row(data,'SOURCE_DUE_SCOPE','parent allowed invalid saturated','PCM')
    ledger=observation(data,1,parent)
    checks=dict(unique=data.count(marker)==1,owner=bool(policy and all(policy[k]==v for k,v in
        dict(version=1,parent=parent,own_reason=32,urgent_mask=24,irq=0).items())),
        due_counter=bool(policy and due and due['parent']==parent and due['invalid']==due['saturated']==0 and
            0<=policy['allowed_due']<=due['allowed']<2**32),
        original_control_resume=ledger['observation_pass'],exercised=bool(policy and policy['allowed_due']>0))
    return dict(selected=True,checks=checks,observation_pass=all(checks.values()),record=policy,handoff=ledger,
        scope='Internal follow-up source eligibility, not submit/air/peer success. Original Host control-resume ledger mandatory.',full_acceptance=False)


def observation(data,version,parent):
    marker=b'[AUDIOCTRL] SOURCE_HANDOFF '
    if type(version) is not int or version not in (0,1):
        return dict(observation_pass=False,reason='typed handoff revision required')
    if not version:
        return dict(version=0,observation_pass=marker not in data,full_acceptance=False)
    row=_row(data,'SOURCE_HANDOFF','version parent yields resumes stale controls pending errors irq','CTRL')
    checks=dict(unique=data.count(marker)==1,ledger=bool(row and row['version']==1 and row['parent']==parent and
        row['yields']>0 and row['resumes']==row['controls']==row['yields'] and
        row['stale']==row['pending']==row['errors']==row['irq']==0 and row.get('owner')=='existing-host-slot'))
    return dict(version=1,checks=checks,observation_pass=all(checks.values()),record=row,
        scope='cold continuation counts, not scheduler response/PCM quality/WCET/RF',full_acceptance=False)


def internal_reason_witness(code):
    """Pinned OR -> same-word store -> original event write, with rollback."""
    import re
    gates=[]
    for i,(address,op,arg) in enumerate(code[:-2]):
        m=re.fullmatch(r'(\w+),(\w+),(32|0x20)',arg)
        if op!='ori' or not m:continue
        store,call=code[i+1:i+3]
        sw=re.fullmatch(re.escape(m[1])+r',(.+)',store[2])
        if store[1]!='sw' or not sw or call[1] not in ('jal','jal16','call') or not call[2].endswith('<LOS_EventWrite>'):continue
        memory=sw[1];old=m[2]
        loads=[j for j,(_,o,a) in enumerate(code[:i]) if o=='lw' and a==old+','+memory]
        if not loads or any(o=='sw' and a.endswith(','+memory) for _,o,a in code[loads[-1]+1:i]):continue
        if any(o in ('jal','jal16','jalr','call') or
            (not o.startswith('b') and o not in ('sw','sh','sb') and a.split(',')[0]==old)
            for _,o,a in code[loads[-1]+1:i]):continue
        if not any(o=='sw' and a==old+','+memory for _,o,a in code[i+3:]):continue
        gates.append(dict(address=address,word=memory,previous_register=old))
    if len(gates)!=1:raise ValueError('unique internal reason store/event/rollback witness required')
    return gates[0]


def linked(assembly,build,*,internal=False):
    """Sized ELF function call witnesses, not complete CFG scheduling proof."""
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('ws63_audio_control_poll','pcm_handoff_try','ws63_native_work_defer_control',
           'audio_pcm_endpoint_handoff_ready')
    chosen=selected_functions(image_layout(build),assembly,names)
    b={n:v['instructions'] for n,v in chosen.items()}
    checks=dict(root_fresh_eligibility=len(_sites(b[names[0]],names[3]))==1,
        root_handoff=len(_sites(b[names[0]],names[1]))==1,
        helper_existing_slot=len(_sites(b[names[1]],names[2]))==1,
        checked_kernel_event=len(_sites(b[names[2]],'LOS_EventWrite'))==1,
        no_new_enqueue_or_log=not any(re.search(r'<[^>]*(?:printk|alloc|fsm_event|free)[^>]*>',a)
            for n in names[1:] for _,_,a in b[n]))
    if not all(checks.values()):raise ValueError('source handoff link witnesses failed: '+repr(checks))
    if internal:
        checks['internal_reason_store_event_rollback']=bool(internal_reason_witness(b['ws63_native_work_defer_control']))
    return dict(scope=linked.__doc__,checks=checks,selected=chosen,
        whole_CFG_proven=False,hardware_execution=False,full_acceptance=False)
