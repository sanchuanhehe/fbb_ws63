"""Versioned RXPD versus fixed-copy retirement; read-only, not RF/application proof.

Used by existing PCM/STOP tools, not a new device entry point. No retroactive
subtraction from legacy released counts. Requires an actual native version1
snapshot and unchanged legacy rows from the same selected boot.
"""
import hashlib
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


def periodic_pipeline(data,peer,*,parent,peer_parent,last_good_version=0):
    """Retired one-PDU320/10ms BODY count partitions, never per-frame causes.

    Inputs must be the two already selected boot windows of ONE campaign.
    Reuse wire, custody, clock and periodic readers. A local mapped-count gap
    is not the TX-to-RXPD boundary: clock rejection happens after FIFO delivery.
    No original verdict is read, modified or waived by this observation.
    """
    import re
    from business_review_evidence import decode_wire
    from service_timing_evidence import periodic_cause_observation
    from rx_clock_evidence import observation as clock_observation
    if any(type(g) is not int or not 0<g<2**32 for g in (parent,peer_parent)):
        raise ValueError('explicit selected local/peer parent generations required')
    custody=observe(data,1,parent)
    causes=periodic_cause_observation(data,parent)
    clock=clock_observation(data,parent,version=3,pair_version=1,last_good_version=last_good_version)
    ready=_row(data,'SERVICE_CHANNEL_READY','generation epoch role associated tx rx observed_generation irq','CTRL')
    other=_row(peer,'SERVICE_CHANNEL_READY','generation epoch role associated tx rx observed_generation irq','CTRL')
    body=_row(data,'BODY_TRANSPORT','version parent epoch role business body mic irq','CTRL')
    peer_body=_row(peer,'BODY_TRANSPORT','version parent epoch role business body mic irq','CTRL')
    tx=_row(peer,'TX_LEDGER','generation valid submitted programmed returned cancelled expired security collected free queued inflight done irq','PCM')
    end=_row(data,'END','node fault received consumed zero bad duplicate irq','PCM')
    checks=dict(custody=custody['observation_pass'],periodic=causes['ledger_consistent'],
        clock=clock['observation_pass'],same_selected_channel=False,one_PDU_periodic_geometry=False,
        peer_native_retired=False,formal_boundary=False,clock_partition=False,nonnegative_boundaries=False,
        count_closure=False)
    counts={};decoded=None
    if ready and other and body and peer_body and tx and end:
        wires=[]
        for raw in (data,peer):
            line=re.findall(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_READY [^\r\n]*\r?$',raw,re.M)
            match=re.search(rb'(?:^| )wire=([0-9a-f]{112})(?: |\r?$)',line[0]) if len(line)==1 else None
            wires.append(match[1].decode() if match else None)
        checks['same_selected_channel']=bool(wires[0] and wires[0]==wires[1] and
            ready['generation']==body['parent']==parent and other['generation']==peer_parent and
            peer_body['parent']==peer_parent and peer_body['epoch']==other['epoch'] and
            peer_body['role']==other['role'] and peer_body['irq']==0 and
            ready['role'] in (0,1) and other['role']==1-ready['role'] and
            ready['epoch']==body['epoch'] and ready['epoch']>0 and other['epoch']>0 and
            ready['associated']==other['associated']==3 and
            all(r[k]==1 for r in (ready,other) for k in ('tx','rx')) and
            all(r['observed_generation']==r['generation'] for r in (ready,other)) and
            ready['irq']==other['irq']==body['irq']==0 and body['role']==ready['role'])
        try:
            if wires[0]:decoded=decode_wire(wires[0])
            checks['one_PDU_periodic_geometry']=bool(decoded and all(b['version']==2 and
                (b['business'],b['body'],b['mic'])==(320,323,4) and
                b.get('source')=='software-body-only' and b.get('native')=='opaque' for b in (body,peer_body)) and
                decoded['group_interval']==80 and decoded['events']==1 and all(
                    decoded[f'{side}_{key}']==value for side in ('first','second') for key,value in
                    (('adaptation',0),('sdu',320),('period_us',10000),('pdu',327),('new_packets',1),('flush',1))))
        except (ValueError,TypeError):pass
        checks['peer_native_retired']=bool(tx['generation']==other['epoch'] and tx['valid']==1 and tx['irq']==0 and
            tx['submitted']==tx['programmed']==tx['returned']==tx['collected'] and tx['free']==2 and
            all(type(v) is int and 0<=v<2**32-1 for v in tx.values()) and
            not any(tx[k] for k in ('cancelled','expired','security','queued','inflight','done')))
        p=causes['fragments'];d=causes['sdus'];q=custody['record'];c=clock['scope_record']
        if q and c and checks['custody'] and checks['periodic'] and checks['clock']:
            counts=dict(peer_native_programmed=tx['programmed'],native_RX_offered=q['offered'],
                native_TX_to_RX_offered_UNKNOWN=tx['programmed']-q['offered'],
                native_RX_blocked=q['blocked'],native_RX_stale=q['stale'],native_RX_invalid=q['invalid'],
                native_RX_full=q['full'],native_copy_cancelled=q['copy_cancelled'],
                before_BODY_UNCLASSIFIED=q['delivered']-p['attempts'],
                RX_clock_rejected=c['task_failed']+c['project_failed'],
                RX_mapped=c['succeeded'],Host_admission_late=p['late'],
                admission_full=p['full'],admission_invalid=p['invalid'],admission_duplicate=p['duplicate'],
                admission_stale=p['stale'],admission_clock=p['clock'],
                periodic_cancel_before_dispatch=p['accepted']-d['dispatches'],
                Host_dispatch_late=d['host_late'],dispatch_invalid=d['invalid'],dispatch_incomplete=d['incomplete'],
                formal_valid=d['valid'])
            checks['formal_boundary']=(end['fault']==end['bad']==end['duplicate']==end['irq']==0 and
                d['valid']==end['received'] and 0<=end['consumed']<=end['received'])
            checks['clock_partition']=(c['attempts']==p['attempts'] and
                c['attempts']==c['succeeded']+c['task_failed']+c['project_failed'] and
                counts['RX_clock_rejected']==p['other'])
            checks['nonnegative_boundaries']=all(type(n) is int and 0<=n<2**32-1 for n in counts.values())
            checks['count_closure']=(tx['programmed']==sum(n for k,n in counts.items()
                if k not in ('peer_native_programmed','native_RX_offered','RX_mapped')) and
                tx['programmed']-c['succeeded']==sum(counts[k] for k in (
                    'native_TX_to_RX_offered_UNKNOWN','native_RX_blocked','native_RX_stale','native_RX_invalid',
                    'native_RX_full','native_copy_cancelled','before_BODY_UNCLASSIFIED','RX_clock_rejected')))
    return dict(version=1,checks=checks,counts=counts,observation_pass=all(checks.values()),
        local_parent=parent,peer_parent=peer_parent,wire=decoded,
        scope='One retired selected paired320B/10ms single-PDU BODY count ledger. Before-BODY aggregate is unclassified, not necessarily prestart. TX-to-offered UNKNOWN is not air loss; no per-frame, zero-fill, RF, clock calibration or quality proof.',
        raw_input_sha256=hashlib.sha256(data).hexdigest(),
        peer_input_sha256=hashlib.sha256(peer).hexdigest(),
        all_clock_failure_details_complete=clock['all_failure_details_complete'],
        per_frame_attribution=False,RF_proven=False,full_acceptance=False)


def main():
    import argparse,json
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Offline selected-boot BODY count boundaries; no device access or quality waiver')
    parser.add_argument('local_selected',type=Path)
    parser.add_argument('peer_selected',type=Path)
    parser.add_argument('--parent',type=int,required=True)
    parser.add_argument('--peer-parent',type=int,required=True)
    parser.add_argument('--rx-last-good',nargs='?',const=1,default=0,type=int,choices=(1,2),
        help='local manifest revision; bare switch selects legacy revision 1')
    args=parser.parse_args()
    result=periodic_pipeline(args.local_selected.read_bytes(),args.peer_selected.read_bytes(),
        parent=args.parent,peer_parent=args.peer_parent,last_good_version=args.rx_last_good)
    print(json.dumps(result,indent=2,sort_keys=True))
    return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
