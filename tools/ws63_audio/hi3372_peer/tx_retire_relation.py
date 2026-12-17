#!/usr/bin/env python3
"""Post-hoc T RX-class / T TX retirement comparison on sealed FangGe windows.

Only the first four TX tickets have individual status witnesses. Beyond them
the observable is a histogram. No RF, ACK, MIC or application inference.
"""
from collections import Counter
import hashlib
import json
import re
import sys

from map_replay import replay, require, UART
import observe_309 as t
import observe_3372 as g
from media_evidence import methods, start_decisions, start_reply, tx_pd_startup
from pcm_observation_evidence import native_tx_counter_observation, tx_residency_observation
from secure_pcm_evidence import _row


BASE = t.ROOT / 'artifacts/ws63-audio'
# Pin the evidence selection, including the interrupted, mixed-source control.
SEALS = {
    t.TX_PD_TRIAL: '9f32e7bfca1f25ff2c72daefe445a31cce9221c6bf46490d5296b59148988c72',
    t.TX_WIRE_TRIAL: 'ef3dc998dda3794b88f964599d56eaf27899d01c98c53d94131272e4a6ac8faf',
    t.B2_MAP_TRIAL: '482895c99a31b82532a652130a2646a4a0d1c209c99130eb5e100656945afe1b',
    t.RX_LEAD_TRIAL: 'a7dac0367f08eaa789a14088c7c16d2717cec5d95a37aa02f2bff1d3bbb35969',
    t.TX_DISPATCH_TRIAL: '3851c908d486a624f6453cdb4f1a1300fdd665d99b36ef94791936e882391c64',
    t.RX_HISTORY_TRIAL: 'c347dc03090678373db8931968d11ec472c17ad784983d7ea2136ea4040ad782',
    t.INSTALL_CHECK_TRIAL: '99b76bde3f9bac167813219ba36d6358d82dbd8c80d77e9d565481df55ddc02b',
    t.REJECT_TRIAL: '8741dd1642299306f1c189eb77a6a2501242e30f70dd09c39ba716512b197b96',
    t.HOST_CANCEL_TRIAL: '904b6ae07e95d693983b5612f782a29b10ca8872324a9083e7b9abc7ae30a58d',
    t.GROUP_INSTALL_TRIAL: 'cce0007bd3bb43c0d7c4b61040d2619468e2fdaa83f32bca9d2c2dc8a63823e2',
    t.LINK_CHECK_TRIAL: '6ce1274fe0c24f4d4de577cb7e3af76faa2cd37802dbd8c3075a73d5f876d878',
    t.IV_LAST_TRIAL: '63dfee463eb5a3f7aa4bf296451d5af985d16635979bad95e27baef710fac35e',
    t.MEMBER_CLOCK_TRIAL: 'f9d09b257eafacff36de3ef81be0995b3b992db23b87cb55a2998f2c060776b1',
}
# Manifest digest and observed normal retirement caller for each T ELF.
BUILDS = {
    t.TX_PD_ELF: ('tx-pd-20261213', '918e6bcb886f373f0a4e8da9347774b57a4885fc7c377c05b19af751ddc07457', 3442610),
    t.B2_MAP_ELF: ('b2-map-20261213', '34b89801c431a5ab62cfa030ffb1e4c366082dba90fa373ab2e936362b880574', 3443346),
    t.INSTALL_CHECK_ELF: ('install-check-20261213', '13ea03271df4d4d49e6345df9c7bdd2e604bd7f63f639464c8ab83abd3845046', 3443826),
    t.LINK_CHECK_ELF: ('link-check-20261213', '6aceb7ce1c967c84ffb7e6b67dde56849a367f4ab4d00c50abac8302ce07f2da', 3444570),
    t.IV_LAST_ELF: ('iv-last-20261214', 'ae4101069c67e222422afb5e8e8daa78fade9b2a7842ac4fe511ca4ef13e3b9f', 3444546),
}
TX_SOURCE = '0341e98accb89ec87517ccd798a70146cfb469324bb38126ef758c1b9e10a69c'
BINS = ('raw00', 'raw80', 'raw08', 'raw88')
SHIFTS = (-1, 0, 1)


def read_checked(path, expected):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == expected, f'hash mismatch {path.name}')
    return data


def build_profile(plan):
    name, digest, pc = BUILDS[plan['ws63_elf']]
    root = BASE / ('build-fangge-media-309-' + name)
    manifest = json.loads(read_checked(root / 'manifest.json', digest))
    for file, sha in [('source/platform/ws63_native_tx.c', TX_SOURCE),
                      ('ws63-audio.elf', plan['ws63_elf']),
                      ('ws63-audio-sign.bin', plan['ws63_signed']),
                      ('ws63-audio-app.fwpkg', plan['ws63_package'])]:
        require(manifest['files'][file]['sha256'] == sha, 'unbound T build')
        read_checked(root / file, sha)
    # This exact build predates the B2-centres policy field.
    if plan['ws63_elf'] == t.TX_PD_ELF:
        require('vendor_b2_map_version' not in manifest, 'unexpected TX_PD profile')
        manifest['vendor_b2_map_version'] = 0
    versions = {k: manifest[k] for k in ('vendor_child_map_version', 'vendor_rx_base_version',
                                        'vendor_tx_pd_version', 'vendor_b2_map_version')}
    require(versions['vendor_tx_pd_version'] == 1, 'missing TX_PD build')
    return pc, versions


def active_uart(raw, receipt, marker):
    boundary = receipt['reset_boundary']
    start = boundary['offset']
    require(receipt['serial'] == marker['serial'] == t.SERIAL and receipt['query_media'] is True
            and receipt['start_seen'] is True and receipt['nominal_source_ms'] == 3000
            and receipt['window_seconds'] == 30 and receipt['boot_count'] == boundary['version'] == 1
            and type(start) is int and 0 <= start < len(raw)
            and boundary['uart_offsets'] == {t.SERIAL: start}
            and boundary['held_observed_s'] >= 0.5
            and boundary['held_observed_s'] >= boundary['quiet_observed_s'] >= 0.2
            and receipt['uart_sha256'] == hashlib.sha256(raw).hexdigest(), 'T reset boundary')
    active = raw[start:]
    require(active.count(t.BOOT) == active.count(t.ANNOUNCE) == 1
            and active.index(t.BOOT) < active.index(t.ANNOUNCE)
            and marker['uart_offset'] == start + active.index(t.ANNOUNCE)
            and marker['text'] == t.ANNOUNCE.decode(), 'T boot or announcement boundary')
    return active


def edge_profile(name):
    """Bind each RX_EDGE trace to its own seal, including a fresh T with the previous G."""
    import media_evidence as media
    if name in (t.AC1_TRIAL, t.PARENT_IV_TRIAL, t.CCM_DUAL_TRIAL):
        variant = name == t.PARENT_IV_TRIAL
        dual = name == t.CCM_DUAL_TRIAL
        tag = 'CCM_DUAL' if dual else 'PARENT_IV' if variant else 'AC1'
        seal = getattr(media, tag + '_SEAL', None)
        require(isinstance(seal, str) and re.fullmatch('[0-9a-f]{64}', seal)
                and seal not in (media.MEMBER_QUEUE_SEAL, media.MEMBER_AUTH_SEAL,
                                 media.TX_RETIRE_SEAL, media.MEMBER_HISTORY_SEAL)
                and (not variant or seal != media.AC1_SEAL)
                and (not dual or seal not in (media.AC1_SEAL, media.PARENT_IV_SEAL))
                and seal not in SEALS.values(), f'unsealed or crossed {tag} window')
        if dual:
            return seal, t.check_ccm_dual_plan
        return seal, t.check_parent_iv_plan if variant else t.check_ac1_plan
    require(name in (t.MEMBER_QUEUE_TRIAL, t.MEMBER_AUTH_TRIAL), 'unknown RX_EDGE window')
    auth = name == t.MEMBER_AUTH_TRIAL
    seal = media.MEMBER_AUTH_SEAL if auth else media.MEMBER_QUEUE_SEAL
    require(isinstance(seal, str) and re.fullmatch('[0-9a-f]{64}', seal)
            and seal not in (media.TX_RETIRE_SEAL, media.MEMBER_HISTORY_SEAL)
            and (not auth or (seal != media.MEMBER_QUEUE_SEAL and seal not in SEALS.values())),
            'unsealed or crossed RX_EDGE window')
    return seal, t.MEMBER_WINDOWS[name].verify


def read_window(name, out, *, seal=None):
    root = BASE / name
    auth = name == t.MEMBER_AUTH_TRIAL
    variant = name == t.PARENT_IV_TRIAL
    dual = name == t.CCM_DUAL_TRIAL
    protected = variant or dual or name == t.AC1_TRIAL
    if auth or protected:
        tag = 'CCM_DUAL' if dual else 'PARENT_IV' if variant else 'AC1' if protected else 'MEMBER_AUTH'
        expected, check = edge_profile(name)
        require(seal == expected and root.resolve() == root, f'unbound {tag} archive')
        if protected:
            require(not (root/'SHA256SUMS').is_symlink(), f'redirected {tag} seal')
    digest = SEALS[name] if seal is None else seal
    seal = read_checked(root / 'SHA256SUMS', digest)
    hashes = {}
    for line in seal.decode().splitlines():
        sha, path = line.split('  ', 1)
        key = path.removeprefix('./')
        require(key not in hashes, 'duplicate sealed path')
        hashes[key] = sha

    def read(path):
        if protected:
            target = root / path
            require(target.resolve() == target and root in target.parents, f'redirected {tag} evidence')
        return read_checked(root / path, hashes[str(path)])

    plan = json.loads(read('plan.json'))
    if protected:
        check(plan)
    receipt = json.loads(read('observe/result.json'))
    marker = json.loads(read('observe/announce-request.json'))
    require(plan['ws63_trial'] == name and plan['role_order'] == 'FangGe G / WS63 23121309 T'
            and json.loads(read('observe-exits.json')) == dict(ws63=0, fangge=0), 'window identity')
    if auth or protected:
        scope = [0x230000, t.CCM_DUAL_END if dual else t.PARENT_IV_END if variant else t.RX_EDGE_END]
        readback = (t.CCM_DUAL_READBACK if dual else t.PARENT_IV_READBACK if variant else
                    t.AC1_READBACK if protected else t.RX_EDGE_READBACK)
        # verified_announcer checks the original installation, full XIP, marker and plan.
        # Also bind this window's AP1 witnesses to its own seal, even when XIP is unchanged.
        for file in ('result.json', 'readback.cfg', 'openocd.log'):
            read('readback309/' + file)
        if protected:
            require(plan['ws63_flash_range'] == scope
                    and len(read('readback309/application.bin')) == scope[1] - scope[0],
                    f'short {tag} application readback')
    verified = t.verified_announcer(root)
    require(all(receipt[k] == v for k, v in verified.items())
            and verified['image'] == plan['ws63_signed'] and verified['package_sha256'] == plan['ws63_package']
            and verified['readback_sha256'] == hashes['readback309/application.bin'], 'T image receipt')
    if dual:
        # Neither image is inherited. Check the signed G, full span and preserved
        # extension sector using the same proof as the paired media reviewer.
        peer = json.loads(read('observed-3372/result.json'))
        require(peer['paired_ws63'] == verified and peer['hi3372_signed_sha256'] == t.CCM_SELECTOR_SIGNED,
                'crossed CCM_DUAL observer')
        g.check_refresh_receipt(root, peer)
        for key in ('before.bin', 'after.bin', 'before-extension.bin', 'events.jsonl'):
            read('flash3372/' + key)
        elf = BASE / 'hi3372-ccm-select-20261216/checked/application.elf'
        require(g.service_install(root/'flash3372', elf) == g.CCM_SELECTOR_RELEASE,
                'wrong CCM_DUAL G readback')
        out['g_readback_sha256'] = hashes['flash3372/after.bin']
    uart = read(UART)
    raw = active_uart(uart, receipt, marker)
    if auth or protected:
        prefix = uart[:receipt['reset_boundary']['offset']]
        require(verified['verified_scope'] == scope and verified['readback_sha256'] == readback
                and b'RX_EDGE' not in prefix and (not protected or b'QUERY_SUITE_' not in prefix)
                and (not variant or b'PARENT_IV_RETIRED' not in prefix)
                and (not dual or (b'CCM_SELECTOR_RETIRED' not in prefix and b'PARENT_IV_RETIRED' not in uart)),
                f'wrong {tag} AP1 or boot')
        out['t_ap1_receipt_sha256'] = hashes['readback309/result.json']
    out.update(seal_sha256=digest, uart_sha256=hashes[str(UART)], plan_sha256=hashes['plan.json'],
               t_elf=plan['ws63_elf'], t_signed=plan['ws63_signed'], g_signed=plan['signed'],
               t_ap1=verified['readback_sha256'], reset_offset=receipt['reset_boundary']['offset'],
               announce_offset=marker['uart_offset'])
    return raw, plan, verified, marker, read


def start_binding(raw, plan, verified, marker, read):
    g.check_install_pair(plan['signed'], (plan['ws63_signed'], plan['ws63_package']), plan)
    rec = json.loads(read('observed-3372/result.json'))
    require(rec['serial'] == g.PROBE and rec['paired_ws63'] == verified and rec['marker'] == marker
            and rec['hi3372_signed_sha256'] == plan['signed'] and rec['boot_exit'] == rec['snapshot_exit'] == 0
            and marker['receipt_monotonic_ns'] <= rec['marker_seen_ns'] <= rec['pmu_launch_ns']
            < rec['record_capture_ns'], 'G observation identity')
    def record(tag):
        data = read('observed-3372/' + tag + '.bin')
        require(hashlib.sha256(data).hexdigest() == rec[tag+'_sha256'], 'G record identity')
        return data
    paths = g.host_path_record(record('host-paths'), guarded=True)
    member = g.native_member_record(record('native-member'))
    channel = g.native_open_record(record('native-open'))
    controller = g.native_controller_record(record('native-controller'))
    peer = {k: paths[k] for k in ('generation', 'connection', 'handle', 'set', 'label')}
    require(all(member[k] == v for k, v in peer.items())
            and all(channel[k] == peer[k] == controller[k] for k in ('generation', 'connection'))
            and controller['member_handle'] == peer['handle'] and controller['member'] == peer['label']
            and controller['group_handle'] == paths['group_handle']
            and controller['set_done'] == controller['count'] == member['up'] == member['host_linked'] == 1
            and controller['role'] == controller['set_status'] == member['failed'] == member['foreign']
            == member['create_rc'] == channel['invalid'] == 0
            and channel['opened'] == channel['member_up'] == 1, 'G member or OPEN identity')
    cmd = methods(record('media-methods'))
    decisions = start_decisions(raw, cmd, paths)
    require(paths['ready'] and paths['generation'] > 0 and paths['handle'] > 0
            and all(op['confirmed'] for op in paths['operations'][:2])
            and start_reply(cmd, paths) and decisions['complete'] and decisions['decisions'][-1]['queued'],
            'G/T accepted START')
    return peer, decisions


def row(raw, tag, fields, subsystem='PCM'):
    r = _row(raw, tag, fields + ' irq', subsystem)
    require(r and r['irq'] == 0, 'missing, duplicate or invalid ' + tag)
    return r


def event_binding(raw, m, peer, start, tx):
    ident, n = m['identity'], m['events']
    parent, child = ident['parent'], ident['child']
    auth = row(raw, 'QUERY_NATIVE_AUTH_READY', 'generation acb auth_seen pair_seen protection sealed', 'CTRL')
    owner = row(raw, 'CHILD_CRYPTO_RETIRED', 'generation acb iob role installed retired result install_result '
                'parent_protection child_protection', 'CTRL')
    ctx = row(raw, 'QUERY_VENDOR_CONTEXT', 'generation acb group label precursor proposal instant ticks '
              'sdu_g sdu_t rejected duplicates error retired', 'CTRL')
    require(auth['generation'] == ctx['generation'] == parent == start['parent'] == tx['scope']['parent']
            and auth['acb'] == ctx['acb'] and auth['auth_seen'] == auth['pair_seen'] == auth['sealed'] == 1
            and owner['generation'] == parent and owner['acb'] == auth['acb'] and owner['iob'] == tx['handle']
            and owner['role'] == owner['installed'] == owner['retired'] == 1
            and owner['result'] == owner['install_result'] == 0
            and auth['protection'] == owner['parent_protection'] == owner['child_protection'] == 3840
            and ctx['group'] == peer['set'] and ctx['label'] == peer['label']
            and ctx['precursor'] == ctx['proposal'] == ctx['retired'] == 1
            and ctx['rejected'] == ctx['duplicates'] == ctx['error'] == 0
            and ctx['instant'] == start['instant'] == m['anchor'] and ctx['ticks'] == m['group_ticks'] == 80
            and ctx['sdu_g'] == ctx['sdu_t'] == 320 and tx['handle'] == ident['handle']
            and tx['epoch'] == start['epoch'] == child and tx['scope']['generation'] == start['stream']
            and start['decisions'][-1]['prepared_us'] <= tx['samples'][0]['native']['submitted_us'],
            'crossed authentication, group, OPEN, stream or anchor')
    fence = row(raw, 'NATIVE_EVENT_FENCE', 'parent child role handle installation result next settled normal '
                'late skipped cancelled active fault pending completed', 'CTRL')
    radio = row(raw, 'RADIO_BUDGET', 'result generation handle checks role valid env_group env_event env_first '
                'env_events sed100 sed156')
    require(all(fence[k] == v for k, v in ident.items()) and ident['role'] == radio['role'] == 1
            and fence['next'] == fence['settled'] == fence['normal'] == n == len(m['event_track']['codes'])
            and all(fence[k] == 0 for k in 'result late skipped cancelled active fault pending completed'.split())
            # PHY retention is keyed by the parent generation and child
            # handle. The child epoch is independently bound by the fence.
            and radio['generation'] == parent and radio['handle'] == ident['handle'] and radio['result'] == 0
            and radio['checks'] >= n and radio['valid'] == radio['env_events'] == 1
            and radio['env_group'] == 80 and radio['env_event'] == radio['sed100'] == 26
            and radio['env_first'] == radio['sed156'] & 511 == 13, 'event fence or budget')


def raw_bucket(r8, r10):
    return BINS[((r8 >> 7) & 1) | ((r10 >> 6) & 2)]


def parent_drain(raw, tx):
    """Exclusive T STOP/fault exit. Native retirement does not establish peer release."""
    from tx_drain_evidence import board, rx_board
    parent = tx['scope']['parent']
    end = row(raw, 'END', 'node fault')
    require(end['node'] == 2 and end['fault'] <= 0, 'unknown T endpoint exit')
    fault = end['fault'] < 0
    for marker in (b'[AUDIOPCM] FAULT_SOURCE_RUN ', b'[AUDIOPCM] QUERY_FAULT_DETAIL ',
                   b'[AUDIOCTRL] SERVICE_CHANNEL_FAULT_RETIRED '):
        require(raw.count(marker) == int(fault), 'crossed T fault evidence')
    require(raw.count(b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED ') == int(not fault), 'crossed T normal evidence')
    quiet = 'native tx rx associated queued inflight rx_used txpd buffers'
    if fault:
        quiet += ' tx_queued tx_inflight tx_done parent_alive'
        retired = row(raw, 'SERVICE_CHANNEL_FAULT_RETIRED',
                      'generation epoch fault native_fault owner_fault state native_retired ' + quiet, 'CTRL')
        require(retired['epoch'] == tx['epoch'] and retired['state'] == 6 and retired['native_retired'] == 1
                and min(retired[k] for k in ('fault', 'native_fault', 'owner_fault')) < 0, 'T fault identity')
    else:
        quiet += ' fault owner_fault term_failed'
        retired = row(raw, 'SERVICE_CHANNEL_RETIRED', 'generation ' + quiet, 'CTRL')
        drain = board(raw, parent)
        rx = rx_board(raw, parent, tx['epoch'], tx['handle'])
        require(drain['observation_pass'] and rx['observation_pass']
                and drain['scope']['started'] == rx['owner']['started'] == 1
                and not drain['scope']['collisions'], 'T STOP drain')
    require(retired['generation'] == parent and not any(retired[k] for k in quiet.split()),
            'unretired T channel')
    return 'fault' if fault else 'stop'


def program_span(raw, tx, pc, out, *, check_outlet=False):
    """Use one-new-PDU strict monotonicity, first four armed bases and terminal base.

    ws63_native_tx.c:1214-1235,1286-1355. Longest residency need not be last.
    """
    require(tx['complete'], tx.get('error', 'incomplete TX_PD'))
    parent, stream = tx['scope']['parent'], tx['scope']['generation']
    counter = native_tx_counter_observation(raw, 1, parent, stream)
    ledger, scope = counter['ledger'], counter['record']
    require(ledger and scope, 'missing counter or ledger')
    raw_scope = row(raw, 'TX_RAW_SCOPE', 'generation returned overflow')
    prefix = b'[AUDIOPCM] TX_RAW_SOURCE '
    sources = [row(line, 'TX_RAW_SOURCE', 'slot pc context samples')
               for line in raw.splitlines(keepends=True) if line.startswith(prefix)]
    out.update(ledger=ledger, counter=scope, raw_scope=raw_scope, sources=sources,
               tx_scope=tx['scope'], handle=tx['handle'], epoch=tx['epoch'])
    reasons = []
    if ledger['cancelled'] or ledger['expired'] or ledger['security']:
        reasons.append('cancelled, expired or security retirement')
    if len(sources) != 1 or raw.count(prefix) != 1 or sources[0]['context'] or sources[0]['pc'] != pc:
        reasons.append('missing, mixed or unexpected retirement source')
    if reasons:
        out['excluded_startup'] = [dict(ticket=s['ticket'], event=s['event'], words=s['words'])
                                   for s in tx['samples']]
        raise ValueError(', '.join(reasons))
    require(counter['observation_pass'] and counter['samples'] == [s['native'] for s in tx['samples']],
            'unbound TX counter or startup')
    if check_outlet:
        out['t_outlet'] = parent_drain(raw, tx)
    if not check_outlet or out['t_outlet'] == 'fault':
        drain = row(raw, 'TX_DRAIN_SCOPE', 'generation started ended collisions held')
        require(drain['generation'] == parent and not any(drain[k] for k in ('started','ended','collisions','held')),
                'TX_DRAIN_SCOPE')
    for tag, fields in [('TX_ACCEPT_SCOPE', 'expired_before_copy expired_after_copy clock_errors saturated'),
                        ('TX_WINDOW_SCOPE', 'receipt before_copy after_copy publication saturated')]:
        check = row(raw, tag, 'generation ' + fields)
        require(check['generation'] == parent and all(check[k] == 0 for k in fields.split()), tag)
    lo, hi = tx['samples'][0]['native']['wire'], scope['wire_base']
    count = hi - lo + 1
    require(4 <= count and 0 <= lo <= hi < 65536 and scope['quota_waits'] == 0
            and scope['groups'] == ledger['programmed'] == ledger['submitted'] == ledger['returned']
            == ledger['collected'] == count, 'sparse, wrapped or inconsistent programmed span')
    require(raw_scope['generation'] == parent and raw_scope['overflow'] == sources[0]['slot'] == 0
            and raw_scope['returned'] == sources[0]['samples'] == count
            and all(type(ledger.get(k)) is int and 0 <= ledger[k] <= count for k in BINS)
            and sum(ledger[k] for k in BINS) == count, 'retirement source accounting')
    first = []
    for i, s in enumerate(tx['samples']):
        native, checks, words = s['native'], s['checks'], s['words']
        require(s['event'] == native['wire'] == lo + i and native['packet'] == lo + i + 1
                and s['ticket'] == i + 1 and words['pc'] == pc and words['ctx'] == 0
                and native['result'] == -14 and checks['address'] and checks['length'] and checks['slot_budget']
                and (checks['selected'] or s['preceding_owned_head']), 'unbound startup event or caller')
        first.append(dict(ticket=s['ticket'], event=s['event'], packet=native['packet'], wire=native['wire'],
                          pd=s['descriptor']['pd'], head=s['installed']['head'], length=s['length'],
                          preceding_owned_head=s['preceding_owned_head'], words=words,
                          observed=raw_bucket(words['r8'], words['r10']), retire_delta=s['retire_delta']))
    require(all(v <= ledger[k] for k, v in Counter(s['observed'] for s in first).items()),
            'startup statuses contradict ledger')
    held = tx_residency_observation(raw)
    origin = row(raw, 'TX_RESIDENCY_ORIGIN', 'generation source_generation ticket valid')
    require(held['pass'] and len(held['rows']) == 1, 'residency accounting')
    longest = held['rows'][0]
    require(origin['generation'] == longest['generation'] == parent and origin['source_generation'] == stream
            and origin['valid'] == 1 and origin['ticket'] == longest['ticket'] and longest['samples'] == count
            and lo <= longest['event'] <= hi and longest['result'] == -14, 'residency identity')
    out.update(first_four=first, longest_residency=longest, lo=lo, hi=hi, loads=count)
    return lo, hi


def rx_class(item):
    if item['kind'] == 'clean_zero':
        return 'clean_zero'
    if item['kind'] == 'error' and (item['signature'], item['raw11']) in (
            (0x8001, 0), (0x8008, 324), (0x8010, 324)):
        return hex(item['signature'])
    return None


def compare(track, lo, hi, first, ledger, shift):
    """Hold TX fixed. Shift only T RX indexing and reset history at first programmed base."""
    legend = track['legend']
    codes = track['codes']
    predicted, classes, deltas = [], [], []
    prior = False
    for event in range(lo + shift, hi + shift + 1):
        i = event - track['first']
        if not 0 <= i < len(codes):
            return dict(supported=False, event=event, reason='missing RX index')
        item = legend[codes[i]]
        label = rx_class(item)
        if label is None:
            return dict(supported=False, event=event, reason='unclassified RX', item=item)
        current = label in ('0x8001', '0x8010')
        predicted.append('raw88' if current else 'raw80' if prior else 'raw00')
        deltas.append(int(current))
        classes.append(label)
        prior = current
    counts = {k: predicted.count(k) for k in BINS}
    differences = {k: counts[k] - ledger[k] for k in BINS}
    startup = [dict(ticket=s['ticket'], rx_event=s['event'] + shift, rx_class=classes[i],
                    predicted=predicted[i], predicted_retire_delta=deltas[i],
                    bucket_match=predicted[i] == s['observed'], delta_match=deltas[i] == s['retire_delta'])
               for i, s in enumerate(first)]
    return dict(supported=True, first_four=startup, predicted_by_base=predicted,
                rx_counts=dict(Counter(classes)), predicted=counts, predicted_minus_observed=differences,
                ledger_match=not any(differences.values()))


def evaluate(name):
    out = dict(window=name, eligible=False)
    try:
        raw, plan, verified, marker, read = read_window(name, out)
        pc, profile = build_profile(plan)
        tx = tx_pd_startup(raw)
        lo, hi = program_span(raw, tx, pc, out)
        peer, start = start_binding(raw, plan, verified, marker, read)
        m = replay(raw, require_event_track=True, **profile)
        event_binding(raw, m, peer, start, tx)
        track = m['event_track']
        # The local RX cookie and map installation have distinct allocators.
        require(track['first'] == 0 and track['cookie'] > 0, 'RX track identity')
        out.update(peer=peer, start=start, identity=m['identity'], profile=profile, track=track,
                   unclassified=[dict(event=i, item=track['legend'][c]) for i, c in enumerate(track['codes'])
                                 if rx_class(track['legend'][c]) is None])
        out['comparisons'] = {str(k): compare(track, lo, hi, out['first_four'], out['ledger'], k) for k in SHIFTS}
        require(out['comparisons']['0']['supported'], 'unsupported RX class or coverage in programmed span')
        out['eligible'] = True
    except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
        out['reason'] = str(exc)
    return out


def report():
    windows = [evaluate(name) for name in SEALS]
    eligible = [w for w in windows if w['eligible']]
    summary = dict(eligible=len(eligible), excluded=[w['window'] for w in windows if not w['eligible']],
                   loads=sum(w['loads'] for w in eligible), first_four_count=4 * len(eligible),
                   observed={k: sum(w['ledger'][k] for w in eligible) for k in BINS}, comparisons={})
    for shift in map(str, SHIFTS):
        seen = {w['window']: w['comparisons'][shift] for w in eligible}
        supported = {k: v for k, v in seen.items() if v['supported']}
        tickets = [s for v in supported.values() for s in v['first_four']]
        summary['comparisons'][shift] = dict(
            unsupported=[k for k in seen if k not in supported],
            ledger_matches=sum(v['ledger_match'] for v in supported.values()),
            ledger_failures=[k for k, v in supported.items() if not v['ledger_match']],
            first_four_compared=len(tickets), bucket_matches=sum(s['bucket_match'] for s in tickets),
            delta_matches=sum(s['delta_match'] for s in tickets),
            both_match=sum(s['bucket_match'] and s['delta_match'] for s in tickets))
    return dict(scope='Post-hoc T-local association only. Individual witnesses cover four tickets per window. '
                      'No independent prediction, ACK, MIC, RF, peer delivery or application verdict.',
                summary=summary, windows=windows)


if __name__ == '__main__':
    result = report()
    print(json.dumps(result, indent=2, sort_keys=True))
    negative, = [w for w in result['windows'] if w['window'] == t.REJECT_TRIAL]
    sys.exit(0 if result['summary']['excluded'] == [t.REJECT_TRIAL]
             and negative.get('ledger', {}).get('cancelled') == 1
             and len(negative.get('sources', [])) == 2 else 1)
