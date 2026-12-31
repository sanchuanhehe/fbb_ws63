"""Closed TURN pairs only. Retain strict failures. No operator, grant, or RF verdict."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import argparse

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ingress
import pair_counts as pc
from pair_counts import pair,ledger,need,SERIAL
from pcm_observation_evidence import source_alignment_observation
from tx_acceptance_evidence import acceptance_observation

FIELDS = 'parent considered before after matched expired other different pending'.split()
MARK = b'[AUDIOPCM] TX_TURN '
TURN = re.compile(rb'^\[AUDIOPCM\] TX_TURN version=1 '+
    b' '.join(k.encode()+b'='+pair.queue_slack.UINT for k in FIELDS)+rb' irq=0\r?\n', re.M)
IDLE = re.compile(rb'APP\|\[SYS INFO\] mem: used:[1-9][0-9]{0,8}, free:[1-9][0-9]{0,8}; log: drop/all\[0/0\], at_recv 0\.\r\n')
EXTRA = {'app/audio_control.c':'3d8add9b3d0dadaa72e29f866963c907dbc059d4ace090ac39818ddf44e1bfc5',
         'app/audio_pcm_endpoint.c':'cf3050a5dcf198caa65e3aeaec0ba21b2977377378e3889ad5ea0ddc881992e4',
         'platform/ws63_service_timing.h':'9d1eaf6797778aab357d350cde4779760cde635916cd31521202d190a344f76d',
         'platform/ws63_service_timing.c':'acc7b1db60b4f72dd9451d1ce5f774d7abd0abee0cb218417ca69169d09d4bd1'}
DUPLEX = {'app/audio_control.c':'a32b8fbbf44f87212038a97b7ac0d1fe0ea9d31c7441fef11396361fd7ff44ea',
          'app/audio_pcm_endpoint.c':'525a46c5fb8545ab9489442129280592495e70998a7d840a8f1c35ebee55fcbc',
          'platform/ws63_service_timing.h':'77dd9b0ec8aaebceec3f429dc0b1207326ff6810b3f6ce8f1b243183d1eb803b',
          'platform/ws63_service_timing.c':'9fdc000c91d84e647573b55f6326e7d02ea592a818b1a5766d4b94ef66800d65',
          'platform/ws63_turn_trace.h':'74eed1407f0c4d87793266c1fb0de40ef4ca46a3a2546b5f122577439070b322',
          'platform/ws63_native_work.c':'610d919033d2151aa89eb7c7a1d77fbfa04620f19c03abda8d45f58e0f77a296',
          'platform/ws63_native_iob.c':'3a3492419261a7c3cba3c5d85f817132c073a503669bad7b0987b5334597a647'}


REASONS = ('owner control priority dirty_control dirty_rx empty held sink fifo early late '
           'credit race bound').split()
EDGE_COUNTS = ['checks',*REASONS,'published','expired','other']


def edges(raw,t,windows):
    """D1 only. Each checked edge has one first decision. Only bound tickets can publish."""
    fields=b'parent slot stream edge '+b' '.join(k.encode() for k in EDGE_COUNTS)
    rows=ingress.rows(raw,b'TURN_EDGE',fields,4,b' overflow=0')
    need(raw.find(b'[AUDIOPCM] TX_LEDGER ')<raw.find(b'TURN_EDGE') and raw.rfind(b'TURN_EDGE')<raw.find(MARK),
         'misplaced TURN_EDGE')
    def total(items):
        return {k:sum(r[k] for r in items) for k in EDGE_COUNTS}
    starts=[]
    for i,w in enumerate(windows):
        part=rows[2*i:2*i+2]
        for j,r in enumerate(part,1):
            need((r['parent'],r['slot'],r['stream'],r['edge'])==(t['parent'],i,w['tx_generation'],j),
                 'crossed TURN_EDGE')
            need(max(r[k] for k in EDGE_COUNTS)<2**16 and r['checks']==sum(r[k] for k in REASONS),
                 'TURN_EDGE decision partition')
            # A subsequent origin retires the preceding ticket as other before switching rows.
            pending=r['bound']-r['published']-r['expired']-r['other']
            need(0<=pending<=int(i==1 and bool(t['pending'])),'TURN_EDGE outcome partition')
        local=total(part)
        need(local['published']<=w['accepted'] and local['expired']<=w['tx_expired'] and
             local['bound']<=w['generated'],'TURN_EDGE exceeds START')
        starts.append(dict(index=i,generation=w['tx_generation'],before=part[0],after=part[1],totals=local))
    x=total(rows)
    need(all(sum(r['bound'] for r in rows[i::2])==t[k] for i,k in enumerate(('before','after'))) and
         (x['published'],x['expired'],x['other'])==(t['matched'],t['expired'],t['other']) and
         t['different']<=sum(min(w['select'],a['totals']['expired']+a['totals']['other'])
                             for w,a in zip(windows,starts,strict=True)),'TURN_EDGE parent totals')
    # Timing increments considered between two early/late gates. A lease check
    # can report owner after timing, so this marginal has no exact edge split.
    low=x['bound']+x['credit']+x['race']
    need(low<=t['considered']<=low+x['early']+x['late']+x['owner'],'TURN_EDGE considered limits')
    return dict(by_START=starts,totals=x,
                scope='First decision per checkpoint. Late precedes binding. Expired follows binding. Published is local.')


def turn(raw, parent, windows, *, require_edges=False):
    """One parent row, two real START populations. Edge is independent of generation."""
    rows=TURN.findall(raw)
    need(raw.count(b'TX_TURN')==len(rows)==1 and
         0 <= raw.find(b'[AUDIOPCM] TX_LEDGER ') < raw.find(MARK) < raw.find(b'[AUDIOPCM] QUEUE_SLACK '),
         'missing, duplicated, misplaced or malformed TX_TURN')
    t=dict(zip(FIELDS,map(int,rows[0]),strict=True))
    need(t['parent']==parent>0 and max(t.values())<2**32-1,'crossed or saturated TX_TURN')
    bound=t['before']+t['after']
    need(t['considered']>=bound==t['matched']+t['expired']+t['other']+int(bool(t['pending'])) and
         t['different']<=t['expired']+t['other'],'TX_TURN partition')
    out=dict(parent_totals=t,bound=bound,by_START=None,
             scope='Parent marginals. Edges are channel/public. Different overlaps failed claims. Other includes re-anchoring.')
    detailed=require_edges or b'TURN_EDGE' in raw
    if t['pending'] and not detailed:
        return dict(out,unresolved='pending ticket at report')
    need([w['index'] for w in windows]==[0,1] and 0<windows[0]['tx_generation']<windows[1]['tx_generation'],
         'wrong START ordinals')
    for w in windows:
        need(all(type(w[k]) is int and 0<=w[k]<2**32-1 for k in
                 ('accepted','tx_expired','tx_other','stale','cancel_before_transport','select','generated')) and
             w['stale']<=w['tx_other'] and w['select']<=w['tx_expired']+w['tx_other'] and
             w['generated']==w['accepted']+w['tx_expired']+w['tx_other']+w['cancel_before_transport'],
             'unreconciled START')
    if detailed:
        out['edges']=edges(raw,t,windows)
        if t['pending']:return dict(out,unresolved='pending ticket at report')
    def limits(n,cap):
        need(0<=n<=sum(cap) and min(cap)>=0, 'infeasible TX_TURN marginal')
        return [(max(0,n-cap[1-i]),min(n,cap[i])) for i in (0,1)]
    # Other can also be incremented by a successful new origin clearing a pending ticket.
    # Do not equate it to CYCLE_TX_REJECT.stale or assume every consideration is a new SDU.
    m=limits(t['matched'],[w['accepted'] for w in windows])
    e=limits(t['expired'],[w['tx_expired'] for w in windows])
    o=limits(t['other'],[w['generated']-a[0]-b[0] for w,a,b in zip(windows,m,e,strict=True)])
    d=limits(t['different'],[min(w['select'],b[1]+c[1]) for w,b,c in zip(windows,e,o,strict=True)])
    caps=[min(windows[i]['generated'],m[i][1]+e[i][1]+o[i][1]) for i in (0,1)]
    ranges=dict(bound=limits(bound,caps),matched=m,expired=e,other=o,different=d,
                before=limits(t['before'],caps),after=limits(t['after'],caps))
    ranges['considered']=[(ranges['bound'][i][0],t['considered']-ranges['bound'][1-i][0]) for i in (0,1)]
    out['by_START']=[dict(index=i,generation=w['tx_generation'],bounds={k:v[i] for k,v in ranges.items()})
                     for i,w in enumerate(windows)]
    return out


def sealed(root,digest):
    lines=pair.pinned(root/'SHA256SUMS',digest).decode().splitlines()
    def read(name):
        matches=[a for a,sep,b in (line.partition('  ') for line in lines) if sep and b in (name,'./'+name)]
        need(len(matches)==1,'missing or duplicate '+name)
        return pair.pinned(root/name,matches[0])
    return read


def prefix(c,uart,g,board):
    """Independent supplemental evidence. Never edit offsets or pass a modified UART to the old readers."""
    t,=[s for s in SERIAL if s!=g]
    seq=c['reset_events']
    need(c['reset_boundary_version']==1 and [r['serial'] for r in seq]==[t,g] and
         seq[0]['finished_s']<=seq[1]['started_s'] and all(r['exit']==0 for r in seq),'reset order')
    out={}
    for e in seq:
        s=e['serial'];b=c['reset_boundaries'][s];x=uart[s];n=c['reset_offsets'][s]
        need(type(n) is int and n==e['uart_before'][s]==b['offset'] and 0<=n<len(x) and
             x[n:].startswith(b'boot.\r\n') and all(x.count(tag)==1 for tag in
                (b'boot.',b'[AUDIOPCM] BOOT ',b'[AUDIOCTRL] BOOT ',b'[AUDIOPCM] END ',b'[AUDIOCTRL] END ')),
             'extra boot or boundary')
        need(all(0<=e['uart_before'][a]<=b['uart_offsets'][a]<=e['uart_after'][a]<=len(uart[a]) and
                 seq[0]['uart_after'][a]<=seq[1]['uart_before'][a] for a in SERIAL),'crossed UART offsets')
        if n:
            need(IDLE.fullmatch(x[:n]) and (s==t or all(y in (0,n) for y in
                 (seq[0]['uart_before'][s],c['reset_boundaries'][t]['uart_offsets'][s],seq[0]['uart_after'][s]))),
                 'unknown prefix')
            solo=board('board/new/'+s+'/solo.uart.bin')
            need(x[:n] in solo.splitlines(keepends=True),'no independent literal idle witness')
        out[s]=dict(offset=n,hex=x[:n].hex(),initial=seq[0]['uart_before'][s],uart_sha256=sha256(x).hexdigest())
    return out


def preparation(raw,b):
    """PRELOCK only. Keep both initial projections separate from the four live brackets."""
    a=source_alignment_observation(raw)
    native=b['formal']['native']['records']['CYCLE_NATIVE']
    t=b['timing']
    role=b['role']
    need(a['observation_pass'] and len(native)==2 and role in (0,1) and
         all(t['checks'][k] for k in ('actual_initial_origin','absolute_source_schedule','target_bound_publication'))
         and t['source_phase_budget']['observation_pass'] and
         (t['checks'].get('T_preparation_grid') is True if role else b'] SOURCE_PREP_GRID ' not in raw),
         'unverified preparation clocks')
    # The endpoint also emits its final snapshot with the UINT32_MAX sentinel.
    first,last,final=a['rows']['SOURCE_ALIGNMENT']
    need(final==dict(last,cycle=0xffffffff) and first['session']==last['session'] and
         first['generation']!=last['generation'],'changed final alignment')
    starts=[]
    for i,(r,n) in enumerate(zip((first,last),native,strict=True)):
        need(r['parent']==n['parent']==native[0]['parent'] and r['cycle']==n['index']==i and
             r['generation']==n['generation'] and n['source_valid']==1 and n['result']==0 and
             r['period_us']==10000 and r['decision']==r['arm_result']==r['query_result']==0,
             'unbound START clock')
        starts.append(dict(generation=n['generation'],group=n['source_counter'],
                           initial_delta_us=r['origin_us']-n['source_after_us']))
    # The second START retains the collection brackets. No timestamp from the peer is used.
    parent=native[1]['parent']
    generation=native[1]['generation']
    accepted=acceptance_observation(raw,parent,generation,323,body_periodic=True)
    windows=t['records']['TX_COLLECT']
    need(accepted['observation_pass'] and len(windows)==4,'incomplete publication prefix')
    tickets=[]
    for w,x,s in zip(windows,accepted['records'],accepted['samples'],strict=True):
        opening=w['after_us']
        need(w['generation']==parent and w['source_generation']==generation and
             w['slot']==x['slot'] and w['ticket']==x['ticket']==s['ticket'] and
             w['targeted']==w['valid']==1 and w['target']==w['wire'] and
             opening<x['before_us']<=x['after_us']<=w['through_us'],'unbound TX collection')
        generated=x['before_us']-s['generated_to_native_acceptance_window_us'][0]
        tickets.append(dict(ticket=w['ticket'],target=w['target'],generated_delta_us=generated-opening,
                            publication_delta_us=[x['before_us']-opening,x['after_us']-opening],
                            minimum_slack_us=w['through_us']-x['after_us']))
    return dict(starts=starts,second_start=tickets,full_acceptance=False,
                scope='Local us from initial or remeasured open_after. Accepted prefix only. No RF verdict.')


def local(raw,b,build):
    f=b['formal'];t=b['timing']
    credit=pair.tx_credit_checks(raw)
    need(credit['pass'] and ledger.consumption_observation(raw)['pass'] and
         all(f['checks'].values()) and b['restart_lifecycle_observed'],'not a clean retired pair')
    native,=credit['ledgers']
    queue=pair.queue_slack.audit(raw,build,f,t,native)
    need(queue is not None and queue['total']==native['submitted'],'no v3 collected ledger')
    expiry=pair.dist.tx_expiry_observation(f,t,stage_bounds=True)
    cut=pair.dist.tx_cutoff_observation(raw,build,f,t,expiry)
    need(expiry['observation_pass'] and (cut['observation_pass'] or cut['errors']==['unobserved first crossing']),
         'unbound cutoff')
    stop=f['stopped_tx_reject_archive']['records']
    first=[]
    for s,e,n in zip(stop,expiry['cycles'],cut['cycles'] if cut['observation_pass'] else [None,None],strict=True):
        first.append(dict(known_expiry=e,stale=s['stale'],strict=None))
        if n is not None:
            try:first[-1]['strict']=ledger.first_late_sample(s,n,e['selection_freshness_late'],split_clock=True)
            except ValueError as exc:
                if str(exc)!='unresolved rejection population':raise
                first[-1].update(strict_rejection=str(exc),native_cutoff=n)
    tx=ledger.tx_notification_checks(raw)
    need(tx['pass'] and all(x['paused'] and x['free']==2 and not(x['queued'] or x['inflight'] or x['done'])
        for x in f['native']['records']['CYCLE_NATIVE']),'incomplete stopped owner')
    outcome,=tx['outcomes']
    need(outcome['unconfirmed']==queue['total'],'retirement mismatch')
    return dict(outcomes=outcome,native=native,queue_slack=queue,first_late=first,cutoff_errors=cut['errors'],
                periodic_cancel_before_dispatch=pc.cancellations(f),role='GT'[b['role']])


def supplement(name,seal,g,pin_g,pin_t,board_seal,*,source='928d2c879a2477ad0777efd71358471ee72b0295'):
    need(re.fullmatch('[0-9a-f]{40}',source),'full source commit required')
    kinds='|'.join(map(re.escape,pair.queue_slack.SPLIT_PINS))
    profile=re.fullmatch(r'control-relay-(turn|duplex|'+kinds+r')-g(301|305)-([0-9]{8})-r1',name)
    need(profile and g[-3:]==profile[2], 'wrong role or trace')
    family=profile[1]
    arms=pair.queue_slack.strict_arms()
    selected=pair.queue_slack.arm_for_commit(source)
    if family in arms or selected:
        need(family==selected and profile[3]==arms[family][1], 'wrong '+family.upper()+' identity')
    base=name[8:-3]
    need(g in SERIAL and name=='control-'+base+'-r1','wrong TURN campaign')
    board_dir=pair.A/base
    alt_dir=pair.A/(base[:-9]+'-application-'+base[-8:])
    if board_seal and (alt_dir/'SHA256SUMS').is_file() and sha256((alt_dir/'SHA256SUMS').read_bytes()).hexdigest()==board_seal:
        board_dir=alt_dir
    read=sealed(pair.A/name,seal);board=sealed(board_dir,board_seal)
    parse=lambda x:json.loads(x,object_pairs_hook=ledger.unique_object)
    capture=read('control-result.json');r=parse(capture);c=parse(read('campaign.json'))
    result=dict(name=name,seal=seal,board_seal=board_seal,control_sha256=sha256(capture).hexdigest(),
        original={k:r.get(k) for k in ('pass','periodic_chain_observed','periodic_restart_lifecycle_observed','full_acceptance')},
        full_acceptance=False,boards=None,directions=None,recorded_offsets=c.get('reset_offsets'),
        scope='FIFO and callback counts by START. No RF, timing, or per-packet delivery verdict.')
    if not all(r.get('boards',{}).get(s,{}).get('restart_lifecycle_observed') is True for s in SERIAL):
        return dict(result,status='no verified pair of normal two-START lifecycles; no PCM sample')
    final=parse(board('board/final.json'))
    need(final['complete'] and final['quiet'] and final['result']==result['control_sha256'],'no final retirement receipt')
    term=board('board/terminal.json');resources=parse(board('board/exit/pair-resources.json'))
    need(sha256(term).hexdigest()==final['terminal'] and resources['completed'] and resources['resources_quiet'] and
         resources['CPU_resumed'],'unproven terminal resource observations')
    result['resources_quiet']=True
    expected=c['expected_boards'];pins=(pin_g,pin_t)
    uart={s:read(s+'.uart.bin') for s in SERIAL}
    result['prefix']=prefix(c,uart,g,board)
    try:pair.held_prefix(c,{s+'.uart.bin':uart[s] for s in SERIAL})
    except ValueError as ex:result['strict_held_prefix_rejection']=str(ex)
    try:
        _,_,builds,logs,_=pair.load(name,seal,g,pins)
    except ValueError as ex:
        if str(ex)!='not the pinned single boot' or not any(c['reset_offsets'].values()):raise
        # load checked source_contract, roles, policy, maps and canonical replay before the offset guard.
        result['strict_boot_rejection']=str(ex)
        builds={};logs={}
        for s,b in r['boards'].items():
            builds[s]=parse(pair.pinned(Path(expected[s]['build'])/'manifest.json',expected[s]['build_manifest_sha256']))
            logs[s],sel=ledger.campaign_boot_epoch(pair.A/name/(s+'.uart.bin'),pair.A/name/'campaign.json',b['node']-1)
            need(sel==b['selection'] and logs[s]==uart[s][sel['pcm_epoch_offset']:],'crossed selected boot')
    info={};directions={}
    for i,s in enumerate((g,next(s for s in SERIAL if s!=g))):
        b=r['boards'][s];m=builds[s];sel=b['selection'];root=Path(expected[s]['build'])
        need(m['repository']['base_commit']==source and m['control_node']==b['node']==i+1 and
             root==pair.A/f'build-host-relay-{family}-node{i+1}-{profile[3]}' and b['role']==i and
             expected[s]['build_manifest_sha256']==b['build_manifest_sha256']==pins[i] and not sel['has_failure_or_exception']
             and sel['serial']==s and sel['selected_sha256']==sha256(logs[s]).hexdigest() and
             sel['uart_sha256']==sha256(uart[s]).hexdigest(),'crossed TURN profile')
        need(parse(term)[s]=={k:v for k,v in sel.items() if k!='has_failure_or_exception'} and
             final['snapshots'][s]==sha256(board('board/exit/'+s+'/snapshot.json')).hexdigest() and
             resources['boards'][s]['quiet'] and resources['boards'][s]['resumed'],'crossed snapshot')
        pins_by_family={'turn':EXTRA,'duplex':DUPLEX,**pair.queue_slack.SPLIT_PINS}
        for path,h in pins_by_family[family].items():pair.pinned(root/'source'/path,h)
        verify=parse(board('board/new/'+s+'/verify.json'))
        need(verify['app']==expected[s]['image_sha256'] and verify['signed'] and verify['all_bytes'] and
             verify['actual']==verify['expected'] and verify['boot_sha']==sha256(board('board/new/'+s+'/solo.uart.bin')).hexdigest(),
             'unbound installed image or solo UART')
        info[s]=local(logs[s],b,m)
        if family in ('prelock','updopen','dueturn','mergeturn','openwake'):
            info[s]['preparation']=preparation(logs[s],b)
        ingress_report=ingress.audit(logs[s],b,m)
        if family!='turn':
            need(ingress_report is not None,'missing FIFO counters')
            info[s]['ingress']=ingress_report
    for s,t in (SERIAL,SERIAL[::-1]):
        direction=directions[s+'-to-'+t]=pc.direction(s,t,logs,r,expected,info)
        for w,tx,rx in zip(direction['windows'],r['boards'][s]['formal']['stopped_tx_reject_archive']['records'],
                            r['boards'][t]['formal']['timing']['records']['CYCLE_RX'],strict=True):
            need(w['rx_generation']==rx['generation'],'crossed consumer')
            w.update(select=tx['select'],stale=tx['stale'],returned=rx['returned'],return_over_target=rx['return_over_target'],
                     dispatches=w['formal']+w['dispatch_late'],native_minus_push=w['accepted']-w['pushes'])
        for key in ('stale','returned','return_over_target','dispatches','native_minus_push'):
            direction['totals'][key]=sum(w[key] for w in direction['windows'])
        info[s]['turn']=turn(logs[s],info[s]['native']['generation'],direction['windows'],
                             require_edges=family!='turn')
    missing=[s for s,b in info.items() if b['turn']['by_START'] is None]
    return dict(result,status='pending TURN ticket' if missing else 'supplement only',turn_unresolved=missing,
                boards=info,directions=directions,
                first_packet_matches={x['source_node']:x['same_first_packet_witness'] for x in r['directions']})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('trial','trial_sha','g','node1_manifest_sha','node2_manifest_sha','maintenance_sha','commit'):
        parser.add_argument(key)
    arg = parser.parse_args()
    result = supplement(arg.trial,arg.trial_sha,arg.g,arg.node1_manifest_sha,arg.node2_manifest_sha,
                        arg.maintenance_sha,source=arg.commit)
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
