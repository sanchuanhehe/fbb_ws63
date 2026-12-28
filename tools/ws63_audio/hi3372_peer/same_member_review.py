"""Offline supplemental ledger for the frozen retained-member fault, never permission to reuse."""
from collections import Counter
from pathlib import Path
import csv
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import same_member_window as window
import same_member_result as pair
import same_member_fault as fault
from media_observe import need, read, fields, g, sha
import media_evidence as media
import compare_native_parent as cp
import compare_services as services
import compare_source_identity as source
import map_replay as maps
import live_map
import rx_edge
from iob_control_evidence import link_setup_observation

qr, frame_map = pair.qr, pair.qr.maps
SNAPSHOT = '10a2a27dc3af8df94afad0150b168b7db3f61a103b1bc8d6da2379c63331e9f9'


def radio(fetch, raw):
    """Bound parent, first map and group lifetime, independent of the number of STARTs.

    The old paired_media reader also checks a single START, one transport
    bitmap and the fault tail. Those parts cannot adjudicate this release.
    """
    link = services.forward(services.decode_services(fetch('services')), services.decode(fetch('connection')),
                            expected_address=services.FANGGE_ADDRESS_ISOLATED_309)
    station = services.reverse(raw)
    labels = source.control_identity(fetch('control'),fetch('ap-read'),g.source_record(fetch('source-identity')))
    group = g.native_group_record(fetch('native-group'))
    ctl = g.native_controller_record(fetch('native-controller'))
    member = g.native_member_record(fetch('native-member'))
    paths = g.host_path_record(fetch('host-paths'),guarded=True)
    channel = g.native_open_record(fetch('native-open'))
    allocation = (group['set'],group['group'],ctl['member_handle'])
    opening = cp.inspect_open(raw,link,channel,member,allocation,query_media=True)
    ingress = cp.inspect_vendor_open_ingress(raw,station,opening,expected_version='2')
    ctx = cp.inspect_vendor_context(raw,ingress)
    air = cp.inspect_vendor_radio(raw,ingress,ctx,require_crc=True)
    trace = g.native_member_hci_record(fetch('native-member-hci'))
    same = all(paths[k]==member[k] for k in ('generation','connection','set','label','handle'))
    same &= allocation==(paths['set'],paths['group_handle'],paths['handle'])
    opening.update(host_paths=dict(paths,same_member=same),member_hci=trace,
                   label_before_create=cp.labels_before_create(trace),
                   vendor_ingress=ingress,vendor_context=ctx,vendor_radio=air)
    install = cp.inspect_vendor_install(raw,opening,guarded=True,require_raw_sed=True)
    opening['vendor_install'] = install
    auth, = cp.ws63_events(raw,'QUERY_NATIVE_AUTH_READY')
    fields(auth,auth_seen='1',sealed='1',protection='3840')
    controller = cp.inspect_controller(link,group,ctl,bandwidth=1)
    protected = bool(link['linked'] and station['link_connected']==1 and ingress['complete'])
    control = dict(open=opening,control_identity=labels,protected=protected,controller=controller,
                   b2_queue=cp.inspect_b2_queue(raw,ingress,ctx))
    witness = live_map.board(raw,dict(service_channel_map_binding_version=1,vendor_child_map_version=1,
                                     service_channel_first_parent_version=1,vendor_b2_map_version=1))
    tags = 'same_installation native_readback first_map_binding first_parent_witness vendor_child_map vendor_b2_map reservation_identity'.split()
    need(all(witness['checks'][k] for k in tags),'first map installation incomplete')
    plan = witness['plan']
    parent, = witness['first_parent_witnesses']
    binding = live_map.transaction(control,dict(parent=plan['parent'],epoch=plan['child'],
        handle=plan['handle'],instant=plan['anchor'],pid=bytes.fromhex(plan['wire'])[22:25][::-1].hex(),
        edges=[dict(parent_sed=maps.native_sed_map(bytes.fromhex(parent['new'])).hex())]))
    phy, = install['rows']['PHY_OBSERVE']
    sync = live_map.encode(int(binding['pid'],16),0)
    need([int(phy['sync'+str(i)]) for i in range(4)]==[sync & 65535,sync >> 16,0,0] and
         plan['group']==80,'T sync/interval mismatch')
    removed = bool(controller.get('confirmed') and controller.get('retired') and
                   group['phase']==4 and group['creates']==group['removes']==group['host_new']==group['host_gone']==1 and
                   group['wrong']==0 and (group['generation'],group['connection'],group['set'],group['group'])==
                   (binding['g_generation'],binding['g_connection'],binding['external_set'],binding['g_local_group']))
    return dict(binding=binding, protected=protected,labels=labels['confirmed'],
                first_map_checks={k:witness['checks'][k] for k in tags},
                plan=plan,sync=sync,g_group=group,g_controller=controller,g_group_removed=removed,
                open_and_release=opening['confirmed'],t_phy=phy,
                t_install=install['confirmed'],b2_queue=control['b2_queue']['confirmed'])


def rx_summary(raw):
    """The whole-binding histogram and a bounded, non-wrapping event prefix are different evidence."""
    rows = media.ws63(raw)
    need(rows.get('rxpd_accounted') is True,'unverified RXPD histogram')
    scope, = rows['RXPD_SCOPE']
    b, = rows['RX_BOUNDARY']
    length, = rows['RX_LENGTH']
    n = scope['descriptors']
    qr._one(raw,'CTRL NATIVE_EVENT_FENCE',parent=1,child=1,role=1,handle=1,installation=1,
            next=n,normal=n,settled=n,late=0,skipped=0,cancelled=0,active=0,pending=0)
    capacity = maps.TRACK_CAPACITY
    kept = min(n,capacity)
    fields(scope,generation=1,handle=1,cookie=1)
    errors = rows.get('RXPD_ERROR',[])
    upper = Counter({'1':b['zero'],'2':b['valid']-b['zero']})
    legend = {'1':'clean_zero','2':'clean_nonzero'}
    by_status = Counter()
    for i,entry in enumerate(errors):
        code = format(i+3,'x')
        upper[code] = entry['count']
        legend[code] = f"0x{entry['signature']:04x}/{entry['raw11']}"
        by_status[legend[code]] += entry['count']
    need(not any(b[k] for k in ('lt4','four')) and b['gt4']>0 and b['first_gt4']==324 and
         length['queried']==b['valid'] and length['minus_four']==b['gt4'] and
         length['returned_zero']==b['zero'] and length['nonzero']==320 and
         length['other']==0,'unexpected length accounting')
    samples = maps.sampled_events(rows,[],rows.get('RX_ERROR_ROW',[]))
    if n<=capacity:
        filtered,edge,_ = rx_edge.split_block(raw)
        fields(edge,generation=1,handle=1,cookie=1,descriptors=n)
        codes = maps.track_codes(filtered,scope,True)
        maps.event_track(codes,rows,samples)
    else:
        lines = raw.splitlines()
        selected = [i for i,x in enumerate(lines) if b'RX_EVENT_TRACK' in x or b'RX_EVENT_BLOCK' in x]
        blocks = kept//maps.BLOCK_EVENTS
        edge, = [i for i,x in enumerate(lines) if b'RX_EDGE_SCOPE' in x]
        need(len(selected)==blocks+1 and 0<selected[0] and selected==list(range(selected[0],selected[0]+blocks+1)) and
             lines[selected[0]-1].startswith((b'[AUDIOPCM] RXPD_HEAD ',b'[AUDIOPCM] RXPD_ERROR ')) and
             selected[-1]+1==edge and lines[edge].startswith(b'[AUDIOPCM] RX_EDGE_SCOPE '),'RX prefix order')
        pair.qr._one(raw,'RX_EDGE_SCOPE',version=1,generation=1,handle=1,cookie=1,descriptors=n,ambiguous=0)
        header = (f'[AUDIOPCM] RX_EVENT_TRACK version=1 generation=1 handle=1 cookie=1 first=0 '
                  f'descriptors={n} kept={kept} capacity={capacity} discontinuities=0 overflow={n-kept} irq=0')
        need(lines[selected[0]]==header.encode(),'RX prefix scope or discontinuities')
        codes = ''
        for i in selected[1:]:
            prefix = f'[AUDIOPCM] RX_EVENT_BLOCK offset={len(codes)} codes='.encode()
            need(lines[i].startswith(prefix) and len(lines[i])==len(prefix)+maps.BLOCK_EVENTS,'RX prefix extent')
            codes += lines[i][len(prefix):].decode('ascii')
        used = Counter(codes)
        need(len(codes)==kept and used<=upper and sum(upper.values())==n,'RX prefix disagrees with histogram')
        for i,entry in enumerate(errors):
            first = entry['event']
            code = format(i+3,'x')
            need(codes.find(code)==(first if first<kept else -1),'RX prefix bin origin')
        for event,item in samples.items():
            if event>=kept:
                continue
            code = codes[event]
            want = errors[int(code,16)-3] if code not in '12' else None
            need(item['status'] & (maps.RXPD_DONE|maps.RXPD_MASK)==
                 (want['signature'] if want else maps.RXPD_DONE),'sample status')
            if 'raw11' in item:
                need(item['raw11']==(want['raw11'] if want else (324 if code=='2' else 0)),'sample length')
    return dict(descriptors=n,kept=kept,not_positioned=n-kept,histogram_verified=True,legend=legend,codes=codes,
                errors=dict(by_status),clean_empty=b['zero'],clean_nonempty=b['gt4'],length=length,
                rejected_8010_raw324=by_status['0x8010/324'],
                scope='Masked RXPD and raw length observations over this installation. An error length can be stale. '
                      'Histogram counts cannot locate individual omitted events. No RF or independent MIC verdict.')

def combined(fetch,raw,*,second_psn=pair.N):
    """Keep protocol, endpoint, radio and consumption claims separate."""
    result = pair.joint(fetch,raw,second_psn=second_psn)
    errors = {}
    for name,fn in (('association',lambda:radio(fetch,raw)),('native_rx',lambda:rx_summary(raw))):
        try:
            result[name] = fn()
        except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
            result[name] = None
            errors[name] = str(exc)
    result.update(review_errors=errors,calibrated_one_way_us=None,independent_mic=None,
                  unique_air_packets=0,iq_captures=0)
    g0 = result['g']['windows'][0]
    control = result['association']
    if control and g0.get('fangge') and g0.get('rx_lead'):
        try:
            identity = control['binding']
            group = media.group_install_points(fetch('install-check'),identity,
                g0['rx_lead'],g0['fangge'],control['sync'])
            result['installation_points'] = group
            proof = link_setup_observation(raw,identity,control['plan'],control['sync'],group)
            result['local_setup'] = proof
        except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
            errors['installation_points'] = str(exc)
    if control:
        result['lifecycle']['g_group_removed'] = control['g_group_removed']
    return result


def t_windows(raw, binding):
    """Keep a failed local operation visible. Validate only what survived retirement."""
    owner = dict(parent=1,session=1)
    def rows(tag, n=2, **facts):
        values = frame_map._rows(raw,tag)
        need(len(values)==n,'fault row count '+tag)
        for at,r in values:
            frame_map._fields(r,**facts)
        return values

    events = rows('EVENT',7)
    for (_,e), (op,phase,gen) in zip(events[:-1],[(0,1,1),(1,2,1),(2,3,1),(3,4,1),(4,3,2),(3,4,2)]):
        frame_map._fields(e,type=0,op=op,state=phase,generation=gen,result=0,sync=0)
    frame_map._fields(events[-1][1],type=3,op=4,result=-8,state=7,generation=2)
    ready = qr._one(raw,'CTRL SERVICE_CHANNEL_READY',generation=1,epoch=1,role=1,handle=1,
                    tx=1,rx=1,associated=3,observed_generation=1)
    request = qr._rows(raw,'CTRL SERVICE_MEDIA_REQUEST',3,handle=17,error=0)
    configured,*reply = qr._rows(raw,'CTRL SERVICE_MEDIA_REPLY',4,error=0)
    qr._check(configured,epoch=0,value='01010200')
    calls = qr._rows(raw,'CTRL SERVICE_REMOTE_CALL',2,handle=22,opcode=3,value='030102')
    replies = qr._rows(raw,'CTRL SERVICE_REMOTE_REPLY',2,handle=22,opcode=3,value='03010200')
    for j,(x,y) in enumerate(zip(request,reply)):
        qr._check(x,epoch=j+2,value='04020102' if j==1 else '030102')
        qr._check(y,epoch=j+2,value='040201000200' if j==1 else '03010200')
    positions = [configured.at,ready.at,events[2][0],request[0].at,reply[0].at,calls[0].at,replies[0].at,
                 events[3][0],request[1].at,events[4][0],reply[1].at,request[2].at,reply[2].at,
                 calls[1].at,replies[1].at,events[5][0],events[6][0]]
    need(sorted(set(positions))==positions,'retained START/STOP order')
    scope = qr._one(raw,'QUERY_START_SCOPE',version=1,parent=1,stream=1,open=1,instant=binding['instant'],
                    count=2,overflow=0)
    _,tail = rows('STOP_TAIL',1,generation=1,token=5,policy=0,result=0,native_quiet=1,
                  associated=1,phase=2,clock_valid=1,cancel_before=0,cancel_after=0,expired=0,released_us=0)[0]
    _,failure = rows('CORE_FAULT',1,**owner,seen=1,generation=2,token=6,result=-8,state=4,
                     operation=3,clock_valid=1)[0]
    need(tail['eligible']==tail['consumed'] and tail['accepted_us']<=tail['tx_retired_us']<=
         tail['tail_done_us']<=tail['completed_us']<=tail['deadline_us'] and
         tail['completed_us']<tail['restarted_us']==failure['streaming_since_us']==failure['last_rx_us']
         and failure['observed_us']-failure['last_rx_us']>=1000000,'drain or inactivity')
    source = rows('QUERY_WINDOW',version=1,**owner,clock_errors=0)
    sent = rows('QUERY_WINDOW_TX',version=1,**owner,credits=2,credit_errors=0,tx_used=0)
    recv = rows('QUERY_WINDOW_RX',version=1,**owner,rx_used=0,valid=1)
    masks = rows('QUERY_RX_MAP',version=1,**owner,changes=0,dup=0,outside=0,reorder=0)
    windows = []
    for i,((a,s),(b,t),(c,r),(d,m)) in enumerate(zip(source,sent,recv,masks)):
        need(a<b<c<d and (not i or masks[0][0]<a),'window report order')
        for item in (s,t,r):
            frame_map._fields(item,index=i,generation=i+1)
        frame_map._fields(s,complete=1-i,fault=-8*i,stop_kind=1+3*i,first_index=0)
        n = s['generated']
        need(s['request_us']<=s['start_us']<=s['origin_us']<=s['first_us']<=s['last_us']
             <=s['stop_observed_us']<=s['end_us'] and 0<n==s['last_index']+1<=300,'T source range')
        frame_map._fields(t,submitted=n,unconfirmed=n,errors=n,completed=0,sent=0,rejected=0,
                          skipped=0,failed=0,expired=0,cancelled=0)
        frame_map._fields(m,generation=i+1,fault=s['fault'],rx=r['delivered'])
        frame_map._fields(r,frozen=1-i,accepted=m['rx'],received=m['rx'],bad_rx=0,
                          valid_consumed=m['rx'],consumed=m['rx'],bad_consume=0,
                          cancel_before=0,cancel_after=0,expire_before=0,expire_after=0)
        decoded = frame_map.decode(raw[d:raw.index(b'\n',d)+1])
        windows.append(dict(source=s,tx=t,rx=r,map=decoded,generation=i+1,
                            actual_source_span_us=s['last_us']-s['first_us'],tail=tail if not i else {}))
    total = sum(d['rx']['received'] for d in windows)
    qr._one(raw,'RX_PERIODIC_TOTAL',epochs=2,active=0,used=0,accepted=total,delivered=total)
    qr._one(raw,'RX_SERVICE',seen=total,pushed=total,push_failed=0)
    qr._one(raw,'RX_NATIVE',queued=total,delivered=total,released=total,used=0)
    qr._one(raw,'RX_PERIODIC',accepted=0,delivered=0,used=0)
    need(windows[1]['rx']['accepted']==0 and source[0][1]['end_us']<=source[1][1]['request_us']
         <=tail['restarted_us']<=source[1][1]['start_us']<failure['observed_us']
         <=source[1][1]['stop_observed_us'],'second source and silence')
    tx = qr._one(raw,'TX_LEDGER',generation=1,valid=1,free=2,inflight=0,queued=0,done=0)
    result = dict(start_scope=scope,windows=windows,ledger=dict(tx=tx),first_stop=tail,
                  failure=failure,no_rx_us=failure['observed_us']-failure['last_rx_us'],
                  normal_release=False,stop_count=1,events=[e for _,e in events])
    qr._decisions(raw,result)
    result['retire_track'] = qr._track(raw,result)
    return result


def classify(rows, psns):
    """One complete 300-index interval. The previous PSN is not the time the callback ran."""
    need(len(rows)==300 and rows[0][0]>0 and
         [e for e,_ in rows]==list(range(rows[0][0],rows[0][0]+300)),'RX interval')
    return {str(lag):{label:dict(Counter(status for e,status in rows if ((e-lag) in psns)==has))
                      for label,has in (('observed',True),('absent',False))}
            for lag in (-1,0,1,2)}


def reference(name, expected):
    path = window.W.parent/('hi3372-bmic-'+name+'-result-20261228')/'events.csv'
    content = read(path)
    need(window.tx.sha(content)==expected,'changed prior event control')
    prior = list(csv.DictReader(content.decode('ascii').splitlines()))
    need(all(int(d['t_event'])==i and (not d['g_psn'] or i==int(d['g_psn']))
             for i,d in enumerate(prior)),'prior DLI positions')
    psns = {int(d['g_psn']) for d in prior if d['g_psn']}
    rows = [(int(d['t_event']),d['t_rx_class']) for d in prior if d['g_index_if_fixed_offset']]
    return dict(first=rows[0][0],file_sha256=expected,positions=len(psns),by_offset=classify(rows,psns))


def first_axis(first, native, observed):
    m = first['map']
    base = m['sequence_base']
    need(base and base+300<=native['kept'],'missing RX prefix')
    status = [native['legend'][code] for code in native['codes']]
    valid = [i for i,code in enumerate(status) if code=='clean_nonzero']
    need(valid==[base+i for i in m['t_indices']] and len(valid)==native['clean_nonempty'],
         'formal ramp and RXPD disagreement')
    dli = {psn for _,psn in observed}
    need(len(dli)==len(observed),'duplicate DLI')
    rows = list(enumerate(status[base:base+300],base))
    return dict(first=base,last=base+299,positions=len(dli),by_offset=classify(rows,dli),
                evidence=[dict(t_event=e,g_index_if_constant=e-base,t_rx=state,
                               g_observed_previous_dli=e-1 in dli,t_formal=e in valid) for e,state in rows],
                scope='Retrospective, first source. Missing reverse ramp means no G observation at that DLI. '
                      'No callback time, packet, physical delivery or cause is inferred from an offset.')


def fault_ledgers(joint, raw, fetch):
    """Closed evidence on this failure only. No completion path or runtime changes."""
    g = joint['g']
    a = joint['association']
    need(not joint['review_errors'] and a['protected'] and a['b2_queue'] and a['t_install'] and
         a['labels'] and not a['g_group_removed'] and not joint['t']['quiet'],'session identity')
    b = a['binding']
    fields(a['g_group'],generation=b['g_generation'],connection=b['g_connection'],group=b['g_local_group'],
           set=b['external_set'],phase=7,creates=1,host_new=1,host_gone=0,removes=0,wrong=0)
    fields(g['member'],generation=b['g_generation'],connection=b['g_connection'],set=b['external_set'],
           label=b['label'],handle=b['g_handle'],up=1,down=1,host_clear=0)
    fields(joint['binding'],g_control_last=True,g_member_linked=True,g_paths_installed=True)
    fields(g['reverse'],actions=2,offered=2,posted_ok=2,taken=2,action_ok=2,occupied=0,failed=0,
           duplicate=0,expired=0,cancelled=0,stale=0,ambiguous=0,request='030102')
    fields(g['windows'][0]['checks'],stop=True,boundary_state=True)
    fields(g['windows'][1]['checks'],stop=False,boundary_state=False)
    t = t_windows(raw,b)
    count = 0
    pairs = []
    for i,(gw,tw,w) in enumerate(zip(g['windows'],t['windows'],joint['windows'])):
        fields(gw['checks'],same_owner=True,start_reply=True)
        fields(gw['fangge']['available'],initial_credit=True)
        fields(gw['fangge'],initial_credit=16)
        gs,gr = w['g_to_t']['source'],w['t_to_g']['receiver']
        need(gs['host_hci_a4_match'] and gr['bitmap_counted'] and
             gs['sdk_indices']==list(range(gs['generated'])) and
             set(tw['map']['t_indices'])<=set(gs['sdk_indices']),'unbound Host activity')
        count += gs['accepted']
        ts = pair._t_source(i,t,tw,True)
        tr = pair._t_rx(tw,True) if not i else dict(tw['rx'],unique_indices=[],duplicates=0,
                                                   reordered=0,seq_base=None,stop_recorded=False)
        dli = gw['fangge']['rx_dli_by_ramp']
        track = [r for r in t['retire_track']['rows'] if r['generation']==i+1]
        need([row[0] for row in dli]==gr['unique_indices'] and
             all(0<=idx<len(track) and (track[idx]['event']&65535)==psn for idx,psn in dli),
             'ramp, ticket progression and DLI offset disagree')
        pairs.append(dict(g_to_t=dict(generated=gs['generated'],a4=gs['accepted'],rx=tr),
                          t_to_g=dict(source=ts,formal=gr['valid'],consumed=gr['valid_consumed'],
                                      dli_event_equal=len(dli),first_t_event=track[0]['event'],
                                      last_t_event=track[-1]['event'])))
    tail = g['credit_tail']
    fields(g['transport']['media_completions'],accepted=count,applied=count-1,paired=count-1,
           member_events=count,returns=count,conflict=1,member_handle=b['g_handle'])
    fields(tail,consistent=True,delta_observed=True,order='down_before_event',ordinal=count,
           member_handle=b['g_handle'],raw_total=count)
    down,pre,post = [tail['samples'][k] for k in ('down','before','after')]
    need(down['order']<pre['order']<post['order'],'DOWN and tail completion order')
    for row in (down,pre):
        fields(row,credit=15,pending=1,returns=count-1)
    fields(post,credit=16,pending=0,returns=count)
    owners = media.fault_owners(fetch,g['paths'],g['member'])
    fields(owners,same_member=True,both_cancelled=True,group_counts=(1,0),list_empty=False)
    fields(owners['flags'],stop=True,cancel=True,invalid=False)
    recovery = media.loss_tail(fetch('media-loss-tail'),g['transport']['media_completions'],
                               tail,dict(accepted=count,initial_credit=16))
    fields(recovery,reconciled=True,checked=1,returned=1,first_bad=0)
    phase = first_axis(t['windows'][0],joint['native_rx'],g['windows'][0]['fangge']['rx_dli_by_ramp'])
    return dict(t=t,segments=pairs,g_final_credit=post['credit'],member_credit_before_down=False,
                group_removed=False,normal_release=False,media_pass=False,owners=owners,
                late_host_return=recovery,first_axis=phase,
                scope='A verified failure only. The first STOP kept the member. No second STOP or RELEASE. '
                      'Ticket order agrees with observed DLI on received ramps only, not a common air sequence.')


def review():
    receipt = fault.verify()
    fields(receipt,failed_window=True,normal_release=False,receipt=SNAPSHOT,g_parent_down=True)
    out, raw = fault.BASE, read(window.W/'observe/23121309.uart.bin')
    def fetch(name):
        need(name in allowed,'unregistered snapshot')
        value = read(out/(name+'.bin'))
        need(len(value)==allowed[name][2] and window.tx.sha(value)==proof[name+'_sha256'],'changed G snapshot')
        return value
    allowed = window.layout()
    proof = window.get(out/'result.json')
    result = combined(fetch,raw)
    result['fault_only'] = fault_ledgers(result,raw,fetch)
    result['earlier_axes'] = {
        'v8':reference('input','a2755438f7295995cd6364570e1b7c3a1f6853feb9095e0f1f8847c6b8adc02d'),
        'v9':reference('timing','9072c20f0adee3d18746bb07d7a6c284d4e042a663c506a22db9fb95ea35d91d')}
    result['observation'] = receipt
    result['evidence'] = dict(trial=window.W.name,plan_sha256=sha(window.W/'plan.json'),
                              snapshot_sha256=sha(out/'result.json'),reset_slice_sha256=window.tx.sha(raw),
                              uart_sha256=sha(window.W/'observe/23121309.uart.bin'),
                              g_signed=window.fg.SIGNED,t_signed=window.tx.IMAGE)
    return result


if __name__=='__main__':
    if sys.argv[1:]!=['--fault']:
        raise SystemExit('use --fault to read the failed retained-member trial offline')
    print(json.dumps(review(),sort_keys=True,indent=2,allow_nan=False))
