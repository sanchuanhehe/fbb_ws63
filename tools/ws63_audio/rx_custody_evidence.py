"""Versioned RXPD versus fixed-copy retirement; read-only, not RF/application proof.

Used by existing PCM/STOP tools, not a new device entry point. No retroactive
subtraction from legacy released counts. Requires an actual native version1
snapshot and unchanged legacy rows from the same selected boot.
"""
from secure_pcm_evidence import _row


def linked(assembly):
    """Actual getter/report/free instruction edges only, not runtime proof."""
    import re
    from stack_audit import instructions
    bodies={}
    for m in re.finditer(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S):
        bodies.setdefault(m[1],[]).append(m[2])
    def calls(name):
        if len(bodies.get(name,[]))!=1:raise ValueError('missing/ambiguous RX custody function '+name)
        return {m[1] for _,op,args in instructions(bodies[name][0]) if op in ('j','j16','jal','jal16','jalr')
            for m in [re.search(r'<([^>]+)>$',args)] if m}
    free=calls('receive_descriptor')
    if 'release_rx_descriptor' in free:free|=calls('release_rx_descriptor')
    checks={'actual_retired_task_getter':{'ws63_native_iob_rx_custody_read','osal_printk'}<=calls('rx_custody_report'),
        'getter_context_and_atomic_snapshot':{'osal_in_interrupt','__wrap_osal_irq_lock','__wrap_osal_irq_restore'}<=calls('ws63_native_iob_rx_custody_read'),
        'owned_RXPD_free': 'em_free_gle_rx_desc' in free}
    if not all(checks.values()):raise ValueError('actual RX custody instruction routes missing: '+repr(checks))
    return dict(scope='actual instruction routes only; host models cover count partitions, hardware still required',checks=checks,full_acceptance=False,hardware_execution=False)

FIELDS=('version parent result offered freed copied blocked stale invalid full quarantined copy_retired copy_cancelled '
        'binds unbinds saturated queued delivered used borrowed active_bindings irq').split()


def observe(data,version,parent):
    if type(version) is not int or version!=1 or type(parent) is not int or not 0<parent<2**32:
        raise ValueError('explicit RX custody version1 and parent required')
    q=_row(data,'RX_CUSTODY',' '.join(FIELDS),'PCM')
    n=_row(data,'RX_NATIVE','queued delivered released overflow invalid stale used irq','PCM')
    d=_row(data,'RX_DRAIN_NATIVE','version blocked_descriptors discarded_copies irq','PCM')
    checks=dict(complete_rows=False,identity=False,counter_range=False,descriptor_partition=False,
        actual_free_count=False,copy_partition=False,legacy_counters_match=False,one_binding_scope=False,
        all_owned_copies_retired=False,no_quarantined_descriptor=False)
    if q and n and d:
        checks['complete_rows']=(set(q)==set(FIELDS)|{'scope'} and
            set(d)==set('version blocked_descriptors discarded_copies irq scope'.split()))
        checks['identity']=(q['version']==d['version']==1 and q['parent']==parent and q['result']==q['irq']==n['irq']==d['irq']==0 and
            q['scope']=='component-lifetime' and d['scope']=='component-lifetime-not-air')
        checks['counter_range']=(q['saturated']==0 and
            all(0<=q[k]<2**32-1 for k in FIELDS if k not in ('result','version')) and
            all(0<=n[k]<2**32-1 for k in ('queued','delivered','released','overflow','invalid','stale','used')) and
            0<=d['blocked_descriptors']<2**32-1 and 0<=d['discarded_copies']<2**32-1)
        checks['descriptor_partition']=(q['offered']==q['freed']+q['quarantined'] and
            q['freed']==sum(q[k] for k in ('copied','blocked','stale','invalid','full')))
        checks['actual_free_count']=q['freed']==n['released']
        checks['copy_partition']=(q['copied']==q['queued']==q['copy_retired']+q['used'] and
            q['copy_retired']==q['delivered']+q['copy_cancelled'] and
            0<=q['borrowed']<=1 and q['borrowed']<=q['used']<=12)
        checks['legacy_counters_match']=(q['queued']==n['queued'] and q['delivered']==n['delivered'] and q['used']==n['used'] and
            q['blocked']==d['blocked_descriptors'] and q['copy_cancelled']>=d['discarded_copies'] and
            q['stale']+q['copy_cancelled']==n['stale'] and q['invalid']+q['quarantined']==n['invalid'] and q['full']==n['overflow'])
        # This normal two-stream observer has one component binding per boot.
        # Multiple/recovered owners need their own scope; never infer per-parent
        # retirement from this aggregate alone.
        checks['one_binding_scope']=(q['binds']==q['unbinds']==1 and q['active_bindings']==0)
        checks['all_owned_copies_retired']=q['used']==q['borrowed']==q['active_bindings']==0
        checks['no_quarantined_descriptor']=q['quarantined']==0
    return dict(version=1,scope=__doc__,checks=checks,record=q,native=n,drain=d,
        observation_pass=all(checks.values()),full_acceptance=False)
