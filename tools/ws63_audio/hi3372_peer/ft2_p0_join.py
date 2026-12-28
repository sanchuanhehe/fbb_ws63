"""Read-only P0 adjudication. Keep the three original review failures and the full UART."""
from collections import Counter
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import ft2_p0_media as m
import ft2_p0_observe as ob
import ft2_p0_rxpd as rxpd
import restart_queue as rq
from ft2_p0_media import fields, need

P0 = ob.W
RESULT = P0.with_name('hi3372-ft2-p0-result-20261228')
PLAN = '10f283bb9df704aa2c2dbe788fa92265ee56d847eab1a360f3f3802e65ee8421'
FROZEN = '6c83d9c52e06aceae92e84459db17cabf18d3e0904ab369e03c583478b2e8409'
INPUTS = '7a30d9583acb1b9b258ca46c356d5f6b45b1ac8c51aeed219fa84fe7d6064dfe'
READER = '0605c8cbd6a11305468abe18ae071491457bcf64ab65e726acb000710d29b935'
XO = b'xo update temp:3,diff:0,xo:0x3083c\r\n'


def pinned(file, digest):
    need(file.is_file() and not file.is_symlink(), 'missing or indirect evidence')
    data = file.read_bytes()
    need(sha256(data).hexdigest() == digest, 'file mismatch '+file.name)
    return data


def capture():
    need(Path.cwd() == Path(__file__).resolve().parents[3], 'run at repository root')
    records = pinned(RESULT/'input.sha256', INPUTS).decode().splitlines()
    for line in records:
        digest, name = line.split('  ', 1)
        pinned(Path(name), digest)
    previous = json.loads(pinned(RESULT/'frozen-review.json', FROZEN))
    fields(previous, trial=P0.name, plan_sha256=PLAN, objects=52,
           t_slice_sha256=rxpd.UART, reusable=False, rf=None)
    fields(previous['result'], errors=dict(association='unexpected fields prior_result',
           rx='unverified RXPD histogram', turn_decode='TURN block boundary or order'),
           normal_release=None, media_pass=None, full_acceptance=False)
    g = P0/'observed-3372'
    retained = json.loads(pinned(g/'result.json', previous['g_retired']))

    @cache
    def fetch(key):
        return pinned(g/(key+'.bin'), retained[key+'_sha256'])

    return fetch, pinned(P0/'observe'/'23121309.uart.bin', rxpd.UART), previous


def turn_records(raw):
    """Demultiplex one complete record between lines, never drop a partial block or arbitrary text."""
    lines = raw.splitlines(keepends=True)
    n = 526
    need(len(lines) > n+1 and lines[n] == XO and
         lines[n-1].startswith(b'[AUDIOPCM] RX_TURN_BLOCK offset=360 data=') and
         lines[n+1].startswith(b'[AUDIOPCM] RX_TURN_BLOCK offset=366 data='), 'P0 XO extent')
    offset = sum(map(len, lines[:n]))
    projected = b''.join(lines[:n]+lines[n+1:])
    need(projected[:offset]+XO+projected[offset:] == raw, 'non-reversible framing')
    decoded = m.turn.decode(projected)
    fields(decoded, uart_sha256=sha256(projected).hexdigest())
    # Verify each original TURN line again in rxpd._projection. Carry both digests.
    proof = dict(offset=offset, interleaved=XO.hex(), line=n+1, projected_sha256=decoded['uart_sha256'])
    return dict(decoded, uart_sha256=sha256(raw).hexdigest(), framing=proof)


def prior_transition(raw):
    """A stale prior sample is a separate fact from validating a new parent at sample 2."""
    parents = m._rows(raw, 'PARENT', 2)
    clocks = m._rows(raw, 'CLOCK_REFERENCE', 2)
    changes = m._rows(raw, 'PARENT_MAP_TRANSITION', 4)
    identity = ('acb','generation','role','interval','duration88','duration92',
                'timeout_native','addr_type','peer','protection')
    need(all(parents[0][k] == parents[1][k] for k in identity), 'parent identity change')
    for i, row in enumerate(changes):
        fields(row, version='1', parent='1', child='1', role='1', handle='1', installation='1',
               result='0', revision=str(i+1), late=str(i+1), failed='0', approved='1', settled='1')
        need(row['old'] != row['new'] and 0 < int(row['effective']) < 1 << 30 and
             (not i or (changes[i-1]['new'] == row['old'] and
                        int(changes[i-1]['effective']) < int(row['effective']))),
             'P0 nonwrapping map continuity')
    for i, (row, clock) in enumerate(zip(parents, clocks, strict=True)):
        change = changes[i]
        fields(row, sample=str(i+1), acb='0', generation='1', role='1', interval='80',
               protection='3840', map_pending='0', revalidated='1', prior_result=('0','-7')[i],
               wire_map=change['new'], sed_map=m.cm._event_sed(change['new'], False))
        fields(clock, sample=row['sample'], generation=row['generation'], role=row['role'],
               seq=row['seq'], interval=row['interval'], quality='uncalibrated')
        need(int(change['effective']) <= int(clock['remote']) < int(changes[i+1]['effective']),
             'new reference outside the approved interval')
    need(int(parents[0]['seq']) < int(parents[1]['seq']) and
         int(clocks[1]['remote'])-int(clocks[0]['remote']) ==
         (int(clocks[1]['event'])-int(clocks[0]['event']))*80, 'reference order')
    return dict(samples=parents, clocks=clocks, changes=changes, prior_sample_matches=False,
                current_revalidated=True, origin_of_stale_proven=False)


def association(fetch, raw, life):
    evidence = prior_transition(raw)
    prior, current = evidence['samples']
    checked = []
    def check(row, **expected):
        if row == current:
            # Only this exact predicate is different in the secondary interpretation.
            # Never mutate either record. A fresh parent is required by both readers.
            need(expected == dict(sample='2', acb='0', generation='1', role='1', peer=current['peer'],
                 protection='3840', interval='80', map_pending='0', revalidated='1', prior_result='0'),
                 'unexpected parent check')
            checked.append(2)
            return fields(row, **(expected | dict(prior_result='-7')))
        if row == prior:
            checked.append(1)
        return fields(row, **expected)

    record = m._reader(m, READER, '_air', fields=check)(fetch, raw, life)
    need(checked == [1,2], 'parent check count')
    lease = record['maps']['lease']
    fields(lease, revision=1, effective=int(evidence['changes'][0]['effective']), map=prior['sed_map'])
    need(int(prior['seq']) <= lease['ref'] < int(current['seq']) and
         int(evidence['clocks'][0]['remote']) <= lease['remote'] and
         lease['remote']*125+lease['remote_fine']+lease['span'] <=
         int(evidence['changes'][1]['effective'])*125, 'reservation crosses revision')
    return dict(record, parent_review=evidence, original_association_pass=False)


def queue_brackets(fetch, j, axes):
    """RQ01 post-accept samples only. Report physical install-check failure independently."""
    b = fetch('restart-queue')
    need(len(b) == rq.SIZE and rq.HEADER.unpack_from(b) == (rq.MAGIC, rq.SIZE), 'RQ01')
    rows = []
    for i, axis in enumerate(axes):
        f = j['g']['windows'][i]['fangge']
        for k, n in enumerate((1,9)):
            point = rq._point(b, i, k, 'no full G installation bracket')
            fields(point, generation=1, stop_epoch=rq.STOP[i], accepted=n,
                   due_us=f['source_begin']+n*rq.PERIOD)
            row = dict(window=i+1, accepted=n, valid=point['valid'],
                       begin_us=point['begin_us'], end_us=point['end_us'], next_us=point['due_us'])
            if point['valid']:
                a, c = point['first'], point['first_count']
                need(point['valid'] == 1 and a == point['last'] and c == point['last_count'] and
                     f['tx_indices'][:n] == list(range(n)) and
                     point['due_us']-rq.PERIOD <= point['begin_us'] <= point['due_us']-2000 and
                     point['begin_us'] < point['end_us'] < point['due_us'], 'RQ01 unstable bracket')
                fields(a, stage=3, bn=1, member_seen=1, group_seen=1, within=1,
                       target=axis['first']+n-1)
                fields(c, scheduled=(j['association']['binding']['instant']+80*c['event']) & rq.h.MASK)
                row.update(queue=a, counts=c, target_minus_event=a['target']-c['event'])
            rows.append(row)
    return rows


def split_events(events, axis, w):
    first, end = axis['first'], axis['end_exclusive']
    data = events[first:end]
    t = w['t_rx']
    fields(t, seq_base=first, seq_changes=0, reordered=0, duplicates=0, invalid=0)
    need(len(data) == end-first == 300 and [r['event'] for r in data] == list(range(first,end)),
         'non-contiguous conditional axis')
    ok = [i for i,e in enumerate(data) if e['category'] == 'clean_nonzero']
    need(ok == t['unique_indices'] and len(ok) == t['valid'], 'nonzero/callback bitmap disagreement')
    fields(t, valid_consumed=len(ok), bad_consume=0, consume_indices=None)
    empty = [i for i,e in enumerate(data) if e['category'] == 'clean_zero']
    def census(rows):
        return dict(Counter('clean_324' if r['category']=='clean_nonzero' else 'clean_0'
                     if r['category']=='clean_zero' else hex(r['signature']) for r in rows))
    after = {}
    for prev in (0x8000,0x8001):
        after[hex(prev)] = census([data[i] for i in range(1,270) if data[i-1]['signature']==prev])
    return dict(axis=axis, totals=census(data), last_clean_zero_index=empty[-1] if empty else None,
                first_270=census(data[:270]), last_30=census(data[270:]),
                transitions_1_to_269_after=after, callback_bitmap_verified=True, sink_bitmap=None)


def join():
    fetch, raw, old = capture()
    life = m.group.lifetime(fetch)
    fields(life['controller'], configured=True, retired=True)
    assoc = association(fetch, raw, life)
    d = turn_records(raw)
    rx = rxpd.supplement(raw, d)
    j, media = m._windows(fetch, raw, assoc)
    fields(j['t'], quiet=True, complete=True)
    tx = m._tx(raw, j['t'])
    observed = m._turn(raw, j['t'], d, rx)
    need(assoc['maps']['events'] == rx['descriptors'] == observed['count'], 'TURN installation scope')
    paired = m._paired_events(raw, j, rx, d, observed)
    census = [split_events(d['events'], a, w) for a,w in
              zip(observed['axes'], media['windows'], strict=True)]
    capabilities = ob.evidence({k:fetch(k) for k in ('connection','native-controller','native-member-hci',
        'native-member','install-check','member-samples','ft2-events','ft2-sed')})
    fields(capabilities['dli'], pair_fields_match=True)
    fields(capabilities['host'], host_callbacks_matched=True)
    fields(capabilities['sed'], owner=True, complete=False)
    fields(j['lifecycle'], t_credit_restored=True, t_normal_exit=True, g_group_removed=None,
           g_member_retired=True, g_host_paths_removed=True, g_host_hci_a4_credit=True,
           t_two_drains_and_retired=True, t_release_reply_and_channel_retired=True)
    fields(media['g_credit'], balanced=True, global_credit_restored=True)
    need(life['local_release'] and assoc['ssap_release'] and assoc['g_open_and_release'] and
         all(media['g_resources'].values()) and media['g_checks']['transport_complete'],
         'incomplete release')
    return dict(original_sha256=FROZEN, inputs_sha256=INPUTS, trial=old['trial'], plan=PLAN,
                original_errors=old['result']['errors'], original_release=None, original_media=None,
                g_group=life, g_observation=capabilities, association=assoc, framing=d['framing'],
                t_tx=tx, t_rx=rx, turn=observed, paired=paired, media=media, census=census,
                local_queue_after_accept=queue_brackets(fetch,j,observed['axes']),
                raw_lifecycle=j['lifecycle'], independent_lifecycle_complete=True,
                g_sed_verified=False, media_pass=False, full_acceptance=False, rf=None, reusable=False,
                scope='Sealed P0 only. Controller removal uses separate command completion. '
                      'Event axes are conditional. Post-accept brackets cannot time enqueue or prove TX. '
                      'No RF, latency, key, reuse or device access verdict.')


if __name__ == '__main__':
    print(json.dumps(join(), sort_keys=True, indent=2))
