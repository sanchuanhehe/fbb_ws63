"""Cold existing-slot handoff ledger; no media, time-bound or RF pass."""
from secure_pcm_evidence import _row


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


def linked(assembly,build):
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
    return dict(scope=linked.__doc__,checks=checks,selected=chosen,
        whole_CFG_proven=False,hardware_execution=False,full_acceptance=False)
