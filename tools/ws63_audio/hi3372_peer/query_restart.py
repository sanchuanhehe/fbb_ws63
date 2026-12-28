"""Offline 309 T only. One reset-bounded, externally authenticated UART slice.

quiet_t checks the T side of permission to read the already retired G.
The caller still verifies artifact identities, both observation windows and G.
read_t reports local evidence. No RF, E2E, other board or PCM pass is inferred.
"""
from pathlib import Path
import re
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import query_rx_map as maps
import tx_drain_evidence as drains
from rx_custody_evidence import observe as custody_observation
from pcm_restart_evidence import cycle_time_observation
from pcm_session_evidence import pcm_boot_epoch
from stop_tail_evidence import cycle_tails, failure_observation

_OWNER = dict(parent=1, session=1)
_OUTCOMES = 'completed unconfirmed failed cancelled expired'.split()
_SOURCE = 'generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors'.split()
_PUBLIC = 'accepted delivered consumed cancel_before cancel_after expire_before expire_after'.split()
_ACCOUNT = 'submitted received consumed tx_error bad duplicate zero skipped rejected accepted delivered cancel_before cancel_after'.split()
_BOOT = b'[AUDIOCTRL] BOOT ws63-audio-control-node-2 '
_PCM = (b'[AUDIOPCM] BOOT ws63-audio-pcm-session-1 node=2 bytes=320 period_us=10000 '
        b'buffer_us=60000 duration_us=3000000 security=required-experimental ')
_FAULT = (b'[AUDIOCTRL] FAIL ', b'FAULT_TX_FINAL ', b'QUERY_TX_FINAL ', b'FAULT_SOURCE_RUN ',
          b'SERVICE_CHANNEL_FAULT_RETIRED ', b'QUERY_FAULT_DETAIL ', b'APP|exception:', b'Load access fault')
_INVALID = (ValueError, KeyError, TypeError, IndexError, OverflowError)


def _need(ok, what):
    if not ok:
        raise ValueError(what)


class _Row(dict):
    """Byte positions never enter the reported source fields."""


def _check(row, **fields):
    for k, v in fields.items():
        _need(row.get(k) == v, f'{row.tag} wrong {k}')
    return row


def _ordered(*rows):
    for a, b in zip(rows, rows[1:]):
        _need(a.at < b.at, f'{a.tag} must precede {b.tag}')


def _rows(raw, name, n=1, **facts):
    owner, _, tag = name.partition(' ')
    if not tag:
        owner, tag = 'PCM', name
    prefix = f'[AUDIO{owner}] {tag} '.encode()
    matches = list(re.finditer(rb'^'+re.escape(prefix)+rb'([^\r\n]+)\r?\n', raw, re.M))
    _need(len(matches) == raw.count(prefix) == n, name+' missing, extra or truncated')
    rows = []
    for m in matches:
        r = _Row()
        r.at, r.stop, r.tag = m.start(), m.end(), name
        for token in m[1].split(b' '):
            _need(re.fullmatch(rb'[a-zA-Z0-9_]+=[-a-zA-Z0-9_.]+', token), 'malformed '+name)
            k, v = token.decode('ascii').split('=')
            _need(k not in r, f'{name} duplicate {k}')
            if k not in ('scope','crc','map','value','wire','address','request','response',
                         'endpoint_scope','core_stats_scope','radio_profile','pid','sed_crc','expected_crc'):
                _need(re.fullmatch(r'0|[1-9][0-9]{0,19}', v) and int(v)<2**64, f'{name} invalid {k}')
                v = int(v)
            r[k] = v
        if 'irq' in r or name not in ('CTRL LLCP_END','CTRL END','STATS'):
            _check(r, irq=0)
        rows.append(_check(r, **facts))
    return rows


def _one(raw, name, **fields):
    return _rows(raw, name, **fields)[0]


def _wire(raw):
    """Application operation epochs are local. SSAP carries no invented serial."""
    ev = _rows(raw, 'EVENT', 8, type=0, result=0, sync=0)
    for e, (op, state, gen) in zip(ev, ((0,1,1),(1,2,1),(2,3,1),(3,4,1),(4,3,2),
                                        (3,4,2),(4,3,3),(5,0,4))):
        _check(e, op=op, state=state, generation=gen)
    scope = _one(raw,'CTRL SERVICE_CHANNEL_SCOPE',generation=1,epoch=1)
    ready = _one(raw,'CTRL SERVICE_CHANNEL_READY',generation=1,epoch=1,role=1,handle=1,
                 associated=3,tx=1,rx=1,observed_generation=1)
    requests = _rows(raw,'CTRL SERVICE_MEDIA_REQUEST',5,handle=17,error=0)
    configured, *replies = _rows(raw,'CTRL SERVICE_MEDIA_REPLY',6,error=0)
    _check(configured,epoch=0,value='01010200')
    calls = _rows(raw,'CTRL SERVICE_REMOTE_CALL',2,opcode=3,handle=22,value='030102')
    returns = _rows(raw,'CTRL SERVICE_REMOTE_REPLY',2,opcode=3,handle=22,value='03010200')
    _ordered(*ev)
    _ordered(configured,scope,ready,ev[2])
    for i in range(2):
        j = i*2
        start, stop = requests[j:j+2]
        ok, done = replies[j:j+2]
        _check(start,epoch=j+2,value='030102')
        _check(ok,epoch=j+2,value='03010200')
        _check(stop,epoch=j+3,value='04020102')
        _check(done,epoch=j+3,value='040201000200')
        _ordered(ready,start,ok,calls[i],returns[i],ev[j+3],stop,done,requests[j+2])
        # The query-restart owner defers STOP until public READY. Unlike
        # v9, its reply cannot precede the synchronous STOP completion.
        _ordered(stop,ev[j+4],done,requests[j+2])
    _check(requests[-1],epoch=6,value='050201010201')
    _check(replies[-1],epoch=6,value='050201000200')
    retired = _one(raw,'CTRL SERVICE_CHANNEL_RETIRED',generation=1,fault=0,owner_fault=0,
                   native=0,tx=0,rx=0,associated=0,queued=0,inflight=0,term_queued=1,term_ack=1,
                   term_failed=0,rx_used=0,txpd=0,buffers=0)
    _ordered(requests[-1],retired,replies[-1],ev[-1])
    return ev, ready, retired


def _pools(raw):
    _need(drains.board(raw,1)['observation_pass'] and drains.rx_board(raw,1,1,1)['observation_pass']
          and custody_observation(raw,1,1)['observation_pass'], 'native TX/RX drains or custody')
    tx = _one(raw,'TX_LEDGER',generation=1,valid=1,free=2,queued=0,inflight=0,done=0,security=0)
    _need(tx['submitted']==tx['collected']==tx['returned']+tx['cancelled']+tx['expired'] and
          tx['programmed']==tx['returned']==sum(tx[k] for k in ('raw00','raw80','raw08','raw88')),
          'native TX retirement')
    td = _one(raw,'TX_DRAIN_SCOPE',version=1,generation=1,started=2,ended=2,held=0,collisions=0)
    rx = _one(raw,'RX_NATIVE',used=0)
    rd = _one(raw,'RX_DRAIN_SCOPE',version=1,generation=1,native_epoch=1,owner_epoch=1,
              handle=1,kind=0,sequence=2,epoch=2,started=2,ended=2,held=0,initialized=0,periodic_used=0)
    native = _one(raw,'RX_DRAIN_NATIVE',version=1)
    custody = _one(raw,'RX_CUSTODY',version=1,parent=1)
    total = _one(raw,'RX_PERIODIC_TOTAL',epochs=2,active=0,used=0)
    _ordered(tx,td,rx,rd,native,custody,total)
    return dict(tx=tx,rx=rx,tx_drain=td,rx_drain=rd,custody=custody,periodic_total=total)


def _resources(raw, ledger):
    capture = _one(raw,'REPORT_CAPTURE',version=2,stored=1,dropped=0,**_OWNER)
    begin = _one(raw,'REPORT_EMIT_BEGIN',version=2,captured_us=capture['captured_us'],**_OWNER)
    sess = _one(raw,'SESSION',id=1,parent=1,pattern_base=1,endpoint_scope='session',core_stats_scope='lifetime')
    times = _rows(raw,'CYCLE_TIME',2,version=2,bytes=320,period_us=10000,valid=1,frozen=1,**_OWNER)
    cycles = _rows(raw,'CYCLE',2,tx_used=0,rx_used=0,credits=2)
    stops = _rows(raw,'CYCLE_STOP_TAIL',2,policy=0,result=0,native_quiet=1)
    failures = _rows(raw,'CYCLE_STOP_FAILURE',2,result=0,seen=0,overflow=0)
    tail = _one(raw,'STOP_TAIL',generation=2,token=7,restarted_us=0)
    end = _one(raw,'END',node=2,fault=0)
    stats = _one(raw,'STATS',tx_used=0,rx_used=0,credits=2)
    public = _one(raw,'RX_PUBLIC',used=0)
    outcomes = _one(raw,'TX_OUTCOME')
    first = _one(raw,'FIRST_FAILURE',version=1,generation=0,phase=0,result=0,**_OWNER)
    clock = _one(raw,'DEADLINE',active=0,armed=0)
    sources = _rows(raw,'QUERY_WINDOW',2,version=1,fault=0,complete=1,**_OWNER)
    tx = _rows(raw,'QUERY_WINDOW_TX',2,version=1,tx_used=0,credits=2,credit_errors=0,**_OWNER)
    rx = _rows(raw,'QUERY_WINDOW_RX',2,version=1,rx_used=0,valid=1,frozen=1,**_OWNER)
    done = _one(raw,'REPORT_EMIT_END',version=2,dropped=0,**_OWNER)
    _ordered(capture,ledger['tx'],ledger['periodic_total'],begin,sess,times[0],cycles[0],
             times[1],cycles[1],tail,end,stats,public,outcomes,first,clock,sources[0],
             tx[0],rx[0],sources[1],tx[1],rx[1],done)
    _need(capture['capacity']>=1 and capture['captured_us']>=tail['released_us'] and
          cycle_tails(raw,times)['observation_pass'] and
          failure_observation(raw,restart=True)['evidence_complete'], 'STOP tail or failure ledger')
    for i,(w,s,t,r,c,h,f) in enumerate(zip(times,sources,tx,rx,cycles,stops,failures)):
        for row in (w,s,t,r,c):
            _check(row,index=i,generation=i+1)
        _ordered(w,h,f,c)
        _check(h,generation=i+1,token=5+2*i,cancel_before=r['cancel_before'])
        _check(f,generation=i+1,token=h['token'])
        _check(s,**{k:w[k] for k in ('request_us','start_us','end_us')})
        _need(0<w['request_us']<=w['start_us']<=w['end_us'] and
              (not i or times[0]['end_us']<=w['request_us']), 'overlap or backwards START')
        _need(t['submitted']==t['sent']+t['errors']==sum(t[k] for k in _OUTCOMES) and
              t['sent']==t['completed'] and t['submitted']<=300, 'public TX retirement')
        _need(r['accepted']==r['delivered']+r['cancel_before']+r['expire_before'] and
              r['delivered']==r['consumed']+r['cancel_after']+r['expire_after'] and
              r['cancel_after']==r['expire_after']==0, 'public RX retirement')
    _need(public['ingress']==public['accepted']+sum(public['reject_'+k] for k in
          ('state','stale','invalid','late','duplicate','full')), 'RX public ingress')
    _check(public,**{k:rx[0][k]+rx[1][k] for k in _PUBLIC})
    _check(outcomes,**{k:tx[0][k]+tx[1][k] for k in _OUTCOMES})
    _check(end,submitted=tx[0]['submitted']+tx[1]['submitted'],consumed=public['consumed'],
           sent=outcomes['completed'],tx_error=tx[0]['errors']+tx[1]['errors'])
    _need(ledger['tx']['submitted']<=end['submitted'] and
          ledger['tx']['returned']==end['sent']+outcomes['unconfirmed'] and
          ledger['tx']['cancelled']<=outcomes['cancelled'] and ledger['tx']['expired']<=outcomes['expired'],
          'native/public TX mismatch')
    ledger.update(public=public,outcomes=outcomes,end=end,stats=stats,deadline=clock)
    return capture,done,[dict(index=i,generation=i+1,source=sources[i],tx=tx[i],rx=rx[i],
                              tail=stops[i],cycle=cycles[i]) for i in range(2)]


def _normal(raw):
    # Same *real* order as bmic_exit.normal_t. Its original 300-frame,
    # fixed-trial guard remains untouched and cannot adjudicate this build.
    _need(type(raw) is bytes and raw.count(_BOOT)==raw.count(b'[AUDIOCTRL] BOOT ')==1 and
          raw.count(_PCM)==raw.count(b'[AUDIOPCM] BOOT ')==1 and not any(s in raw for s in _FAULT),
          'not a single normal T reset slice')
    _need(pcm_boot_epoch(raw)[1]==raw.index(_PCM), 'spliced or partial boot')
    restart = _one(raw,'QUERY_RESTART',version=1,node=2,windows=2,frames=300,step=4,parent_reuse=1)
    up,down = _rows(raw,'CTRL CONNECTION',2,id=0)
    _check(up,state=1,reason=0)
    _check(down,state=2,reason=16)
    _need(raw.index(_PCM)<restart.at<raw.index(_BOOT)<up.at, 'boot order')
    auth = _one(raw,'CTRL QUERY_NATIVE_AUTH_READY',generation=1,conn=0,acb=0,auth_seen=1,
                pair_seen=1,protection=3840,sealed=1)
    bind = _one(raw,'CTRL SERVICE_CHANNEL_BIND',generation=1,role=1)
    attach = _one(raw,'ATTACH',core_generation=1,**_OWNER)
    ev,ready,retired = _wire(raw)
    config = _one(raw,'CTRL PCM_CONFIG_CLOSE',generation=1,active=0,ap1=0,ap2=0)
    notices = [_one(raw,'CTRL '+name,pending=0,faults=0,rejected=0) for name in
               ('CONNECTION_RETIRED','SERVICE_NOTIFICATIONS_RETIRED','SECURITY_NOTIFICATIONS_RETIRED')]
    _need(all(n['submitted']==n['completed'] for n in notices), 'unfinished notifications')
    ledger = _pools(raw)
    capture,done,windows = _resources(raw,ledger)
    child = _one(raw,'CTRL QUERY_VENDOR_CHILD',version=1,generation=1,epoch=1,handle=1,
                 phy_result=0,installed=1,scheduled=1)
    installer = _one(raw,'CTRL BMIC_INPUT_RETIRED',version=1,generation=1,epoch=1,acb=0,iob=1,
                     installed=1,checked=1,matched=1,retired=1)
    cleared = _one(raw,'CTRL PARENT_MATERIAL_RETIRED',generation=1,fault=0,cleared=1,
                   scope='private-copy-only')
    parent = _one(raw,'CTRL PARENT_AUTH_RETIRED',generation=1,fault=0,notification_error=0)
    close = _one(raw,'CTRL LLCP_END',close=0,destroyed=1,queued=0,submitted=0,received=0)
    vendor = _one(raw,'CTRL QUERY_VENDOR_CONTEXT',version=1,generation=1,acb=0,group=8,label=0,
                  precursor=1,proposal=1,member=0,ticks=80,sdu_g=320,sdu_t=320,error=0,retired=1)
    end = _one(raw,'CTRL END',bound=1,native_disconnect=1,detach_failed=0,scope='pcm-control')
    disc = _one(raw,'DISC SCOPE',version=3,generation=1,phase=5,fault=0,removed=1,queued=0)
    peer = _one(raw,'CTRL DEVICE_SERVER_HANDOFF',version=2,generation=1,parent=0,type=0,
                address='eeef339b8d5c',known_peer_only=1,radio_removed=1)
    query = _one(raw,'CTRL QUERY_RESPONDER_END',version=2,generation=1,conn=0,state=98,down=1,
                 reason=16,pair_events=1,pair_status=0,auth_events=1,auth_status=0,auth_info=1,
                 foreign=0,invalid=0,first_control=17)
    _ordered(up,auth,bind,attach,ev[0],ev[1],ready,retired,ev[-1],capture,down,config,*notices,
             ledger['tx'],child,done,installer,cleared,parent,close,vendor,end,disc,peer,query)
    _need(b'[AUDIO' not in raw[query.stop:] and not re.search(rb'(?m)^(?:boot\.|APP\|dbg uart init ok\.)',raw[restart.at:]),
          'new activity after initial boot')
    timing = _one(raw,'OPEN_TIMING',epoch=1,generation=1,role=1,instant=vendor['instant'])
    starts = _one(raw,'QUERY_START_SCOPE',version=1,parent=1,stream=1,open=1,instant=vendor['instant'])
    _need(starts['count'] in (2,3), 'unexpected number of START decisions')
    _ordered(config,starts,timing,ledger['tx'])
    _need(0<timing['ready_us']<=starts['associated_us']<=windows[0]['source']['start_us'],'START binding')
    wire = ready['wire']
    _need(re.fullmatch('[0-9a-f]{112}',wire) and
          struct.unpack_from('<BBI',bytes.fromhex(wire))==(vendor['group'],vendor['label'],vendor['instant']),
          'READY/retired B2 identity')
    identity = dict(parent=1,conn=0,acb=0,session=1,epoch=1,handle=1,role=1,group=vendor['group'],
                    label=vendor['label'],member_slot=vendor['member'],instant=vendor['instant'],
                    peer=peer['address'],local_method=17,remote_method=22,generations=[1,2])
    return dict(identity=identity,ledger=ledger,windows=windows,start_scope=starts,
                exit_offsets=dict(connection_up=up.at,auth=auth.at,ready=ready.at,channel_retired=retired.at,
                                  down=down.at,ledger=ledger['tx'].at,report_end=done.at,installer=installer.at,
                                  cleared=cleared.at,retired=parent.at,close=close.at,end=end.at,query=query.at))


def quiet_t(raw: bytes) -> bool:
    """False means no T permission. The caller must check the boolean explicitly."""
    try:
        _normal(raw)
        return True
    except _INVALID:
        return False


def _samples(rows, w):
    """Check formal callback witnesses against this generation's public ramp."""
    i, m = w['index'], w['map']
    r = m['row']
    seen, changes = set(), []
    duplicate = outside = reordered = last = 0
    for n,s in enumerate(rows,1):
        _check(s,cycle=i,generation=i+1)
        seq, frame = s['seq'], s['frame']
        _need(seq<65536 and frame<2048 and last<=s['capture_us'] and
              w['source']['start_us']<=s['capture_us']<=w['source']['end_us'], 'callback range')
        last = s['capture_us']
        pcm = struct.pack('<160H',*((0x1001+4*i+160*frame+j)&65535 for j in range(160)))
        _check(s,crc=f'{zlib.crc32(pcm):08x}')
        if seen and (seq-frame)&65535!=r['base']:
            changes.append(dict(at=n,seq=seq,frame=frame))
        if frame>=300:
            outside += 1
        else:
            _need(frame in m['t_indices'] and (seen or (seq-frame)&65535==r['base']), 'map prefix/base')
            duplicate += frame in seen
            reordered += bool(seen) and frame not in seen and frame<max(seen)
            seen.add(frame)
    _need((changes[0] if changes else None)==(m['first_change'] if r['at']<=len(rows) else None),
          'map first change')
    for k,v in dict(dup=duplicate,reorder=reordered,outside=outside,changes=len(changes)).items():
        _need(v<=r[k]<=v+r['rx']-len(rows),'map prefix '+k)
    return rows


def _decisions(raw, result):
    windows = result['windows']
    starts = result['start_scope']
    decisions = _rows(raw,'QUERY_START_DECISION',starts['count'],parent=1)
    result['start_decisions'] = decisions
    _ordered(starts,*decisions,_one(raw,'OPEN_TIMING'))
    _need(not starts['overflow'], 'START decision prefix overflow, wire replies remain separate')
    early = starts['count']-2
    if early:
        _check(decisions[0],index=0,operation=1,associated=0,ready=0,queued=0,result=12)
        _need(0<decisions[0]['prepared_us']<=starts['associated_us'], 'late first refusal')
    for i,r in enumerate(decisions[early:]):
        _check(r,index=i+early,operation=2+2*i,associated=3,ready=1,queued=1,result=0)
        _need(starts['associated_us']<=r['prepared_us']<=windows[i]['source']['start_us'] and
              (i==0 or windows[i]['source']['request_us']<=r['prepared_us']), 'START timing')


def _data(raw, result):
    windows, ledger = result['windows'],result['ledger']
    service = _one(raw,'RX_SERVICE',seen=ledger['rx']['delivered'])
    radio = _one(raw,'RX_RADIO_DELIVERY',generation=1)
    latest = _one(raw,'RX_PERIODIC',fragments=1,used=0)
    total_rx = ledger['periodic_total']
    _need(service['seen']==sum(service[k] for k in 'foreign prestart stopped faulted stale invalid pushed push_failed'.split())+radio['dropped'] and
          all(latest[k]<=total_rx[k] for k in ('accepted','delivered','expired','cancelled')) and
          ledger['public']['accepted']<=total_rx['accepted']<=service['seen'], 'RX service/periodic/public')
    ledger.update(service=service,radio=radio,periodic_latest=latest)
    timing = cycle_time_observation(raw,2,semantics_version=2)
    _need(timing['observation_pass'], 'CYCLE '+str(timing['errors']))
    records = timing['records']
    # Typed v2 readers check scope/length. Also reject spliced rows or a
    # plausible-looking chronology obtained only by regrouping the tags.
    per_tag = [_rows(raw,name,2) for name in records]
    for i,w in enumerate(windows):
        _ordered(*(pair[i] for pair in per_tag),w['tail'])
    source = _one(raw,'SOURCE_RUN',version=1,parent=1,generation=2)
    report = _one(raw,'REPORT_EMIT_END')
    rows = _rows(raw,'QUERY_RX_MAP',2,parent=1,session=1,version=1,fault=0)
    _need(raw.count(b'QUERY_RX_MAP')==2, 'map framing')
    total = {k:0 for k in _ACCOUNT}
    samples = _rows(raw,'CYCLE_SAMPLE',sum(min(4,w['rx']['received']) for w in windows))
    for i,(w,m) in enumerate(zip(windows,rows)):
        c,s,t,r = (w[k] for k in ('cycle','source','tx','rx'))
        h = w['tail']
        _ordered(r,m,windows[1]['source'] if not i else report)
        _check(m,generation=i+1,rx=r['received'])
        w['map'] = maps.decode(raw[m.at:m.stop])
        w['unique_in_range'] = len(w['map']['t_indices'])
        cyc = records['CYCLE_SOURCE'][i]
        for entries in records.values():
            _need(entries[i]['generation']==i+1 and entries[i]['index']==i,'crossed CYCLE')
        _check(s,**{k:cyc[k] for k in _SOURCE})
        _check(c,end_us=s['end_us'],origin_us=s['origin_us'],samples=min(4,r['received']))
        _need(s['start_us']<=s['origin_us']<=s['end_us'] and
              (s['stop_kind']!=1 or s['stop_observed_us']<=h['accepted_us']) and s['generated']==t['submitted']+t['rejected'] and
              s['generated']+t['skipped']<=300 and
              (not s['generated'] or (s['origin_us']<=s['first_us'] and
               s['last_index']+1==s['generated']+t['skipped'])), 'actual source bounds')
        w['actual_source_span_us'] = timing['streams'][i]['actual_source_span_us']
        w['core_rx'] = records['CYCLE_RX'][i]
        _check(r,**{k:w['core_rx'][k] for k in _PUBLIC+['zero']})
        _need(r['received']+r['bad_rx']==r['delivered'] and
              r['valid_consumed']<=r['consumed']<=r['valid_consumed']+r['bad_consume'] and
              r['bad_consume']<=r['consumed']-r['valid_consumed']+r['zero'],'callback accounting')
        batch,samples = samples[:c['samples']],samples[c['samples']:]
        _ordered(c,*batch,per_tag[0][1] if not i else _one(raw,'TRACE'))
        w['samples'] = _samples(batch,w)
        delta = dict(t,**r,tx_error=t['errors'],bad=r['bad_rx']+r['bad_consume'],duplicate=m['dup'])
        for k in total:
            total[k] += delta[k]
        _check(c,**total)
    t = windows[-1]['tx']
    credit = _one(raw,'SOURCE_CREDIT',generation=2,scope='latest-stream',errors=t['credit_errors'],
                  **{k:t[k] for k in ('checks','collected','restored')})
    _one(raw,'BAD_PCM_SCOPE',rx=sum(w['rx']['bad_rx'] for w in windows),
         consume=sum(w['rx']['bad_consume'] for w in windows))
    _check(ledger['stats'],rx_bytes=total['delivered']*320)
    consumption = _one(raw,'CONSUMPTION',consumed=total['consumed'],zero=total['zero'],scope='core-lifetime')
    _ordered(ledger['stats'],consumption,ledger['public'],credit,ledger['outcomes'])
    ledger.update(latest_credit=credit,consumption=consumption)
    _check(source,**{k:windows[-1]['source'][k] for k in _SOURCE})
    _ordered(source,windows[0]['source'])
    _check(ledger['end'],**{k:total[k] for k in _ACCOUNT[:9]})
    trace = _one(raw,'TRACE',generation=2,samples=len(windows[-1]['samples']))
    # received_inner samples TCXO twice, with the cycle CRC between
    # readings. Both records must belong to the same callback.
    prefix = windows[-1]['samples']
    endpoint = _rows(raw,'SAMPLE',trace['samples'])
    for i,(s,a) in enumerate(zip(endpoint,prefix)):
        _ordered(trace,s,ledger['end'])
        _check(s,bytes=320,**{k:a[k] for k in ('generation','seq','frame','crc')})
        limit = prefix[i+1]['capture_us'] if i+1<len(prefix) else windows[-1]['source']['end_us']
        _need(a['capture_us']<=s['capture_us']<=limit, 'endpoint sample outside callback order')
    windows[-1]['endpoint_samples'] = endpoint


def _track(raw, result):
    """Same >8H2I wire words as tx_retire_track.decode. Dual scope only.

    Source boundaries come from the successful transport starts, never the
    nominal 300. The repeated event clock is a T observation, not a G PSN.
    """
    tx = result['ledger']['tx']
    scope = _one(raw,'TX_RETIRE_TRACK',version=2,parent=1,epoch=1,handle=1,capacity=600,
                 overflow=0,words=12,first_source=1,second_source=2,identity_errors=0)
    n, cut = scope['count'],scope['first_count']
    _need(list(scope)=='version parent epoch handle count capacity overflow words first_source first_count second_source identity_errors irq'.split()
          and cut<=n==tx['collected']<=600 and scope.at<tx.at, 'dual TX track scope')
    mark = b'[AUDIOPCM] TX_RETIRE_'
    lines = [s for s in raw.splitlines(keepends=True) if mark in s]
    _need(len(lines)==raw.count(mark)==1+(n+2)//3 and lines[0].startswith(mark+b'TRACK '),
          'TX track framing')
    rows, bins = [],[0]*4
    for line in lines[1:]:
        block = re.fullmatch(rb'\[AUDIOPCM\] TX_RETIRE_BLOCK offset=(0|[1-9][0-9]{0,2}) data=([0-9a-f]{48,144})\r?\n',line)
        _need(block and int(block[1])==len(rows) and len(block[2])==48*min(3,n-len(rows))
              and scope.at<raw.index(line)<tx.at,'TX track offset/extent/order')
        for word in struct.iter_unpack('>8H2I',bytes.fromhex(block[2].decode())):
            ticket,event,retired,pd,head,r8,r10,flags,clock,deadline = word
            # Identity, raw return, programming, PD address, 320/324 extent
            # and FT1 counter must be observed. Missing clock/status witnesses
            # remain explicit; a retirement never establishes RF delivery.
            _need(ticket==len(rows)+1 and clock<1<<30 and flags<=255 and flags&0x77==0x77 and
                  pd and head and event<=retired and (not rows or rows[-1]['event']<event),
                  'incomplete TX row identity, event or raw status')
            bins[((r8>>7)&1)|((r10>>6)&2)] += 1
            rows.append(dict(ticket=ticket,generation=1 if len(rows)<cut else 2,event=event,
                             retire_event=retired,pd=pd,head=head,r8=r8,r10=r10,flags=flags,
                             adjusted=clock,deadline=deadline,retire_delta=retired-event,
                             clock_sampled=bool(flags&8),initial_status_clear=bool(flags&128)))
    _need(len(rows)==n==tx['returned'] and bins==[tx[k] for k in ('raw00','raw80','raw08','raw88')]
          and (not n or (rows[-1]['r8'],rows[-1]['r10'])==(tx['last8'],tx['last10'])),
          'TX words vs native lifetime ledger')
    for i,count in enumerate((cut,n-cut)):
        w = result['windows'][i]
        _need(count==w['tx']['unconfirmed']==w['tx']['submitted'], 'TX track vs source '+str(i))
    return dict(scope=scope,rows=rows,source_counts=[cut,n-cut],complete=True,
                all_flags=all(r['flags']==255 for r in rows) if rows else None)


def read_t(raw: bytes) -> dict:
    """JSON-ready local receipt. complete is evidence consistency, never a delivery verdict."""
    out = dict(quiet=False,exit_error=None,identity=None,windows=[],ledger=None,errors=[],
               retire_track=None,track_error=None,complete=False,full_acceptance=False)
    try:
        out.update(_normal(raw))
    except _INVALID as exc:
        out['exit_error'] = str(exc)
        return out
    out['quiet'] = True
    for observe in (_decisions,_data):
        try:
            observe(raw,out)
        except _INVALID as exc:
            out['errors'].append(str(exc))
    try:
        out['retire_track'] = _track(raw,out)
    except _INVALID as exc:
        out['track_error'] = str(exc)
    out['complete'] = not out['errors'] and out['track_error'] is None
    return out
