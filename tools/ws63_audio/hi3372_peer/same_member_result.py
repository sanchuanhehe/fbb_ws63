"""Two normal STARTs on one FangGe G / WS63 T member. Offline evidence only.

joint(fetch,raw) takes G objects from one boot and a reset-bounded T UART slice.
The caller must verify both builds/boots, the parent and B0/B2 transaction, G
installation and final group removal. No air result or global pass is computed.
Indices are inferred by the endpoint's full public 320-byte ramp check, never by
cross-device clocks. The two boards' local handles and sequence origins differ.
"""
import struct

import media_restart_evidence as ge
import query_restart as qr

N, PERIOD = 300, 10000
SLOTS = set(range(N))


def _last_control(fetch):
    """One retained G server slot. The first reverse request ID is not stored."""
    try:
        raw = fetch('control')
        if not isinstance(raw, (bytes, bytearray)) or not ge.m.checked(raw, 100, 0x54434350):
            raise ValueError('missing G control')
        r = ge.m.fields(raw, 12, 'phase callbacks_rc add_rc method_rc event_rc route_rc start_rc '
                       'start_status start_events invalid generation connection requests denied '
                       'malformed reply_rc replies busy')
        r.update(ge.m.fields(raw, 84, 'service method event request', 'H'))
        r.update(ge.m.fields(raw, 92, 'server reply_length', 'B'))
        if r['reply_length'] > 6:
            raise ValueError('control reply extent')
        r['reply'] = raw[94:94+r['reply_length']].hex()
        return r, None
    except (KeyError, FileNotFoundError, ValueError, struct.error) as exc:
        return None, str(exc)


def _t_checks(t, raw):
    # read_t preserves partial rows on failure. Validate each independent
    # layer with its own original reader before using those rows in a join.
    if not t['quiet']:
        return None, None
    if not t['errors']:
        return True, True
    checks = []
    for observe in (qr._decisions, qr._data):
        scratch = dict(t, windows=[dict(w) for w in t['windows']], ledger=dict(t['ledger']))
        try:
            observe(raw, scratch)
            checks.append(True)
        except qr._INVALID:
            checks.append(False)
    return tuple(checks)


def _binding(g, t, ctrl, error, decisions):
    ap, op, p = g['local_ap'], g['opening'], g['paths']
    rev, ident = g['reverse'] or {}, t['identity'] or {}
    operations = p.get('operations', [])
    paths = bool(p.get('ready') and not p.get('conflicts') and len(operations) == 4
                 and all(x['confirmed'] for x in operations[:2]))
    linked = bool(g['resources']['open_member'] and paths and
                  all(ap[k] == p[name] for k, name in zip(
                      ('generation','conn','member','set','slot'),
                      ('generation','connection','handle','set','label'))))
    # Local G AP property handles 20,21 are distinct from the AS IDs 1,2.
    endpoints = bool(ident and linked and op['method'] == ident['local_method'] == 17
                     and (ap['source'], ap['sink']) == (20, 21)
                     and ap['method'] == rev.get('method') == ident['remote_method'] == 22
                     and (op['source'], op['sink']) == (1, 2))
    same_group = bool(ident and linked and p['set'] == ident['group'] and
                      p['label'] == ident['label'] == ident['member_slot'] == 0)
    last = None if ctrl is None else bool(
        linked and ctrl['generation'] == p['generation'] == rev.get('request_generation') and
        ctrl['connection'] == p['connection'] == rev.get('request_conn') and
        ctrl['phase'] == 2 and ctrl['start_events'] == 1 and
        0 < ctrl['service'] < ap['source'] < ap['sink'] < ctrl['method'] < ctrl['event'] < 65535 and
        ctrl['method'] == ap['method'] and ctrl['requests'] == ctrl['replies'] == 2 and
        ctrl['request'] == rev.get('request_id') == rev.get('last_id') and
        ctrl['reply'] == '03010200' and not any(ctrl[k] for k in
        ('callbacks_rc','add_rc','method_rc','event_rc','route_rc','start_rc','start_status',
         'invalid','denied','malformed','reply_rc','busy')))
    methods = [w['methods'] or {} for w in g['windows']]
    retry = bool(decisions and methods[0].get('rechecked') == len(t['start_decisions'])-2
                 and methods[1].get('rechecked') == 0)
    paired = bool(same_group and endpoints and last and retry and g['checks']['reverse_starts']
                  and g['ordered'] and all(w['checks']['start_reply'] for w in g['windows']))
    return dict(g_control=ctrl, g_control_error=error, g_control_last=last, g_first_reverse_id=None,
                g_paths_installed=paths, g_member_linked=linked, methods_and_aps=endpoints,
                group_label_slot=same_group, t_start_decisions=decisions, first_retry_agrees=retry,
                reverse_starts=g['checks']['reverse_starts'], ordered=g['ordered'],
                control_pair=paired, scope='Conditional on outer parent and B0/B2 verification')


def _life(g, t, binding):
    r = g['resources']
    return dict(g_resources=r, g_paths_installed=binding['g_paths_installed'],
                g_open=r['open_member'], g_host_paths_removed=r['host_paths_removed'],
                g_release=r['release_reply'], g_member_retired=r['retired'],
                g_credit_snapshots=r['credit_16'], g_member_event9=r['member_credit'],
                g_event9_before_down=r['final_event_before_down'],
                g_host_hci_a4_credit=g['checks']['transport_complete'],
                t_normal_exit=t['quiet'], t_ready_and_installed=True if t['quiet'] else None,
                t_two_drains_and_retired=True if t['quiet'] else None,
                t_release_reply_and_channel_retired=True if t['quiet'] else None,
                t_credit_restored=all(w['tx']['credits'] == 2 and not w['tx']['tx_used']
                                      and not w['tx']['credit_errors'] for w in t['windows'])
                                  if t['quiet'] else None,
                t_tx_retire_track=bool(t['retire_track']) if t['quiet'] else None,
                g_group_removed=None,
                scope='T normal exit requires the full ordered lifecycle. Missing T proof leaves individual states unknown.')


def _g_source(i, g, w, *, second_psn=N):
    f, lead = w['fangge'], w['rx_lead'] or {}
    if not f or w['number'] != i+1:
        return None
    sdk = f['tx_indices']
    counted = len(sdk) == f['accepted'] <= f['generated'] <= N
    tr = g['transport']
    h, d = tr.get('tx_handoff'), tr.get('tx_dispatch')
    confirmed = a4 = None
    if d and d['comparable'] and h:
        hand, host = h['windows'][i], d['windows'][i]
        a4 = hand['returned_ok_indices']
        confirmed = bool(counted and a4 and
                         all(host[k+'_indices'] == sdk for k in ('host','hci','returned')) and
                         hand['entered_indices'] == a4 == sdk and not hand['late_indices'])
    gate = bool(lead.get('complete') and w['checks']['source_order'])
    delta = first = None
    witness = g['first_tx_icb'] if i == 0 else None
    if witness and gate and witness['length']:
        delta = witness['observed_us'] - lead['begin']
        first = bool(g['checks']['first_tx_handoff'] and counted and sdk and
                     witness['psn'] == sdk[0] and
                     max(lead['observed'], f['first_generated'], lead['due']+sdk[0]*PERIOD)
                     <= witness['observed_us'] <= f['source_end'])
    return dict(generated=f['generated'], accepted=f['accepted'], expired=f['expired'],
                no_credit=f['no_credit'], rejected=f['sdk_reject'], sdk_indices=sdk if counted else None,
                sdk_bitmap_counted=counted, psn_base=i*second_psn, returned_a4_indices=a4,
                host_hci_a4_match=confirmed, full_source=w['checks']['source'],
                actual_source_span_us=f['generation_span_us'], source_elapsed_us=f['source_elapsed_us'],
                origin_us=f['source_begin'], end_us=f['source_end'], first_us=f['first_generated'],
                last_us=f['last_generated'], lead_gate=gate, rx_lead_us=lead['due']-lead['begin'] if gate else None,
                callbacks_before_generation=lead['callbacks'] if gate else None,
                unique_before_generation=lead['valid'] if gate else None,
                consumed_before_generation=lead['consumed'] if gate else None,
                first_callback_from_lead_us=f['first_callback']-lead['begin'] if gate and f['first_callback'] else None,
                first_a4_from_lead_us=delta, first_a4_not_early=first,
                first_a4_in_returned_bitmap=(witness.get('psn') in a4
                                             if witness and a4 is not None else None),
                first_a4_scope='First Host call of the installation only. No second-window A4 clock or RF timestamp.')


def _t_source(i, t, w, data_ok):
    if not w:
        return None
    s, x = w['source'], w['tx']
    track = t['retire_track']
    n = x['submitted']
    bounded = bool(data_ok and not s['clock_errors'] and 0 <= n <= s['generated'] <= N and
                   (not s['generated'] or s['first_index'] <= s['last_index'] < N))
    all_submitted = bool(bounded and n == N and not x['skipped'] and not x['rejected'] and
                         s['first_index'] == 0 and s['last_index'] == N-1)
    # No TX bitmap on T. Exactly N generated and accepted with zero skips
    # identifies the full scheduled set. Tickets are not ramp indices.
    elapsed = s['stop_observed_us']-s['origin_us']
    full = bool(all_submitted and s['stop_kind'] == 1 and elapsed >= N*PERIOD and
                0 <= s['first_us']-s['origin_us'] < PERIOD and
                (N-1)*PERIOD <= s['last_us']-s['origin_us'] < N*PERIOD)
    return dict(generated=s['generated'], submitted=n, skipped=x['skipped'], rejected=x['rejected'],
                first_index=s['first_index'] if s['generated'] else None,
                last_index=s['last_index'] if s['generated'] else None,
                bounds_checked=bounded, all_submitted=all_submitted, full_source=full,
                actual_source_span_us=w.get('actual_source_span_us') if data_ok else None,
                source_elapsed_us=elapsed if data_ok and elapsed >= 0 else None,
                origin_us=s['origin_us'], first_us=s['first_us'], last_us=s['last_us'],
                stop_observed_us=s['stop_observed_us'], stop_kind=s['stop_kind'], public_end_us=s['end_us'],
                tx_outcomes={k:x[k] for k in ('sent','errors','unconfirmed','failed','expired','cancelled')},
                retired_tickets=track['source_counts'][i] if track else None)


def _t_rx(w, data_ok):
    if not w:
        return None
    r, tail = w['rx'], w['tail']
    m = w.get('map') if data_ok else None
    row = m['row'] if m else {}
    indices = m['t_indices'] if m else None
    content = (len(indices) == r['delivered'] == r['received'] == N and not r['bad_rx']) if m else None
    clean = not any(r[k] for k in ('cancel_before','cancel_after','expire_before','expire_after'))
    consumed = (r['valid_consumed'] == r['consumed'] == N and not r['zero'] and
                not r['bad_consume']) if data_ok else None
    return dict(callbacks=r['delivered'], valid=r['received'], invalid=r['bad_rx'],
                unique_indices=indices, unique=len(indices) if m else None,
                missing_slots=sorted(SLOTS-set(indices)) if m else None,
                duplicates=row.get('dup'), outside=row.get('outside'), reordered=row.get('reorder'),
                seq_changes=row.get('changes'), seq_first_change=m['first_change'] if m else None,
                seq_base=m['sequence_base'] if m else None,
                full_callback_content=content,
                consumed=r['consumed'], valid_consumed=r['valid_consumed'], bad_consume=r['bad_consume'],
                zero=r['zero'], consume_indices=None,
                valid_consumption_count_300=consumed, full_consumption=content and consumed and clean,
                stop_cancel_before=tail['cancel_before'], cancel_after=r['cancel_after'],
                expire_before=r['expire_before'], expire_after=r['expire_after'],
                stop_expired=tail['expired'], stop_eligible=tail['eligible'], stop_consumed=tail['consumed'],
                cancel_before=r['cancel_before'], no_cancel_or_expire=clean,
                scope='T consumption revalidates PCM but retains counts only. No consumption bitmap.')


def _g_rx(i, w):
    f = w['fangge']
    if not f or w['number'] != i+1:
        return None
    got, played = set(f['rx_indices']), set(f['sink_indices'])
    # receive_pcm marks a unique verified offer before slot admission.
    # stats.invalid and stats.late also include consume-time incidents.
    bad = f['callbacks']-f['valid']-f['repeat']
    counted = len(got) == f['valid'] and 0 <= bad <= f['invalid']
    sink = len(played) == f['consumed'] and played <= got
    interval = w['icb_interval']
    icb = interval['counts'] if interval else {}
    accounted = bool(counted and icb and icb['delivered']+icb['refused'] == f['callbacks'])
    return dict(callbacks=f['callbacks'], valid=f['valid'], invalid=bad if counted else None,
                combined_invalid=f['invalid'], duplicates=f['repeat'], unique=len(got),
                bitmap_counted=counted, icb_accounted=accounted,
                unique_indices=sorted(got) if counted else None, missing_slots=sorted(SLOTS-got) if counted else None,
                before_start=interval['before_start'] if interval else None, stopping=icb.get('stopping'),
                icb_delivered=icb.get('delivered'), icb_refused=icb.get('refused'),
                icb_duplicate=icb.get('duplicate'), icb_stale=icb.get('stale'),
                icb_status0=icb.get('status0'),
                full_callback_content=bool(accounted and f['callbacks'] == len(got) == N),
                full_admission=w['checks']['callbacks'], dli_offsets_mod16=w['t_to_g']['dli_offsets_mod16'],
                consumed=f['consumed'], valid_consumed=f['consumed'], zero=f['zeros'],
                bad_consume=f['invalid']-bad if counted else None, full=f['full'], late=f['late'],
                cancelled=f['cancelled'], consume_indices=sorted(played) if sink else None,
                callback_not_consumed=sorted(got-played) if counted and sink else None,
                full_consumption=w['checks']['consumption'],
                scope='G valid counts unique verified offers before admission. Cancellation includes slot races and fault clearance.')


def _forward(src, rx, bound):
    if not (bound and src and rx and src['sdk_indices'] is not None and rx['unique_indices'] is not None):
        return None
    sdk, got = set(src['sdk_indices']), set(rx['unique_indices'])
    a4 = src['returned_a4_indices']
    return dict(sdk_callback_overlap=sorted(got & sdk), accepted_not_received=sorted(sdk-got),
                received_without_acceptance=sorted(got-sdk), receiver_subset=got <= sdk,
                received_without_a4_return=sorted(got-set(a4)) if a4 is not None else None,
                accepted_bitmap_equal=bool(sdk and got == sdk),
                full_content_coverage=bool(got == sdk == SLOTS and rx['full_callback_content']),
                scope='In-window content-index comparison. Missing at T has no assigned loss stage.')


def _backward(src, rx, bound):
    if not (bound and src and rx and src['bounds_checked'] and rx['unique_indices'] is not None):
        return None
    # An incomplete T submission count is not a bitmap. Distinguish a
    # contradiction (even the maximum possible overlap is too small) from
    # an unobserved identity, including when the sink bitmap is empty.
    got, n = set(rx['unique_indices']), src['submitted']
    possible = set(range(src['first_index'], src['last_index']+1)) if src['generated'] else set()
    known = SLOTS if src['all_submitted'] else (set() if n == 0 else None)
    subset = got <= possible and len(got) <= n
    return dict(compatible_counts_and_range=subset,
                unique_above_submitted=max(0, len(got)-n),
                outside_generated_range=sorted(got-possible),
                submitted_not_received_bounds=[max(0,n-len(possible & got)), min(n,len(possible-got))],
                submitted_set_known=known is not None,
                submitted_not_received=sorted(known-got) if known is not None else None,
                received_without_submission=sorted(got-known) if known is not None else None,
                full_content_coverage=bool(known == got == SLOTS and rx['full_callback_content']),
                scope='T has no submission bitmap. Bounds concern unique content only. No ticket to DLI or RF mapping.')


def joint(fetch, raw, *, second_psn=N):
    """Return JSON-ready local receipts plus independent per-window comparisons."""
    g = ge.observe_restart(fetch, second_psn=second_psn)
    t = qr.read_t(raw)
    decisions, data = _t_checks(t, raw)
    ctrl, error = _last_control(fetch)
    binding = _binding(g, t, ctrl, error, decisions)
    windows = []
    for i, gw in enumerate(g['windows']):
        tw = t['windows'][i] if t['quiet'] else None
        decision = t['start_decisions'][-2+i] if decisions else None
        ctl = dict(paired=binding['control_pair'], g_window=gw['number'],
                   g_start=gw['checks']['start_reply'], g_stop=gw['checks']['stop'],
                   g_stopped_edge=gw['checks']['boundary_state'],
                   t_generation=tw['generation'] if tw else None,
                   t_start_operation=decision['operation'] if decision else None,
                   t_stop_token=tw['tail']['token'] if tw else None,
                   t_tail_associated=bool(tw['tail']['associated']) if tw else None,
                   t_restarted_us=tw['tail']['restarted_us'] if tw else None,
                   t_released_us=tw['tail']['released_us'] if tw else None)
        gs, tr = _g_source(i, g, gw, second_psn=second_psn), _t_rx(tw, data)
        ts, gr = _t_source(i, t, tw, data), _g_rx(i, gw)
        windows.append(dict(number=i+1, control=ctl,
            g_to_t=dict(origin=0x1001+4*i, source=gs, receiver=tr, comparison=_forward(gs,tr,ctl['paired'])),
            t_to_g=dict(origin=0x8002+4*i, source=ts, receiver=gr, comparison=_backward(ts,gr,ctl['paired']))))
    return dict(g=g, t=t, binding=binding, lifecycle=_life(g,t,binding), t_data_validated=data,
                windows=windows, rf=None, scope='Each direction and window stands alone. '
                'Local completion or content agreement is not RF proof. No cross-clock timing or global verdict.')
