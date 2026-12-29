"""Read-only supplemental counts. Retain strict verdicts, never qualify a capture."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pair_delivery as pair
from pair_delivery import SERIAL, ledger, need


def cancellations(f):
    """Require agreement between the unmodified STOP deltas, current and lifetime assembler."""
    native = f['native']
    checkpoints = native['records']['CYCLE_TRANSPORT']
    rows = f['legacy']['rx_ownership']['rows']
    out = []
    for i,(p,t) in enumerate(zip(native['deltas'],checkpoints,strict=True)):
        prior = checkpoints[i-1] if i else {}
        x = t['rx_cancelled']-prior.get('rx_cancelled',0)
        mapped = t['rx_mapped_total']-prior.get('rx_mapped_total',0)
        clock = t['clock_errors_total']-prior.get('clock_errors_total',0)
        tx = f['stopped_tx_reject_archive']['records'][i]
        reject = f['timing']['records']['CYCLE_REJECT'][i]
        expected = dict(cancelled=x,accepted=p['push_attempts'],delivered=p['dispatch_valid'],expired=p['dispatch_late'])
        need(t['index'] == i and t['rx_epochs'] == i+1 and t['generation'] == tx['generation'] == reject['generation'] ==
             f['timing']['records']['CYCLE_RX'][i]['generation'] and 0 <= x < 2**32-1 and
             p['push_accepted'] == p['dispatches']+x and p['dispatches'] == p['dispatch_valid']+p['dispatch_late'] and
             clock == tx['clock_sample']+p['push_other'] and tx['clock_sample'] == tx['clock'] and
             mapped == p['push_accepted']+p['push_late'] and mapped+p['push_other'] == p['push_attempts'] and
             p['dispatch_late'] == reject['host_late'], 'unproven periodic gap')
        for k,v in expected.items():
            name = 'rx_'+k
            need(t[name]-prior.get(name,0) == v and
                 (not i or (rows['RX_PERIODIC_TOTAL'][k] == t[name] and rows['RX_PERIODIC'][k] == v)),
                 'crossed assembler snapshot '+k)
        out.append(x)
    need(len(out) == rows['RX_PERIODIC_TOTAL']['epochs'] == 2 and not rows['RX_PERIODIC_TOTAL']['active'],
         'missing retirement')
    return out


def local(raw,b,build,policy):
    f = b['formal']
    counts = cancellations(f)
    try:
        d = pair.board_summary(raw,b,build,policy)
    except ValueError as error:
        if str(error) != 'RX assembler archive cancelled' or not sum(counts):
            raise
        # Strict assembler refused. Only collect independent sender and STOP readings.
        tx = ledger.tx_notification_checks(raw)
        need(tx['pass'] and ledger.consumption_observation(raw)['pass'] and all(f['checks'].values()),
             'missing independent retirement')
        ledger_rows = f['native']['records']['CYCLE_NATIVE']
        need(all(x['paused'] and x['free'] == 2 and not (x['queued'] or x['inflight'] or x['done'])
                 for x in ledger_rows), 'not paused at both STOPs')
        outcome, = tx['outcomes']
        d = pair.timing_counts(raw,b,build,policy,ledger_rows[0]['parent'],outcome['unconfirmed'])
        d.update(outcomes=outcome,strict_board_rejection=str(error))
    d.update(selection=b['selection'],periodic_cancel_before_dispatch=counts)
    return d


def direction(s,peer,logs,r,meta,local_data):
    f,t = (r['boards'][k]['formal'] for k in (s,peer))
    p = ledger.periodic_pipeline(logs[peer],logs[s],parent=t['native']['records']['CYCLE_NATIVE'][0]['parent'],
        peer_parent=f['native']['records']['CYCLE_NATIVE'][0]['parent'],
        last_good_version=meta[peer]['pcm_rx_last_good_version'])
    need(p['observation_pass'],'unclosed custody')
    c = p['counts']
    service = ledger._row(logs[peer],'RX_SERVICE','seen pushed push_failed foreign prestart stopped faulted stale invalid irq','PCM')
    gates = {k:service[k] for k in ('foreign','prestart','stopped','faulted','stale','invalid')}
    need(not service['irq'] and sum(gates.values()) == c['before_BODY_UNCLASSIFIED'] and
         service['seen'] == sum(gates.values())+service['pushed']+service['push_failed'], 'receiver gate mismatch')
    windows = []
    for i,x in enumerate(local_data[peer]['periodic_cancel_before_dispatch']):
        reason = None
        try:
            ledger.segment(f,t,i)
        except ValueError as err:
            if not x or str(err) != 'additional periodic outcome or parent delta mismatch':
                raise
            reason = str(err)
        tx = f['stopped_tx_reject_archive']['records'][i]
        src = f['timing']['streams'][i]
        rx = t['timing']['streams'][i]['rx']
        app = t['timing']['app_distributions'][i]
        owner = f['source_owner']['records'][i]
        q = t['native']['deltas'][i]
        need(owner['next'] == owner['skipped']+src['generated'] and tx['generation'] == src['generation'] and src['generated'] >= tx['attempts'] ==
             tx['accepted']+tx['rejected'] and tx['accepted'] >= q['push_attempts'] and
             q['dispatch_valid'] == rx['accepted'] == rx['delivered'] == app['samples'] and
             rx['delivered'] == rx['consumed']+rx['cancel_after']+rx['expire_after'] and
             rx['consumed'] == rx['returned'] and not (rx['return_invalid'] or rx['cancel_before'] or rx['expire_before']), 'RX or source closure')
        windows.append(dict(index=i,tx_generation=src['generation'],rx_generation=app['generation'],
            skipped=owner['skipped'],span_us=src['actual_source_span_us'],generated=src['generated'],cancel_before_transport=src['generated']-tx['attempts'],
            tx_expired=tx['expired'],tx_other=tx['rejected']-tx['expired'],accepted=tx['accepted'],pushes=q['push_attempts'],
            admission_late=q['push_late'],clock_reject=q['push_other'],periodic_cancel_before_dispatch=x,
            dispatch_late=q['dispatch_late'],formal=rx['delivered'],callback_cutoff=app['cutoff'],
            consumed=rx['consumed'],zero=rx['zero'],cancel_after=rx['cancel_after'],expire_after=rx['expire_after'],
            source_jobs=pair.phases(f['source_distribution'],dict(index=i,tx_generation=src['generation'],counts=src)),
            strict_segment_rejection=reason))
    totals = {k:sum(w[k] for w in windows) for k in windows[0]
              if k not in ('index','tx_generation','rx_generation','span_us','strict_segment_rejection','source_jobs')}
    need(all(totals[k] == c[j] for k,j in (
        ('accepted','peer_native_programmed'),('periodic_cancel_before_dispatch','periodic_cancel_before_dispatch'),
        ('admission_late','Host_admission_late'),('dispatch_late','Host_dispatch_late'),
        ('clock_reject','RX_clock_rejected'),('formal','formal_valid'))) and
        totals['pushes'] == c['RX_mapped']+c['RX_clock_rejected'] == service['pushed']+service['push_failed'] and
        local_data[s]['outcomes'] == dict(completed=0,unconfirmed=totals['accepted'],expired=totals['tx_expired'],
            cancelled=totals['cancel_before_transport'],failed=totals['tx_other']), 'lifetime mismatch')
    return dict(windows=windows,totals=totals,lifetime=c,service_gates=gates)


def counts(name,seal,g,*pins):
    need(len(pins)==2 and name not in (pair.DUE,pair.IDLE), 'explicit candidate required')
    strict_failure = None
    try:
        pair.review(name,seal,g=g,builds_sha=pins)
    except ValueError as error:
        if str(error) not in ('not the pinned single boot','RX assembler archive cancelled'):
            raise
        strict_failure = str(error)
    r,meta,builds,logs,ids = pair.load(name,seal,g,pins,memory_prefix=True)
    boards = {}
    for s,b in r['boards'].items():
        sel = b['selection']
        need(sel['selected_sha256'] == sha256(logs[s]).hexdigest() and sel['serial']==s,'selected digest')
        boards[s] = local(logs[s],b,builds[s],meta[s]['pcm_service_timing_policy'])
        boards[s].update(role='GT'[b['role']],build_manifest_sha256=b['build_manifest_sha256'])
    return dict(version=1,campaign=name,seal=seal,input_pins=ids,strict_reader_rejection=strict_failure,
        original={k:r[k] for k in ('pass','periodic_chain_observed','periodic_restart_lifecycle_observed','full_acceptance')},
        first_packet_matches={d['source_node']:d['same_first_packet_witness'] for d in r['directions']},
        boards=boards,directions={a+'-to-'+b:direction(a,b,logs,r,meta,boards) for a,b in (SERIAL,SERIAL[::-1])},
        scope='Supplemental counts by START only. No per-frame or RF attribution.',full_acceptance=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate',nargs=5,required=True,
        metavar=('SEALED_FOLDER','SUMS_SHA','G_SERIAL','G_MANIFEST_SHA','T_MANIFEST_SHA'))
    print(json.dumps(counts(*parser.parse_args().candidate),sort_keys=True,indent=2,allow_nan=False))
