"""Replay local RX descriptor spacings from archived G3372/T309 sessions. No RF verdict."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duplex_events as duplex
import map_replay as maps
import media_observe as board
import rx_edge

ROOT = board.bmic.INPUT.parent
VERSIONS = ('vendor_child_map_version', 'vendor_b2_map_version',
            'vendor_rx_base_version', 'vendor_tx_pd_version')
ORIGINS = {'hi3372-bmic-input-20261228','hi3372-bmic-timing-20261228'}
SIGNATURES = ('0x8001', '0x8008')
DELAY = 41
MAX = 82


def checked(folder, name, manifest):
    raw = board.read(folder/name)
    want = [s[0] for s in manifest if len(s)==2 and s[1] in (name,'./'+name)]
    board.need(want==[sha256(raw).hexdigest()], 'unbound '+name)
    return raw


def firmware():
    options = defaultdict(list)
    for path in sorted(ROOT.glob('build-fangge-media-309-*/manifest.json')):
        m = board.get(path)
        sig = m.get('files',{}).get('ws63-audio-sign.bin',{}).get('sha256')
        if sig:
            options[sig].append((path,m))
    return options


def read_track(folder, builds):
    """Read plan, boot and UART together, including older plans that lack the map flags."""
    seal = folder/'SHA256SUMS'
    board.need(seal.is_file(), 'unsealed')
    manifest = [s.split(maxsplit=1) for s in board.read(seal).decode().splitlines()]
    def load(name):
        return checked(folder,name,manifest)
    uart = load('observe/23121309.uart.bin')
    board.need(b'RX_EVENT_TRACK ' in uart, 'no RX_EVENT_TRACK')
    p = json.loads(load('plan.json'))
    r = json.loads(load('observe/result.json'))
    board.fields(p,role_order='FangGe G / WS63 23121309 T',ws63_trial=folder.name,
                 controller=board.g.HI3372_CONTROLLER_PIN)
    board.fields(r,uart_sha256=sha256(uart).hexdigest(),serial='23121309',
                 image=p['ws63_signed'],package_sha256=p['ws63_package'],
                 readback_sha256=p['readback_309_expected'],boot_count=1,query_media=True)
    pos = r['reset_boundary']['offset']
    board.need(type(pos) is int and 0 <= pos < len(uart) and uart[pos:].count(board.t.BOOT)==1,
               'not one selected boot')
    candidates = builds.get(r['image'],[])
    board.need(len(candidates)==1, 'ambiguous or missing build')
    path, build = candidates[0]
    board.fields(build,query_media=True)
    for name,digest in (('ws63-audio-sign.bin',r['image']),('ws63-audio-app.fwpkg',r['package_sha256'])):
        board.fields(build['files'][name],sha256=digest)
        board.need(board.sha(path.parent/name)==digest,'build file mismatch')
    flags = {k:build.get(k,0) for k in VERSIONS}
    board.fields(p,**{k:v for k,v in flags.items() if k in p})
    raw = uart[pos:]
    if 'vendor_rxpd_window_version' in p:
        board.fields(build,vendor_rxpd_window_version=1,**{k:1 for k in VERSIONS})
        mapped = rx_edge.replay_window(raw,p)
    else:
        mapped = maps.replay(raw,require_event_track=True,explain_events=True,**flags)
    board.fields(mapped,group_ticks=80)
    board.fields(mapped['identity'],role=1,handle=1)
    return dict(window=folder.name,seal=board.sha(seal),uart=r['uart_sha256'],manifest=board.sha(path),
                g_image=p['signed'],t_image=r['image'],controller=p['controller'],
                application_readback=r['readback_sha256'],b2_map=flags['vendor_b2_map_version'],
                event_count=mapped['events'],map_fault=mapped['map_fault']),mapped


def pairs(track):
    """No circular padding. Each lag denominator belongs to its own finite recording."""
    board.need(track['first']==0 and track['codes'], 'empty or shifted axis')
    series = []
    for e,c in enumerate(track['codes']):
        item = track['legend'][c]
        label = f"0x{item['signature']:04x}" if item['kind']=='error' else item['kind']
        series.append(dict(t_event=e,t_rx_class=label))
    return {k:duplex.lag_counts(series,k,MAX) for k in SIGNATURES}


def projection_hits(track, predictions):
    """T centre predictions are conditional on the pinned native algorithm, never RF samples."""
    codes = track['codes']
    board.need([p['event'] for p in predictions]==list(range(len(codes))) and
               all(p['code']==c for p,c in zip(predictions,codes)), 'crossed centre projection')
    return {e for e,c in enumerate(codes) if track['legend'][c].get('signature')==0x8001}


def projected(track, predictions):
    hits = projection_hits(track, predictions)
    origins = [e for e in hits if e+DELAY in hits]
    return dict(pairs=len(origins),predicted_centres=len({predictions[e]['t_2mhz_rf'] for e in hits}),
                same_centre=sum(predictions[e]['t_2mhz_rf']==predictions[e+DELAY]['t_2mhz_rf']
                                for e in origins))


def group(items):
    stats = {}
    for signature in SIGNATURES:
        counts = defaultdict(Counter)
        top = sole = 0
        for item in items:
            lags = item['histogram'][signature]
            for lag,c in lags.items():
                counts[lag].update(c)
            peak = max(c['pairs'] for c in lags.values())
            if lags[DELAY]['pairs']==peak and peak:
                top += 1
                sole += sum(c['pairs']==peak for c in lags.values())==1
        stats[signature] = dict(counts=counts,at_peak_including_ties=top,sole_peak=sole)
    return dict(windows=len(items),events=sum(x['event_count'] for x in items),
                equal_predicted_centre=sum(x['projection']['same_centre'] for x in items),**stats)


def phase_review(track, predictions):
    """Freeze membership on the first block. No lookahead or cross-window pooling."""
    codes = track['codes']
    board.need(track['first']==0 and len(codes)>DELAY, 'phase origin or coverage')
    hits = projection_hits(track,predictions)
    marked = {e for e in hits if e<DELAY}
    totals, centres = Counter(), defaultdict(Counter)
    for e in range(DELAY,len(codes)):
        centre = predictions[e]['t_2mhz_rf']
        label = 'marked' if e%DELAY in marked else 'other'
        for counts in (totals,centres[centre]):
            counts[label+'_n'] += 1
            counts[label+'_hits'] += int(e in hits)
    both = {k:v for k,v in centres.items() if v['marked_n'] and v['other_n']}
    # Only events strictly after the last successful RX plus two following
    # group positions. This excludes new clean samples, not all clock motion.
    last = max((e for e,c in enumerate(codes) if track['legend'][c]['kind']
                in ('clean_zero','clean_nonzero')),default=None)
    tail, stable = {}, {}
    revisions = [p['revision'] for p in predictions]
    board.need(all(a<=b for a,b in zip(revisions,revisions[1:])), 'parent timeline rollback')
    if last is not None:
        for lag in range(DELAY-1,DELAY+2):
            eligible = [e for e in hits if e>=last+3 and e+lag<len(codes)]
            tail[lag] = dict(eligible=len(eligible),pairs=sum(e+lag in hits for e in eligible))
            same = [e for e in eligible if revisions[e]==revisions[e+lag]]
            stable[lag] = dict(eligible=len(same),pairs=sum(e+lag in hits for e in same))
    return dict(first_block_hits=sorted(marked),later=totals,matched=both,
                last_clean=last,after_last_clean=tail,same_revision_tail=stable)


def phase_totals(items):
    totals, matched = Counter(), Counter()
    tails, stable = defaultdict(Counter), defaultdict(Counter)
    higher = covered = units = 0
    for item in items:
        phase = item['phase']
        t = phase['later']
        totals.update(t)
        if t['marked_n'] and t['other_n']:
            covered += 1
            higher += t['marked_hits'] * t['other_n'] > t['other_hits'] * t['marked_n']
        for counts in phase['matched'].values():
            units += 1
            matched.update(counts)
        for lag,c in phase['after_last_clean'].items():
            tails[lag].update(c)
        for lag,c in phase['same_revision_tail'].items():
            stable[lag].update(c)
    return dict(later=totals,comparable_windows=covered,marked_rate_higher=higher,
                matched_window_centres=units,matched=matched,after_last_clean=tails,
                same_revision_tail=stable)


def review(names, *, phases=False):
    board.need(type(names) is list and names, 'empty or invalid inventory')
    builds = firmware()
    rows, skipped, seen = [], {}, set()
    for name in names:
        board.need(isinstance(name,str) and Path(name).name==name and name.startswith('hi3372-') and name not in seen,
                   'invalid or duplicate window name')
        seen.add(name)
        folder = ROOT/name
        board.need(folder.resolve()==folder,'alias in input')
        try:
            record, m = read_track(folder,builds)
            board.need(m['events']>DELAY,'too short for 41 groups')
            board.need(record['uart'] not in {x['uart'] for x in rows}, 'duplicate UART')
            track = m['event_track']
            hist = pairs(track)
            projected_pair = projected(track,m['channel_diagnostics']['predictions'])
            board.fields(projected_pair,pairs=hist[SIGNATURES[0]][DELAY]['pairs'])
            cohort = 'discovery' if name in ORIGINS else 'older_b2_'+str(record['b2_map'])
            if phases:
                record['phase'] = phase_review(track,m['channel_diagnostics']['predictions'])
            rows.append(dict(record,cohort=cohort,histogram=hist,projection=projected_pair))
        except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
            skipped[name] = str(exc)
    groups = {k:group([r for r in rows if r['cohort']==k]) for k in sorted({r['cohort'] for r in rows})}
    if phases:
        for k,v in groups.items():
            v['phase'] = phase_totals([r for r in rows if r['cohort']==k])
    return dict(scope='Local masked status spacings. No calibrated RF channel, cause, independent trials or PCM pass.',
                delay=DELAY,max_delay=MAX,group_us=10000,candidates=len(names),excluded=skipped,
                exclusion_counts=Counter(skipped.values()),groups=groups,windows=rows)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--list',action='store_true',help='print candidate directory names without reading traces')
    parser.add_argument('--inventory',type=Path,help='replay the previously saved list (JSON array)')
    parser.add_argument('--phase-check',action='store_true',help='compare later positions by initial 41 groups and predicted centre')
    args = parser.parse_args()
    if args.list == bool(args.inventory) or (args.list and args.phase_check):
        parser.error('choose --list or --inventory <list.json>')
    if args.list:
        output = sorted(p.parents[1].name for p in ROOT.glob('hi3372-*/observe/23121309.uart.bin'))
    else:
        output = review(board.get(args.inventory),phases=args.phase_check)
    print(json.dumps(output,indent=2))
