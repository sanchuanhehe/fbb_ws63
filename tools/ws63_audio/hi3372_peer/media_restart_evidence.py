"""Read-only FangGe two-START receipts. No peer, radio or overall pass verdict.

The first snapshot is saved at rearm, without a release. The second contains
the cumulative ICB totals after retirement. Only the PCM bitmaps and callback
statistics are per-window. Keep the v1 parser's raw output intact.
"""
import struct

import media_evidence as m
import tx_handoff_restart as tx

NAMES = ('generation', 'conn', 'member')
INGRESS = ('entries', 'malformed', 'unbound', 'foreign', 'matched')
ICB = m.ICB_FIELDS.split()
SLOTS = list(range(300))


def _read(errors, key, fn):
    """Malformed or missing records do not erase independent observations."""
    try:
        return fn()
    except (KeyError, FileNotFoundError, ValueError, struct.error) as e:
        errors[key] = str(e) or type(e).__name__
        return None


def _bytes(fetch, key):
    raw = fetch(key)
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError('missing or nonbinary record')
    return raw


def _public(record):
    return {k: v for k, v in record.items() if k != 'prefix'} if record else None


def _window(fetch, prefix, ap, errors):
    def read(key, decoder):
        name = prefix + key
        return _read(errors, name, lambda: decoder(_bytes(fetch, name)))
    fg = read('media', m.media)
    cmd = read('media-methods', m.methods)
    if fg and 'before_start' not in fg:
        errors[prefix+'media'] = 'expected v2 media'
        fg = None
    if cmd and 'fresh' not in cmd:
        errors[prefix+'media-methods'] = 'expected v2 methods'
        cmd = None
    return dict(prefix=prefix, fangge=fg, methods=cmd,
                rx_lead=read('rx-lead', lambda raw: m.rx_lead(raw, fg)),
                boundary=read('media-boundary', lambda raw: m.boundary(raw, ap, fg)))


def _delta(c, baseline):
    d = {k: c[k] - (baseline[k] if baseline else 0) for k in ICB}
    if min(d.values()) < 0:
        raise ValueError('ICB reset or crossed snapshot')
    return d


def _settled(c, early):
    return early + sum(c[k] for k in ICB if k != 'status0')


def _only_stopping(c, baseline):
    if any(n for k, n in _delta(c, baseline).items() if k != 'stopping'):
        raise ValueError('new non-stopping decision after STOP')


def _icb_window(w, previous=None):
    """Reconcile one interval against cumulative, boot-wide ingress counts."""
    f, trace = w['fangge'], w['boundary']
    second = previous is not None
    if not (f and trace and trace['complete'] and f['bound'] and f['streaming'] == 3 and
            f['stopped'] == 1 and not f['fault'] and f['retired'] == int(second)):
        raise ValueError('missing live phases, STOP or interval fence')
    s = trace['samples']
    linked = s['source_linked']
    baseline, early = None, 0
    if second:
        if not previous.get('icb_interval') or previous['boundary']['identity'] != trace['identity']:
            raise ValueError('missing same-owner rearm boundary')
        prior = previous['boundary']['samples']['peer_stop_exit']
        baseline, early = previous['fangge']['icb'], previous['fangge']['before_start']
        # The old binding is still stopping at SOURCE_LINKED. accept_sink()
        # opens the new gate later. New packets can be freeing, never offered.
        if (any(linked[k] < prior[k] for k in INGRESS) or not linked['counts'] or
                not linked['stopping'] or linked['matched'] != _settled(linked['counts'], early)):
            raise ValueError('lost binding or unsettled packet across restart')
        _only_stopping(linked['counts'], baseline)
    elif linked['matched'] or linked['counts'] is not None or linked['stopping']:
        raise ValueError('unexpected binding before first START')
    before = f['before_start'] - early
    if before < 0:
        raise ValueError('before_start reset')
    base_n = _settled(baseline, early) if baseline else 0
    last = linked['counts']
    pending = {}
    bad, malformed = 0, 0
    for key in ('duplex_exit', 'local_stop_exit', 'peer_stop_exit'):
        row = s[key]
        c = row['counts']
        stop = key != 'duplex_exit'
        if not c or row['stopping'] != int(stop) or row['stopped'] != int(stop):
            raise ValueError('invalid ICB phase at '+key)
        _delta(c, last)
        d = _delta(c, baseline)
        n = row['matched'] - base_n
        p = n - _settled(d, before)
        if (not 0 <= p <= row['in_flight'] or (stop and p) or not m._start_counts(f, d, p) or
                not d['delivered'] + d['refused'] <= d['status0'] <= n - before):
            raise ValueError('unresolved ICB count at '+key)
        # Length rejects occur either before status or after it. Neither
        # class can decrease, even if the pending offer was just accepted.
        after = m._bad_sdu_length(d, p)
        if after < bad or d['invalid_length'] - after < malformed:
            raise ValueError('reclassified ICB decision at '+key)
        bad, malformed = after, d['invalid_length'] - after
        pending[key], last = p, c
    _only_stopping(last, s['local_stop_exit']['counts'])
    _only_stopping(f['icb'], last)
    counts = _delta(f['icb'], baseline)
    total = _settled(f['icb'], f['before_start'])
    if total > 0xffffffff or not m._start_counts(f, counts, 0):
        raise ValueError('invalid ending ICB counts')
    return dict(counts=counts, before_start=before, settled=total-base_n, pending=pending,
                end='retirement' if second else 'rearm', cumulative_settled=total,
                scope='Dispositions since preceding fence, including STOP rejects, not packet timing')


def _checks(w, paths, remote, number):
    f, cmd, lead, trace = (w[k] or {} for k in ('fangge', 'methods', 'rx_lead', 'boundary'))
    interval = w['icb_interval']
    owner = bool(trace and f and cmd and paths.get('initialized') and paths.get('ready') and
                 not paths.get('conflicts') and all(f[k] == cmd[k] for k in NAMES) and
                 all(trace['identity'][k] == paths.get(p) for k, p in zip(
                     (*NAMES, 'set', 'slot'), ('generation', 'connection', 'handle', 'set', 'label'))))
    start = bool(owner and m.start_reply(cmd, paths) and (number == 1 or not cmd['rechecked'])
                 and f['linked'] == f['bound'] == f['reply'] == 1 and f['streaming'] == 3)
    stop = bool(owner and remote and cmd['remote_stop'] == cmd['stopped'] == f['stopped'] == 1 and
                cmd['stop'] == dict(rc=0, responses=1, value='0402%02x00%02x00' % remote))
    phases = bool(owner and trace['complete'] and all(r['authorized'] for r in trace['samples'].values())
                  and not trace['samples']['source_linked']['stopped'] and not f['fault'])
    timed = False
    if phases and lead.get('complete'):
        s = trace['samples']
        timed = bool(cmd['end_us'] <= s['source_linked']['observed_us'] <= lead['begin']
                     and f['source_begin'] < f['source_end'] <= s['duplex_exit']['observed_us'])
    source = bool(timed and start and cmd['ran'] == 1 and f['generated'] == f['accepted'] == 300
                  and f['source_elapsed_us'] >= 3000000 and f['tx_indices'] == SLOTS
                  and 0 <= f['first_generated']-f['source_begin'] < 10000
                  and 2990000 <= f['last_generated']-f['source_begin'] < 3000000
                  and not any(f[k] for k in ('no_credit', 'sdk_reject', 'last_sdk', 'expired')))
    balanced = callbacks = consumption = False
    if interval:
        c = interval['counts']
        balanced = (len(f['tx_indices']) == f['accepted'] and len(f['rx_indices']) == f['valid'] and
                    len(f['sink_indices']) == f['consumed'] and
                    set(f['sink_indices']) <= set(f['rx_indices']) and
                    f['callbacks'] == f['valid']+f['invalid']+f['repeat'] == c['delivered']+c['refused'])
        callbacks = bool(balanced and start and phases and c['delivered'] == f['valid'] == 300
                         and not c['refused'] and not any(f[k] for k in
                         ('invalid', 'repeat', 'full', 'late', 'cancelled'))
                         and trace['samples']['source_linked']['observed_us'] <= f['first_callback']
                         <= trace['samples']['local_stop_exit']['observed_us'])
        # Pass only the interval-local inputs to the old 60 ms drain test.
        # Do not alter the retained retired/final_credit/available fields.
        consumption = bool(callbacks and f['last_consume'] <= trace['samples']['local_stop_exit']['observed_us']
                           and m.complete_sink(dict(f, balanced=balanced, icb=c)))
    edge = bool(stop and phases and cmd['closed'] == f['retired'] == number-1
                and (number == 2 or not f['final_credit']))
    return dict(same_owner=owner, start_reply=start, phases=phases, source_order=timed,
                stop=stop, boundary_state=edge, icb_interval=bool(interval), balanced=balanced,
                source=source, callbacks=callbacks, consumption=consumption)


def windows_report(fetch, paths, ap, first_icb=None, *, remote_aps=None, second_psn=tx.FRAMES):
    """Read the eight per-window records. Caller supplies independently known
    path/AP identities and, optionally, the raw or decoded first matching ICB.
    Missing first-* may mean that media is still window one. Never rebase it.
    """
    errors = {}
    tx.check_second_psn(second_psn)
    if remote_aps is not None and (not isinstance(remote_aps, tuple) or len(remote_aps) != 2 or
            any(type(n) is not int or not 0 < n <= 255 for n in remote_aps) or remote_aps[0] == remote_aps[1]):
        raise ValueError('invalid independent remote APs')
    if isinstance(first_icb, (bytes, bytearray)):
        first_icb = _read(errors, 'first-icb', lambda: m.icb(first_icb))
    a, b = [_window(fetch, p, ap or {}, errors) for p in ('first-', '')]
    first = a['fangge']
    for n, w in enumerate((a, b), 1):
        w['icb_interval'] = _read(errors, w['prefix']+'icb-interval',
                                  lambda: _icb_window(w, a if n == 2 else None))
        w['checks'] = _checks(w, paths or {}, remote_aps, n)
    # First-ever prefix only. The second START reuses the ICB binding, so
    # neither a first prefix nor an empty binding is expected in that window.
    prefix = _read(errors, 'first-disposition', lambda: m.icb_accounting(
        a['boundary'], first, first_icb))
    second = b['fangge']
    assigned = bool(first and second and a['checks']['same_owner'] and b['checks']['same_owner'] and
                    a['checks']['boundary_state'] and a['checks']['start_reply'] and
                    a['methods']['ran'] == first['linked'] == second['linked'] == 1)
    ordered = bool(assigned and b['checks']['phases'] and
                   0 < first['source_end'] < second['source_begin'] and
                   a['methods']['end_us'] < b['methods']['begin_us'] and
                   a['boundary']['samples']['peer_stop_exit']['observed_us'] <= b['methods']['begin_us'])
    for i, w in enumerate((a, b)):
        f = w['fangge']
        known = bool(f and (assigned if i else w['checks']['same_owner']))
        w['number'] = i+1 if known else None
        w['g_to_t'] = dict(ramp_origin=0x1001+4*i if known else None,
                           psn_base=second_psn*i if known else None,
                           source_complete=w['checks']['source'] if known else None,
                           peer_callbacks=None)
        # A shape check, not a T event identity. In particular the initial
        # prefix may precede either committed START and carries no callback proof.
        pairs = f['rx_dli_by_ramp'] if f else []
        offsets = sorted({(psn-i) & 65535 for i, psn in pairs})
        w['t_to_g'] = dict(dli_offsets_mod16=offsets, ramp_origin=0x8002+4*i if known else None,
                           callbacks_complete=w['checks']['callbacks'] if known else None,
                           consumption_complete=w['checks']['consumption'] if known else None,
                           peer_source=None)
    # With two full, consecutive per-ramp DLI runs, the accepted sequence
    # order is unique. The retained SDK watermark rejects a delta of zero or
    # >= 0x8000, but there may be a gap of unknown duration across STOP.
    step = None
    if ordered and all(w['checks']['callbacks'] and len(w['t_to_g']['dli_offsets_mod16']) == 1
                       for w in (a, b)):
        step = (second['rx_dli_by_ramp'][0][1] - first['rx_dli_by_ramp'][-1][1]) & 65535
    return dict(windows=[a, b], assigned=assigned, ordered=ordered, first_icb=_public(first_icb),
                rx_dli_step=step, rx_dli_watermark=None if step is None else 0 < step < 0x8000,
                first_disposition=prefix, errors=errors, media_pass=None,
                scope='G observations only. DLI by ramp is not arrival order. '
                      'fangge.balanced and available preserve the single-window decoder. '
                      'Use checks and icb_interval for window accounting.')


def _reverse(a, b, ap, rev, clock):
    """Only the second reverse ID/body survives. First admission is a clock
    latch, two callbacks and the code's rearm preconditions, not two raw IDs.
    """
    if not (rev and clock and clock['consistent'] and
            all(w['checks']['start_reply'] and w['checks']['source_order'] for w in (a, b))):
        return False
    first, second = a['methods'], b['methods']
    issued = first['fresh_us'] if first['rechecked'] else first['begin_us']
    return bool(rev['phase'] == 5 and rev['seen'] == 1 and rev['request'] == '030102' and
                rev['last_id'] == rev['request_id'] and rev['method'] == ap.get('method') != 0 and
                all(rev[k] == 2 for k in ('token', 'offered', 'taken', 'actions', 'action_ok',
                                          'posted', 'posted_ok')) and
                not any(rev[k] for k in ('expired', 'cancelled', 'duplicate', 'occupied', 'stale',
                                          'ambiguous', 'failed', 'reply_rc')) and
                0 < rev['armed_us'] <= first['begin_us'] <= issued <= clock['request_us']
                <= a['rx_lead']['begin'] < second['begin_us'] <= rev['received_us'] <= b['rx_lead']['begin'] and
                all(m.systick_origin(v, clock['hz']) is not None for w in (a, b)
                    for v in (w['methods']['begin_us'], w['methods']['end_us'], w['rx_lead']['begin'],
                              w['boundary']['samples']['source_linked']['observed_us'])))


def _resources(opening, paths, ap, member, tr, tail, a, b):
    owned = bool(paths.get('initialized') and member.get('initialized') and opening.get('initialized') and
                 all(member[k] == paths[k] for k in ('generation', 'connection', 'set', 'label', 'handle')) and
                 all(opening[k] == paths[k] for k in ('generation', 'connection')) and
                 all(w['checks']['same_owner'] for w in (a, b)))
    up = bool(owned and not any(member[k] for k in ('foreign', 'failed', 'create_rc')) and
              member['up'] == member['host_linked'] == opening['member_up'] == opening['opened'] == 1 and
              opening['method'] and (opening['source'], opening['sink']) == (1, 2) and
              opening['open'] == dict(call_rc=0, responses=1, value='020201000200') and
              ap.get('accepted') == ap.get('associated') == 3 and not ap.get('failed'))
    release = bool(up and not opening['pending'] and not opening['invalid'] and opening['released'] == 1
                   and opening['release'] == dict(call_rc=0, responses=1, value='050201000200'))
    # Both confirmed removal callbacks must still see the member linked.
    # The standalone path decoder also accepts a final callback after DOWN.
    paths_removed = bool(owned and paths.get('confirmed') and paths.get('retired') and
                         all(op['callback']['removal_phase'] == 1 for op in paths['operations'][2:]))
    retired = bool(owned and opening['member_retired'] == member['down'] == member['host_clear'] == 1
                   and member['last_state'] == 2 and ap.get('retired') == 1 and not ap.get('published')
                   and all(w['checks']['boundary_state'] for w in (a, b)))
    completions = tr.get('media_completions') or {}
    credit = bool(tr.get('credit_snapshots') and a['fangge']['initial_credit'] == 16)
    return dict(open_member=up, host_paths_removed=paths_removed, release_reply=release, retired=retired,
                credit_16=credit, member_credit=bool(completions.get('balanced')),
                final_event_before_down=bool(tail and tail['consistent'] and tail['delta_observed']
                                            and tail['order'] == 'down_after_event'),
                # Historical normal G release signature. Not a definition of every DOWN reason.
                down_matches_baseline=bool(owned and member['last_reason'] == 0x16))


def observe_restart(fetch, *, second_psn=tx.FRAMES):
    """fetch(key) -> bytes from one already verified boot. G only.

    The caller owns image and boot verification, T-side joins, native group
    clearance and the complete release/operational verdict.
    """
    tx.check_second_psn(second_psn)
    errors = {}

    def read(key, decoder):
        return _read(errors, key, lambda: decoder(_bytes(fetch, key)))

    ap = read('local-audio', m.local_audio) or {}
    paths = read('host-paths', lambda r: m.host_path_record(r, guarded=True)) or {}
    opening = read('native-open', m.native_open_record) or {}
    member = read('native-member', m.native_member_record) or {}
    rev = read('media-control', m.request)
    remote = (1, 2) if (opening.get('source'), opening.get('sink')) == (1, 2) else None
    out = windows_report(fetch, paths, ap, read('first-icb', m.icb), remote_aps=remote, second_psn=second_psn)
    a, b = out['windows']
    clock = read('media-clock', lambda raw: m.media_clock(raw, rev, a['boundary']))
    first = read('first-tx-icb', lambda raw: m.first_tx_icb(raw, paths))
    witness = bool(a['boundary'] and _read(errors, 'first-tx', lambda: m.tx_handoff(
        first, a['boundary']['identity'], a['fangge'])) and first['observed_us'] <= a['fangge']['source_end'])
    sources = (a['fangge'], b['fangge']) if out['assigned'] else None
    tr = _read(errors, 'transport', lambda: tx.observe_restart(
        lambda key: _bytes(fetch, key), paths, sources, second_psn=second_psn)) or {}
    completed = tr.get('media_completions')
    tail = read('media-credit-tail', lambda raw: m.member_tail(raw, completed, member))
    order = read('tx-first-order', lambda raw: tx.decode_first_order(
        raw, tr.get('tx_handoff'), tr.get('tx_dispatch'), completed))
    order_ok = bool(order and witness and first['psn'] == order['calls'][0]['psn'])
    if order and not order_ok:
        errors['first-order'] = 'first TX and order not both observed and matching'
    tr.update(tx_first_order=order, order_observed=order_ok)
    resources = _resources(opening, paths, ap, member, tr, tail, a, b)
    out['errors'].update(errors)
    checks = dict(ordered=out['ordered'], reverse_starts=_reverse(a, b, ap, rev, clock),
                  first_icb=bool((out['first_disposition'] or {}).get('consistent') and out['first_icb']),
                  first_tx_handoff=witness, order_observed=order_ok,
                  rx_dli_shape=out['rx_dli_watermark'] is True,
                  status0_matches_callbacks=all(w['icb_interval'] and
                      w['icb_interval']['counts']['status0'] == w['fangge']['callbacks'] for w in (a, b)),
                  transport_complete=bool(tr.get('transport_complete')),
                  windows_complete=bool(out['assigned'] and all(all(w['checks'].values()) for w in (a, b))),
                  resources_complete=all(resources.values()))
    out.update(paths=paths, local_ap=ap, opening=opening, member=member, reverse=rev, media_clock=clock,
               first_tx_icb=_public(first), transport=tr, credit_tail=tail, resources=resources, checks=checks,
               first_reverse_id=None, first_reverse_body=None,
               local_evidence_complete=not out['errors'] and all(checks.values()))
    return out
