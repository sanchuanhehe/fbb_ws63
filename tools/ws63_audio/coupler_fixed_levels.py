#!/usr/bin/env python3
"""Offline RX_LABEL control and sealed 2441 MHz boot A/B diagnostics. No device operations.

The caller independently freezes each new trial, plan and observation digest.
A fitted slot describes a conditional schedule, never a verified RF to PCM join.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json

import numpy as np

import coupler_ft1_labels as labels
import duplex_events
import passive_fixed as manual
import query_rx_map as callback_map
import query_restart as uart
import rx_phase_transfer as phase
import tx_flush_first

media, ft, require, fields = labels.media, labels.ft, labels.require, labels.fields
ADC, G, T = media.ADC, media.G, media.T
TRIALS = {f'hi3372-boot-{a}-20261228': a for a in ('a', 'b')}
PROFILE = manual.fixed_dual_profile(40, 0)
IQ = dict(center_hz=2441000000, sample_hz=16000000, analog_bandwidth_hz=10000000, manual_gain_db=0)
POSITIONS = 'a50a8ca8f12e0cfa43ef1df080d20d8a30a8b0a2092c23defe82c44f489a0135'
SNAPSHOTS = frozenset('''ap-read connection control host-paths install-check local-audio media
media-completions media-credit-tail media-loss-tail media-methods native-controller native-group native-member
native-member-hci native-open owner-cancel owner-groups owner-invalid owner-list owner-paths owner-stop
rx-lead services source-identity tx-dispatch tx-handoff first-icb'''.split())


class Selected(media.Archive):
    """Open only fixed data paths. Do not walk the trial or follow paths from metadata."""
    def __init__(self, trial, seal, plan_sha):
        self.legacy = trial == labels.NAME
        if self.legacy:
            require((seal, plan_sha) == (labels.SEAL, labels.PLAN), 'wrong historical pins')
        else:
            require(trial in TRIALS and all(type(h) is str and media.cdc.HASH.fullmatch(h)
                    for h in (seal, plan_sha)) and len({labels.SEAL, labels.PLAN, seal, plan_sha}) == 4,
                    'unbound A/B trial')
        self.root = phase.ROOT/trial
        self.plan_sha, self.seal = plan_sha, seal
        self.guard = self.ac2 = True
        manifest = labels.receipt.regular(self.root/'SHA256SUMS')
        require(manifest.stat().st_nlink == 1 and ft.sha(manifest) == seal, 'seal mismatch')
        self.index, self.checked = {}, set()
        for line in manifest.read_text().splitlines():
            digest, name = line.split('  ', 1)
            require(media.cdc.HASH.fullmatch(digest) and name.startswith('./') and
                    not {'', '.', '..'}.intersection(name[2:].split('/')) and
                    name[2:] not in self.index, 'invalid seal entry')
            self.index[name[2:]] = digest
        require(self.index.get('plan.json') == plan_sha, 'different plan')

    def file(self, name, expected=None):
        require(name in self.index and labels.receipt.regular(self.root/name).stat().st_nlink == 1,
                'unsealed or shared input')
        return super().file(name, expected)


def profile(p, trial):
    fields(p, ws63_trial=trial, hi3372_trial=trial, controller=labels.receipt.SIGNATURE,
           role_order='FangGe G / WS63 23121309 T', vendor_tx_retire_version=1, vendor_rx_label_version=1,
           vendor_slot_trace_version=1, pcm_bytes=320, interval_us=10000, receive_first_us=400000,
           stock_bandwidth=1, rounds=1, retry=0, diagnostic_only=True, performance_eligible=False)
    media.iq.check_auxiliary(p, required=True)
    if trial == labels.NAME:
        labels.check_plan(p)
        return
    arm = TRIALS[trial]
    fields(p, boot_arm=arm, sle_only_boot_version=0 if arm == 'a' else 2,
           signed=labels.MEMBER_SIGNED, vendor_flush_first_version=1)


def check_masks(raw, owner, rows):
    result = {f'm{mask:03x}': sum((r['r10'] & 0x180) == mask for r in rows)
              for mask in (0, 128, 256, 384)}
    n = len(rows)
    expected = dict(version=1, parent=owner['parent'], epoch=owner['epoch'], handle=owner['handle'],
                    rows=n, omitted=0, returned=n, **result, irq=0)
    mark = b'TX_PD10_SCOPE'
    header = b'[AUDIOPCM] '+mark+b' '+' '.join(f'{k}={v}' for k, v in expected.items()).encode()
    require(raw.count(mark) == 1 and 0 <= raw.rfind(b'TX_FLUSH_FIRST_BLOCK') < raw.index(mark)
            < raw.find(b'TX_LEDGER') and any(x in (header+b'\r\n', header+b'\n')
            for x in raw.splitlines(keepends=True)), 'different TXPD+10 population or scope')
    return result


def g_callbacks(endpoint, fetch, rows):
    """Only a real G callback with matching ramp and DLI PSN can be indexed by a T event."""
    rx, sink = endpoint['rx_indices'], endpoint['sink_indices']
    fields(endpoint, callbacks=len(rx), valid=len(rx), consumed=len(sink), invalid=0, repeat=0)
    require(rx == sorted(set(rx)) and sink == sorted(set(sink)) and set(sink) <= set(rx)
            and all(0 <= i < len(rows) for i in rx), 'unbound ramp')
    expected = [[i, rows[i]['event']] for i in rx]
    fields(endpoint, rx_dli_by_ramp=expected)
    if rx:
        fields(media.cdc.media.icb(fetch('first-icb')), generation=endpoint['generation'], pb=0, ts=0,
               status=0, handle=endpoint['member'], length=320, sequence=expected[0][1])
    return {e: dict(ramp=i, consumed=i in sink) for i, e in expected}


GUARD = '919fd91f6b8e97fa19fc6a0d736ee10d6846b849bef8e4bfa296056832625bce'
INSTALL = {
    'a': (0x197000, '73f3d35454904ba5d8bc02736a8da4a7ebee23415c4ab7e325c03a47c40f484c',
          '1f07b00d245da3fe726f1a3fee3b11686cdd9050537a5f6273ce2fbf62fff6c3'),
    'b': (0x196fc0, 'd94dc970fa16c7c607cee5aae222bf6cdc7f4bbcdbbd91f4e61a67d01351d3d4',
          'c8cab2bb19694bd65ba3d8897a2b932db7c7e588198d077d6933310c9377de60')}


def readback(a, p, g):
    """The AP1 receipt is bound to the deployment pair. The G/T session has its own plan."""
    name = 'readback309/result.json'
    end = 0x3c8000 if a.legacy else 0x3ca000
    expected = p['readback_309_expected']
    r = a.row(name)
    fields(r, trial=a.root.name, serial='23121309', openocd_exit=0, scope=[0x230000,end],
           bytes_read=end-0x230000, whole_range_matches=True, sha256_read=expected)
    fields(g, t_result_sha256=a.index[name], flash_sha256=p['fangge_after'])
    data = a.file('readback309/application.bin', expected).read_bytes()
    require(len(data) == r['bytes_read'], 'AP1 readback extent')
    if a.legacy:
        fields(r, plan_sha256=a.plan_sha, cpu_running_before_and_after=True,
               same_signed_image=True, erased_pad=True)
        n = r['signed_image_length']
    else:
        arm = TRIALS[a.root.name]
        n, signed, manifest = INSTALL[arm]
        bound = p['pair_sha256']
        require(type(bound) is str and media.cdc.HASH.fullmatch(bound) and bound != a.plan_sha,
                'missing independent deployment binding')
        fields(p, boot_arm=arm, ws63_signed=signed)
        fields(a.row(T+'result.json'), installation_receipt=a.index[name])
        app, guard = data[:0x197000], data[0x197000:]
        require(app[n:] == b'\xff'*(len(app)-n) and sha256(guard).hexdigest()==GUARD,
                'changed application padding or guard')
        digest = sha256(app).hexdigest()
        fields(r, step='readback309', plan_sha256=bound, observed_running=True,
               previous_verified_prefix=False, guard_page_matches=True, guard_page=GUARD, application_sha256=digest)
        fields(a.row('installed.json'), plan_sha256=bound, trial=a.root.name, boot_arm=arm,
               sle_only_boot_version=0 if arm=='a' else 2, serial='23121309', complete_readback=True,
               read_scope=r['scope'], application_scope=[0x230000,0x3c7000], manifest=manifest,
               signed=signed, length=n, application=digest, package=p['ws63_package'], elf=p['ws63_elf'],
               expected_readback=expected, guard_sha256=GUARD, t_result_sha256=a.index[name],
               t_signed_sha256=signed, t_flash_sha256=expected)
    require(0 < n <= len(data) and sha256(data[:n]).hexdigest() == p['ws63_signed'],
            'different signed T image')


def descriptors(raw, mapped, tx, rows, pair, legacy):
    """Public local RXPD/TXPD and T callbacks. Never identify a waveform by its payload length."""
    owner = (tx['scope']['parent'],tx['epoch'],int(ft.one(raw,'QUERY_VENDOR_RADIO')['acb']),tx['handle'])
    _, packets = media.stage.t_stages(raw, owner)
    require(packets['complete'], 'incomplete descriptor observation')
    classes = duplex_events.descriptor_axis(mapped['event_track'], packets['rx']['rows'])
    for t, p in zip(rows, packets['tx']['rows'], strict=True):
        fields(p, event=t['event'], offset=t['pd'], valid=True, length=324)
    if legacy:
        return classes, None
    local = callback_map.decode(raw)
    require(local is not None, 'missing T callback bitmap')
    fields(local['row'], parent=1, session=1, generation=1, fault=0)
    ws = media.cdc.media.ws63(raw)
    context = dict(ws63=ws, tx_selection=tx, binding=pair['binding'])
    try:
        samples = callback_map._local(raw,local)
        actual = callback_map._events(raw,local,samples,context,mapped,classes)
    except callback_map._Unknown as exc:
        raise ValueError('unbound T callback axis') from exc
    g = pair['fangge']
    sdk = g['endpoint']['tx_indices']
    require(sdk == sorted(set(sdk)) and set(local['t_indices']) <= set(sdk)
            and g['dispatch']['comparable'] and all(data[k] == sdk for data, keys in
            ((g['handoff'],('entered','returned_ok')), (g['dispatch'],('host','hci','returned'))) for k in keys),
            'T ramp outside G source or dispatch evidence')
    end, = ws['END']
    fields(end, received=len(actual), bad=0, duplicate=0, fault=0)
    return classes, dict(ramp_by_event=dict(actual), consumed=end['consumed'], zero=end['zero'])


def local(a, p):
    obs = a.row(T+'result.json')
    fields(obs, serial='23121309', image=p['ws63_signed'], package_sha256=p['ws63_package'],
           readback_sha256=p['readback_309_expected'])
    name = T+'23121309.uart.bin'
    whole = a.file(name).read_bytes()
    marker = a.row(T+'announce-request.json')
    raw = media.active_uart(whole, obs, marker)
    cuts = media.stage.t.label_status_boundaries(whole, obs['reset_boundary']['offset'])
    require(cuts == {k:v['uart_offset'] for k,v in a.row(T+'label-status-boundaries.json').items()} and
            marker['uart_offset'] < cuts['connected'] < cuts['configured'] < cuts['disconnected'],
            'different serial trigger boundaries')
    g = a.row(G+'result.json')
    fields(g, trial=a.root.name, plan_sha256=a.plan_sha, signed=p['signed'], boot_exit=0,
           marker=marker, g_phase='disconnected',
           t_window_sha256=a.index[T+'result.json'], t_signed_sha256=p['ws63_signed'],
           t_flash_sha256=p['readback_309_expected'], stage='retired', snapshot_verified=True,
           snapshot_exit=0, g_parent_down=True, same_boot_reuse=False, confirmed=True,
           t_quiet='connected_then_disconnected')
    readback(a,p,g)

    def fetch(tag):
        require(tag in SNAPSHOTS, 'unexpected snapshot')
        return a.file(G+tag+'.bin', g[tag+'_sha256']).read_bytes()

    ident, m, tx = media.cdc.bind_member(raw, p, fetch)
    pair = media.cdc.media.paired_media(fetch, raw)[0]
    endpoint = pair['fangge']['endpoint']
    fields(ident['t'], parent=1, child=1, handle=1, installation=1, role=1)
    fields(tx['scope'], parent=1, generation=1)
    fields(tx, epoch=1, handle=1)
    owner = dict(parent=1, epoch=1, source=1, handle=1)
    table = ft.predict(m)
    predictions = m['channel_diagnostics']['predictions']
    hits = phase.spacing.projection_hits(m['event_track'], predictions)
    axis = [e in hits for e in range(len(table))]
    rf = [x['t_2mhz_rf'] for x in predictions]
    require(m['map_fault'] == (-9 if a.legacy else 0) and rf == [x['t_rf'] for x in table] and
            axis == [x['descriptor'].get('signature') == 0x8001 for x in table], 'event/channel mismatch')
    ledger = uart._one(raw, 'TX_LEDGER', generation=1, valid=1, free=2, inflight=0, queued=0, done=0)
    rows = labels.retire.decode(raw, owner, ledger['returned'])
    records = labels.match_retirements(rows, ft.first_pd(tx, table), ledger, table)
    classes, received = descriptors(raw, m, tx, rows, pair, a.legacy)
    for x,(kind,n) in zip(table, classes, strict=True):
        x.update(t_kind=kind, t_rxpd_length=n,
                 t_callback_ramp=received['ramp_by_event'].get(x['event']) if received else None)
    observed = g_callbacks(endpoint, fetch, rows)
    masks = first = None
    if not a.legacy:
        first = tx_flush_first.decode_first(raw, dict(scope=owner, rows=rows))
        masks = check_masks(raw, owner, rows)
    for e, r in records.items():
        f = first['by_ticket'][r['ticket']] if first else None
        r.update(g_callback=observed.get(e), pd10_mask=rows[r['ticket']-1]['r10'] & 0x180,
                 first_flush=f and dict(status=f['status'], event=f['first_event'],
                                        delta_ticks=f['first_minus_deadline_ticks']))
    require(ft.sha(phase.SPEC) == phase.FROZEN, 'different phase rules')
    fields(json.loads(phase.SPEC.read_bytes()), periods_us=list(phase.PERIODS),
           subwindows_us_inclusive=list(map(list, phase.BANDS)))
    curves = {str(k): phase.transfer(axis, k) for k in phase.PERIODS}
    origin = curves['102400']['origin_us']
    phase.tally(rows, set(observed), rf, axis, origin)  # require unique in-range tickets and retirements
    return ident, table, records, dict(events=len(table), map_fault=m['map_fault'], t_8001=sum(axis), transfer=curves,
        lags={str(k): phase.lag(axis, k) for k in (40, 41, 42)}, origin_us=origin,
        txpd10=masks, first_flush=first and first['counts'], tickets=len(rows),
        t_callbacks=len(received['ramp_by_event']) if received else None,
        t_consumed=received['consumed'] if received else None, t_zero=received['zero'] if received else None,
        g_zero=endpoint['zeros'], g_callbacks=len(observed), g_consumed=endpoint['consumed'], uart_sha256=a.index[name])


def manual_controls(meta, text):
    """Cross-check all five text snapshots, including the post-restore AGCs."""
    import re
    fields(meta, boot_id=media.iq.BOOT, serial=media.iq.DEVICE, version=3, dual_profile=PROFILE,
           configuration=IQ, capture_capacity=1, mutated=True, configured=True, restored=True,
           scan_before=['0']*4, scan_after=['0']*4, buffer_length_before='4096', buffer_length_after='4096')
    gain = 'in_voltage1_hardwaregain'
    keys = manual.rf.ATTRS
    idle = dict(zip(keys, ('30720000','18000000','2400000000','slow_attack',None,'0','fdd'), strict=True))
    active = dict(zip(keys, ('16000000','10000000','2441000000','manual','0.000000 dB','1','fdd'), strict=True))
    fields(meta, actual=active)
    for row in (meta['before'], meta['after']):
        require({**row, gain: None} == idle and re.fullmatch(r'-?\d+\.\d{6} dB', row[gain]) and
                -3 <= float(row[gain].split()[0]) <= 71, 'unexpected idle readback')
    inv, gains = meta['inventory'], {}
    for point in ('inventory_dual','configured_dual','armed_dual','after_dual','restored_dual'):
        target = None if point in ('inventory_dual','restored_dual') else (40,0)
        layout = manual.fixed_layout(text(f'iio-{point}.txt'), inv['ad9361-phy'], inv['cf-ad9361-lpc'],
                                     serial=media.iq.DEVICE, gains=target)
        fields(meta, **{point:layout})
        gains[point] = [r['gain_db'] for r in layout['inputs']]
    return gains


def rails(x):
    return int(np.count_nonzero((x == -2048) | (x == 2047)))


def receiver(a, p):
    root = a.root/ADC
    fields(a.row(ADC+'plan.json'), iq=IQ, dual_iq=manual.rf.DUAL_PROFILE if a.legacy else PROFILE)
    if a.legacy:
        spec = labels.receipt.Input(a.root, a.seal, a.plan_sha, None, None, root/'transition.rx1.iq16',
                                    root/'transition.rx2.iq16', root/'transition.iq16')
        return labels.receipt.receiver(a, p, spec), None
    iq = media.iq
    trigger, result, meta = (a.row(ADC+n+'.json') for n in ('trigger', 'result', 'receiver'))
    fields(result, boot=iq.BOOT, serial=iq.DEVICE, plan_sha256=a.plan_sha, delay_ns=iq.DELAY_NS,
           complete=True, restored=True, trigger=trigger)
    fields(a.row(ADC+'armed.json'), boot=iq.BOOT, serial=iq.DEVICE, plan_sha256=a.plan_sha,
           complete=False, restored=False, armed_monotonic_ns=result['armed_monotonic_ns'])
    fields(trigger, announcement=a.row(T+'announce-request.json'),
           connected=a.row(T+'label-status-boundaries.json')['connected'])
    gains = manual_controls(meta, lambda name: a.file(ADC+name).read_text())
    cap, = meta['captures']
    fields(cap, complete=True, summary=result['summary'], shared_scan=True, live_buffer_enabled=True,
           live_mask=[1]*4, columns=[0,1,2,3], bytes_per_scan=8, samples_requested=ft.SCANS,
           local_bytes=8*ft.SCANS, capture_exit=0, download_exit=0, capture_stderr='', sample_loss='unknown')
    require(result['armed_monotonic_ns'] <= trigger['announcement']['receipt_monotonic_ns'] <=
            trigger['request_monotonic_ns'] and iq.DELAY_NS <= trigger['age_ns'] <= iq.DELAY_NS+150_000_000
            and cap['launch_host_monotonic_ns']-trigger['request_monotonic_ns'] == result['prepare_ns'] >= 0,
            'wrong T trigger or ADC launch')
    summary = cap['summary']
    fields(summary, scans=ft.SCANS, rate_hz=ft.RATE)
    joint = np.memmap(a.file(ADC+'transition.iq16', summary['sha256']), '<i2', 'r').reshape(ft.SCANS,4)
    channels = {}
    for ch, row in zip((1,2), summary['channels'], strict=True):
        name = f'transition.rx{ch}.iq16'
        x = np.memmap(a.file(ADC+name, row['sha256']), '<i2','r').reshape(ft.SCANS,2)
        require(np.array_equal(x, joint[:,2*ch-2:2*ch]) and -2048 <= x.min() and x.max() <= 2047,
                'swapped, clipped outside ADC range or truncated split')
        fields(row, path=name, clipped_words=rails(x))
        channels[ch] = x
    return channels, gains


def levels(channels, start, end):
    """ADC codes over the common aperture. No subtraction, gain correction or extrapolation."""
    if not 0 <= start < end <= min(len(channels[k]) for k in (1,2)):
        return None
    result = dict(start=start, end=end)
    for k in (1,2):
        x = channels[k][start:end]
        rms = float(np.sqrt(np.sum(np.square(x, dtype=np.float64))/len(x)))
        result[f'rx{k}'] = dict(rms_codes=round(rms,3), peak_code=int(np.max(np.abs(x))),
                                rail_words=rails(x), words=int(x.size))
    return result


def population_stats(views, channels):
    """Keep both ADC views independent even if no defensible event assignment exists."""
    result = {}
    for k in (1,2):
        found = [v for v in views if v['channel'] == k]
        def classify(v):
            if labels.interval.valid(v):
                return 'installed_crc24_'+str(v['length'])
            return 'other_crc24' if v['status']=='crc24' else v['status']
        stats = {}
        for v in found:
            x = stats.setdefault(classify(v), dict(views=0, with_rails=0))
            x['views'] += 1
            x['with_rails'] += int(v['rail_words'] > 0)
        result[f'rx{k}'] = dict(rail_words=rails(channels[k]), words=int(channels[k].size), by_type=stats)
    return result


def slots(population, table, records, channels, ident, *, legacy):
    """Assign the entire population or none. Preserve old six-interval enumeration."""
    controls = {1: [], 2: []}
    for v in population['observations']:
        control = v['status'] == 'empty_control' and not v['reserved']
        if control or labels.interval.valid(v):
            labels.receipt.check_view(channels[v['channel']], v, ident, control=control)
        if control:
            controls[v['channel']].append(v)
    # An isolated RX2 control is outside the assumptions of the original RX1 reference model.
    matched = set()
    for v in controls[2]:
        matches = [q['start'] for q in controls[1] if abs(q['start']-v['start']) <= 1 and
                   all(q[k] == v[k] for k in ('seed','centre_mhz','header28'))]
        require(len(matches) == 1 and matches[0] not in matched, 'unmatched RX2 control view')
        matched.add(matches[0])
    groups = labels.member_groups(population, channels, ident)
    digests = []
    for group in groups:
        require(len({v['channel'] for v in group}) == len(group) and
                len({v['opaque_sha256'] for v in group}) == 1 and
                all(v['length'] == 324 and labels.interval.valid(v) for v in group),
                'unbound payload views')
        digests.append(group[0]['opaque_sha256'])
    require(len(set(digests)) == len(groups), 'repeated payload identity across positions')
    base = {e: {k:v for k,v in r.items() if k not in ('first_flush','g_callback','pd10_mask')}
            for e,r in records.items()}
    result = labels.coverage(population, table, base, channels, ident, member_events=not legacy)
    if legacy:
        path = labels.receipt.regular(phase.ROOT/'hi3372-rx-label-iq-20261228/positions.json')
        require(ft.sha(path) == POSITIONS, 'different historical position ledger')
        fields(json.loads(path.read_bytes())['primary'], **result)
    require(result['slots'] and result['model_support'] == ['direct','modulo16'],
            'no joint schedule over the full population')
    return dict(result, dual_controls=len(matched))


def position_levels(result, channels, table):
    """Cross-check conditional slots against the original view indices. Never infer a missing side."""
    output, keys = [], set()
    for slot in result['slots']:
        e, role, n, mhz = (slot[k] for k in ('event','role','length','mhz'))
        require(role in ('G','T') and 0 <= e < len(table) and n in (0,324)
                and (e,role) not in keys, 'duplicate or invalid conditional slot')
        keys.add((e,role))
        predicted = table[e]['g_rf'][result['policy']] if role == 'G' else table[e]['t_rf']
        require(mhz == slot['bin_mhz'] == 2402+predicted and slot['seed'] == table[e]['seed'],
                'different bin or whitening seed')
        choices = sorted(map(tuple, slot['rx1_gap_choices']))
        stable = choices == [(e,role,mhz)]
        require(stable is slot['rx1_gap_agrees'], 'different gap assignment')
        starts = {v['channel']:v['scan'] for v in slot['views']}
        require(len(starts) == len(slot['views']) and 1 in starts and set(starts) <= {1,2}
                and max(starts.values())-min(starts.values()) <= 1, 'duplicate or inconsistent ADC starts')
        width = labels.receipt.FRAME if n else ft.SPS*(ft.PREFIX+ft.CONTROL)
        for v in slot['views']:
            c, i = v['channel'], v['scan']
            require(0 <= i <= len(channels[c])-width and rails(channels[c][i:i+width]) == v['rail_words'],
                    'view rail/extent mismatch')
        i = starts[1]
        item = dict(event_if_continuous=e, role_if_continuous=role, mhz=mhz, length=n, starts=starts,
                    gap_choices=choices, gap_stable=stable, matches_t_bin=mhz == 2402+table[e]['t_rf'],
                    frame=levels(channels,i,i+width), reference=levels(channels,i-128*16,i-16*16))
        require(item['frame'] is not None, 'truncated common aperture')
        if stable and item['matches_t_bin'] and role == 'G':
            response = slot['rx2_response']
            midpoint, delta = i + phase.DELAY*16, media.gaps.GATE
            fields(response, event=e, g_scan=i, nominal_scan=midpoint, bin_mhz=mhz)
            item.update(follower_gate=levels(channels,midpoint-delta,midpoint+delta+ft.PREFIX*ft.SPS),
                        follower_prefix_offsets_us=[x['offset_us'] for x in response['hits']])
        output.append(item)
    return output


def unassigned_views(views, channels):
    # Independent antenna taps can observe the same waveform. Never add their counts.
    out = []
    for v in views:
        if v['status'] != 'empty_control' and not labels.interval.valid(v):
            continue
        i = v['start']
        out.append(dict(channel=v['channel'], bin_mhz=v['centre_mhz'], length=v['length'],
                        frame=levels(channels,i,i+v['inspected_scans']),
                        reference=levels(channels,i-128*16,i-16*16)))
    return out


def regions(points, table, records, origin):
    """Independent event opportunities. A projected bin is not proof of temporal coverage."""
    seen, uncertain = {}, set()
    for point in points:
        role, event = point['role_if_continuous'], point['event_if_continuous']
        if point['gap_stable'] and point['matches_t_bin']:
            require((role,event) not in seen, 'duplicate stable position')
            seen[role,event] = point
        else:
            uncertain.add((role,event))
            uncertain.update((r,e) for e,r,_ in point['gap_choices'])
    def state(role, event, mhz):
        if mhz not in ft.CENTRES:
            return 'outside_primary_bins'
        if (role,event) in uncertain:
            return 'ambiguous'
        if (role,event) not in seen:
            return 'unassigned'
        return 'control' if not seen[role,event]['length'] else 'loaded'
    events = []
    for e, t in enumerate(table):
        mhz = 2402+t['t_rf']
        kind = t.get('t_kind', labels.classify(t['descriptor']))
        events.append(dict(event=e, projected_mhz=mhz, analog_edge=mhz in (2436,2446),
                           inside_g=phase.inside(e,origin,102400),
                           inside_t=phase.inside(e,origin,102400,phase.DELAY),
                           t_rx=kind,
                           t_rxpd_length=t.get('t_rxpd_length'), t_callback_ramp=t.get('t_callback_ramp'),
                           t_tx=dict(records[e], rx=kind) if e in records else None,
                           conditional_g=state('G',e,mhz), conditional_t=state('T',e,mhz)))
    return events


def level_table(points):
    """Only gap-stable conditional positions. The common reference may contain other signals."""
    result = {}
    for role in ('G','T'):
        for length in (0,324):
            rows = [p for p in points if p['gap_stable'] and p['role_if_continuous']==role and
                    p['length']==length]
            by_channel = {}
            for k in ('rx1','rx2'):
                def distribution(key):
                    data = [p[key][k] for p in rows if p[key]]
                    if not data:
                        return None
                    rms = [v['rms_codes'] for v in data]
                    return dict(n=len(data), touched_rail=sum(v['rail_words']>0 for v in data),
                                min_rms=min(rms), median_rms=float(np.median(rms)), max_rms=max(rms))
                by_channel[k] = dict(frame=distribution('frame'), reference=distribution('reference'))
            result[f'{role}_{length}'] = by_channel
    return result


def breakdown(events):
    stats = {}
    for side in ('g','t'):
        for inside in (False,True):
            x = [r for r in events if r['event'] >= phase.SPLIT and r['inside_'+side] == inside]
            hits = [r for r in x if r['t_rx']=='0x8001']
            tx = [r['t_tx'] for r in x if r['t_tx']]
            key = 'conditional_'+side
            count = dict(events=len(x), conditional=dict(Counter(r[key] for r in x)))
            if side == 'g':
                count.update(t_8001=len(hits), t_8001_positions=dict(Counter(r[key] for r in hits)),
                             t_rxpd_324=sum(r['t_rxpd_length']==324 for r in x))
            else:
                timed = [r for r in tx if r['first_flush'] and r['first_flush']['status']=='observed']
                count.update(first_flush_before_due=sum(r['first_flush']['delta_ticks'] < 0 for r in timed),
                             first_flush_cross_group=sum(r['first_flush']['event'] > r['programmed'] for r in timed),
                             t_programmed=len(tx), t_cross_group=sum(r['returned']>r['programmed'] for r in tx),
                             g_callbacks=sum(r['g_callback'] is not None for r in tx),
                             g_consumed=sum(bool(r['g_callback'] and r['g_callback']['consumed']) for r in tx),
                             first_flush=dict(Counter(r['first_flush']['status'] if r['first_flush']
                                                      else 'not_recorded' for r in tx)))
            stats[side+('_inside' if inside else '_outside')] = count
    return stats


def evaluate(a):
    p = a.row('plan.json')
    profile(p, a.root.name)
    ident, table, records, data = local(a,p)
    channels, gains = receiver(a,p)
    views = ft.dual_scan(channels,ident,1)
    population = media.edges.populations(views,[])
    out = dict(trial=a.root.name, seal=a.seal, plan=a.plan_sha, historical_agc=a.legacy,
               adc_sha256=a.index[ADC+'transition.iq16'], g_signed=p['signed'], t_signed=p['ws63_signed'],
               t_readback=p['readback_309_expected'], gains_db=gains, raw=population_stats(views,channels),
               scans=ft.SCANS, rate_hz=ft.RATE, nominal_duration_us=ft.SCANS//16, sample_loss='unknown',
               initial_1ms=levels(channels,0,16000), continuous_capture_proved=False, hardware_joins=0,
               pcm_joins=0, mic_verified=None, performance_eligible=False, local=data,
               phase_spec_sha256=phase.FROZEN, primary_bins_mhz=list(ft.CENTRES),
               scope='Conditional schedules only. Wideband ADC codes. No measured RF-to-PCM identity, '
                     'sender power or AP inference. References may contain signals.')
    try:
        result = slots(population,table,records,channels,ident,legacy=a.legacy)
        points = position_levels(result,channels,table)
        out.update(direction_models=result['models'], dual_payload_views=result['dual_views'],
                   dual_control_views=result['dual_controls'], map_hypothesis=result['policy'],
                   replayed_positions=a.legacy)
    except ValueError as error:
        if a.legacy:
            raise
        points = []
        out['schedule_unavailable'] = str(error)
        out['unassigned_views'] = unassigned_views(views,channels)
    events = regions(points,table,records,data['origin_us'])
    first4 = [e for e in events if e['t_tx'] and e['t_tx']['ticket'] <= 4]
    out.update(positions=points, events=events, test_only=breakdown(events),
               regular_slot_levels=level_table(points) if points else None,
               programmed_first4={e['event']:e['conditional_t'] for e in first4},
               programmed_positions=dict(Counter(e['conditional_t'] for e in events if e['t_tx'])),
               projected_t_8001=dict(Counter(x['conditional_g'] for x in events if x['t_rx']=='0x8001')),
               loaded_in_primary=sum(x['length']>0 for x in points) if points else None,
               gap_ambiguous=sum(not x['gap_stable'] for x in points) if points else None)
    return out


def fixed(trial, seal, plan_sha):
    """Use independent, externally reviewed pins. The trial must be a fixed A/B basename."""
    require(trial in TRIALS, 'not the fixed A/B cohort')
    return evaluate(Selected(trial,seal,plan_sha))


def legacy():
    return evaluate(Selected(labels.NAME,labels.SEAL,labels.PLAN))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--rx-label', action='store_true', required=True)
    cli.parse_args()
    print(json.dumps(legacy(), sort_keys=True, indent=2, allow_nan=False))
