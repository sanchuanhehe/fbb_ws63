"""Public, offline FT1 packet attribution after sealed CDC1 review.

The schedule is a hypothesis. Nothing here turns it into a hardware or PCM
witness. No files are read and no decoder or admission threshold is changed.
"""

from collections import Counter

import coupler_ft1 as ft
from coupler_ft1 import require


def slot(s):
    return s['event'], s['role'], s['mhz']


def matches(p, s, folded):
    spacing = ft.RATE // 1_000_000
    return (p['seed'] == s['seed'] and (p['centre_mhz'] == s['mhz'] or
            folded and (s['mhz'] - p['centre_mhz']) % spacing == 0))


def supports(valid, slots, folded):
    """Union over policies. Order only is a necessary condition, not a gap model."""
    loose = [set() for p in valid]
    ordered = [set() for p in valid]
    for choices in slots.values():
        options = [[s for s in choices if matches(p, s, folded)] for p in valid]
        for index, xs in enumerate(options):
            loose[index].update(map(slot, xs))
        # A candidate must have both a strictly earlier feasible prefix and
        # a strictly later feasible suffix. Never combine different map policies.
        for i in range(1, len(options)):
            prev = min((s['nominal_us'] for s in options[i-1]), default=float('inf'))
            options[i] = [s for s in options[i] if s['nominal_us'] > prev]
        for i in reversed(range(len(options)-1)):
            after = max((s['nominal_us'] for s in options[i+1]), default=-1)
            options[i] = [s for s in options[i] if s['nominal_us'] < after]
        for index, xs in enumerate(options):
            ordered[index].update(map(slot, xs))
    return loose, ordered


def predict(p, direct, folded_fits, slots):
    """Predict by scan from the others. Do not select a fit using the omitted header."""
    predictions = set()
    for folded, fits in ((False,direct),(True,folded_fits)):
        if not fits:
            return None
        for fit in fits:
            ref = fit['assignment'][0]
            used = {s['nominal_us'] for s in fit['assignment']}
            t = ref['nominal_us'] + (p['start'] - ref['scan'])/16
            hits = [s for s in slots[fit['policy']] if s['nominal_us'] not in used
                    and abs(s['nominal_us']-t) <= 125]
            if len(hits) != 1 or not matches(p, hits[0], folded):
                return None
            predictions.add(slot(hits[0]))
    return next(iter(predictions)) if len(predictions) == 1 else None


def holdout(i, valid, table, slots, expected):
    others = valid[:i] + valid[i+1:]
    if len(others) < 2 or expected is None:
        return None
    return predict(valid[i], ft.align(others, table), ft.align(others, table, folded=True),
                   slots) == slot(expected)


def control_only(summary, slots):
    """Project weaker A3 views against the strong fits, never the reverse."""
    out = []
    for p in summary['packets']:
        if p['reserved'] or p['status'] not in ('empty_control','bad_data'):
            continue
        guess = None
        if summary['conditional_slots']:
            guess = predict(p, summary['direct_fits'], summary['modulo16_fits'], slots)
        others = [s for s in summary['conditional_slots'] if guess and s['event'] == guess[0]
                  and s['role'] != guess[1] and s['seed'] == p['seed']]
        pair = None
        if len(others) == 1:
            other, = others
            opposite, = [s for s in summary['direct_fits'][0]['assignment']
                         if s['event'] == other['event'] and s['role'] == other['role']]
            if opposite['mhz'] == guess[2]:
                delta = (other['start']-p['start']) * (1 if guess[1]=='G' else -1)
                pair = dict(other_scan=other['start'], t_minus_g_scans=delta,
                            t_minus_g_us=delta/16, g_rx_enabled=None)
        out.append(dict(scan=p['start'], bin_mhz=p['centre_mhz'], status=p['status'],
                        length=p['length'], model_only=guess, conditional_opposite=pair))
    return out


def packet_matrix(summary, table, identity, instrument):
    """A3 SN and whitening do not uniquely identify a group (10002 §§6.4–6.5,6.10)."""
    sync = identity['sync']
    require(ft.RATE == 16_000_000 and instrument['samples'] == ft.SCANS
            and summary['relative_gate_us'] == 125 and table
            and sync == ft.encode(identity['pid'], 0), 'unbound FT1 review')
    require(all(e['event'] == i and e['g_tick'] == (identity['anchor']+80*i) & ((1<<30)-1)
                and e['seed'] == (64 | (e['g_tick'] & 63)) for i,e in enumerate(table)),
            'incomplete or unrelated 10 ms schedule')
    views = {(v['channel'], v['start'], v['centre_mhz']): v for v in summary['observations']}
    require(len(views) == len(summary['observations']), 'duplicate ADC view')
    slots = {k: list(ft.locations(table, k)) for k in table[0]['g_rf']}
    valid = [p for p in summary['packets'] if p['status'] == 'crc24' and p['crc24']['installed']
             and p['length'] > 0 and not p['reserved'] and not p['empty']]
    witness = summary['conditional_slots']
    require(len(valid) == summary['installed_candidates'] and
            (not witness or len(valid) == len(witness) >= 2), 'inconsistent CDC1 fit')
    direct, direct_order = supports(valid, slots, False)
    folded, folded_order = supports(valid, slots, True)
    matrix = []
    for i,p in enumerate(valid):
        per_view = []
        for ch in p['views']:
            v = views[ch,p['start'],p['centre_mhz']]
            require(ft.profile(v) == ft.profile(p) and v['crc24'] == p['crc24'] and
                    v['inspected_scans'] == p['frame_scans'] and v['status'] == 'crc24',
                    'mixed dual-channel evidence')
            per_view.append({k:v[k] for k in ('channel','rail_words','sync_errors','preamble_errors')})
        assignment = None
        evidence = None
        if witness:
            assignment = summary['direct_fits'][0]['assignment'][i]
            e, role, mhz = slot(assignment)
            require((e,role,p['start']) == tuple(witness[i][k] for k in ('event','role','start'))
                    and assignment['scan'] == p['start'] and matches(p,assignment,False)
                    and slot(assignment) in direct_order[i], 'inconsistent event association')
            m = table[e]
            t_mhz = 2402 + m['t_rf']
            evidence = dict(event=e, model_role=role, model_first_sender=role=='G',
                            scheduled_mhz=mhz, t_model_mhz=t_mhz, t_revision=m['revision'],
                            tick=m['g_tick'], residual_us=assignment['delta_us'],
                            # A T receive status can never identify T's own transmission.
                            t_receive_class_same_event=m['descriptor'] if role=='G' else None,
                            t_programmed_tickets_same_event=[r['ticket'] for r in summary['first_pd']
                                    if role=='T' and r['programmed']==e])
        matrix.append(dict(scan=p['start'], end=p['span']['end'], bin_mhz=p['centre_mhz'],
                           filter_edge=p['span']['centre_on_filter_edge'], views=per_view,
                           a3={k:p[k] for k in ('seed','kind','empty','tx','rx','flow','async_flag','length')},
                           crc24=p['crc24'], direct_alone=len(direct[i]), folded_alone=len(folded[i]),
                           ordered_direct=sorted(direct_order[i]), ordered_folded=sorted(folded_order[i]),
                           conditional=evidence, held_out_match=holdout(i,valid,table,slots,assignment),
                           actual_sender=None, actual_mhz=None, actual_group=None, did=None,
                           pd_identity=None, mic_verified=False, media_identity=None))
    return dict(version=1, sync=sync, lo_mhz=2441, bins_mhz=ft.CENTRES, adc_hz=ft.RATE,
                sample_loss=instrument['sample_loss'], absolute_clock_error_us=None,
                distinct_crc_inputs=len(set(identity['crc_inputs'].values()))==2,
                view_status=dict(Counter(v['status'] for v in views.values())),
                fitted_packets=len(witness), held_out_matches=sum(r['held_out_match'] is True for r in matrix),
                packets=matrix, control_only=control_only(summary, slots),
                unique_hardware_joins=0, unique_pcm_joins=0,
                scope='Gate 125 us. Order-only candidates ignore spacing and retain map alternatives. '
                      'Held-out matches assume a single open and continuous samples. A3 has no DID, '
                      'absolute group, LQI or PCM sequence. Neither RX port proves direction.')
