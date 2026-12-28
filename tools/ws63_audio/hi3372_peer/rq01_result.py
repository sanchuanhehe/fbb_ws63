"""Offline supplement to rq01_observe.combined. Never an operator or exit gate.

Caller pins the complete RQ01 image/transaction, G readout and single T reset
slice. Keep every original field. Neither a queue projection nor a failed
stream's receipts grant normal closure, permission to read, or RF credit.
"""
import rq01_observe as rq

v = rq.review
maps, qr = v.frame_map, v.qr
INVALID = qr._INVALID + (maps._Unknown, FileNotFoundError)


def _normal_identity(j):
    """Additional join. Keep the old local/control and lifetime results separate."""
    a, t = j.get('association'), j['t']
    if not (a and t['quiet'] and t['identity']):
        return None
    b, ident = a['binding'], t['identity']
    return (all(a[k] for k in ('protected','labels','t_install','b2_queue'))
            and all(j['binding'][k] for k in ('g_paths_installed','g_member_linked','control_pair'))
            and all(w['checks']['same_owner'] for w in j['g']['windows'])
            and all(j['g']['paths'][k] == b[n] for k,n in (
                ('generation','g_generation'),('connection','g_connection'),('set','external_set'),
                ('label','label'),('group_handle','g_local_group'),('handle','g_handle')))
            and all(ident[k] == b[n] for k,n in (
                ('instant','instant'),('group','external_set'),('label','label'),
                ('member_slot','member_slot'),('acb','t_acb'),('peer','peer')))
            and t['start_scope']['instant'] == b['instant'])


def _silence(raw):
    """The specific generation-2 no-RX fault only. No old trial's packet counts."""
    v.window.marker(raw)
    v.need(raw.count(qr._PCM)==raw.count(b'[AUDIOPCM] BOOT ')==1 and
           raw.count(qr._BOOT)==raw.count(b'[AUDIOCTRL] BOOT ')==1 and
           not any(k in raw for k in (b'APP|exception:',b'Load access fault',b' SERVICE_CHANNEL_RETIRED ')),
           'unexpected T boot, exception or normal release')
    v.need(qr.pcm_boot_epoch(raw)[1]==raw.index(qr._PCM),'spliced or partial T boot')
    timing = qr._one(raw,'OPEN_TIMING',generation=1,epoch=1,role=1)
    t = v.t_windows(raw,timing)
    v.need(0 < timing['ready_us'] <= t['start_scope']['associated_us'] <= t['windows'][0]['source']['start_us'],
           'T READY/START timing')
    a,b = t['windows']
    n1,n2 = t['retire_track']['source_counts']
    n = n1+n2
    count = sum(w['rx']['received'] for w in (a,b))
    v.need((n1,n2)==(a['tx']['submitted'],b['tx']['submitted']),'wrong TX split')
    ends = []
    def one(tag, **checks):
        pos,_ = maps._one(raw,tag,**checks)
        ends.append(pos)
    one('END',node=2,fault=-8,received=count,submitted=n,skipped=0,rejected=0,sent=0,tx_error=n,
        bad=0,duplicate=0,consumed=count,zero=a['rx']['zero']+b['rx']['zero'])
    one('REARM_RETIRED',parent=1,session=1,fault=-8,submitted=n,received=count,state='parked',
        tx_used=0,rx_used=0,credits=2)
    one('TX_LEDGER',generation=1,valid=1,submitted=n,programmed=n,returned=n,collected=n,expired=0,cancelled=0)
    one('RX_CUSTODY',parent=1,offered=count,freed=count,copy_retired=count,quarantined=0,used=0,borrowed=0,
        binds=1,unbinds=1,active_bindings=0)
    one('FAULT_SOURCE_RUN',version=1,parent=1,session=1,generation=2,period_us=10000,fault=-8,dropped=0,
        **{k:b['source'][k] for k in qr._SOURCE})
    one('QUERY_TX_FINAL',version=1,parent=1,session=1,index=1,generation=2,valid=1,
        submitted=n2,dispatch=n2,unconfirmed=n2,invalid=0,completed=0,expired=0,cancelled=0,failed=0,
        credits=2,tx_used=0,rx_used=0)
    ends.append(maps._rows(raw,'QUERY_WINDOW')[0][0])
    v.need(ends == sorted(set(ends)),'T timeout record order')
    return dict(no_rx_us=t['no_rx_us'],first_stop=t['first_stop'],stop_count=t['stop_count'],
                normal_release=False, t_sources=[v.pair._t_source(i,t,w,True) for i,w in enumerate((a,b))],
                t_receivers=[v.pair._t_rx(a,True),dict(b['rx'],unique_indices=b['map']['t_indices'],
                                                      stop_recorded=False)],
                scope='Only the T generation-2 no-RX report and counts. No T exit or G retirement permission.')


def enrich(joint, raw, fetch):
    """Use only the exact input bytes passed to combined. Return a new mapping."""
    extra = dict(normal_transaction=_normal_identity(joint), t_silence=None,
                 matched_fault=None, errors={}, scope='Independent evidence only. No global verdict.')
    if not joint['t']['quiet']:
        try:
            extra['t_silence'] = _silence(raw)
        except INVALID as exc:
            extra['errors']['t_silence'] = str(exc)
        if extra['t_silence'] is not None:
            try:
                v.need(joint.get('association') is not None,'missing B0/B2 association')
                f = v.fault_ledgers(joint,raw,fetch)
                extra['matched_fault'] = {k:f[k] for k in ('segments','owners','g_final_credit',
                    'member_credit_before_down','late_host_return','group_removed','normal_release','scope')}
            except INVALID as exc:
                extra['errors']['matched_fault'] = str(exc)
    return dict(joint,rq01_supplement=extra)


def compare(fetch, raw):
    """Same verified 49-object getter and reset slice as rq01_observe.combined."""
    return enrich(rq.combined(fetch,raw),raw,fetch)
