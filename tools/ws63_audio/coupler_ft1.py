#!/usr/bin/env python3
"""Offline FT1/A3 analysis of an identified HANDOFF / TX_PD dual-IQ observation.

Only this child's installed sync is searched. Acquisition and symbol timing are
independent of payload, CRC, map and the expected PCM. No device access.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from scipy.signal import firwin

from coupler_phy_review import scalar_crc_matches
from syncword_reference import encode

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/'hi3372_peer'))
import map_replay
from media_evidence import tx_pd_startup

RATE = 16_000_000
SPS = 8
SCANS = 33_554_432
CENTRES = tuple(range(2436, 2447, 2))
EDGE_BINS = (2434, 2448)  # ±7 MHz digital offsets, outside nominal RF passband
CONTROL = 40
PREFIX = 52
CRC_WIDTH = 24
MAX_FRAME = SPS * (PREFIX + CONTROL + 2047*8 + CRC_WIDTH)
KERNEL = firwin(49, 1.1, fs=16).astype(np.float32)
BLOCK = 1 << 20


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def number(bits):
    return sum(int(v) << i for i, v in enumerate(bits))


@lru_cache(maxsize=64)
def stream(seed):
    """6.10.4, slot low six bits plus a one. Never restart at the body."""
    require(64 <= seed < 128, 'not an event seed')
    r = seed
    out = bytearray()
    for _ in range(CONTROL + 2047*8 + CRC_WIDTH):
        top = r >> 6
        out.append(top)
        r = ((r << 1) & 127) ^ (0x11 if top else 0)
    return np.frombuffer(bytes(out), dtype=np.uint8)


def decode(bits, sync, seeds):
    """bits starts at A3. Preserve ambiguous, incomplete and invalid observations."""
    if len(bits) < CONTROL:
        return dict(status='short_control')
    matches = []
    for seed in range(64, 128):
        ctrl = bits[:CONTROL] ^ stream(seed)[:CONTROL]
        if scalar_crc_matches(ctrl, 12, 0x80f, sync & 4095):
            matches.append((seed, number(ctrl[:28])))
    if len(matches) != 1:
        return dict(status='ambiguous_control' if matches else 'bad_control',
                    control_seeds=[s for s, _ in matches])
    seed, value = matches[0]
    length = value >> 17
    row = dict(seed=seed, header28=value, kind=value & 3, empty=(value >> 2) & 1,
               tx=(value >> 3) & 31, rx=(value >> 8) & 31, flow=(value >> 13) & 1,
               async_flag=(value >> 14) & 1, reserved=(value >> 15) & 3, length=length)
    if not length:
        # A zero length does not license reading the following noise as a payload CRC.
        return dict(row, status='empty_control' if row['empty'] else 'zero_control')
    end = CONTROL + length*8 + CRC_WIDTH
    if len(bits) < end:
        return dict(row, status='short_data')
    data = bits[CONTROL:end] ^ stream(seed)[CONTROL:end]
    checks = {k: scalar_crc_matches(data, CRC_WIDTH, 0x65b, v) for k,v in seeds.items()}
    digest = hashlib.sha256(np.packbits(data[:-CRC_WIDTH], bitorder='little')).hexdigest()
    return dict(row, status='crc24' if any(checks.values()) else 'bad_data',
                crc24=checks, opaque_sha256=digest, frame_scans=SPS*(PREFIX+end))


def prefix(sync):
    require(0 <= sync < 1 << 32, 'FT1 sync width')
    b = [sync & 1, 1-(sync & 1)] * 10 + [(sync >> i) & 1 for i in range(32)]
    return 2*np.asarray(b, dtype=np.float32)-1


def acquire(freq, target):
    """Find local maxima by normalized preamble + sync correlation, all eight phases."""
    unit = target - target.mean()
    norm = np.linalg.norm(unit)
    # Eight-sample integrate-and-dump. The discriminator samples are in MHz.
    cumulative = np.empty(len(freq)+1, dtype=np.float64)
    cumulative[0] = 0
    np.cumsum(freq, dtype=np.float64, out=cumulative[1:])
    samples = ((cumulative[SPS:] - cumulative[:-SPS])/SPS).astype('f')
    candidates = []
    for phase in range(SPS):
        y = samples[phase::SPS]
        if y.size < PREFIX:
            continue
        corr = np.correlate(y, unit)
        # Only test gains >= 0.16 MHz. The threshold is on the sync alone.
        ix = np.flatnonzero(corr > (0.16*norm*norm))
        if not ix.size:
            continue
        # Avoid dense strided copies on strong blockers.
        for start in range(0, len(ix), 4096):
            pos = ix[start:start+4096]
            h = y[pos[:,None]+np.arange(PREFIX)]
            off = h.mean(axis=1) - corr[pos]/(norm*norm)*target.mean()
            score = corr[pos]/np.maximum(np.std(h, axis=1)*(PREFIX**0.5)*norm, 1e-6)
            for j in np.flatnonzero((score >= 0.76) & (abs(off) < 0.25)):
                err = (h[j]-off[j])*target <= 0
                if err[:20].sum() <= 4 and err[20:].sum() <= 3:
                    candidates.append((float(score[j]), int(pos[j]*SPS+phase), float(off[j]),
                                       int(err[:20].sum()), int(err[20:].sum())))
    # No header/CRC can vote on a timing decision.
    chosen = []
    for candidate in sorted(candidates, key=lambda v: (-v[0], v[1])):
        if all(abs(candidate[1]-old[1]) > SPS*3 for old in chosen):
            chosen.append(candidate)
    return chosen, samples


def scan_channel(iq, centre, sync, seeds, block=BLOCK, *, edge_review=False):
    require(centre in (EDGE_BINS if edge_review else CENTRES), 'outside declared search')
    require(block >= MAX_FRAME, 'insufficient block size')
    mix = np.exp(-2j*np.pi*(centre-2441)*np.arange(16)/16).astype('c8')
    target = prefix(sync)
    rows = []
    for begin in range(0, len(iq), block):
        base = max(0, begin-64)
        part = iq[base:begin+block+MAX_FRAME+64]
        if len(part) < PREFIX*SPS+1:
            continue
        buf = np.ascontiguousarray(part, dtype='f').view('c8').ravel()
        mixed = buf * np.resize(mix, len(buf))
        y = np.convolve(mixed, KERNEL, 'same')
        freq = np.angle(y[1:]*y[:-1].conj())*(8/np.pi)
        peaks, samples = acquire(freq, target)
        for score, index, offset, perr, serr in peaks:
            first = base+index
            if not begin <= first < begin+block:
                continue
            soft = samples[index:index+MAX_FRAME:SPS] - offset
            bits = (soft[PREFIX:] > 0).astype(np.uint8)
            result = decode(bits, sync, seeds)
            size = result.get('frame_scans', (PREFIX+CONTROL)*SPS)
            extent = part[index:index+size]
            rails = int(np.count_nonzero((extent == -2048) | (extent == 2047)))
            rows.append(dict(start=first, start_us=first/16, centre_mhz=centre,
                             edge=edge_review or centre in (2436,2446), sync_corr=score,
                             cfo_khz=offset*1000, preamble_errors=perr, sync_errors=serr,
                             rail_words=rails, inspected_scans=len(extent), **result))
    return sorted(rows, key=lambda v: v['start'])


def one(raw, name):
    matches = [line.split()[2:] for line in raw.decode('ascii', 'replace').splitlines()
               if line.startswith('[AUDIOCTRL] '+name+' ')]
    require(len(matches) == 1, 'missing or duplicate '+name)
    fields = dict(pair.split('=', 1) for pair in matches[0])
    require(len(fields) == len(matches[0]), 'duplicate field in '+name)
    return fields


def radio_identity(raw, m, g):
    """Public T radio and B0 comparison. Caller must bind G and the active boot."""
    t = m['identity']
    require(t['role'] == 1 and t['installation'] == 1 and g['instant'] == m['anchor']
            and m['group_ticks'] == 80, 'unbound G/T OPEN')
    child = one(raw, 'QUERY_VENDOR_CHILD')
    observed = one(raw, 'QUERY_VENDOR_CRC')
    radio = one(raw, 'QUERY_VENDOR_RADIO_CRC')
    phy = one(raw, 'QUERY_VENDOR_RADIO')
    for record in (child, observed):
        require((int(record['generation']), int(record['epoch']), int(record['handle'])) ==
                (t['parent'], t['child'], t['handle']), 'foreign child')
    pid = int(child['pid'], 16)
    require(int(phy['pid'], 16) == pid and int(phy['generation']) == t['parent']
            and int(phy['acb']) == g['t_acb'] and phy['frame'] == '0' and phy['bw'] == '1'
            and phy['slot_g'] == phy['slot_t'] == '13' and phy['result'] == '0'
            and phy['period_g'] == phy['period_t'] == '10000'
            and phy['pdu_g'] == phy['pdu_t'] == '327', 'not the reviewed FT1 A3 radio configuration')
    sync = encode(pid, 0)
    require(child['installed'] == child['scheduled'] == '1' and child['phy_result'] == '0'
            and pid == int(g['pid'], 16) and sync == m['sync_word'], 'wrong fixed FT1 pair')
    require(observed['result'] == observed['diff'] == observed['saturated'] == '0'
            and observed['valid'] == '3' and int(observed['checks']) > 0
            and observed['before'] == observed['after'] == observed['latest'] ==
            child['sed_crc'] == child['expected_crc'], 'unproven installed CRC seed')
    initial = int(radio['initial'], 16)
    require(int(radio['generation']) == t['parent'] and int(radio['acb']) == g['t_acb']
            and int(radio['raw_g'], 16) & 0xffffff == initial == int(radio['raw_t'], 16) & 0xffffff,
            'unbound B0 CRC')
    return dict(pid=pid, sync=sync, phy=phy, crc_inputs=dict(installed=int(child['sed_crc'],16), b0=initial),
                checks=int(observed['checks']), t=t, anchor=g['instant'],
                g={k:g[k] for k in ('g_generation','g_connection','g_handle','external_set','label','member_slot')})


def binding(raw, m, live):
    """Check a single G member, T installation, two G sync reads and both CRC inputs."""
    t = m['identity']
    g = live['identity']
    require(m['replayable'] and t['role'] == 1 and t['installation'] == 1
            and live['uart_sha256'] == m['sha256'] == hashlib.sha256(raw).hexdigest()
            and live['ap0']['map_fields_bound'] and g['instant'] == m['anchor']
            and m['group_ticks'] == 80, 'unbound G/T OPEN')
    result = radio_identity(raw, m, g)
    sync = result['sync']
    ap = live['ap0']['tx_pd']
    require(ap['configuration_stable'] and len(ap['reads']) == 2
            and all(r['sync_word'] == sync and r['member48'] & 511 == 13 and
                    r['sed180_low9'] == 13 and r['sed100'] == 26 for r in ap['reads']),
            'wrong fixed FT1 pair or slot geometry')
    return dict(result, atomic_g_read=live['ap0']['whole_read_equal'], map_observation_errors=live['errors'])


def evidence(trial):
    """Verify the original shared scan, its transfer and both derived channels before use."""
    import live_map
    import passive_transition
    plan = (trial/'plan.json').read_bytes()
    config = json.loads(plan)
    passive_transition.check_window(config)
    require(config['ws63_trial'] == trial.name and config['tx_wire_version'] == 1, 'wrong observation')
    record, channels, uart = dual_record(trial, plan)
    t = map_replay.window(trial, require_event_track=True, explain_events=True, require_rx_stamps=True, by_revision=True)
    live = live_map.review(trial)
    identity = binding(uart, t, live)
    return record, identity, channels, t, tx_pd_startup(uart)


def restored_controls(meta):
    """Check Receiver.restore() for this slow-attack → manual → slow-attack run.

    The capture-side after_dual is sampled *before* restoring the settings.
    Do not treat a varying AGC telemetry read as a manual setting or hide the
    old byte-for-byte snapshot failure.
    """
    from passive_rx2 import ATTRS, DUAL_PROFILE
    import re

    prev, active, post = (meta[k] for k in ('before', 'actual', 'after'))
    gain = 'in_voltage1_hardwaregain'
    mode = 'in_voltage1_gain_control_mode'
    require(meta['configured'] is True and meta['restored'] is True and meta['dual_profile'] == DUAL_PROFILE
            and prev.keys() == active.keys() == post.keys() == set(ATTRS)
            and prev[mode] == post[mode] == 'slow_attack' and active[mode] == 'manual'
            and active[gain] == '0.000000 dB' and active['out_altvoltage1_TX_LO_powerdown'] == '1'
            and all(prev[k] == post[k] for k in ATTRS if k != gain)
            and all(re.fullmatch(r'-?[0-9]+[.][0-9]{6} dB', v[gain]) for v in (prev,post))
            and meta['scan_before'] == meta['scan_after'] == ['0']*4
            and meta['buffer_length_before'] == meta['buffer_length_after'] == '4096',
            'unexpected stored RF controls, scan mask or buffer length')
    for stage in ('configured_dual','after_dual'):
        rx1, rx2 = meta[stage]['inputs']
        require(rx1['mode'] == 'slow_attack' and rx2['mode'] == 'manual' and rx2['gain_db'] == 0
                and all(i['port']=='B_BALANCED' and i['hz']==RATE and i['bandwidth']==10000000
                        for i in (rx1,rx2)), 'wrong active gain or receive path')
    return dict(settings_restored=True, identical_snapshots=prev==post,
                gain_mode=prev[mode], gain_before=prev[gain], gain_after=post[gain],
                active_mode=active[mode], active_gain=active[gain])


def dual_record(trial, plan, *, diagnose_agc=False):
    """Shared receipt and raw IQ checks, after a caller-specific frozen plan gate."""
    import passive_transition
    config = json.loads(plan)
    p = trial/'passive-transition'
    receipt = json.loads((p/'result.json').read_bytes())
    meta = json.loads((p/'receiver.json').read_bytes())
    cap, = meta['captures']
    layout = meta['configured_dual']
    cfg = config['passive_iq_auxiliary']
    settings = restored_controls(meta) if diagnose_agc else None
    require(receipt['boot'] == cfg['boot'] == meta['boot_id'] and receipt['serial'] == cfg['serial']
            and receipt['complete'] and receipt['restored'] and meta['restored']
            and (settings is not None or meta['before'] == meta['after']) and receipt['summary'] == cap['summary']
            and receipt['plan_sha256'] == hashlib.sha256(plan).hexdigest()
            and receipt['trigger'] == json.loads((p/'trigger.json').read_bytes()),
            'unbound instrument or failed acquisition')
    require(len(layout['inputs']) == 2 and cap['complete'] and cap['shared_scan'] and cap['capture_exit'] == cap['download_exit'] == 0
            and not cap['capture_stderr'] and cap['live_buffer_enabled'] and cap['live_mask'] == [1]*4
            and cap['columns'] == layout['columns'] == [0,1,2,3] and layout['adc_rates'] == [RATE]*4
            and cap['bytes_per_scan'] == layout['bytes_per_scan'] == 8
            and layout['components'] == ['rx1_i','rx1_q','rx2_i','rx2_q'] and layout['format']=='le:S12/16>>0'
            and int(meta['actual']['out_altvoltage0_RX_LO_frequency']) == cfg['center_hz'] == 2441000000
            and all(i['port']=='B_BALANCED' and i['hz']==RATE and i['bandwidth']==10000000 for i in layout['inputs'])
            and cap['samples_requested'] == cap['summary']['scans'] == SCANS and cap['local_bytes'] == SCANS*8,
            'wrong or incomplete dual layout')
    joint = p/'transition.iq16'
    remote, = (r for r in map(json.loads, (p/'ssh.jsonl').read_bytes().splitlines())
               if r['command'] == 'sha256sum ' + cap['remote_path'])
    digest = sha(joint)
    require(remote['status'] == 0 and remote['stdout'].split()[0] == digest == cap['summary']['sha256'],
            'remote digest mismatch')
    shared = np.memmap(joint, '<i2', 'r').reshape(SCANS, 4)
    channels = {}
    for i in range(2):
        path = p/f'transition.rx{i+1}.iq16'
        samples = np.memmap(path,'<i2','r').reshape(SCANS, 2)
        row = cap['summary']['channels'][i]
        require(sha(path) == row['sha256'] and -2048 <= samples.min() and samples.max() <= 2047
                and np.array_equal(samples, shared[:,2*i:2*i+2])
                and np.count_nonzero((samples==-2048)|(samples==2047)) == row['clipped_words'],
                'dual stream differs from ADC')
        channels[i+1] = samples
    uart = (trial/'observe/23121309.uart.bin').read_bytes()
    trigger = receipt['trigger']
    conn = trigger['connected']
    announce = trigger['announcement']
    require(announce == json.loads((trial/'observe/announce-request.json').read_bytes()) and
            announce['serial'] == '23121309' and 0 <= announce['uart_offset'] < conn['uart_offset']
            and uart.startswith(passive_transition.ANNOUNCE, announce['uart_offset'])
            and uart.startswith(b'[AUDIOCTRL] CONNECTION id=', conn['uart_offset']) and
            conn == json.loads((trial/'observe/label-status-boundaries.json').read_bytes())['connected']
            and trigger['age_ns'] in range(cfg['trigger_delay_ns'], cfg['trigger_delay_ns']+150000001)
            and cap['launch_host_monotonic_ns'] - trigger['request_monotonic_ns'] == receipt['prepare_ns'] >= 0,
            'wrong parent receipt')
    record = dict(sha256=digest, layout=layout, samples=SCANS, plan_sha256=receipt['plan_sha256'],
                  channels=cap['summary']['channels'], trigger_ns=trigger['age_ns'],
                  extra_to_launch_ns=receipt['prepare_ns'], host_read_s=cap['host_elapsed_s'],
                  receiver_read_s=cap['command_elapsed_s'], first_output_seen_s=cap['first_output_delay_s'],
                  sample_loss=cap['sample_loss'], nominal_s=SCANS/RATE,
                  source_overlap_by_clocks=False, raw_uart_sha256=hashlib.sha256(uart).hexdigest())
    if settings is not None:
        record['agc_review'] = settings
    return record, channels, uart


def profile(row):
    return (row['centre_mhz'], row['seed'], row['header28'], row['opaque_sha256'])


def combine(observations):
    """Merge two views only on the same ADC scan and exact CRC-valid bytes."""
    packets = []
    for row in sorted(observations, key=lambda x: (x['start'],x['channel'])):
        if 'seed' not in row:
            continue
        if (row['status'] == 'crc24' and row['length'] and packets and
                packets[-1]['start'] == row['start'] and packets[-1]['status'] == 'crc24'
                and profile(packets[-1]) == profile(row) and packets[-1]['crc24'] == row['crc24']
                and row['channel'] not in packets[-1]['views']):
            packets[-1]['views'].append(row['channel'])
        else:
            packets.append(dict(row, views=[row['channel']]))
    return packets


def predict(m):
    codes = m['event_track']['codes']
    require(m['event_track']['first'] == 0 and len(codes) == m['events'], 'partial T class record')
    return [dict(row, event=e, index=map_replay.physical(row['prn'], sed), seed=64 | (row['g_tick'] & 63),
                 descriptor=m['event_track']['legend'][codes[e]])
            for e, sed, row in map_replay.predict(m['anchor'],m['seed'],m['events'],m['timeline'])]


def first_pd(startup, table):
    require(startup['complete'] and len(startup['samples']) == 4, 'incomplete TX_PD samples')
    out = []
    for r in startup['samples']:
        early, late = r['event'], r['words']['retire_event']
        require(0 <= early <= late < len(table) and r['native']['event'] == r['installed']['event'] == early
                and r['checks']['address'] and r['checks']['length'] and r['checks']['slot_budget'],
                'unbound TX_PD samples')
        low = r['words']['r8'] & 127
        out.append(dict(ticket=r['ticket'], programmed=early, returned=late, program_index=table[early]['index'],
                        return_index=table[late]['index'], r8low7=low, program_match=low == table[early]['index'],
                        return_match=low == table[late]['index'], return_mhz=2402+table[late]['t_rf'],
                        head_match=r['checks']['selected'], prior_owned=r['preceding_owned_head'],
                        overlap_us=r['next_program_to_return_us'], pd=r['descriptor']['pd'],
                        p0=r['descriptor']['p0'], f=r['descriptor']['f'], length=r['length'],
                        result=r['native']['result']))
    return out


def nominal_us(event, role):
    """Offset in this frozen 10 ms FT1 schedule, not a wall-clock reading."""
    require(role in ('G', 'T') and type(event) is int and event >= 0, 'invalid FT1 slot')
    return event*10000 + (13*125 if role=='T' else 0)


def locations(table, policy):
    """Both transmissions use the event's whitening seed. No absolute clock offset."""
    for e in table:
        for role, rf in (('G', e['g_rf'][policy]), ('T', e['t_rf'])):
            yield dict(event=e['event'], role=role, mhz=2402+rf, seed=e['seed'],
                       nominal_us=nominal_us(e['event'], role))


def align(packets, table, tolerance_us=125, *, folded=False):
    """Enumerate every reference event and direction using ADC differences only.

    One tick is a discrimination grid, not a clock-error bound. Require one and
    only one candidate for every row. No voting by payload contents or RX result.
    """
    if not packets:
        return []
    fits = []
    for policy in table[0]['g_rf']:
        slots = list(locations(table, policy))
        candidates = [[s for s in slots if s['seed']==p['seed'] and
                       (s['mhz']==p['centre_mhz'] or
                        (folded and (s['mhz']-p['centre_mhz']) % (RATE//1_000_000)==0))]
                      for p in packets]
        for reference in candidates[0]:
            assignment = []
            for p, possible in zip(packets,candidates):
                t = reference['nominal_us'] + (p['start']-packets[0]['start'])/16
                hit = [s for s in possible if abs(t-s['nominal_us']) <= tolerance_us]
                if len(hit) != 1:
                    break
                s, = hit
                assignment.append(dict(**s, scan=p['start'], delta_us=t-s['nominal_us']))
            if len(assignment) == len(packets) and len({s['nominal_us'] for s in assignment}) == len(packets):
                fits.append(dict(policy=policy, assignment=assignment))
    return fits


def schedule(packets, table, startup):
    verified = [r for r in packets if r['status']=='crc24' and r['length'] and not r['reserved'] and not r['empty']]
    fits = align(verified, table)
    diagnostic = align(packets, table)
    result = dict(crc24_fits=fits, all_control_fits=diagnostic, grid_us=125,
                  first_tx=first_pd(startup,table), joins=[], pd_joins=0,
                  scope='Conditional on complete samples, a single OPEN, and the tested map and slot models. '
                        'ADC positions are not calibrated across boards. No ACK, MIC or SDU identity.')
    if len(fits) != 1 or len(verified) < 2:
        return result
    fit, = fits
    for slot, packet in zip(fit['assignment'], verified):
        e = table[slot['event']]
        result['joins'].append(dict(event=e['event'], revision=e['revision'], role=slot['role'],
            start=packet['start'], t_mhz=2402+e['t_rf'], measured_mhz=packet['centre_mhz'],
            seed=e['seed'], t_class=e['descriptor'], views=packet['views'],
            length=packet['length'], send=packet['tx'], receive=packet['rx']))
    if len(diagnostic) == 1 and diagnostic[0]['policy'] == fit['policy']:
        strong = {(s['scan'], s['event'], s['role']) for s in fit['assignment']}
        all_slots = diagnostic[0]['assignment']
        if strong.issubset({(s['scan'],s['event'],s['role']) for s in all_slots}):
            result['paired_header_timing'] = paired_headers(all_slots, packets, strong)
    result['other_grids'] = {str(tol): [f['policy'] for f in align(verified,table,tol)]
                             for tol in (25, 250, 500)}
    result['map_sensitivity'] = {}
    for policy in table[0]['g_rf']:
        scores = []
        for slot in fit['assignment']:
            if slot['role'] == 'G':
                e = table[slot['event']]
                scores.append([e['event'], e['g_rf'][policy]+2402 == slot['mhz']])
        result['map_sensitivity'][policy] = scores
    return result


def paired_headers(slots, packets, good):
    # Report only same-event, same carrier, matching whitening and compatible A3
    # headers. The schedule is NOT the effective G receiver enable interval.
    outputs = []
    for left, a in zip(slots, packets):
        if left['role'] != 'G':
            continue
        for right, b in zip(slots, packets):
            if (right['role'] != 'T' or right['event'] != left['event'] or left['mhz'] != right['mhz']
                    or not b.get('frame_scans') or (right['scan'],right['event'],'T') not in good):
                continue
            delta = right['scan']-left['scan']
            outputs.append(dict(event=left['event'], centre_mhz=left['mhz'], seed=left['seed'],
                g_scan=left['scan'], t_scan=right['scan'], g_status=a['status'], t_status=b['status'],
                g_length=a['length'], t_length=b['length'], delta_scans=delta, delta_us=delta/16,
                nominal_offset_us=1625, displacement_us=delta/16-1625, t_duration_us=b['frame_scans']/16,
                nominal_group_remaining_us=3250-(delta+b['frame_scans'])/16, g_rx_enabled=None))
    return outputs


def coverage(table, first, fits):
    """Conditional opportunities, never an inference from silence or coincident time."""
    require(len(fits) == 1, 'no unique primary schedule model')
    fit, = fits
    slots = {s['event']:s for s in fit['assignment'] if s['role']=='T'}
    def entry(event):
        row = table[event]
        mhz = 2402 + row['t_rf']
        region = 'primary' if mhz in CENTRES else 'edge' if mhz in EDGE_BINS else 'outside'
        observed = slots.get(event)
        if observed:
            require(mhz == observed['mhz'] and row['seed'] == observed['seed'], 'T assignment mismatch')
        return dict(event=event, predicted_t_mhz=mhz, region=region,
                    predicted_g_mhz=2402+row['g_rf'][fit['policy']],
                    rx_class=row['descriptor'], primary_t_crc_scan=observed['scan'] if observed else None)
    return dict(model=fit['policy'], by_event=[entry(e) for e in range(len(table))],
                first_pd=[dict(ticket=pd['ticket'], program=entry(pd['programmed']),
                               retirement=entry(pd['returned'])) for pd in first])


def alias_review(primary, supplemental, table):
    """Sensitivity only. An ADC bin alone has no unique physical RF inverse."""
    packets = sorted(primary + supplemental, key=lambda row: row['start'])
    valid = [p for p in packets if p['status']=='crc24' and p['length']]
    results = {}
    for label, subset in (('data',valid),('headers',packets)):
        for folded in (False,True):
            key = label + ('_modulo' if folded else '_exact')
            results[key] = {str(g):[h['policy'] for h in align(subset,table,g,folded=folded)]
                            for g in (25,125,250,500)}
    augmented = align(packets,table,folded=True)
    info = dict(grid_models=results, slots=[], pairs=[], unique_physical_centres=False)
    if len(augmented)!=1 or len(valid)<2:
        return info
    fit, = augmented
    if any(options != [fit['policy']] for key in ('data_modulo','headers_modulo')
           for options in results[key].values()):
        return info
    # Do not let weak controls select a different assignment for valid data.
    strong = align(valid,table,folded=True)
    ref = align([p for p in primary if p['status']=='crc24' and p['length']],table)
    def ids(h):
        return {(s['scan'],s['event'],s['role'],s['mhz']) for s in h['assignment']}
    if (len(ref)!=1 or ref[0]['policy']!=fit['policy'] or
            not ids(ref[0]) <= ids(strong[0]) <= ids(fit)):
        return info
    for slot, row in zip(fit['assignment'], packets):
        info['slots'].append(dict(event=slot['event'],role=slot['role'],scan=slot['scan'],
            seed=slot['seed'],bin_mhz=row['centre_mhz'],model_mhz=slot['mhz'],views=row['views'],
            status=row['status'],length=row['length'],rx_class=table[slot['event']]['descriptor'],
            cfo_khz=row['cfo_khz'],supplemental=row['centre_mhz'] in EDGE_BINS))
    for a,b in zip(info['slots'],info['slots'][1:]):
        if (a['role']=='G' and b['role']=='T' and a['event']==b['event'] and
                a['seed']==b['seed'] and a['model_mhz']==b['model_mhz']):
            dt = b['scan']-a['scan']
            info['pairs'].append(dict(event=a['event'],g_status=a['status'],t_status=b['status'],
                                      scans=dt, us=dt/16, delta_from_slot_us=dt/16-1625,
                                      g_rx_enabled=None))
    return info


def pulse_edges(iq, start, length):
    """Contrast around an already decoded burst, never used to choose a packet."""
    per_us = RATE//1_000_000
    duration, remainder = divmod(SPS*(PREFIX+CONTROL+length*8+CRC_WIDTH),per_us)
    first, last = start-32*per_us, start+(duration+32)*per_us
    require(not remainder and duration > 64 and 0 <= first < last <= len(iq),
            'incomplete RX2 burst interval')
    raw = iq[first:last].astype(np.int64)
    power = np.sum(raw*raw,axis=1).reshape(-1,per_us).mean(axis=1)
    floor = float(np.median(np.r_[power[:16],power[-16:]]))
    inside = float(np.median(power[64:-64]))
    rails = int(np.count_nonzero((raw == -2048) | (raw == 2047)))
    crossings = []
    if inside > floor and not rails:
        for fraction in (.25,.5,.75):
            above = np.flatnonzero(power > floor+(inside-floor)*fraction)
            # Do not merge split runs or turn a truncated burst into a start/end.
            if (len(above) and above[0] > 0 and above[-1] < len(power)-1 and
                    above[-1]-above[0]+1 == len(above) and above[0] < 32+duration//2 <= above[-1]):
                crossings.append(dict(fraction=fraction,begin_us=int(above[0])-32,
                                      exclusive_end_us=int(above[-1])+1-32))
    return dict(start_scan=start, duration_us=duration, floor_power=floor, interior_power=inside,
                rail_words=rails, crossings=crossings)


def rx2_activity(iq, joins, events, *, slot_peaks=False):
    """Partition one conditional ADC timeline. Only primary G data fixes its slope."""
    points = [(r['event'],r['start']) for r in joins if r['role']=='G']
    require(len(points) >= 3 and len({e for e,_ in points}) == len(points) and
            all(0 <= e < events for e,_ in points), 'missing or duplicate G anchors')
    x, y = zip(*points)
    n = len(points)
    den = n*sum(e*e for e in x)-sum(x)**2
    slope = n*sum(e*p for e,p in points)-sum(x)*sum(y)
    intercept = sum(y)*den-sum(x)*slope
    require(slope > 0 and all(abs(n*(p*den-e*slope)-intercept) <= n*den*16*125 for e,p in points),
            'inconsistent G grid')
    # Round each boundary independently. Fractional sample drift must not create
    # overlapping bins or holes. Use Python integers for the large products.
    total = 200*n*den
    limits = [(200*intercept+i*n*slope+total//2)//total for i in range(events*200+1)]
    require(0 <= limits[0] < limits[-1] <= len(iq) and
            all(b-a in (799,800,801) for a,b in zip(limits,limits[1:])), 'invalid ADC coverage')
    rows = []
    for event in range(events):
        bounds = np.asarray(limits[200*event:200*event+201])
        segment = iq[bounds[0]:bounds[-1]].astype(np.int64)
        starts = bounds[:-1]-bounds[0]
        count = np.diff(bounds)
        sums = np.add.reduceat(segment,starts,axis=0)
        squares = np.add.reduceat(segment*segment,starts,axis=0).sum(axis=1)
        ac = count*squares-(sums*sums).sum(axis=1)
        rms = np.sqrt(ac)/count
        rows.append(dict(event=event, start=limits[200*event], end=limits[200*event+200],
                         peak_first_3250us=float(rms[:65].max()), peak_rest=float(rms[65:].max()),
                         bins_over={str(v):np.flatnonzero(ac > (count*v)**2).tolist() for v in (6,10,20)}))
        if slot_peaks:
            # The nominal 1625 us switch falls *inside* a 50 us bin.
            rows[-1].update(boundary_rms=float(rms[32]), t_peak_rms=float(rms[33:65].max()))
    pulses = [dict(event=r['event'], **pulse_edges(iq,r['start'],r['length'])) for r in joins
              if r['role']=='T' and sorted(r['views']) == [1,2]]
    return dict(g_anchors=points, period_scans=slope/den, origin_scans=intercept/(n*den),
                nominal_bin_us=50, events=rows, dual_t_pulses=pulses)


def program_span(uart, startup):
    """Bound distinct local programming bases only for this inspected BN=1 build."""
    from pcm_observation_evidence import native_tx_counter_observation, tx_residency_observation
    from secure_pcm_evidence import _row
    require(startup['complete'], 'missing four TXPD witnesses')
    parent, source = startup['scope']['parent'], startup['scope']['generation']
    counter = native_tx_counter_observation(uart, 1, parent, source)
    residence = tx_residency_observation(uart)
    require(counter['observation_pass'] and residence['pass'] and len(residence['rows']) == 1,
            'incomplete native ledger')
    # TX_STARTUP is recorded in collection order. Only the first four
    # programmed descriptors can be armed. Check the order and all four.
    samples = startup['samples']
    require(len(samples) == 4 and all(r['descriptor']['armed'] == 1 and
            r['native'] == s and r['length'] == 324 and s['wire'] == r['event'] == s['event'] and
            s['result'] == -14 and s['bytes'] == 320 and r['checks']['length'] and
            r['checks']['slot_budget'] and r['checks']['address']
            for r,s in zip(samples,counter['samples'],strict=True)), 'inconsistent first programmed counters')
    c, ledger = counter['record'], counter['ledger']
    lo, hi = samples[0]['event'], c['wire_base']
    count = ledger['programmed']
    require(0 <= lo <= hi < 65536 and c['used'] == c['batch_high'] == 1 and
            c['quota_waits'] == c['faults'] == 0 and count == c['groups'] == hi-lo+1 and
            count == ledger['submitted'] == ledger['returned'] == ledger['collected'] and
            [r['event'] for r in samples] == list(range(lo,lo+4)), 'non-contiguous or incomplete TX span')
    # The longest residency happened to witness the upper endpoint on this
    # record. Never project a maximum residence as the final event in general.
    held, = residence['rows']
    last = _row(uart, 'TX_RESIDENCY_ORIGIN', 'generation source_generation ticket valid irq', 'PCM')
    require(last and last['generation'] == parent == held['generation'] and last['source_generation'] == source
            and last['valid'] == 1 and last['irq'] == 0 and last['ticket'] == held['ticket']
            and held['event'] == hi and held['samples'] == count and held['result'] == -14,
            'no matching final-base residency witness')
    return dict(first_wire_base=lo, last_wire_base=hi, programmed=count,
                collected=ledger['collected'], free=ledger['free'], quota_waits=c['quota_waits'],
                faults=c['faults'], retained_txpd_events=[r['event'] for r in samples],
                residency_event=held['event'], residency_ticket=held['ticket'])


def program_opportunities(span, cover, activity):
    """Project a gapless local counter range onto a conditional event model. Never assign tickets."""
    opportunities = cover['by_event']
    lo, hi = span['first_wire_base'], span['last_wire_base']
    require(len(opportunities) == len(activity['events']) and 0 <= lo <= hi < len(opportunities) and
            hi-lo+1 == span['programmed'] and activity['nominal_bin_us'] == 50,
            'outside recorded event coverage')
    rows = []
    for i, (slot, rms) in enumerate(zip(opportunities,activity['events'],strict=True)):
        require(slot['event'] == rms['event'] == i, 'broken conditional event grid')
        if lo <= i <= hi:
            rows.append(dict(slot, projected_program_ordinal=i-lo+1,
                             boundary_rms=rms['boundary_rms'], t_peak_rms=rms['t_peak_rms']))
    decoded = [r for r in rows if r['primary_t_crc_scan'] is not None]
    require(len(decoded) == 1 and decoded[0]['region'] == 'primary' and
            sum(r['primary_t_crc_scan'] is not None for r in opportunities) == 1,
            'expected a single primary T reference')
    reference = decoded[0]
    regions = {key:sum(r['region'] == key for r in rows) for key in ('primary','edge','outside')}
    require(sum(regions.values()) == len(rows), 'undefined digital coverage')
    return dict(regions=regions, reference_event=reference['event'], reference_mhz=reference['predicted_t_mhz'],
                same_centre=[r['event'] for r in rows if r['predicted_t_mhz'] == reference['predicted_t_mhz']],
                by_event=rows)


def program_review(trial, build, base, startup, table, iq):
    """Use the exact single-program-per-group adapter and the saved signed application readback."""
    from audit_iob_install import TX_PD
    require(sha(build/'manifest.json') == '918e6bcb886f373f0a4e8da9347774b57a4885fc7c377c05b19af751ddc07457'
            and sha(trial/'SHA256SUMS') == 'ef3dc998dda3794b88f964599d56eaf27899d01c98c53d94131272e4a6ac8faf',
            'requires the reviewed TX_PD build and TX_WIRE trial')
    manifest = json.loads((build/'manifest.json').read_bytes())
    files = {p:sha(build/p) for p in ('ws63-audio.elf','ws63-audio-sign.bin','source/platform/ws63_native_tx.c')}
    require(files['ws63-audio.elf'] == TX_PD and manifest['vendor_tx_pd_version'] == 1 and
            all(manifest['files'][p]['sha256'] == h for p,h in files.items()), 'changed TX_PD producer')
    uart = trial/'observe/23121309.uart.bin'
    receipt = trial/'readback309/result.json'
    app = trial/'readback309/application.bin'
    seals = set((trial/'SHA256SUMS').read_text().splitlines())
    for path in (uart, receipt, app):
        require(f'{sha(path)}  ./{path.relative_to(trial)}' in seals, 'unsealed TX_WIRE input')
    r = json.loads(receipt.read_bytes())
    image = (build/'ws63-audio-sign.bin').read_bytes()
    require(r['serial'] == '23121309' and r['scope'] == [0x230000,0x3c4000] and
            r['whole_range_matches'] and r['plan_sha256'] == base['instrument']['plan_sha256'] and
            sha(uart) == base['instrument']['raw_uart_sha256'] and sha(app) == r['sha256_read'] and
            len(image) == r['signed_image_length'] <= r['bytes_read'] == 0x3c4000-0x230000 and
            app.read_bytes() == image.ljust(r['bytes_read'],b'\xff'), 'follower readback mismatch')
    span = program_span(uart.read_bytes(),startup)
    timing = base['schedule']
    cover = coverage(table,timing['first_tx'],timing['crc24_fits'])
    activity = rx2_activity(iq,timing['joins'],len(table),slot_peaks=True)
    return dict(version=1, primary_sha256=sha(trial/'ft1-review.json'), iq_sha256=base['instrument']['sha256'],
                uart_sha256=sha(uart), build=files, readback=r['sha256_read'], span=span,
                first_tx=timing['first_tx'], model=cover['model'], anchors=activity['g_anchors'],
                nominal_us=dict(boundary=[1600,1650],t_peak=[1650,3250],bin=50),
                **program_opportunities(span,cover,activity),
                rf_to_txpd_joins=0, rf_to_pcm_joins=0, performance_eligible=False,
                scope='Local programming counters projected as event ordinals only. RX2 wideband AC RMS in ADC '
                      'counts. No per-event TXPD selection, physical silence, RX gate or delivery verdict.')


def symbol_sequence(freq, target):
    """One least-squares sequence detector. Fit only the known prefix, not A3, CRC or data."""
    n = len(target)
    require(n == PREFIX and freq.ndim == 2 and freq.shape[1] == SPS and
            len(freq) >= n+CONTROL and np.isfinite(freq).all(), 'incomplete discriminator samples')
    # Ignore either end of the prefix. Predict the eight phase increments per
    # symbol from its neighbours and a DC term, all independent of payload.
    x = np.lib.stride_tricks.sliding_window_view(target, 3)[3:-3]
    coeff, _, rank, _ = np.linalg.lstsq(np.column_stack((x, np.ones(len(x)))),
                                       freq[4:n-4], rcond=None)
    require(rank == 4, 'singular prefix fit')
    triples = 2*((np.arange(8)[:,None] >> np.arange(2,-1,-1)) & 1)-1
    predicted = triples @ coeff[:3] + coeff[3]
    loss = ((freq[n-1:,None,:] - predicted[None,:,:])**2).sum(axis=2)
    # States are previous/current symbol. Start with the last two known
    # symbols, then minimize over both possible predecessors at each step.
    cost = np.full(4, np.inf)
    cost[2*int(target[-2]>0)+int(target[-1]>0)] = 0
    path = np.empty((len(loss),4), dtype=np.uint8)
    for i, branch in enumerate(loss):
        score = (cost.repeat(2)+branch).reshape(2,4)
        path[i] = score.argmin(axis=0)
        cost = score.min(axis=0)
    state = int(cost.argmin())
    result = np.empty(len(path), dtype=np.uint8)
    for i in range(len(path)-1,-1,-1):
        result[i] = state & 1
        state = (state >> 1) + 2*int(path[i,state])
    return result[:-1]  # unconstrained look-ahead at the end of the observation


def fixed_view(iq, row, sync, seeds):
    """Recheck a frozen view at its exact ADC sample, including the failed controls' data."""
    start, width = row['start'], row['inspected_scans']
    require(start >= 64 and start+width+64 <= len(iq) and
            width == SPS*(PREFIX+CONTROL+(8*row['length']+CRC_WIDTH if row['length'] else 0))
            and row['centre_mhz'] in CENTRES+EDGE_BINS, 'wrong frozen observation extent')
    x = iq[start-64:start+width+64]
    raw = x[:,0]+1j*x[:,1]
    lo = np.exp(-2j*np.pi*(row['centre_mhz']-2441)*np.arange(16)/16)
    y = np.convolve(raw*np.resize(lo,len(raw)), KERNEL, 'same')
    phase = np.angle(y[1:]*y[:-1].conj())*(8/np.pi)
    freq = phase[64:64+width].reshape(-1,SPS)
    base = (freq.mean(axis=1)>row['cfo_khz']/1000).astype(np.uint8)[PREFIX:]
    original = decode(base,sync,seeds)
    require(all(row[k]==v for k,v in original.items()), 'frozen decoder view differs')
    sample = x[64:-64]
    rails = (sample==-2048)|(sample==2047)
    require(int(rails.sum()) == row['rail_words'], 'clipping count differs')
    alternate = symbol_sequence(freq, prefix(sync))
    result = decode(alternate,sync,seeds)
    differences = np.flatnonzero(alternate != base)
    # Non-overlapping bins, including the partial last bin. Out-of-band
    # phase excursions have no per-bit error meaning.
    bins = []
    stride = RATE//10000
    for i in range(0,width,stride):
        j = min(i+stride,width)
        bins.append(dict(first_scan=i, scans=j-i, rail_words=int(rails[i:j].sum()),
                         raw_rms=float(np.sqrt(np.mean(abs(raw[i+64:j+64])**2))),
                         filtered_rms=float(np.sqrt(np.mean(abs(y[i+64:j+64])**2))),
                         large_steps=int((np.abs(phase[64+i:64+j])>1.5).sum())))
    return dict(scan=start, channel=row['channel'], original=original, alternative=result,
                differences_from_a3=differences.tolist(), same_a3=not bool(np.any(differences<CONTROL)),
                bins=bins)


def slot_review(base, edge, channels, table):
    """Retrospective diagnostic. Keep the original joint schedule fixed even on disagreement."""
    identity = base['identity']
    extra = combine(edge['observations'])
    frozen = alias_review(base['packets'],extra,table)
    require(edge['version']==1 and edge['digital_bins_mhz']==list(EDGE_BINS)
            and frozen == edge['alias_test'] and frozen['slots'], 'unbound supplemental schedule')
    slots = {slot['scan']:slot for slot in frozen['slots']}
    rows = base['observations']+edge['observations']
    keys = [(r['start'],r['channel']) for r in rows]
    require(len(keys)==len(set(keys)) and len(slots)==len(frozen['slots']) and
            sorted(keys)==sorted((s['scan'],ch) for s in slots.values() for ch in s['views']),
            'unmatched or repeated ADC view')
    views = []
    for r in sorted(rows,key=lambda v:(v['start'],v['channel'])):
        slot = slots[r['start']]
        view = fixed_view(channels[r['channel']],r,identity['sync'],identity['crc_inputs'])
        views.append(dict(event=slot['event'],role=slot['role'],supplemental=slot['supplemental'],
                          t_descriptor=slot['rx_class'],**view))
    return dict(version=1, primary_count=base['crc24_payloads'], iq_sha256=base['instrument']['sha256'],
                identity=identity, slots=frozen['slots'], pairs=frozen['pairs'], views=views,
                clock_bound_us=None, g_rx_enabled=None, pd_joins=0, rf_to_pcm_joins=0,
                performance_eligible=False,
                scope='TX_WIRE only. Fixed ADC starts and conditional roles from the original '
                      'schedule. No alternative CRC included in primary evidence. Threshold of '
                      '1.5 MHz is descriptive only. No MIC, receive aperture or delivery verdict.')


def dual_scan(channels, identity, workers, *, edge_review=False):
    """Search both views. Do not use a payload, event or CRC to set timing."""
    centres = EDGE_BINS if edge_review else CENTRES
    def run(task):
        n, centre = task
        return [dict(channel=n, **r) for r in scan_channel(channels[n], centre, identity['sync'],
                                                          identity['crc_inputs'], edge_review=edge_review)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = [r for block in pool.map(run, [(n,c) for n in channels for c in centres]) for r in block]
    return rows


def scan(trial, workers, *, edge_review=False, envelope=False, slots=None, tx_coverage=None):
    require(sum((edge_review, envelope, slots is not None, tx_coverage is not None)) <= 1, 'choose one diagnostic')
    record, identity, channels, m, startup = evidence(trial)
    table = predict(m)
    require(startup['complete'] and startup['scope']['parent'] == identity['t']['parent']
            and startup['handle'] == identity['t']['handle'] and startup['epoch'] == identity['t']['child'],
            'foreign startup transaction')
    if edge_review or envelope or slots is not None or tx_coverage is not None:
        frozen = trial/'ft1-review.json'
        digest = sha(frozen)
        entries = [s.split()[0] for s in (trial/'SHA256SUMS').read_text().splitlines()
                   if s.split()[1:] == ['./ft1-review.json']]
        require(entries == [digest], 'missing or ambiguous primary review digest')
        base = json.loads(frozen.read_bytes())
        require(base['version']==1 and base['centres_mhz']==list(CENTRES) and
                base['instrument']==record and base['identity']==identity and
                combine(base['observations'])==base['packets'] and
                schedule(base['packets'],table,startup)==base['schedule'], 'unbound primary evidence')
        if tx_coverage is not None:
            return program_review(trial,tx_coverage,base,startup,table,channels[2])
        if slots is not None:
            supplemental = sha(slots)
            require(digest=='d20826d6aaac169510c34d5e6a6b7fa492982d5c5652f12c67d930ff77a94412' and
                    supplemental=='3fc349591de73d3fb702881e4224e179df22e1654852d5ef7e821436eabf89b7',
                    'requires sealed TX_WIRE and the original digital edge report')
            edge = json.loads(slots.read_bytes())
            require(edge['primary_sha256']==digest and edge['iq_sha256']==record['sha256'],
                    'different ADC capture')
            return dict(primary_sha256=digest, supplemental_sha256=supplemental,
                        **slot_review(base, edge, channels, table))
        if envelope:
            timing = base['schedule']
            return dict(version=1, scope='RX2 wideband AC RMS in ADC counts. Conditional on the original '
                        'primary schedule. No source, packet, PD, silence or actual RX gate inference from energy.',
                        primary_sha256=digest, iq_sha256=record['sha256'],
                        coverage=coverage(table,timing['first_tx'],timing['crc24_fits']),
                        activity=rx2_activity(channels[2],timing['joins'],len(table)),
                        performance_eligible=False)
    rows = dual_scan(channels, identity, workers, edge_review=edge_review)
    packets = combine(rows)
    if edge_review:
        return dict(version=1, scope='Offline digital edges only. Aliasing and attenuation unknown. '
                    'No change to primary event assignment, packet count or TXPD and PCM verdicts.',
                    primary_sha256=digest, iq_sha256=record['sha256'], digital_bins_mhz=centres,
                    observations=rows, coverage=coverage(table,base['schedule']['first_tx'],
                                                          base['schedule']['crc24_fits']),
                    alias_test=alias_review(base['packets'],packets,table),
                    edge_pd_joins=0, performance_eligible=False)
    return dict(version=1, instrument=record, identity=identity, observations=rows, packets=packets,
                centres_mhz=CENTRES, control_views=sum('seed' in r for r in rows),
                crc24_payload_views=sum(r['status']=='crc24' and r['length']>0 for r in rows),
                crc24_payloads=sum(r['status']=='crc24' and r['length']>0 for r in packets),
                schedule=schedule(packets,table,startup), rf_to_pcm_joins=0, performance_eligible=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('--workers', default=3, type=int, choices=range(1,7))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--edge-review', action='store_true',
                      help='separate ±7 MHz digital-bin diagnostics for an already sealed primary scan')
    mode.add_argument('--rx2-envelope', action='store_true',
                      help='measure RX2 ADC activity separately from the sealed packet verdicts')
    mode.add_argument('--slot-review', type=Path, metavar='EDGE_JSON',
                      help='compare the frozen TX_WIRE ADC views without changing acquisition or verdicts')
    mode.add_argument('--tx-coverage', type=Path, metavar='TX_PD_BUILD',
                      help='compare local programming coverage and conditional RX2 opportunities in TX_WIRE')
    args = parser.parse_args()
    report = scan(args.trial.resolve(strict=True), args.workers, edge_review=args.edge_review,
                  envelope=args.rx2_envelope, slots=args.slot_review, tx_coverage=args.tx_coverage)
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
