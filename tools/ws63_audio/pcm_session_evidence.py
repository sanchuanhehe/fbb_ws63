"""Short public PCM session evidence, NOT M5/security/calibrated latency acceptance."""
import re
from pcm_profile import dimensions,tx_block_start_policy
import struct
import zlib
from service_config_evidence import vectors
from service_channel_evidence import native_channel_rows,release_response_contract


def playout_wake_observation(data,version=0):
    """Declared local wake selection only; not a Host response/latency bound."""
    from secure_pcm_evidence import _row
    if type(version) is not int or version not in (0,1):raise ValueError('typed playout wake revision required')
    marker=b'[AUDIOPCM] PLAYOUT_WAKE '
    r=_row(data,'PLAYOUT_WAKE','version source playout irq','PCM')
    passed=(not data.count(marker)) if version==0 else bool(r and set(r)=={'version','source','playout','irq'} and
        r['version']==r['source']==r['playout']==1 and r['irq']==0)
    return dict(configured_version=version,record=r,observation_pass=passed,
        scope='local absolute source/playout wake selection; no drift/RF/timing guarantee',full_acceptance=False)


def pcm_boot_epoch(raw):
    """One PCM boot preceding one control boot after the recorded reset offset.

    Delayed UART bytes from the old shutdown may precede this boot. Never select
    the last of multiple boots: a reboot within a trial must remain a failure.
    Caller retains the full reset slice for exception/failure checks.
    """
    pcm=list(re.finditer(rb'^\[AUDIOPCM\] BOOT [^\r\n]+\r?\n',raw,re.M))
    control=list(re.finditer(rb'^\[AUDIOCTRL\] BOOT [^\r\n]+\r?\n',raw,re.M))
    if (len(pcm)!=1 or len(control)!=1 or
        raw.count(b'[AUDIOPCM] BOOT')!=1 or raw.count(b'[AUDIOCTRL] BOOT')!=1 or
        pcm[0].start()>=control[0].start()):
        return b'',None
    return raw[pcm[0].start():],pcm[0].start()


def application_stop_wire_checks(data,node,stop_node,service):
    """Real STOP request/response on the selected side, not a success event alone."""
    def matches(pattern):return list(re.finditer(pattern+rb' irq=0\r?\n',data))
    complete=matches(rb'\[AUDIOPCM\] EVENT type=0 op=4 result=0 state=3 sync=0 generation=2')
    calls=matches(rb'\[AUDIOCTRL\] SERVICE_REMOTE_CALL opcode=4 handle=(\d+) value=([0-9a-f]+)')
    replies=matches(rb'\[AUDIOCTRL\] SERVICE_REMOTE_REPLY opcode=4 handle=(\d+) value=([0-9a-f]+)')
    local=matches(rb'\[AUDIOCTRL\] SERVICE_LOCAL opcode=4 error=(-?\d+) request=([0-9a-f]+) response=([0-9a-f]+)')
    media=matches(rb'\[AUDIOCTRL\] SERVICE_MEDIA_REQUEST handle=(\d+) epoch=(\d+) error=(-?\d+) value=(04[0-9a-f]*)')
    responses=matches(rb'\[AUDIOCTRL\] SERVICE_MEDIA_REPLY epoch=(\d+) error=(-?\d+) value=(04[0-9a-f]*)')
    if len(complete)!=1 or not service:return False
    if node==stop_node:
        if len(calls)!=1 or len(replies)!=1 or len(local)!=1 or media or responses:return False
        c,r,l=calls[0],replies[0],local[0]
        return (l.start()<c.start()<r.start()<complete[0].start() and
            int(c[1])==int(r[1])==service.get('peer_method') and
            c[2]==l[2]==b'04020102' and r[2]==l[3]==b'040201000200' and l[1]==b'0')
    if calls or replies or local or len(media)!=1 or len(responses)!=1:return False
    m,r=media[0],responses[0]
    return (m.start()<r.start()<complete[0].start() and int(m[1])==service.get('local_method') and
        int(m[2])>0 and m[2]==r[1] and m[3]==r[2]==b'0' and
        m[4]==b'04020102' and r[3]==b'040201000200')


def application_stop_checks(data,node,stop_node,service=None,preinit_probe=False):
    """Independent short stop observation; never changes the PCM verdict."""
    def rows(prefix,tag):
        marker=b'['+prefix+b'] '+tag+b' '
        found=list(re.finditer(re.escape(marker)+rb'([^\r\n]*)\r?\n',data))
        return [(m.start(),{k.decode():int(v) for k,v in re.findall(
            rb'(\w+)=(-?\d+)(?= |$)',m[1])}) for m in found]
    events=rows(b'AUDIOPCM',b'EVENT')
    request=rows(b'AUDIOPCM',b'APP_STOP_REQUEST');result=rows(b'AUDIOPCM',b'APP_STOP_RESULT')
    control=rows(b'AUDIOCTRL',b'APPLICATION_STOP');cancel=rows(b'AUDIOCTRL',b'RECOVERY_CANCEL')
    ends=rows(b'AUDIOPCM',b'END');stats=rows(b'AUDIOPCM',b'STATS')
    down=[r for r in rows(b'AUDIOCTRL',b'CONNECTION') if r[1].get('state')==2]
    ops={op:[r for r in events if r[1].get('op')==op] for op in (3,4,5)}
    checks={'valid_nodes':node in (1,2) and stop_node in (1,2),
            'selected_stop_method_wire':application_stop_wire_checks(data,node,stop_node,service),
            'all_events_success':len(events)==6 and [e.get('op') for _,e in events]==list(range(6)) and all(e.get('type')==e.get('result')==e.get('irq')==0 for _,e in events),
            'control_retirement_reported':len(rows(b'AUDIOCTRL',b'END'))==1,
            'one_boot':data.count(b'[AUDIOPCM] BOOT ')==data.count(b'[AUDIOCTRL] BOOT ')==1,
            'single_stream_stop_release':all(len(ops[o])==1 for o in ops),
            'ordered_real_completion':False,'request_origin':False,'source_stopped_within_deadline':False,
            'final_public_pools':len(stats)==1 and all(stats[0][1].get(k)==0 for k in ('tx_used','rx_used')) and stats[0][1].get('credits')==2,
            'native_credit_retired':tx_credit_checks(data)['pass'],
            'callback_lifecycle':len(ends)==1 and ends[0][1].get('node')==node and ends[0][1].get('received',0)>0 and
                all(ends[0][1].get(k)==0 for k in ('fault','bad','duplicate','irq')),
            'no_fault_or_reconnect':not any(k in data for k in (b'[AUDIOCTRL] FAIL ',b'[AUDIOCTRL] RECOVERY_BEGIN ',b'[AUDIOPCM] RESUME '))}
    metrics={}
    if preinit_probe:
        early=rows(b'AUDIOCTRL',b'STOP_PREINIT')
        checks['preinit_request_rejected']=(not early if node!=stop_node else
            len(early)==1 and early[0][0]<data.find(b'[AUDIOCTRL] BOOT ') and
            early[0][1].get('result')==-3 and early[0][1].get('node')==node and
            early[0][1].get('tid',0)>0 and early[0][1].get('irq')==0)
    if checks['single_stream_stop_release']:
        start,stop,release=[ops[o][0] for o in (3,4,5)]
        checks['ordered_real_completion']=(start[0]<stop[0]<release[0] and len(down)==1 and release[0]<down[0][0] and
            all(e.get('type')==e.get('result')==e.get('irq')==0 and e.get('state')==state and e.get('generation')==g
                for (_,e),state,g in ((start,4,1),(stop,3,2),(release,0,3))))
        if node==stop_node and len(request)==len(result)==len(control)==len(cancel)==1:
            qi,q=request[0];ri,r=result[0];ci,c=control[0];ki,k=cancel[0]
            checks['request_origin']=(start[0]<qi<ci<ki<stop[0]<release[0]<ri<down[0][0] if len(down)==1 else False) and (
                q.get('result')==q.get('irq')==0 and q.get('received')==40 and q.get('tid')==15 and
                c.get('result')==c.get('irq')==k.get('irq')==0 and c.get('generation')==k.get('generation')==1)
            elapsed=r.get('finished_us',0)-r.get('started_us',0)
            checks['source_stopped_within_deadline']=(0<=elapsed<2000000 and r.get('started_us',0)>0 and
                r.get('submitted_at_request')==r.get('submitted_final') and r.get('submitted_final',0)>0 and
                r.get('fault')==r.get('state')==r.get('irq')==0)
            metrics={'request_to_local_release_us':elapsed,'source_submissions':r.get('submitted_final')}
        elif node!=stop_node:
            checks['request_origin']=not(request or result or control or cancel)
            checks['source_stopped_within_deadline']=checks['request_origin']  # peer has no local request clock
    return {'scope':'single-stream application STOP/RELEASE and retirement in captured interval only; NOT indefinite cancellation, all phases, calibrated E2E or M0-M5',
            'pass':all(checks.values()),'checks':checks,'metrics':metrics,'full_acceptance':False}


def tx_credit_checks(data):
    """Short (<2**32 operations) local retirement accounting, never air success.

    Kept separate from existing PCM verdict: no TX result is reclassified here.
    Missing/duplicate/invalid rows fail observation; old logs remain old results.
    """
    names=('generation valid submitted programmed returned cancelled expired security collected '
           'free queued inflight done raw00 raw80 raw08 raw88 last8 last10').split()
    pattern=rb'\[AUDIOPCM\] TX_LEDGER '+b' '.join(n.encode()+rb'=(\d+)' for n in names)+rb' irq=0\r?\n'
    ledgers=[dict(zip(names,map(int,row))) for row in re.findall(pattern,data)]
    timing_names='generation stage samples invalid sum_us max_us'.split()
    timing_pattern=rb'\[AUDIOPCM\] TX_DELAY '+b' '.join(n.encode()+rb'=(\d+)' for n in timing_names)+rb' scope=local-tcxo irq=0\r?\n'
    timings=[dict(zip(timing_names,map(int,row))) for row in re.findall(timing_pattern,data)]
    checks={'unique_task_ledger':len(ledgers)==data.count(b'[AUDIOPCM] TX_LEDGER ')==1,
            'three_task_stages':len(timings)==data.count(b'[AUDIOPCM] TX_DELAY ')==3,
            'retirement_accounting':False,'quiescent_before_close':False,
            'raw_accounting':False,'valid_local_timing':False}
    if len(ledgers)==1:
        s=ledgers[0]
        checks['retirement_accounting']=(s['valid']==1 and s['generation']>0 and s['submitted']>0 and
            s['submitted']==s['collected']+s['queued']+s['inflight']+s['done'] and
            s['programmed']==s['returned']+s['inflight'] and
            s['returned']+s['cancelled']+s['expired']+s['security']==s['collected']+s['done'])
        checks['quiescent_before_close']=s['free']==2 and not any(s[k] for k in ('queued','inflight','done'))
        checks['raw_accounting']=sum(s[k] for k in ('raw00','raw80','raw08','raw88'))==s['returned'] and all(s[k]<=65535 for k in ('last8','last10'))
        checks['valid_local_timing']=(len(timings)==3 and [r['stage'] for r in timings]==[0,1,2] and all(
            r['generation']==s['generation'] and r['invalid']==0 and
            r['samples']==(s['collected'] if r['stage']==2 else s['returned']) and
            (r['sum_us']==r['max_us']==0 if not r['samples'] else
             r['max_us']<=r['sum_us']<=r['max_us']*r['samples']) for r in timings))
    for row in timings:
        row['mean_us']=row['sum_us']/row['samples'] if row['samples'] else None
    return {'pass':all(checks.values()),'checks':checks,'ledgers':ledgers,'timings':timings,
            'scope':'local native retirement/credit accounting only; NOT air outcome, peer RX or end-to-end latency'}


def tx_notification_checks(data, overdue_source_version=None):
    """Wake plumbing and public outcome accounting, not PCM/air acceptance."""
    names='signals wakes rearms timeouts errors posted executed coalesced context_errors'.split()
    pattern=rb'\[AUDIOPCM\] TX_WAKE '+b' '.join(n.encode()+rb'=(\d+)' for n in names)+rb'(?: submit_signals=(\d+))?(?: deadline_signals=(\d+))?(?: control_signals=(\d+))? irq=0\r?\n'
    wakes=[]
    for row in re.findall(pattern,data):
        parsed=dict(zip(names,map(int,row[:len(names)])))
        for name,value in zip(('submit_signals','deadline_signals','control_signals'),row[len(names):]):
            if value:parsed[name]=int(value)
        wakes.append(parsed)
    outcomes='completed unconfirmed expired cancelled failed'.split()
    pattern=rb'\[AUDIOPCM\] TX_OUTCOME '+b' '.join(n.encode()+rb'=(\d+)' for n in outcomes)+rb' irq=0\r?\n'
    results=[dict(zip(outcomes,map(int,row))) for row in re.findall(pattern,data)]
    ends=re.findall(rb'\[AUDIOPCM\] END node=\d+ fault=-?\d+ submitted=(\d+) .*? sent=(\d+) tx_error=(\d+) ',data)
    ledger=tx_credit_checks(data)
    checks={'explicit_enable':len(re.findall(rb'\[AUDIO\] tx_completion_notify=0\r?\n',data))==data.count(b'[AUDIO] tx_completion_notify=')==1,
            'one_task_snapshot':len(wakes)==data.count(b'[AUDIOPCM] TX_WAKE ')==1,
            'one_outcome_snapshot':len(results)==data.count(b'[AUDIOPCM] TX_OUTCOME ')==1,
            'wake_accounting':False,'public_outcome_accounting':False}
    receive=None
    if b'[AUDIOPCM] RX_WAKE ' in data:
        from secure_pcm_evidence import _row
        receive=_row(data,'RX_WAKE','signals irq','PCM')
        native=_row(data,'RX_NATIVE','queued irq','PCM')
        checks['receive_notification_accounting']=bool(receive and native and receive['irq']==native['irq']==0 and
            0<=receive['signals']==native['queued']<2**32)
    source_tag=b'[AUDIOPCM] SOURCE_OVERDUE_WAKE '
    source_hints=0
    source_record={}
    if source_tag in data or overdue_source_version:
        hints=[]
        for version,field in ((1,'signals'),(2,'requests')):
            pattern=re.escape(source_tag)+f'version={version} {field}='.encode()+rb'(\d{1,10}) scope=boot-level-host-hint irq=0\r?\n'
            hints.extend((version,field,int(value)) for value in re.findall(pattern,data))
        valid=len(hints)==data.count(source_tag)==1 and hints[0][2]<2**32
        if valid and overdue_source_version is not None:valid=hints[0][0]==overdue_source_version
        if valid:
            version,field,count=hints[0]
            source_record['overdue_source_'+field]=count
            if version==1:source_hints=count
            else:valid=len(wakes)==1 and count<=wakes[0]['rearms']
        checks['overdue_source_notification_accounting']=valid
    if len(wakes)==1 and ledger['pass']:
        w=wakes[0];s=ledger['ledgers'][0]
        checks['wake_accounting']=(w['signals']==s['returned']+s['expired']+s['security']+w.get('submit_signals',0)+w.get('deadline_signals',0)+w.get('control_signals',0)+(receive['signals'] if receive else 0)+source_hints and
            0<w['wakes']<=w['signals']+w['rearms'] and w['errors']==w['context_errors']==0 and
            w['posted']>=w['executed']>0)
    if len(results)==len(ends)==1:
        r=results[0];submitted,sent,errors=map(int,ends[0])
        checks['public_outcome_accounting']=sum(r.values())==submitted and r['completed']==sent and submitted-sent==errors
    delays=[]
    if b'submit_signals=' in data or b'[AUDIOPCM] TX_PUBLIC_DELAY ' in data:
        fields='samples invalid sum_us max_us'.split()
        pattern=rb'\[AUDIOPCM\] TX_PUBLIC_DELAY '+b' '.join(n.encode()+rb'=(\d+)' for n in fields)+rb' scope=local-tcxo irq=0\r?\n'
        delays=[dict(zip(fields,map(int,row))) for row in re.findall(pattern,data)]
        checks['submission_wake_accounting']=(len(wakes)==len(ends)==1 and 'submit_signals' in wakes[0] and
                                              wakes[0]['submit_signals']==int(ends[0][0]))
        checks['public_dispatch_timing']=False
        if len(delays)==data.count(b'[AUDIOPCM] TX_PUBLIC_DELAY ')==1 and len(ends)==1 and ledger['pass']:
            d=delays[0];n=d['samples']
            checks['public_dispatch_timing']=(d['invalid']==0 and 0<ledger['ledgers'][0]['submitted']<=n<=int(ends[0][0]) and
                                              d['max_us']<=d['sum_us']<=n*d['max_us'])
            d['mean_us']=d['sum_us']/n if n else None
    result={'pass':all(checks.values()),'checks':checks,'wakes':wakes,'outcomes':results,
            'scope':'completion notification and resource-outcome accounting only; unconfirmed is NOT successful TX'}
    if delays:result['public_delays']=delays
    if receive is not None:result['receive_notification']=receive
    result.update(source_record)
    return result


def rx_notification_checks(data):
    """New-image RX publication signal ledger, not delivery or timing proof."""
    from secure_pcm_evidence import _row
    receive=_row(data,'RX_WAKE','signals irq','PCM');native=_row(data,'RX_NATIVE','queued used irq','PCM')
    ledger=tx_notification_checks(data)
    passed=bool(receive and native and receive['irq']==native['irq']==native['used']==0 and
        0<=receive['signals']==native['queued']<2**32 and ledger['pass'])
    return dict(scope='RX publication/event and combined signal accounting only, not successful application frames or timing bound',
        observation_pass=passed,record=receive,native=native,combined_notification=ledger,
        exercised=bool(passed and receive['signals']>0),full_acceptance=False)


def deadline_observation(data,source_timer_version=0):
    """Retained timer leases and retired arms, not source-rate acceptance."""
    if type(source_timer_version) is not int or source_timer_version not in (0,1,2,3):
        raise ValueError('typed source timer version0/1/2/3 required')
    fields='arms fired cancelled stale errors early allocated active armed generation late_max_us'.split()
    pattern=rb'\[AUDIOPCM\] DEADLINE '+b' '.join(n.encode()+rb'=(\d+)' for n in fields)+rb' irq=0\r?\n'
    rows=[dict(zip(fields,map(int,m))) for m in re.findall(pattern,data)]
    wakes=re.findall(rb'\[AUDIOPCM\] TX_WAKE [^\r\n]* deadline_signals=(\d+)(?: control_signals=\d+)? irq=0\r?\n',data)
    checks={'one_task_snapshot':len(rows)==data.count(b'[AUDIOPCM] DEADLINE ')==1,
            'retired_arm_accounting':False,'wake_accounting':False}
    if len(rows)==1:
        r=rows[0]
        checks['retired_arm_accounting']=(r['allocated']==1 and r['active']==r['armed']==r['errors']==0 and
            r['generation']>0 and r['arms']==r['fired']+r['cancelled']>0 and r['early']<=r['fired'])
        checks['wake_accounting']=len(wakes)==1 and int(wakes[0])==r['fired']>0
    result={'checks':checks,'rows':rows,
            'scope':'retained single timer lease and arm retirement only; not RF, PCM rate, latency or recovery acceptance'}
    tag=b'[AUDIOPCM] DEADLINE_SOURCE '
    if source_timer_version:
        source_fields=fields+(['repeat_skipped'] if source_timer_version>=2 else [])
        if source_timer_version==3:source_fields+=['cadence_arms']
        source_pattern=(rb'\[AUDIOPCM\] DEADLINE_SOURCE version='+str(source_timer_version).encode()+b' '+
            b' '.join(n.encode()+rb'=(\d+)' for n in source_fields)+rb' irq=0\r?\n')
        source_rows=[dict(zip(source_fields,map(int,m))) for m in re.findall(source_pattern,data)]
        checks['one_source_timer_snapshot']=len(source_rows)==data.count(tag)==1
        checks['source_timer_retired']=False
        checks['wake_accounting']=False
        if len(rows)==len(source_rows)==1:
            s=source_rows[0]
            checks['source_timer_retired']=(s['allocated']==1 and s['active']==s['armed']==s['errors']==0 and
                s['generation']==r['generation'] and s['arms']==s['fired']+s['cancelled'] and 0<s['fired'] and s['early']<=s['fired'])
            checks['wake_accounting']=len(wakes)==1 and int(wakes[0])==r['fired']+s['fired']
        if source_timer_version>=2:
            checks['source_repeat_counter_valid']=len(source_rows)==1 and 0<=source_rows[0]['repeat_skipped']<=0xffffffff
        if source_timer_version==3:
            checks['source_cadence_arm_subset']=len(source_rows)==1 and 0<=source_rows[0]['cadence_arms']<=source_rows[0]['arms']<2**32
        result.update(source_rows=source_rows,scope='two retained timer1 leases and separate arm retirement; no source-rate, RF or latency acceptance')
    elif tag in data:
        checks['undeclared_source_timer']=False
    return {'pass':all(checks.values()),**result}


def cadence_observation(data,period_us=10000):
    dimensions(period_us)
    """Local source/native RX accounting, never a PCM/RF or timing acceptance gate."""
    def rows(label, names, suffix=rb' irq=0\r?\n'):
        pattern=rb'\[AUDIOPCM\] '+label.encode()+b' '+b' '.join(n.encode()+rb'=(\d+)' for n in names)+suffix
        return [dict(zip(names,map(int,m))) for m in re.findall(pattern,data)]
    sources=rows('SOURCE_TIMING','polls attempts skip_events records gap_max_us phase_sum_us phase_max_us'.split(),rb' scope=local-tcxo irq=0\r?\n')
    skips=rows('SOURCE_SKIP','sample index missed elapsed_us gap_us'.split())
    native=rows('RX_NATIVE','descriptors errors valid queued delivered released overflow invalid stale used high missing_done masked error_or first_error last_status'.split())
    ends=re.findall(rb'\[AUDIOPCM\] END node=\d+ fault=-?\d+ submitted=(\d+) skipped=(\d+) rejected=(\d+) received=(\d+) ',data)
    checks={'one_source_snapshot':len(sources)==data.count(b'[AUDIOPCM] SOURCE_TIMING ')==1,
            'one_native_snapshot':len(native)==data.count(b'[AUDIOPCM] RX_NATIVE ')==1,
            'source_accounting':False,'bounded_skip_records':False,'native_accounting':False}
    if len(sources)==len(ends)==1:
        s=sources[0];submitted,missed,rejected,received=map(int,ends[0]);n=s['attempts']
        checks['source_accounting']=(0<n==submitted+rejected<=s['polls']<=0xffffffff and
            n+missed<=0xffffffff and
            s['skip_events']<=missed and s['phase_max_us']<period_us and
            s['phase_max_us']<=s['phase_sum_us']<=n*s['phase_max_us'])
        total=sum(x['missed'] for x in skips)
        checks['bounded_skip_records']=(len(skips)==data.count(b'[AUDIOPCM] SOURCE_SKIP ')==s['records']==min(8,s['skip_events']) and
            (total==missed if s['skip_events']<=8 else total<=missed) and
            all(x['sample']==i and x['missed']>0 and x['elapsed_us']//period_us==x['index'] and
                # The source advances next to index+1 on every attempt,
                # including rejected submissions. Hence attempts+skipped is
                # the final exclusive index bound. Do not restrict truthful
                # long-run failures to a historical ten-second fixture.
                x['missed']<=x['index']<n+missed and
                0<=x['elapsed_us']<1<<64 and
                x['gap_us']<=min(s['gap_max_us'],x['elapsed_us']) and
                (not i or skips[i-1]['index']<x['index']) for i,x in enumerate(skips)))
    if len(native)==len(ends)==1:
        r=native[0];received=int(ends[0][3]);errors=r['errors']
        checks['native_accounting']=(errors+r['valid']<=r['descriptors'] and
            max(r['missing_done'],r['masked'])<=errors<=r['missing_done']+r['masked'] and
            received<=r['delivered']<=r['queued']<=r['released'] and
            r['queued']==r['delivered']+r['stale']+r['used'] and r['used']<=r['high']<=12 and
            r['error_or']<=65535 and r['first_error']<=65535 and r['last_status']<=65535 and
            (r['error_or']&r['first_error'])==r['first_error'] and
            (errors>0 or r['error_or']==r['first_error']==0))
    return {'pass':all(checks.values()),'checks':checks,'sources':sources,'skips':skips,'native':native,
            'scope':'local source polling and global native counters only; no RF loss cause, successful TX or calibrated E2E claim'}


def rx_phase_observation(data):
    """Bounded scheduler-to-parent phase samples; never use bad RX timestamps."""
    def parse(label,fields):
        pattern=rb'\[AUDIOPCM\] '+label.encode()+b' '+b' '.join(n.encode()+rb'=(-?\d+)' for n in fields)+rb' irq=0\r?\n'
        return [dict(zip(fields,map(int,m))) for m in re.findall(pattern,data)]
    headers=parse('RX_PHASE','result generation group_ticks event_step descriptors errors bit0 missing_done samples saturated first last first_event last_event'.split())
    rows=parse('RX_PHASE_ROW','i n event scheduled status local fine remote remote_fine window ref age_us rx rx_fine'.split())
    native=re.findall(rb'\[AUDIOPCM\] RX_NATIVE descriptors=(\d+) errors=(\d+) ',data)
    checks={'one_boot':data.count(b'[AUDIOCTRL] BOOT')==1,'one_header':len(headers)==data.count(b'[AUDIOPCM] RX_PHASE ')==1,
            'row_count':len(rows)==data.count(b'[AUDIOPCM] RX_PHASE_ROW '),
            'bounded_sampling':False,'descriptor_accounting':False,'valid_metadata':False,'sample_errors':False}
    if len(headers)==1:
        h=headers[0];n=h['descriptors']
        # Avoid allocation proportional to a corrupt/long-run descriptor count.
        expected=list(range(1,min(n,4)+1))+[i*32 for i in range(1,13) if i*32<=n]
        checks['bounded_sampling']=(0<n<=0xffffffff and h['samples']==len(rows)==len(expected) and
            [r['i'] for r in rows]==list(range(len(rows))) and [r['n'] for r in rows]==expected)
        checks['descriptor_accounting']=(all(0<=v<=0xffffffff for v in h.values()) and h['result']==0 and
            h['generation']>0 and 0<h['group_ticks']<=65535 and 0<h['event_step']<=255 and h['saturated']==0 and
            0<=h['bit0']<=h['errors']<=n and 0<=h['missing_done']<=h['errors'] and
            (h['first']==h['last']==h['first_event']==h['last_event']==0 if not h['errors'] else
             1<=h['first']<=h['last']<=n and 0<=h['first_event']<=65535 and 0<=h['last_event']<=65535) and
            len(native)==1 and tuple(map(int,native[0]))==(n,h['errors']))
        checks['valid_metadata']=bool(rows) and all(
            0<=r['event']==r['scheduled']<=65535 and 0<=r['status']<=65535 and
            all(0<=r[k]<2**30 for k in ('local','remote','rx')) and
            0<=r['fine']<125 and 0<=r['remote_fine']<125 and 0<=r['window']<=65535 and
            0<r['ref']<=0xffffffff and 0<=r['age_us']<=100000 and 0<=r['rx_fine']<=1023
            for r in rows)
        bad=[r for r in rows if not r['status']&0x8000 or r['status']&0x3b3f]
        checks['sample_errors']=(len(bad)<=h['errors'] and
            sum(bool(r['status']&1) for r in rows)<=h['bit0'] and
            sum(not bool(r['status']&0x8000) for r in rows)<=h['missing_done'] and
            all(h['first']<=r['n']<=h['last'] for r in bad))
    # Keep the initial acquisition jump separate: ordinal4 is the first
    # reference candidate, never promote this projection to E2E clock quality.
    baseline=next((r for r in rows if r['n']==4),None)
    for r in rows:
        r['rx_timestamp_valid']=bool(r['status']&0x8000 and not r['status']&0x3b3f and r['rx_fine']<=125)
        if baseline and r['n']>=4 and checks['valid_metadata'] and checks['descriptor_accounting']:
            events=(r['scheduled']-baseline['scheduled'])&0xffff
            ticks=(r['remote']-baseline['remote'])&((1<<30)-1)
            if ticks>=1<<29:ticks-=1<<30
            r['relative_parent_phase_us']=ticks*125+r['remote_fine']-baseline['remote_fine']-(events//headers[0]['event_step'])*headers[0]['group_ticks']*125 if events<32768 and events%headers[0]['event_step']==0 else None
    return {'pass':all(checks.values()),'checks':checks,'headers':headers,'rows':rows,
            'scope':'one-boot native descriptor and scheduled parent projection (WS63 125us group ticks); raw bad RX timestamps are untrusted; NOT PCM, root cause, E2E or drift-recovery acceptance'}


def rx_error_observation(data):
    """First four native error snapshots; metadata integrity, never RF cause."""
    def parse(label,fields):
        pattern=rb'\[AUDIOPCM\] '+label.encode()+b' '+b' '.join(n.encode()+rb'=(-?\d+)' for n in fields)+rb' irq=0\r?\n'
        return [dict(zip(fields,map(int,m))) for m in re.findall(pattern,data)]
    headers=parse('RX_ERROR','result generation seen samples omitted'.split())
    rows=parse('RX_ERROR_ROW','i n event scheduled status local fine remote remote_fine window ref age_us rx rx_fine'.split())
    phase=rx_phase_observation(data)
    checks={'one_task_header':len(headers)==data.count(b'[AUDIOPCM] RX_ERROR ')==1,
            'complete_rows':len(rows)==data.count(b'[AUDIOPCM] RX_ERROR_ROW '),
            'phase_evidence':phase['pass'],'accounting':False,'error_rows':False}
    if len(headers)==1 and len(phase['headers'])==1:
        h=headers[0];p=phase['headers'][0]
        checks['accounting']=(h['result']==0 and h['generation']==p['generation']>0 and
            h['seen']==p['errors'] and h['samples']==min(4,h['seen'])==len(rows) and
            h['omitted']==h['seen']-h['samples'] and [r['i'] for r in rows]==list(range(len(rows))))
        checks['error_rows']=all(
            1<=r['n']<=p['descriptors'] and 0<=r['event']<=65535 and 0<=r['scheduled']<=65535 and
            0<=r['status']<=65535 and (not r['status']&0x8000 or r['status']&0x3b3f) and
            all(0<=r[k]<2**30 for k in ('local','remote','rx')) and
            0<=r['fine']<125 and 0<=r['remote_fine']<125 and 0<=r['window']<=65535 and
            0<r['ref']<=0xffffffff and 0<=r['age_us']<=0xffffffff and 0<=r['rx_fine']<=1023
            for r in rows) and all(a['n']<b['n'] for a,b in zip(rows,rows[1:]))
        if rows:
            checks['error_rows'] &= ((rows[0]['n'],rows[0]['event'])==(p['first'],p['first_event']) and
                all(p['first']<=r['n']<=p['last'] for r in rows) and
                (h['seen']>4 or (rows[-1]['n'],rows[-1]['event'])==(p['last'],p['last_event'])))
    for r in rows:
        r['rx_timestamp_valid']=False
        r['scheduled_event_matches']=r['event']==r['scheduled']
    return {'pass':all(checks.values()),'checks':checks,'headers':headers,'rows':rows,
            'scope':'bounded native error metadata only; raw RX timestamps untrusted; NOT root cause, PCM delivery or E2E'}


def start_fault_observation(data,role):
    """Integrity of first rejected pre-native START snapshots, not a run pass."""
    names='result generation stage error role valid scheduled step event local fine previous_event previous_local previous_fine expected track_event track_tick track_fine'.split()
    pattern=rb'\[AUDIOPCM\] START_FAULT '+b' '.join(k.encode()+rb'=(-?\d+)' for k in names)+rb' irq=0\r?\n'
    rows=[dict(zip(names,map(int,r))) for r in re.findall(pattern,data)]
    headers=re.findall(rb'\[AUDIOPCM\] RX_PHASE result=0 generation=(\d+) group_ticks=(\d+) event_step=(\d+) [^\r\n]* irq=0\r?\n',data)
    groups={int(g):(int(t),int(s)) for g,t,s in headers}
    labels=('none','event_map','owner','sync_watch','track_apply','event_step',
            'coarse_phase','map_install','counter_begin','input')
    checks={'single_boot':data.count(b'[AUDIOPCM] BOOT ')==1,
        'task_records':bool(rows) and len(rows)==data.count(b'[AUDIOPCM] START_FAULT '),
        'matching_phase_generations':len(headers)==len(groups)==len(rows)==data.count(b'[AUDIOPCM] RX_PHASE ') and
            set(groups)=={r['generation'] for r in rows},'field_bounds':True,'rejection_consistent':True}
    for r in rows:
        stage=r['stage'];group,step=groups.get(r['generation'],(0,0))
        valid=(r['result']==0 and r['generation']>0 and 0<=stage<len(labels) and
            all(0<=r[k]<2**30 for k in ('local','expected','previous_local','track_tick')) and
            all(0<=r[k]<65536 for k in ('event','fine','previous_event','previous_fine','track_event','track_fine')) and
            all(r[k] in (0,1) for k in ('role','valid','scheduled')) and 0<=r['step']<=255)
        checks['field_bounds'] &= valid
        if not valid:continue
        if stage==0:
            checks['rejection_consistent'] &= all(r[k]==0 for k in names[2:])
        else:
            checks['rejection_consistent'] &= r['error']<0 and r['role']==role and (r['valid']==1 and r['step']==step>0 if stage!=9 else not r['valid'] or r['step']==0)
            if stage in (4,5,6):checks['rejection_consistent'] &= r['error']==-7
            if stage in (7,9):checks['rejection_consistent'] &= r['error']==-11
            if stage==2:checks['rejection_consistent'] &= r['error']==-3
            if stage not in (4,6):checks['rejection_consistent'] &= r['expected']==0
            if stage in (4,5,6) and r['step']:
                gap=(r['event']-r['track_event' if stage==4 else 'previous_event'])&65535
                if stage==4:
                    expected=(r['track_tick']+(gap//r['step'])*group)&((1<<30)-1)
                    checks['rejection_consistent'] &= gap<32768 and r['expected']==expected and (gap%r['step']!=0 or r['local']!=expected or r['fine']%125!=r['track_fine'])
                elif stage==5:
                    checks['rejection_consistent'] &= r['scheduled']==1 and r['role']==1 and (not gap or gap>=32768 or gap%r['step']!=0)
                else:
                    expected=(r['previous_local']+(gap//r['step'])*group)&((1<<30)-1)
                    delta=(r['local']-expected)&((1<<30)-1)
                    checks['rejection_consistent'] &= r['scheduled']==1 and r['role']==1 and 0<gap<32768 and gap%r['step']==0 and r['expected']==expected and 8<delta<(1<<30)-8
        r['stage_name']=labels[stage]
    return {'scope':'first rejected owned pre-native START per reported generation; not all failure paths, RF cause, calibrated time or PCM acceptance',
            'pass':all(checks.values()),'checks':checks,'rows':rows,'full_acceptance':False}


def rx_tracking_observation(data,role):
    """Native accepted/applied/cancelled requests, never PCM or recovery proof."""
    names='result generation seen requested applied cancelled busy invalid pending fault last_us max_us'.split()
    pattern=rb'\[AUDIOPCM\] RX_TRACK '+b' '.join(k.encode()+rb'=(-?\d+)' for k in names)+rb' irq=0\r?\n'
    rows=[dict(zip(names,map(int,r))) for r in re.findall(pattern,data)]
    phase=rx_phase_observation(data)
    checks={'phase_evidence':phase['pass'],'one_task_record':len(rows)==data.count(b'[AUDIOPCM] RX_TRACK ')==1,
            'request_accounting':False,'role_and_sample_bounds':False}
    if len(rows)==1 and len(phase['headers'])==1:
        r=rows[0];h=phase['headers'][0]
        checks['request_accounting']=(r['result']==r['fault']==r['invalid']==r['pending']==0 and
            r['generation']==h['generation'] and r['requested']==r['applied']+r['cancelled'] and
            all(0<=r[k]<=h['descriptors'] for k in ('seen','requested','applied','cancelled','busy')) and
            r['requested']<=r['seen'] and abs(r['last_us'])<=r['max_us']<=32)
        checks['role_and_sample_bounds']=(role in (0,1) and
            (r['seen']>0 if role==1 else all(r[k]==0 for k in names[2:])))
    return {'pass':all(checks.values()),'checks':checks,'rows':rows,
            'correction_exercised':bool(len(rows)==1 and rows[0]['applied']>0),
            'scope':'native T future-instant request/apply/retire accounting only; NOT PCM, E2E, loss recovery or whole scheduler safety'}


def fault_pool_checks(data):
    """Only owned-pool cleanup observations; not recovery, heap or PCM acceptance."""
    names='sample elapsed_ms tx_used rx_used credits rx_cancelled native_rx txpd buffers queued inflight completed'.split()
    pattern=rb'\[AUDIOPCM\] FAULT_POOLS '+b' '.join(n.encode()+rb'=(\d+)' for n in names)+rb' irq=0\r?\n'
    rows=[dict(zip(names,map(int,m))) for m in re.findall(pattern,data)]
    checks={'three_task_snapshots':len(rows)==data.count(b'[AUDIOPCM] FAULT_POOLS ')==3,
            'ordered_observations':False,'rx_cancellation_exercised':False,'final_owned_pools_clear':False,
            'survivor_did_not_reboot':data.count(b'[AUDIOCTRL] BOOT')==1,
            'no_stack_exception':b'SP error!' not in data and b'APP|exception:' not in data,
            'fault_and_disconnect':b'HOST_STACK_PHASE phase=7 ' in data and b'HOST_STACK_PHASE phase=8 ' in data}
    if len(rows)==3:
        checks['ordered_observations']=([r['sample'] for r in rows]==[0,1,2] and rows[0]['elapsed_ms']==0 and
            2000<=rows[1]['elapsed_ms']<rows[2]['elapsed_ms'] and rows[2]['elapsed_ms']>=5000)
        checks['rx_cancellation_exercised']=0<rows[0]['rx_cancelled']<=rows[1]['rx_cancelled']==rows[2]['rx_cancelled']
        fields='tx_used rx_used native_rx txpd buffers queued inflight completed'.split()
        checks['final_owned_pools_clear']=all(r['credits']==2 and all(r[n]==0 for n in fields) for r in rows[1:])
    return {'pass':all(checks.values()),'checks':checks,'snapshots':rows,
        'scope':'Owned pools at recorded elapsed times only; no 2s stop bound, global heap, auto recovery or PCM acceptance'}


def fault_deadline_checks(data):
    """Three same-session post-fault timer snapshots, not recovery acceptance."""
    fields=('sample elapsed_ms arms fired cancelled stale errors early allocated active armed '
            'generation late_max_us deadline_signals').split()
    pattern=rb'\[AUDIOPCM\] FAULT_DEADLINE '+b' '.join(n.encode()+rb'=(\d+)' for n in fields)+rb' irq=0\r?\n'
    matches=list(re.finditer(pattern,data))
    rows=[dict(zip(fields,map(int,m.groups()))) for m in matches]
    pools=fault_pool_checks(data)
    checks={k:pools['checks'][k] for k in ('survivor_did_not_reboot','no_stack_exception','fault_and_disconnect')}
    checks.update(three_task_snapshots=len(rows)==data.count(b'[AUDIOPCM] FAULT_DEADLINE ')==3,
                  paired_pool_times=False,retired_arms=False,stable_after_fault=False,session_fault_before_snapshots=False)
    if len(rows)==3:
        checks['paired_pool_times']=(pools['checks']['three_task_snapshots'] and pools['checks']['ordered_observations'] and
            [(r['sample'],r['elapsed_ms']) for r in rows]==[(r['sample'],r['elapsed_ms']) for r in pools['snapshots']])
        checks['retired_arms']=all(r['allocated']==1 and r['active']==r['armed']==r['errors']==0 and
            r['generation']>0 and r['arms']==r['fired']+r['cancelled'] and
            r['deadline_signals']==r['fired']>0 and r['early']<=r['fired'] for r in rows)
        checks['stable_after_fault']=all(all(r[k]==rows[0][k] for k in fields[2:]) for r in rows[1:])
        start=list(re.finditer(rb'\[AUDIOPCM\] EVENT type=0 op=3 result=0 state=4 sync=\d+ generation=(\d+) irq=0\r?\n',data))
        fault=list(re.finditer(rb'\[AUDIOPCM\] EVENT type=3 op=\d+ result=-\d+ state=7 sync=\d+ generation=(\d+) irq=0\r?\n',data))
        checks['session_fault_before_snapshots']=(len(start)==len(fault)==1 and
            int(start[0][1])==int(fault[0][1])==rows[0]['generation'] and
            start[0].start()<fault[0].start()<matches[0].start())
    return {'pass':all(checks.values()),'checks':checks,'snapshots':rows,
            'scope':'Owned timer arms and deadline notifications at three fault samples; no global IRQ bound, RX cancellation or automatic PCM recovery acceptance'}


def deferred_trace_checks(data,period_us=10000):
    size=dimensions(period_us)
    """Callback capture time, not deferred UART emission time. Local clock only."""
    def rows(pattern):return list(re.finditer(pattern+rb'\r?\n',data))
    trace=rows(rb'\[AUDIOPCM\] TRACE generation=(\d+) origin_us=(\d+) end_us=(\d+) samples=(\d+) sync_count=(\d+) sync_records=(\d+) scope=local-callback-capture irq=0')
    samples=rows(rb'\[AUDIOPCM\] SAMPLE seq=(\d+) frame=(\d+) bytes='+str(size).encode()+rb' crc=([0-9a-f]{8}) quality=0 capture_us=(\d+) generation=(\d+) irq=0')
    sync=rows(rb'\[AUDIOPCM\] SYNC_CAPTURE sample=(\d+) type=2 op=3 result=0 state=4 sync=([0-3]) generation=(\d+) capture_us=(\d+) irq=0')
    stack=rows(rb'\[AUDIOPCM\] HOST_STACK_PHASE phase=6 point=1 tid=15 size=8192 peak=(\d+) current=(\d+) overflow=0 capture_us=(\d+) sample=(\d+) deferred=1 irq=0')
    headers=rows(rb'\[AUDIOPCM\] HOST_STACK_CAPTURE samples=(\d+) records=(\d+) saturated=0 irq=0')
    releases=rows(rb'\[AUDIOPCM\] EVENT type=0 op=5 result=0 state=0 sync=0 generation=3 irq=0')
    end=data.find(b'[AUDIOPCM] END ')
    checks={'advertised':data.count(b'deferred_trace=1')==1,'no_trace_fault':b'[AUDIOPCM] TRACE_FAULT ' not in data,
            'header':len(trace)==data.count(b'[AUDIOPCM] TRACE ')==1,
            'samples':len(samples)==data.count(b'[AUDIOPCM] SAMPLE ')==4,
            'sync_rows':len(sync)==data.count(b'[AUDIOPCM] SYNC_CAPTURE '),
            'stack_header':len(headers)==data.count(b'[AUDIOPCM] HOST_STACK_CAPTURE ')==1,
            # Other protocol records may declare deferred completion too. Only
            # stack records are stack samples; malformed/extra stack rows must
            # still fail rather than being hidden by the strict row parser.
            'stack_capture_rows':len(stack)==len(re.findall(rb'\[AUDIOPCM\] HOST_STACK_PHASE[^\r\n]*\bdeferred=1\b',data))==data.count(b'HOST_STACK_PHASE phase=6 point=1 '),
            'capture_bounds':False,'bounded_records':False,'emission_order':False}
    if len(trace)==1 and len(headers)==1:
        gen,origin,stop,count,total,records=map(int,trace[0].groups())
        stack_total,stack_records=map(int,headers[0].groups())
        bounded=lambda n:list(range(min(n,7)))+([n-1] if n>=8 else [])
        checks['capture_bounds']=(gen==1 and 0<origin<stop<2**64 and count==4 and
            all(int(r[5])==gen and origin<=int(r[4])<=stop for r in samples) and
            all(int(r[3])==gen and origin<=int(r[4])<=stop for r in sync) and
            all(origin<=int(r[3])<=stop and 0<int(r[1])<=7168 and int(r[2])<=int(r[1]) for r in stack) and
            all(int(a[4])<=int(b[4]) for a,b in zip(samples,samples[1:])) and
            all(int(a[4])<=int(b[4]) for a,b in zip(sync,sync[1:])) and
            all(int(a[3])<int(b[3]) for a,b in zip(stack,stack[1:])))
        checks['bounded_records']=(0<total<2**32 and records==len(sync)==min(total,8) and
            [int(r[1]) for r in sync]==bounded(total) and 0<stack_total<2**32 and
            stack_records==len(stack)==min(stack_total,8) and [int(r[4]) for r in stack]==bounded(stack_total))
        checks['emission_order']=(len(releases)==1 and releases[0].start()<trace[0].start()<end and
            all(trace[0].start()<r.start()<end for r in samples+sync) and
            all(end<r.start() for r in stack) and end<headers[0].start() and
            not re.search(rb'\[AUDIOPCM\] EVENT type=2 ',data))
    return {'pass':all(checks.values()),'checks':checks,
            'trace':[dict(zip(('generation','origin_us','end_us','samples','sync_count','sync_records'),map(int,r.groups()))) for r in trace],
            'scope':'bounded snapshots captured in callbacks/live stack checks; emission after release, local clock only; not E2E or PCM success'}


def rx_ownership_checks(data, streams=1):
    """One channel, 320B unfragmented streams; cancellations are not successful RX."""
    specs={
      'RX_NATIVE':'descriptors errors valid queued delivered released overflow invalid stale used high missing_done masked error_or first_error last_status',
      'RX_SERVICE':'seen foreign prestart stopped faulted stale invalid pushed push_failed',
      'RX_PERIODIC':'fragments accepted delivered duplicates stale invalid expired overflow cancelled used',
      'RX_PUBLIC':'ingress accepted delivered consumed reject_state reject_stale reject_invalid reject_late reject_duplicate reject_full cancel_before cancel_after expire_before expire_after used',
      'SOURCE_STOP':'gates',
      'TX_REJECT':'credit full state busy expired'}
    radio=b'[AUDIOPCM] RX_RADIO_DELIVERY ' in data
    if radio:
        specs['RX_RADIO_DELIVERY']='generation dropped resyncs lost'
    if streams>1 or radio:
        specs['RX_PERIODIC_TOTAL']='epochs active accepted delivered duplicates stale invalid expired overflow cancelled high used'
    parsed={};positions={};checks={'advertised':data.count(b'rx_ledger=1')==1,'streams':streams in (1,2)}
    for label,fields in specs.items():
        keys=fields.split();pattern=rb'\[AUDIOPCM\] '+label.encode()+b' '+b' '.join(k.encode()+rb'=(\d+)' for k in keys)+rb' irq=0\r?\n'
        rows=list(re.finditer(pattern,data));checks[label.lower()]=len(rows)==data.count(b'[AUDIOPCM] '+label.encode()+b' ')==1
        if len(rows)==1:parsed[label]=dict(zip(keys,map(int,rows[0].groups())));positions[label]=rows[0].start()
    for k in ('native_service','service_partition','periodic_delivery','public_admission','callback_retirement','consume_retirement','quiescent','source_stopped','ordering'):checks[k]=False
    if len(parsed)==len(specs):
        n,s,p,u,g,t=(parsed[k] for k in ('RX_NATIVE','RX_SERVICE','RX_PERIODIC','RX_PUBLIC','SOURCE_STOP','TX_REJECT'))
        resyncs=dropped=0
        if radio:
            rd=parsed['RX_RADIO_DELIVERY'];resyncs=rd['resyncs'];dropped=rd['dropped']
            checks['radio_delivery_fields']=(rd['generation']>0 and rd['lost'] in (0,1) and
                all(0<=v<2**32 for v in rd.values()))
        if streams>1 or radio:
            total=parsed['RX_PERIODIC_TOTAL']
            checks['retired_epochs']=(total['epochs']==streams+resyncs and total['active']==0 and p['fragments']==1 and
                all(total[k]>=p[k] for k in ('accepted','delivered','duplicates','stale','invalid','expired','overflow','cancelled')) and
                0<total['high']<=12 and positions['RX_PERIODIC']<positions['RX_PERIODIC_TOTAL']<data.find(b'[AUDIOPCM] END '))
            p=dict(total,fragments=1)
        checks['native_service']=n['delivered']==s['seen']
        checks['service_partition']=s['seen']==dropped+sum(s[k] for k in ('foreign','prestart','stopped','faulted','stale','invalid','pushed','push_failed'))
        # This evidence contract is intentionally not a fragmented-session verifier.
        checks['periodic_delivery']=(p['fragments']==1 and p['accepted']==s['pushed']==p['delivered']==u['ingress'] and
            not any(p[k] for k in ('duplicates','stale','invalid','expired','overflow','cancelled')))
        checks['public_admission']=u['ingress']==u['accepted']+sum(u[k] for k in u if k.startswith('reject_'))
        checks['callback_retirement']=u['accepted']==u['delivered']+u['cancel_before']+u['expire_before']
        checks['consume_retirement']=u['delivered']==u['consumed']+u['cancel_after']+u['expire_after']
        checks['quiescent']=n['used']==p['used']==u['used']==0 and not any(s[k] for k in ('foreign','faulted','stale','invalid','push_failed'))
        checks['source_stopped']=g['gates']<=streams and t['state']==0
        retired=data.find(b'SERVICE_CHANNEL_RETIRED ');end=data.find(b'[AUDIOPCM] END ');close=data.find(b'PCM_CONFIG_CLOSE ')
        checks['ordering']=(0<=retired<positions['RX_NATIVE']<positions['RX_SERVICE']<positions['RX_PERIODIC']<end<positions['RX_PUBLIC']<positions['SOURCE_STOP']<close)
    return {'pass':all(checks.values()),'checks':checks,'rows':parsed,
      'scope':f'{streams} stream(s) in one channel, 320B/one PDU: lifetime retirement accounted, cancellation/rejection is NOT successful receive/consume; no TX or recovery acceptance'}


def pcm_session_checks(data, node, role, service, properties, diagnostic_build=False,period_us=10000):
    size=dimensions(period_us);sample_count=size//2
    def rows(pattern): return list(re.finditer(pattern+rb'\r?\n', data))
    bind,ready,retired,closed=native_channel_rows(data)
    deferred_release,contract_valid,contract_at=release_response_contract(data)
    calls=rows(rb'SERVICE_REMOTE_CALL opcode=(\d+) handle=(\d+) value=([0-9a-f]+) irq=0')
    replies=rows(rb'SERVICE_REMOTE_REPLY opcode=(\d+) handle=(\d+) value=([0-9a-f]+) irq=0')
    local=rows(rb'SERVICE_LOCAL opcode=(\d+) error=0 request=([0-9a-f]+) response=([0-9a-f]+) irq=0')
    served=rows(rb'PCM_CONFIG_SERVE handle=(\d+) error=0 ap1=\d+ ap2=\d+ request=([0-9a-f]+) response=([0-9a-f]+) irq=0')
    media=rows(rb'SERVICE_MEDIA_REQUEST handle=(\d+) epoch=(\d+) error=0 value=([0-9a-f]+) irq=0')
    responses=rows(rb'SERVICE_MEDIA_REPLY epoch=(\d+) error=0 value=([0-9a-f]+) irq=0')
    events=rows(rb'\[AUDIOPCM\] EVENT type=(\d+) op=(\d+) result=(-?\d+) state=(\d+) sync=(\d+) generation=(\d+) irq=0')
    deferred=b'deferred_trace=1' in data
    sample_suffix=rb' capture_us=(\d+) generation=(\d+)' if deferred else b''
    samples=rows(rb'\[AUDIOPCM\] SAMPLE seq=(\d+) frame=(\d+) bytes='+str(size).encode()+rb' crc=([0-9a-f]{8}) quality=0'+sample_suffix+rb' irq=0')
    ends=rows(rb'\[AUDIOPCM\] END node=(\d+) fault=(-?\d+) submitted=(\d+) skipped=(\d+) rejected=(\d+) received=(\d+) bad=(\d+) duplicate=(\d+) sent=(\d+) tx_error=(\d+) consumed=(\d+) zero=(\d+) irq=(\d+)')
    stats=rows(rb'\[AUDIOPCM\] STATS rx_bytes=(\d+) rx_late=(\d+) rx_duplicate=(\d+) rx_reordered=(\d+) rx_overflow=(\d+) tx_used=(\d+) rx_used=(\d+) credits=(\d+) tx_high=(\d+) rx_high=(\d+) verified=(\d+) unverified=(\d+) local_max_us=(\d+)')
    stack=rows(rb'\[AUDIOPCM\] HOST_STACK tid=15 size=8192 peak=(\d+) current=(\d+) overflow=0 irq=0')
    checks={}
    for label,found,prefix in [('bind',bind,b'SERVICE_CHANNEL_BIND '),('ready',ready,b'SERVICE_CHANNEL_READY '),
            ('retired',retired,b'SERVICE_CHANNEL_RETIRED '),('close',closed,b'PCM_CONFIG_CLOSE '),
            ('summary',ends,b'[AUDIOPCM] END '),('stats',stats,b'[AUDIOPCM] STATS ')]:
        checks['pcm_'+label]=len(found)==data.count(prefix)==1
    for label,found,prefix in [('calls',calls,b'SERVICE_REMOTE_CALL '),('replies',replies,b'SERVICE_REMOTE_REPLY '),
            ('local',local,b'SERVICE_LOCAL '),('served',served,b'PCM_CONFIG_SERVE '),
            ('media_requests',media,b'SERVICE_MEDIA_REQUEST '),('media_responses',responses,b'SERVICE_MEDIA_REPLY '),
            ('events',events,b'[AUDIOPCM] EVENT '),('samples',samples,b'[AUDIOPCM] SAMPLE ')]:
        checks['pcm_parse_'+label]=len(found)==data.count(prefix)
    checks['pcm_no_diagnostic_substitute']=not diagnostic_build and not any(x in data for x in (b'PCM_PDU_OPEN ',b'PCM_SDU_RESULT ',b'SERVICE_EXERCISE_DONE ',b'PCM_CONFIG_CALL ',b'HCI_FRAGMENT_PROBE'))
    # Set all gates before inspecting partial/failure logs, retaining useful rows.
    for key in ('identity','native_rx','termination','method_wire','method_order','service_wire',
                'public_lifecycle','callback_digests','callback_counts','completion_accounting',
                'tx_success','cleanup','ordering','final_response_order'):
        checks['pcm_'+key]=False
    row={'samples':[], 'scope':'short plaintext public callback experiment; no calibrated E2E or M5 pass'}
    checks['pcm_host_stack']=len(stack)==data.count(b'[AUDIOPCM] HOST_STACK ')==1 and 0<int(stack[0][1])<=7168 and int(stack[0][2])<=int(stack[0][1])
    if len(stack)==1:row['host_stack']={'bytes':8192,'peak':int(stack[0][1]),'current':int(stack[0][2])}
    phase_suffix=rb'(?: capture_us=\d+ sample=\d+ deferred=1)?' if deferred else b''
    phases=rows(rb'\[AUDIOPCM\] HOST_STACK_PHASE phase=(\d+) point=([01]) tid=15 size=8192 peak=(\d+) current=(\d+) overflow=0'+phase_suffix+rb' irq=0')
    if deferred or b'[AUDIOPCM] TRACE ' in data or b'[AUDIOPCM] SYNC_CAPTURE ' in data:
        observed=deferred_trace_checks(data,period_us);row['deferred_trace']=observed
        checks['pcm_deferred_trace']=observed['pass']
    # Historical firmware has only the final record. New boot explicitly opts
    # into phase evidence; missing/malformed phase rows cannot silently pass.
    if b'stack_phases=1' in data or b'[AUDIOPCM] HOST_STACK_PHASE ' in data:
        values=[tuple(map(int,p.groups())) for p in phases]
        complete=[phase for phase,point,_,_ in values if point==1 and phase<6]
        checks['pcm_host_stack_phases']=(data.count(b'stack_phases=1')==1 and
            len(phases)==data.count(b'[AUDIOPCM] HOST_STACK_PHASE ') and
            complete==list(range(6)) and any(v[:2]==(6,1) for v in values) and
            any(v[:2]==(8,0) for v in values) and
            all(phase<=9 and 0<peak<=7168 and current<=peak for phase,_,peak,current in values))
        row['host_stack_phases']=[dict(phase=phase,point=point,peak=peak,current=current)
                                 for phase,point,peak,current in values]
    if ends:
        names='node fault submitted skipped rejected received bad duplicate sent tx_error consumed zero irq'.split()
        row['counts']=dict(zip(names,map(int,ends[0].groups())))
    if stats:
        names='rx_bytes rx_late rx_duplicate rx_reordered rx_overflow tx_used rx_used credits tx_high rx_high verified unverified local_max_us'.split()
        row['stats']=dict(zip(names,map(int,stats[0].groups())))
    if b'rx_ledger=1' in data or b'[AUDIOPCM] RX_PUBLIC ' in data or b'[AUDIOPCM] RX_SERVICE ' in data:
        observed=rx_ownership_checks(data);row['rx_ownership']=observed
        if 'RX_PUBLIC' in observed['rows'] and 'counts' in row and 'stats' in row:
            u=observed['rows']['RX_PUBLIC'];c=row['counts'];st=row['stats']
            observed['checks']['public_summary']=(u['delivered']==c['received'] and u['consumed']==c['consumed'] and u['used']==st['rx_used'])
        else:observed['checks']['public_summary']=False
        observed['pass']=all(observed['checks'].values());checks['pcm_rx_ownership']=observed['pass']
    if len(ready)==1:row.update(wire=ready[0][4].decode(),map=ready[0][5].decode())
    if not all(checks['pcm_'+k] for k in ('bind','ready','retired','close','summary','stats')):return checks,row
    checks['pcm_identity']=int(bind[0][1])==int(ready[0][1])==role and row['counts']['node']==node
    status=int(ready[0][3]);checks['pcm_native_rx']=int(ready[0][2])<256 and status<65536 and bool(status&0x8000) and not status&0x3b3f
    checks['pcm_termination']=tuple(map(int,retired[0].groups()))==((0,0,1) if node==1 else (1,1,0))
    request={1:vectors(3,1,properties.get('peer_media',0),period_us)[0].hex(),2:'02020102',3:'030102',4:'04020102',5:'050201010201'}
    response={op:(bytes((3,1,2,0)) if op==3 else bytes((op,2,1,0,2,0))).hex() for op in request}
    ops=[int(c[1]) for c in calls]
    expected=([1,2]+[3]*ops.count(3)+[4,5]) if node==1 else [3]*ops.count(3)
    def valid_reply(op,wire): return wire==response.get(op) or (op==3 and wire=='0301020c')
    checks['pcm_method_wire']=bool(ops.count(3)) and ops==expected and len(calls)==len(replies) and all(
        int(c[2])==service.get('peer_method') and c[3].decode()==request.get(op) and
        int(r[1])==op and int(r[2])==service.get('peer_method') and valid_reply(op,r[3].decode())
        for c,r,op in zip(calls,replies,ops))
    starts=[r[3].decode() for r in replies if int(r[1])==3]
    checks['pcm_method_wire'] &= bool(starts) and starts==['0301020c']*(len(starts)-1)+['03010200']
    checks['pcm_method_order']=len(calls)==len(replies) and all(c.start()<r.start() for c,r in zip(calls,replies)) and all(
        replies[i].start()<calls[i+1].start() for i in range(len(calls)-1))
    local_request=dict(request);local_request[1]=vectors(3,properties.get('peer_media',0),1,period_us)[0].hex()
    local_ops=[int(c[1]) for c in local]
    local_valid=local_ops==([1,2,4,5] if node==1 else []) and all(
        c[2].decode()==local_request.get(int(c[1])) and c[3].decode()==response.get(int(c[1])) for c in local)
    # Match actual received methods to actual final responses, including rejected
    # START retries. Deferred request/response ordering cannot be inferred from
    # a public success flag or immediate local request acceptance.
    received=[];served_valid=True
    for s in served:
        req=s[2].decode();op=int(req[:2],16)
        served_valid &= int(s[1])==service.get('local_method') and req==local_request.get(op) and s[3].decode()==response.get(op)
        received.append((s.start(),req,s[3].decode()))
    served_valid &= [int(s[2][:2],16) for s in served]==([] if node==1 else [1,2] if deferred_release else [1,2,5])
    if deferred_release:
        served_valid &= contract_valid and contract_at<ready[0].start()
        served_valid &= sum(r[3].startswith(b'05') for r in media)==(node==2)
    served_valid &= len(media)==len(responses) and bool(media)
    for req,rsp in zip(media,responses):
        value=req[3].decode();op=int(value[:2],16)
        served_valid &= int(req[1])==service.get('local_method') and op in ((3,4,5) if deferred_release else (3,4)) and value==request.get(op) and valid_reply(op,rsp[2].decode())
        served_valid &= req[2]==rsp[1] and req.start()<rsp.start()
        if rsp[2].decode()==response.get(op):served_valid &= int(req[2])>0
        received.append((req.start(),value,rsp[2].decode()))
    checks['pcm_service_wire']=bool(local_valid and served_valid)
    complete=[e for e in events if int(e[1])==0]
    checks['pcm_public_lifecycle']=len(complete)==6 and [tuple(map(int,(e[2],e[3],e[4],e[6]))) for e in complete]==[
        (0,0,1,1),(1,0,2,1),(2,0,3,1),(3,0,4,1),(4,0,3,2),(5,0,0,3)] and all(int(e[1]) in (0,2) and int(e[3])==0 for e in events)
    crc_valid=len(samples)==4
    for s in samples:
        seq,frame=int(s[1]),int(s[2]);crc=int(s[3],16)
        source_offset=0x8002 if node==1 else 0x1001
        pcm=struct.pack(f'<{sample_count}H',*((source_offset+frame*sample_count+i)&65535 for i in range(sample_count)))
        crc_valid &= seq<65536 and frame<1000 and crc==zlib.crc32(pcm)
        row['samples'].append({'sequence':seq,'frame':frame,'crc32':f'{crc:08x}'})
    checks['pcm_callback_digests']=bool(crc_valid and len({s['frame'] for s in row['samples']})==4)
    c=row['counts'];st=row['stats']
    checks['pcm_callback_counts']=c['fault']==c['bad']==c['duplicate']==c['irq']==0 and c['submitted']>=100 and 100<=c['received']<1000 and 0<c['consumed']<=c['received'] and st['rx_bytes']==size*c['received'] and st['verified']==0 and st['unverified']==c['consumed']
    checks['pcm_completion_accounting']=c['sent']+c['tx_error']==c['submitted']
    checks['pcm_tx_success']=c['tx_error']==0
    checks['pcm_cleanup']=st['tx_used']==st['rx_used']==0 and st['credits']==2 and st['tx_high']<=8 and st['rx_high']<=12
    if len(complete)==6:
        checks['pcm_ordering']=bind[0].start()<ready[0].start()<complete[2].start()<complete[3].start()<complete[4].start()<retired[0].start()<complete[5].start()<ends[0].start()<stats[0].start()<closed[0].start() and (checks.get('pcm_deferred_trace',False) if deferred else all(complete[3].start()<s.start()<complete[4].start() for s in samples))
        def before(found,event):return bool(found) and all(x.start()<event.start() for x in found)
        checks['pcm_final_response_order']=before([r for r in replies if r[3]==b'03010200'],complete[3]) and before(
            [r for r in responses if r[2]==b'03010200'],complete[3])
        if node==1:
            checks['pcm_final_response_order'] &= before([r for r in replies if int(r[1])==1],complete[1]) and before(
                [r for r in replies if int(r[1])==4],complete[4]) and before([r for r in replies if int(r[1])==5],complete[5])
            opens=[c for c in calls if int(c[1])==2];local_opens=[c for c in local if int(c[1])==2]
            open_replies=[r for r in replies if int(r[1])==2]
            checks['pcm_final_response_order'] &= len(opens)==len(local_opens)==len(open_replies)==1 and complete[1].start()<min(opens[0].start(),local_opens[0].start()) and (
                open_replies[0].start()<local_opens[0].start() if role==0 else local_opens[0].start()<opens[0].start())
        else:
            checks['pcm_final_response_order'] &= before([s for s in served if s[2].startswith(b'01')],complete[1]) and before(
                [r for r in responses if r[2]==b'040201000200'],complete[4])
            if deferred_release:
                release_requests=[r for r in media if r[3]==b'050201010201']
                release_responses=[r for r in responses if r[2]==b'050201000200']
                checks['pcm_final_response_order'] &= len(release_requests)==len(release_responses)==1
                if len(release_requests)==len(release_responses)==1:
                    checks['pcm_final_response_order'] &= (complete[4].start()<release_requests[0].start()<
                        retired[0].start()<release_responses[0].start()<complete[5].start())
    row['calls']=[c[3].decode() for c in calls];row['replies']=[r[3].decode() for r in replies]
    received.sort();row['served']=[x[1] for x in received];row['responses']=[x[2] for x in received]
    return checks,row


def pcm_session_pair_matches(boards):
    by_node={b['node']:b.get('pcm_session',{}) for b in boards.values()}
    if set(by_node)!={1,2} or not all(by_node.values()):return False
    a,b=by_node[1],by_node[2]
    needed=('wire','map','calls','replies','served','responses','counts')
    if any(k not in x for x in (a,b) for k in needed):return False
    return a['wire']==b['wire'] and a['map']==b['map'] and int(a['map'],16)!=0 and all(
        src['calls']==dst['served'] and src['replies']==dst['responses'] and
        dst['counts']['received']<=src['counts']['submitted'] for src,dst in ((a,b),(b,a)))


def duration_observation(data,node,duration_ms,period_us=10000):
    size=dimensions(period_us)
    """Explicit sustained fixture; preserves every legacy aggregate criterion."""
    from pcm_recovery_evidence import _records, _pcm_samples_valid
    valid=isinstance(duration_ms,int) and not isinstance(duration_ms,bool) and 1000<=duration_ms<=86400000 and duration_ms%(period_us//1000)==0
    checks={'configuration':valid,'one_boot':False,'one_session':False,'normal_lifecycle':False,
            'no_recovery_or_fault':False,'requested_interval':False,'formal_counts':False,
            'sample_crc':False,'final_pools':False}
    metrics={}
    if not valid:return {'pass':False,'checks':checks,'metrics':metrics,'full_acceptance':False}
    boot=(f'node={node} bytes={size} period_us={period_us} buffer_us=60000 duration_us={duration_ms*1000} security=plaintext time=LOCAL').encode()
    # Duration used to be the last BOOT token. New builds append a versioned
    # source and local-playout policies. Accept only known suffixes on the same unique BOOT;
    # a free-standing marker, duplicate token or unknown extension is no proof.
    boots=re.findall(rb'^\[AUDIOPCM\] BOOT [^\r\n]*\r?$',data,re.M)
    policies=b'half|lead5ms20' if period_us==20000 else b'half'
    suffix=(b' pcm_duration_ms='+str(duration_ms).encode()+
            b'(?: pcm_source_policy=(?:'+policies+b'))?'+
            b'(?: pcm_playout_policy=(?:fixed|bounded-local-phase-v1))?\r?$')
    checks['one_boot']=(len(boots)==data.count(b'[AUDIOPCM] BOOT ')==1 and
        data.count(boot)==1 and boot in boots[0] and
        data.count(b'pcm_duration_ms=')==1 and
        data.count(b'pcm_source_policy=')==boots[0].count(b'pcm_source_policy=')<=1 and
        data.count(b'pcm_playout_policy=')==boots[0].count(b'pcm_playout_policy=')<=1 and
        re.search(suffix,boots[0]) is not None)
    def rows(tag):return _records(data,tag)
    events=rows('EVENT');ends=rows('END');stats=rows('STATS');sessions=rows('SESSION');traces=rows('TRACE');attached=rows('ATTACH')
    checks['one_session']=len(ends)==len(stats)==len(sessions)==len(traces)==len(attached)==1
    checks['no_recovery_or_fault']=(b'[AUDIOCTRL] FAIL ' not in data and b'APP|exception:' not in data and
        b'SP error!' not in data and not any(rows(t) for t in ('RESUME','REARM_RETIRED','RECOVERY_BEGIN','TRACE_FAULT')) and
        all(e.get('type') in (0,2) and e.get('result')==0 for _,e in events))
    if checks['one_session']:
        ei,e=ends[0];si,st=stats[0];_,ss=sessions[0];_,t=traces[0];ai,a=attached[0]
        start=[(i,x) for i,x in events if x.get('type')==0 and x.get('op')==3 and x.get('state')==4 and x.get('result')==0 and x.get('irq')==0]
        stop=[i for i,x in events if x.get('type')==0 and x.get('op')==4 and x.get('state')==3 and x.get('result')==0 and x.get('irq')==0]
        release=[i for i,x in events if x.get('type')==0 and x.get('op')==5 and x.get('state')==0 and x.get('result')==0 and x.get('irq')==0]
        checks['normal_lifecycle']=(len(start)==len(stop)==len(release)==1 and ai<start[0][0]<stop[0]<release[0]<ei<si and
            a.get('parent')==ss.get('parent')==1 and a.get('session')==ss.get('id')==1 and
            a.get('core_generation')==t.get('generation')==start[0][1].get('generation'))
        elapsed=t.get('end_us',0)-t.get('origin_us',0);frames=duration_ms*1000//period_us
        checks['requested_interval']=t.get('origin_us',0)>0 and duration_ms*1000<=elapsed<duration_ms*1000+7000000
        checks['formal_counts']=(e.get('node')==node and e.get('fault')==e.get('bad')==e.get('duplicate')==e.get('irq')==0 and
            e.get('skipped')==e.get('rejected')==0 and frames<=e.get('submitted',0)<=frames+7000000//period_us and
            e.get('received',0)*1000>=frames*999 and 0<e.get('consumed',0)<=e.get('received',0) and
            st.get('rx_bytes')==size*e.get('received',0) and e.get('sent',0)+e.get('tx_error',0)==e.get('submitted',-1))
        checks['final_pools']=st.get('tx_used')==st.get('rx_used')==0 and st.get('credits')==2
        checks['sample_crc']=_pcm_samples_valid(data,node,ss.get('pattern_base',0),t.get('generation'),period_us)
        metrics={k:e.get(k) for k in ('submitted','received','consumed','bad','duplicate','zero','skipped','rejected','tx_error')}
        metrics.update(requested_ms=duration_ms,observed_local_stream_us=elapsed,received_bytes=st.get('rx_bytes'),local_max_us=st.get('local_max_us'),
            rx_late=st.get('rx_late'),rx_reordered=st.get('rx_reordered'),rx_overflow=st.get('rx_overflow'))
    passed=all(checks.values())
    return {'scope':'one configured uninterrupted local PCM interval, counts and four sample CRCs; peer delivery ratio, E2E, encryption and M0-M5 remain separate',
            'pass':passed,'checks':checks,'metrics':metrics,'zero_fill_free':passed and metrics.get('zero')==0,
            'full_acceptance':False}


def bad_pcm_observation(data, node):
    """Bounded diagnostic records only; never valid PCM/MIC/RF acceptance.

    Test a concrete two-byte-prefix hypothesis against the deterministic peer
    ramp, recorded edges and full-buffer CRC. This neither recovers missing
    samples nor proves where the offset originated. Session/rekey patterns and
    other formats require a separate oracle; do not guess their identities.
    """
    if node not in (1, 2):
        raise ValueError('endpoint node must be 1 or 2')
    pattern=(rb'^\[AUDIOPCM\] BAD_PCM lane=(\d+) reason=(\d+) generation=(\d+) '
             rb'id=(\d+) seq=(\d+) status=(\d+) length=(\d+) sampled=(\d+) '
             rb'crc=([0-9a-f]{8}) capture_us=(\d+) first=((?:[0-9a-f]{2})*) last=((?:[0-9a-f]{2})*) irq=0\r?$')
    rows=[]
    for m in re.finditer(pattern,data,re.M):
        row=dict(zip(('lane','reason','generation','id','sequence','status','length','sampled'),map(int,m.groups()[:8])))
        row.update(crc=m[9].decode(),capture_us=int(m[10]),first=m[11].decode(),last=m[12].decode())
        first=bytes.fromhex(row['first']);last=bytes.fromhex(row['last'])
        row['two_byte_prefix_ramp_match']=False
        if ((row['lane'],row['reason']) in ((0,4),(1,6)) and row['status']==0 and row['generation']==1 and row['id']==2 and
                row['length']==row['sampled']==320 and len(first)==len(last)==16):
            initial=int.from_bytes(first[2:4],'little')
            peer_base=0x8002 if node==1 else 0x1001
            if ((initial-peer_base)&0xffff)%32==0:
                candidate=first[:2]+b''.join(((initial+i)&0xffff).to_bytes(2,'little') for i in range(159))
                row['two_byte_prefix_ramp_match']=(candidate[:16]==first and candidate[-16:]==last and
                                                  zlib.crc32(candidate)==int(row['crc'],16))
                if row['two_byte_prefix_ramp_match']:
                    row['observed_prefix']=first[:2].hex();row['peer_ramp_initial']=initial
        rows.append(row)
    return {'scope':'first RX/consume diagnostic samples; matching a ramp-prefix hypothesis is NOT valid PCM or MIC evidence',
            'records':rows,'parsed_records':len(rows),
            'raw_record_markers':data.count(b'[AUDIOPCM] BAD_PCM lane='),
            'full_acceptance':False}


def native_layout_observation(data,node):
    """Reconstruct the dedicated bounded raw capture; never repairs PCM.

    Offset0/2 ramp checks describe native-buffer hypotheses, not formal delivery,
    decryption/MIC, air results or a supported layout contract.
    """
    if type(node) is not int or node not in (1,2):raise ValueError('node must be1/2')
    fields='kind generation ticket epoch handle index offset pd_offset raw length extent status control event counter'.split()
    pattern=rb'^\[AUDIOPCM\] PCM_LAYOUT '+b' '.join(f.encode()+rb'=(\d+)' for f in fields)+rb' irq=0\r?$'
    headers=list(re.finditer(pattern,data,re.M))
    chunks=list(re.finditer(rb'^\[AUDIOPCM\] PCM_LAYOUT_DATA kind=([01]) offset=(\d+) hex=((?:[0-9a-f]{2}){1,32}) irq=0\r?$',data,re.M))
    scope=re.findall(rb'^\[AUDIOPCM\] PCM_LAYOUT_SCOPE version=1 capacity=2 per_boot=1 tx=([01]) rx=([01]) irq=0\r?$',data,re.M)
    valid=(len(scope)==data.count(b'[AUDIOPCM] PCM_LAYOUT_SCOPE ')==1 and
           len(headers)==data.count(b'[AUDIOPCM] PCM_LAYOUT kind=') and
           len(chunks)==data.count(b'[AUDIOPCM] PCM_LAYOUT_DATA '))
    records=[];seen=set()
    for index,header in enumerate(headers):
        row=dict(zip(fields,map(int,header.groups())))
        if (row['kind'] not in (0,1) or row['kind'] in seen or not row['generation'] or
            not 1<=row['length']<=640 or not row['length']<=row['extent']<=row['length']+8):
            valid=False;continue
        seen.add(row['kind']);parts=[];cursor=0;end=headers[index+1].start() if index+1<len(headers) else len(data)
        for chunk in chunks:
            if int(chunk[1])!=row['kind']:continue
            payload=bytes.fromhex(chunk[3].decode())
            if not header.end()<chunk.start()<end or int(chunk[2])!=cursor or len(payload)!=min(32,row['extent']-cursor):
                valid=False
            cursor+=len(payload);parts.append(payload)
        raw=b''.join(parts)
        if cursor!=row['extent']:valid=False
        row['bytes_hex']=raw.hex();row['offset_hypotheses']=[]
        if row['generation']==1 and row['length']==320 and len(raw)==row['extent']:
            origin=node if row['kind']==0 else 3-node
            base=0x1001 if origin==1 else 0x8002
            for offset in (0,2):
                sample=raw[offset:offset+320]
                if len(sample)!=320:continue
                initial=int.from_bytes(sample[:2],'little')
                ramp=b''.join(((initial+i)&0xffff).to_bytes(2,'little') for i in range(160))
                row['offset_hypotheses'].append({'offset':offset,'crc':f'{zlib.crc32(sample):08x}',
                    'initial':initial,'ramp_match':(initial-base)%32==0 and sample==ramp})
        records.append(row)
    expected={i for i,value in enumerate(scope[0]) if value==b'1'} if len(scope)==1 else set()
    valid=valid and seen==expected and all(int(chunk[1]) in seen for chunk in chunks)
    return {'scope':'native-buffer capture only; offset candidates never alter formal PCM acceptance',
            'complete':valid,'records':records,'full_acceptance':False}


def native_tx_storage_observation(data,build):
    from pcm_profile import tx_storage_policy
    try:version,alignment,probe=tx_storage_policy(build)
    except ValueError as error:return dict(observation_pass=False,error=str(error),full_acceptance=False)
    present=b'[AUDIOPCM] PCM_TX_STORAGE ' in data
    if not version:return dict(version=0,observation_pass=not present,full_acceptance=False)
    rows=re.findall(rb'^\[AUDIOPCM\] PCM_TX_STORAGE version=1 alignment=([14]) allocator_headroom=2 restore=([01]) probe=([01]) irq=0\r?$',data,re.M)
    good=(len(rows)==data.count(b'[AUDIOPCM] PCM_TX_STORAGE ')==1 and
        tuple(map(int,rows[0]))==(alignment,0 if probe else 1,int(probe)))
    return dict(version=version,alignment=alignment,probe=probe,observation_pass=good,
        scope='Compiled owned-storage policy only; not descriptor readback, frame layout, RF or app acceptance',full_acceptance=False)


def native_tx_envelope_observation(data,node,version,*,block_start=False):
    """Native boundary evidence, never decodes prefix bytes as a wire header.

    Reuses the untouched layout record for the SAME ticket/owner and PCM bytes.
    Post-START is a bounded software readback, not an atomic DMA/air snapshot.
    Missing/truncated/wrong-head evidence fails independently of formal PCM.
    """
    if type(version) is not int or version not in (0,1) or type(block_start) is not bool:raise ValueError('typed TX envelope/frame-start revision required')
    if type(node) is not int or node not in (1,2):raise ValueError('node must be1/2')
    present=b'[AUDIOPCM] TX_ENVELOPE_' in data
    result=dict(version=version,full_acceptance=False,header_owner_proven=False,
        physical_fetch_mechanism_proven=False,scope='First owned TX input and post-original-START readback only; no air result')
    if not version:return dict(result,evidence_complete=not present,observation_pass=not present)
    def row(tag,fields):
        fields=fields.split();prefix=b'[AUDIOPCM] TX_ENVELOPE_'+tag.encode()+b' '
        matches=re.findall(rb'^'+re.escape(prefix)+b' '.join(f.encode()+rb'=(-?\d+)' for f in fields)+rb' irq=0\r?$',data,re.M)
        if len(matches)!=data.count(prefix) or len(matches)!=1:return None
        return dict(zip(fields,map(int,matches[0])))
    scope=row('SCOPE','version capacity first_tx used valid installed reason overflow sed_redact_begin sed_redact_end')
    owner=row('OWNER','generation source_generation ticket handle index counter length role env264 env265 new_packets')
    memory=row('MEMORY','em_size block stride original offset capacity pd sed prefix')
    timing=row('TIME','generated accepted programmed begin end installed_begin installed_end callback_event env_event native_result head_before head_after')
    chunks=list(re.finditer(rb'^\[AUDIOPCM\] TX_ENVELOPE_DATA kind=(\d+) offset=(\d+) hex=((?:[0-9a-f]{2}){1,32}) irq=0\r?$',data,re.M))
    complete=(scope==dict(version=1,capacity=1,first_tx=1,used=1,valid=1,installed=1,reason=0,overflow=0,sed_redact_begin=38,sed_redact_end=62) and
        all(x is not None for x in (owner,memory,timing)) and len(chunks)==data.count(b'[AUDIOPCM] TX_ENVELOPE_DATA ') and
        data.count(b'[AUDIOPCM] TX_ENVELOPE_')==4+len(chunks))
    if not complete:return dict(result,evidence_complete=False,observation_pass=False,scope_record=scope,owner=owner,memory=memory,timing=timing)
    lengths={0:8,1:memory['prefix'],2:28,3:16,4:memory['prefix'],5:28,6:16,7:196}
    raw={};seen=[]
    markers=[data.find(b'[AUDIOPCM] TX_ENVELOPE_'+tag+b' ') for tag in (b'SCOPE',b'OWNER',b'MEMORY',b'TIME')]
    if markers!=sorted(markers) or any(c.start()<data.find(b'\n',markers[-1]) for c in chunks):complete=False
    for kind,length in lengths.items():
        cursor=0;parts=[]
        if not (0<length<=196 or block_start and kind in (1,4) and length==0):complete=False
        for c in chunks:
            if int(c[1])!=kind:continue
            payload=bytes.fromhex(c[3].decode());seen.append(kind)
            if int(c[2])!=cursor or len(payload)!=min(32,length-cursor):complete=False
            cursor+=len(payload);parts.append(payload)
        if cursor!=length:complete=False
        raw[kind]=b''.join(parts)
    if any(int(c[1]) not in lengths for c in chunks) or seen!=[int(c[1]) for c in chunks]:complete=False
    m=memory;o=owner;t=timing;checks={}
    checks['geometry']=(0<m['em_size']<=65536 and m['stride']>=6 and
        0<=m['block']<=m['em_size']-m['stride'] and m['original']==m['block']+2 and
        ((m['offset']==m['block'] and m['offset']%4==m['stride']%4==0) if block_start else 0<=m['offset']-m['original']<=3) and
        m['capacity']==m['block']+m['stride']-m['offset'] and
        1<=o['length']<=640 and o['length']+4<=m['capacity'] and m['prefix']==min(8,m['offset']-m['block']) and
        0<=m['pd']<=m['em_size']-28 and 0<=m['sed']<=m['em_size']-196 and
        all(a+n<=b or b+k<=a for a,n,b,k in ((m['pd'],28,m['sed'],196),
            (m['pd'],28,m['block'],m['stride']),(m['sed'],196,m['block'],m['stride']))))
    block_line=b'[AUDIOPCM] PCM_TX_FRAME_START version=1 allocator_headroom=2 frame_headroom=0 body_header=3 restore=1 experimental=1 irq=0'
    checks['declared_block_start']=(data.count(block_line)==int(block_start) and data.count(b'[AUDIOPCM] PCM_TX_FRAME_START ')==int(block_start))
    restored_header=re.findall(rb'^\[AUDIOPCM\] TX_STORAGE_RESTORED version=(\d+) generation=(\d+) handle=(\d+) count=(\d+) capacity=(\d+) invalid=(\d+) overflow=(\d+) free_returned=(\d+) irq=0\r?$',data,re.M)
    restored_rows=re.findall(rb'^\[AUDIOPCM\] TX_STORAGE_RESTORE slot=(\d+) index=(\d+) frame=(\d+) original=(\d+) before=(\d+) restored=(\d+) irq=0\r?$',data,re.M)
    restored=[dict(zip(('slot','index','frame','original','before','restored'),map(int,x))) for x in restored_rows]
    if block_start:
        checks['allocator_restored']=(restored_header==[tuple(str(x).encode() for x in
            (1,o['generation'],o['handle'],2,2,0,0,1))] and
            data.count(b'[AUDIOPCM] TX_STORAGE_RESTORED ')==1 and
            data.count(b'[AUDIOPCM] TX_STORAGE_RESTORE ')==2 and len(restored)==2 and
            [x['slot'] for x in restored]==[0,1] and len({x['index'] for x in restored})==2 and
            all(0<=x['index']<65536 and x['frame']%4==0 and 0<=x['frame']<=m['em_size']-m['stride'] and
                x['original']==x['frame']+2 and x['before']==x['frame'] and x['restored']==x['original'] for x in restored) and
            abs(restored[0]['frame']-restored[1]['frame'])>=m['stride'] and
            sum(x['index']==o['index'] and x['frame']==m['block'] and x['original']==m['original'] for x in restored)==1 and
            all(a+n<=x['frame'] or x['frame']+m['stride']<=a for x in restored for a,n in ((m['pd'],28),(m['sed'],196))))
    else:
        checks['allocator_restored']=b'[AUDIOPCM] TX_STORAGE_RESTORE' not in data
    checks['owner']=(0<o['generation']<2**32 and 0<o['ticket']<2**32 and 0<=o['source_generation']<2**32 and
        0<=o['counter']<2**39 and 0<=o['handle']<65536 and o['role'] in (0,1) and
        o['env264']==o['env265']==0 and o['new_packets']==1)
    checks['time_brackets']=(0<t['accepted']<=t['programmed']<=t['begin']<=t['end']<=t['installed_begin']<=t['installed_end'] and
        (0<t['generated']<=t['accepted'] if o['source_generation'] else t['generated']==0) and
        0<=t['callback_event']<65536 and 0<=t['env_event']<65536 and t['native_result']==0)
    checks['same_installed_head']=(t['head_before']==t['head_after']==m['pd'])
    layout=native_layout_observation(data,node);tx=[r for r in layout['records'] if r['kind']==0]
    checks['same_layout_owner']=(layout['complete'] and len(tx)==1 and all(tx[0][key]==o[key] for key in
        ('generation','ticket','handle','index','length','counter')) and tx[0]['offset']==m['offset'] and tx[0]['pd_offset']==m['offset'])
    def word(p,off):return int.from_bytes(p[off:off+2],'little')
    if complete:
        checks['node_offset']=(word(raw[0],4)==m['offset'] and raw[0][7]&7==1)
        checks['pd_payload_length']=(word(raw[2],4)==word(raw[5],4)==m['offset'] and
            word(raw[2],24)&2047==word(raw[5],24)&2047==o['length']+4)
        checks['sed_head']=(word(raw[7],22)==m['pd'])
        checks['sed_redaction']=(raw[7][38:62]==bytes(24))
        checks['unchanged_prefix']=(raw[1]==raw[4])
        if checks['same_layout_owner']:
            pcm=bytes.fromhex(tx[0]['bytes_hex'])[:o['length']];edge=min(8,len(pcm))
            expected=pcm[:edge]+bytes(8-edge)+pcm[-edge:]+bytes(8-edge)
            checks['same_payload_edges']=(raw[3]==raw[6]==expected)
        else:checks['same_payload_edges']=False
    return dict(result,evidence_complete=bool(complete),observation_pass=bool(complete and all(checks.values())),
        checks=checks,scope_record=scope,owner=o,memory=m,timing=t,
        captures={str(k):v.hex() for k,v in raw.items()},allocator_restore=restored,layout_complete=layout['complete'])


def native_rx_envelope_observation(data,node,version):
    """First RXPD/SED before free, paired to the existing owned PCM capture.

    These are unclassified Controller fields, not a standard-header decoder.
    No ticket, native base or byte-pattern inference certifies an on-air SDU.
    """
    if type(version) is not int or version not in (0,1):raise ValueError('typed RX envelope revision required')
    if type(node) is not int or node not in (1,2):raise ValueError('node must be1/2')
    import hashlib
    result=dict(version=version,input_sha256=hashlib.sha256(data).hexdigest(),scope='First checked RX descriptor before free and redacted SED; no atomic DMA or decoded header claim',
        full_acceptance=False,header_owner_proven=False,standard_sdu_identity_proven=False)
    prefix=b'[AUDIOPCM] RX_ENVELOPE_';present=prefix in data
    if not version:return dict(result,evidence_complete=not present,observation_pass=not present)
    def row(tag,fields):
        fields=fields.split();key=prefix+tag.encode()+b' '
        matches=re.findall(rb'^'+re.escape(key)+b' '.join(f.encode()+rb'=(-?\d+)' for f in fields)+rb' irq=0\r?$',data,re.M)
        if len(matches)!=1 or len(matches)!=data.count(key):return None
        return dict(zip(fields,map(int,matches[0])))
    scope=row('SCOPE','version capacity first_rx used valid reason overflow prefix sed_redact_begin sed_redact_end')
    owner=row('OWNER','generation epoch handle index buffer counter length raw status control event sed_group role metadata_valid env264 env265')
    memory=row('MEMORY','em_size pd sed offset buffer_size')
    timing=row('TIME','begin end status_before status_after')
    chunks=list(re.finditer(rb'^\[AUDIOPCM\] RX_ENVELOPE_DATA kind=(\d+) offset=(\d+) hex=((?:[0-9a-f]{2}){1,32}) irq=0\r?$',data,re.M))
    complete=(scope==dict(version=1,capacity=1,first_rx=1,used=1,valid=1,reason=0,overflow=0,prefix=0,sed_redact_begin=38,sed_redact_end=62) and
        all(x is not None for x in (owner,memory,timing)) and len(chunks)==data.count(prefix+b'DATA ') and data.count(prefix)==4+len(chunks))
    if not complete:return dict(result,evidence_complete=False,observation_pass=False,scope_record=scope,owner=owner,memory=memory,timing=timing)
    order=[data.find(prefix+tag+b' ') for tag in (b'SCOPE',b'OWNER',b'MEMORY',b'TIME')]
    complete=order==sorted(order) and all(c.start()>order[-1] for c in chunks)
    captures={};seen=[]
    for kind,length in ((0,72),(1,196)):
        cursor=0;parts=[]
        for c in chunks:
            if int(c[1])!=kind:continue
            blob=bytes.fromhex(c[3].decode());seen.append(kind)
            if int(c[2])!=cursor or len(blob)!=min(32,length-cursor):complete=False
            cursor+=len(blob);parts.append(blob)
        if cursor!=length:complete=False
        captures[kind]=b''.join(parts)
    if seen!=[int(c[1]) for c in chunks]:complete=False
    o=owner;m=memory;t=timing
    checks=dict(owner=0<o['generation']<2**32 and 0<o['epoch']<2**32 and 0<=o['counter']<2**39 and
        0<=o['handle']<65536 and 0<=o['index']<256 and 0<=o['buffer']<256 and
        0<=o['event']<65536 and 0<=o['sed_group']<65536 and o['role'] in (0,1) and
        o['metadata_valid']==1 and o['env264']==o['env265']==0,
        geometry=0<m['em_size']<=65536 and 0<m['buffer_size']<=65535 and
        1<=o['length']<=min(640,m['buffer_size']) and 0<=m['offset']<=m['em_size']-m['buffer_size'] and
        0<=m['pd']<=m['em_size']-72 and 0<=m['sed']<=m['em_size']-196 and
        all(a+n<=b or b+k<=a for a,n,b,k in ((m['pd'],72,m['sed'],196),
            (m['pd'],72,m['offset'],m['buffer_size']),(m['sed'],196,m['offset'],m['buffer_size']))),
        time_bracket=0<t['begin']<=t['end'],native_secure_length=o['raw']==o['length']+4)
    layout=native_layout_observation(data,node);rx=[x for x in layout['records'] if x['kind']==1]
    keys={'generation':'generation','epoch':'epoch','handle':'handle','index':'index','counter':'counter',
        'length':'length','raw':'raw','status':'status','control':'control','event':'event','buffer':'pd_offset'}
    checks['same_first_rx']=bool(layout['complete'] and len(rx)==1 and
        all(o[k]==rx[0][v] for k,v in keys.items()) and rx[0]['offset']==m['offset'])
    if complete:
        pd=captures[0];sed=captures[1];word=lambda p,i:int.from_bytes(p[i:i+2],'little')
        checks['same_descriptor']=(word(pd,2)==o['status']==t['status_before']==t['status_after'] and
            o['status']&0x8000!=0 and o['status']&0x3b3f==0 and word(pd,4)==o['control'] and
            word(pd,26)>>5==o['raw'] and pd[34]==o['buffer'])
        checks['redaction']=sed[38:62]==bytes(24)
    return dict(result,evidence_complete=bool(complete),observation_pass=bool(complete and all(checks.values())),
        checks=checks,scope_record=scope,owner=o,memory=m,timing=t,
        captures={str(k):v.hex() for k,v in captures.items()},layout_complete=layout['complete'])


def native_rx_identity_observation(data,node,version):
    """Checked RXPD word14 across selected native events; no wire semantics.

    First row is bound to the independently checked first RX envelope. A
    numerical match to a native counter is covariance, NOT a decoded standard
    group, SDU ordinal or hardware header-owner proof.
    """
    if type(version) is not int or version not in (0,1):raise ValueError('typed raw RX identity revision required')
    if type(node) is not int or node not in (1,2):raise ValueError('node must be1/2')
    prefix=b'[AUDIOPCM] RXPD_IDENTITY_'
    result=dict(version=version,selected=bool(version),scope='raw checked RXPD word14/native metadata, first epoch and selected events only',
        header_owner_proven=False,standard_sdu_identity_proven=False,full_acceptance=False)
    if not version:return dict(result,evidence_complete=False,window_complete=False,
        observation_pass=prefix not in data,status='NOT_SELECTED')
    def parse(tag,fields):
        fields=fields.split();key=prefix+tag.encode()+b' '
        found=re.findall(rb'^'+re.escape(key)+b' '.join(k.encode()+rb'=(-?\d+)' for k in fields)+rb' irq=0\r?$',data,re.M)
        return [dict(zip(fields,map(int,x))) for x in found] if len(found)==data.count(key) else []
    scopes=parse('SCOPE','version capacity used seen filtered duplicate foreign invalid overflow saturated first_checked range_begin range_end raw_only')
    rows=parse('ROW','slot generation epoch handle index counter event sed_group control length raw status word14 role valid')
    stamps=parse('STAMP','slot begin end')
    h=scopes[0] if len(scopes)==1 else None
    complete=bool(h and h['version']==1 and h['capacity']==8 and h['first_checked']==1 and
        h['range_begin']==253 and h['range_end']==258 and h['raw_only']==1 and
        1<=h['used']<=8 and len(rows)==len(stamps)==h['used'] and data.count(prefix)==1+2*h['used'])
    if not complete:return dict(result,evidence_complete=False,window_complete=False,observation_pass=False,
        scope_record=h,rows=rows,stamps=stamps)
    first=rows[0];identity=('generation','epoch','handle','role')
    checks=dict(counts=all(0<=h[k]<2**32 for k in ('seen','filtered','duplicate','foreign','invalid','overflow')) and
        h['invalid']==h['overflow']==h['saturated']==0 and
        h['seen']==h['used']+h['filtered']+h['duplicate']+h['foreign'],
        slots=[v['slot'] for v in rows]==list(range(h['used']))==[v['slot'] for v in stamps],
        rows=all(0<q['generation']<2**32 and 0<q['epoch']<2**32 and 0<=q['counter']<2**39 and
            0<=q['handle']<65536 and 0<=q['index']<256 and 0<=q['event']<65536 and
            0<=q['sed_group']<65536 and 0<=q['control']<65536 and 0<=q['word14']<65536 and
            1<=q['length']<=640 and q['raw']==q['length']+4 and 0<=q['status']<65536 and
            q['status']&0x8000!=0 and q['status']&0x3b3f==0 and q['role'] in (0,1) and q['valid']==1 and
            all(q[k]==first[k] for k in identity) for q in rows),
        time=all(0<t['begin']<=t['end']<2**64 for t in stamps) and
            all(a['end']<=b['begin'] for a,b in zip(stamps,stamps[1:])),
        selected_events=all(253<=q['event']<=258 for q in rows[1:]),
        unique=len({(q['event'],q['counter'],q['control']) for q in rows})==len(rows))
    line_order=re.findall(rb'^\[AUDIOPCM\] RXPD_IDENTITY_(SCOPE|ROW|STAMP) ',data,re.M)
    checks['line_order']=line_order==[b'SCOPE']+[x for _ in rows for x in (b'ROW',b'STAMP')]
    paired=native_rx_envelope_observation(data,node,1)
    o=paired.get('owner');timing=paired.get('timing');raw=paired.get('captures',{}).get('0','')
    checks['same_first_checked_rx']=bool(paired['observation_pass'] and o and timing and
        all(first[k]==o[k] for k in ('generation','epoch','handle','index','counter','event','sed_group','control','length','raw','status','role'))
        and first['word14']==int.from_bytes(bytes.fromhex(raw)[14:16],'little') and stamps[0]['end']<=timing['begin'])
    window=[q for q in rows if 253<=q['event']<=258]
    window_complete=sorted(q['event'] for q in window)==list(range(253,259))
    relation={}
    if window_complete:
        for target,bits in (('event',16),('event',8),('sed_group',16),('sed_group',8)):
            relation['word14_equals_'+target+str(bits)]=all(q['word14']==(q[target]&((1<<bits)-1)) for q in window)
    return dict(result,evidence_complete=True,window_complete=window_complete,checks=checks,
        scope_record=h,rows=rows,stamps=stamps,raw_covariance=relation,
        observation_pass=bool(window_complete and all(checks.values())))


def native_rx_envelope_campaign(path):
    import json
    from pathlib import Path
    from secure_pcm_evidence import campaign_boot_epoch
    from pcm_profile import campaign_profile
    path=Path(path);manifest=json.loads((path/'campaign.json').read_text());expected=manifest['expected_boards']
    campaign_profile(expected);boards={}
    for serial,e in expected.items():
        if e.get('pcm_rx_envelope_version')!=1:raise ValueError('explicit paired RX envelope capture required')
        data,selection=campaign_boot_epoch(path/(serial+'.uart.bin'),path/'campaign.json',e['node']-1)
        boards[serial]=dict(selection=selection,observation=native_rx_envelope_observation(data,e['node'],1),
            identity=native_rx_identity_observation(data,e['node'],e.get('pcm_rx_identity_version',0)))
    tx=native_tx_envelope_pair(path)
    return dict(scope='paired raw Controller boundaries; existing PCM correlation reported separately, not a standard SDU/air proof',
        boards=boards,tx_pair=tx,observation_pass=bool(tx['observation_pass'] and
            all(x['observation']['observation_pass'] and x['identity']['observation_pass'] and
                not x['selection']['has_failure_or_exception'] for x in boards.values())),
        header_owner_proven=False,standard_sdu_identity_proven=False,full_acceptance=False)


def linked_rx_envelope(assembly,build):
    """Selected actual capture/free/report edges; not all DMA/IRQ paths."""
    from kernel_context_evidence import image_layout,selected_functions,_sites
    from wake_budget_evidence import _reachable
    layout=image_layout(build)
    names=('receive_descriptor','release_rx_descriptor','ws63_pcm_rx_envelope_capture',
        'ws63_pcm_layout_report','rx_envelope_report','ws63_pcm_rx_identity_capture','rx_pd_identity_report')
    fs=selected_functions(layout,assembly,names);code=fs['receive_descriptor']['instructions']
    capture=_sites(code,'ws63_pcm_rx_envelope_capture');payload=_sites(code,'ws63_pcm_layout_capture')
    frees=_sites(code,'release_rx_descriptor');entry=code[0][0];outlined=[]
    # GCC may share exactly `mv a0,sN; j release_rx_descriptor` inside this
    # FUNC. Calls into it execute the free even when its address is BEFORE
    # the capture. Resolve only this two-instruction thunk, not arbitrary
    # local calls or data, and use caller CFG reachability, not address order.
    for i,(at,op,arg) in enumerate(code):
        if at not in frees or i==0 or op not in ('j','j16'):continue
        start,previous,operand=code[i-1]
        if previous!='mv' or not re.fullmatch(r'a0,s(?:[0-9]|1[01])',operand):continue
        for call,operation,arguments in code:
            if operation in ('jal','jal16') and re.fullmatch(r'(?:ra,)?'+format(start,'x')+r' <receive_descriptor\+0x[0-9a-f]+>',arguments):
                outlined.append(dict(call=call,start=start,tail=at))
    actual_frees=frees+[x['call'] for x in outlined]
    identity=_sites(code,'ws63_pcm_rx_identity_capture')
    checks=dict(one_owned_capture=len(capture)==1,one_existing_payload_capture=len(payload)==1,
        same_checked_payload_before_capture=False,capture_can_reach_free=False,
        actual_free=bool(_sites(fs['release_rx_descriptor']['instructions'],'em_free_gle_rx_desc')),
        retired_report=bool(_sites(fs['ws63_pcm_layout_report']['instructions'],'rx_envelope_report')),
        one_identity_capture=len(identity)==1,identity_after_checked_copy=False,identity_can_reach_free=False,
        retired_identity_report=bool(_sites(fs['ws63_pcm_layout_report']['instructions'],'rx_pd_identity_report')),
        identity_has_no_direct_print_alloc_app=not any(re.search(r'<[^>]*(?:printk|printf|alloc|fsm_|audio_(?:backend|submit|poll))[^>]*>',arg)
            for _,op,arg in fs['ws63_pcm_rx_identity_capture']['instructions'] if op in ('jal','jal16','call','tail','j','j16')),
        capture_has_no_direct_print_alloc_app=not any(re.search(r'<[^>]*(?:printk|printf|alloc|fsm_|audio_(?:backend|submit|poll))[^>]*>',arg)
            for _,op,arg in fs['ws63_pcm_rx_envelope_capture']['instructions'] if op in ('jal','jal16','call','tail','j','j16')))
    if len(capture)==len(payload)==1:
        checks['same_checked_payload_before_capture']=payload[0]<capture[0] and not _reachable(code,entry,capture[0],{payload[0]})
        checks['capture_can_reach_free']=any(_reachable(code,capture[0],f,set()) for f in actual_frees)
    if len(identity)==len(payload)==1:
        checks['identity_after_checked_copy']=payload[0]<identity[0] and not _reachable(code,entry,identity[0],{payload[0]})
        checks['identity_can_reach_free']=any(_reachable(code,identity[0],f,set()) for f in actual_frees)
    if not all(checks.values()):raise ValueError('RX envelope selected call witness failed: '+repr(checks))
    return dict(version=2,checks=checks,functions=fs,release_thunks=outlined,elf_sha256=layout['elf_sha256'],
        scope='Exact selected FUNC/call sites only; not all CFG/DMA writers, key read proof, IRQ cost or standard header ownership',full_acceptance=False)


def linked_tx_envelope(assembly,build):
    """ELF-sized sites plus a bounded native-return barrier, not full CFG proof."""
    from kernel_context_evidence import image_layout,selected_functions,_sites
    from wake_budget_evidence import _reachable
    layout=image_layout(build)
    names=('evt_task_gle_iob_start_cbk','ws63_native_tx_observe_installed')
    fs=selected_functions(layout,assembly,names)
    start=fs[names[0]]['instructions'];observe=fs[names[1]]['instructions']
    native=_sites(start,'native_evt_task_gle_iob_start_cbk')
    readback=_sites(start,names[1])
    logical=set(native);outlines=[];positions={a:i for i,(a,_,_) in enumerate(start)}
    # GCC may move restore/native/lock into a shared, non-RA-link outline at
    # the END of this same FUNC. Recognize only its exact nine instructions;
    # its two external OSAL calls preserve the callee-saved link register.
    # Arbitrary local thunks, stores, branches or indirect calls fail closed.
    for at,op,arg in start:
        if len(native)!=1:continue
        m=re.fullmatch(r'(s(?:[0-9]|10|11)),([0-9a-f]+) <[^>]+>',arg)
        if op!='jal' or not m or int(m[2],16) not in positions:continue
        body=start[positions[int(m[2],16)]:positions[int(m[2],16)]+9]
        expected=['mv','jal16','mv','mv','jal','mv','jal16','mv','jr']
        if ([x[1] for x in body]!=expected or body[-1][2]!=m[1] or
            not _sites(body,'__wrap_osal_irq_restore') or not _sites(body,'__wrap_osal_irq_lock') or
            _sites(body,'native_evt_task_gle_iob_start_cbk')!=native or
            any(x[2].split(',')[0] in ('sp','ra',m[1]) for x in body if x[1]=='mv')):continue
        logical.discard(native[0]);logical.add(at);outlines.append(dict(call=at,entry=body[0][0],return_pc=body[-1][0],link=m[1]))
    checks=dict(post_original_start=(len(native)==len(readback)==1 and bool(logical) and
        _reachable(start,start[0][0],readback[0],set()) and
        not _reachable(start,start[0][0],readback[0],logical)))
    for name in ('ws63_pcm_envelope_pending','ws63_pcm_envelope_bounds','ws63_pcm_envelope_installed'):
        checks['owner->'+name]=bool(_sites(observe,name))
    if not all(checks.values()):raise ValueError('missing TX envelope call witness: '+repr(checks))
    return dict(version=1,elf_sha256=layout['elf_sha256'],checks=checks,functions=fs,native_sites=sorted(logical),outlines=outlines,
        scope='Actual ELF FUNC call sites plus selected local branch/native-return barrier and exact9-instruction outline; not whole-program CFG/atomic hardware/RF proof',full_acceptance=False)


def native_tx_envelope_pair(path):
    """Read-only, first native TX/RX pairing within ONE normal single stream.

    Recheck common OPEN/event/map identity with the existing map observer.
    Match native base+PDU ordinal, never compare native epoch to RX epoch or
    guess by adjacent captures/content. A valid observation can prove BAD PCM.
    Neither counter matching nor native-buffer equality proves app delivery.
    A separate match to the endpoint's post-validation SAMPLE can certify its
    first formal callback only; sink per-frame timing remains unrecorded here.
    """
    import hashlib,json
    from pathlib import Path
    from channel_map_evidence import campaign as map_campaign
    from secure_pcm_evidence import campaign_boot_epoch
    path=Path(path);manifest=json.loads((path/'campaign.json').read_text())
    original=json.loads((path/'control-result.json').read_text());expected=manifest['expected_boards']
    if len(expected)!=2 or {x.get('node') for x in expected.values()}!={1,2}:raise ValueError('two typed PCM nodes required')
    maps=map_campaign(path);boards={};selected={}
    for serial,e in expected.items():
        if (type(e['node']) is not int or type(e.get('pcm_tx_envelope_version')) is not int or
            e['pcm_tx_envelope_version']!=1 or e.get('pcm_secure_experiment') is not True or
            any(e.get(k) for k in ('pcm_restart_experiment','pcm_period_switch_experiment','pcm_recovery_experiment','pcm_1440_session_experiment'))):
            raise ValueError('first-envelope pairing requires the supported single secure <=640B stream')
        data,selection=campaign_boot_epoch(path/(serial+'.uart.bin'),path/'campaign.json',e['node']-1)
        selected[serial]=data
        envelope=(native_tx_envelope_observation(data,e['node'],1,block_start=True) if tx_block_start_policy(e) else
            native_tx_envelope_observation(data,e['node'],1));layout=native_layout_observation(data,e['node'])
        from tx_prefix_evidence import observation as prefix_observation
        prefix=prefix_observation(data,e.get('pcm_tx_prefix_marker_version',0),envelope)
        boards[serial]=dict(node=e['node'],selection=selection,envelope=envelope,layout=layout,prefix=prefix,
            original_checks=original['boards'][serial]['checks'])
    checks=dict(common_open_event_map=maps['pair']['observation_pass'],
        both_owned_snapshots=all(x['envelope']['observation_pass'] for x in boards.values()),
        owned_prefix_observations=all(x['prefix']['observation_pass'] for x in boards.values()),
        clean_selected_boots=all(not x['selection']['has_failure_or_exception'] for x in boards.values()))
    roles=[x['envelope'].get('owner',{}).get('role') for x in boards.values()]
    checks['opposite_native_roles']=set(roles)=={0,1}
    directions=[];serials=list(boards)
    for sender,receiver in ((serials[0],serials[1]),(serials[1],serials[0])):
        a=boards[sender];b=boards[receiver];tx=next((x for x in a['layout']['records'] if x['kind']==0),None)
        rx=next((x for x in b['layout']['records'] if x['kind']==1),None)
        row=dict(sender=sender,receiver=receiver,classification='UNKNOWN',paired=False,formal_delivery_proven=False)
        if tx and rx and all(checks.values()):
            # Exactly the receive_identity() native extraction, NOT header B0.
            ordinal=(rx['control']>>3)&31;counter=rx['counter']+ordinal
            rx_owner=b['envelope']['owner'];owner=a['envelope']['owner']
            pair_ok=(tx['counter']==counter<2**39 and ordinal==tx['control']&31==0 and
                rx['generation']==rx_owner['generation'] and rx['handle']==rx_owner['handle'] and
                tx['length']==rx['length']==owner['length'])
            row.update(tx_generation=tx['generation'],tx_source_generation=owner['source_generation'],
                tx_ticket=tx['ticket'],tx_counter=tx['counter'],rx_generation=rx['generation'],
                rx_epoch=rx['epoch'],rx_base=rx['counter'],rx_ordinal=ordinal,rx_event=rx['event'],paired=pair_ok)
            if pair_ok:
                length=tx['length'];sent=bytes.fromhex(tx['bytes_hex'])[:length];got=bytes.fromhex(rx['bytes_hex'])[:length]
                prefix=bytes.fromhex(a['envelope']['captures']['1']);plain=got==sent
                shifted=len(prefix)>=2 and got==prefix[-2:]+sent[:-2]
                row.update(classification='PURE_PCM_MATCH' if plain else 'OWNED_PREFIX2_PLUS_TRUNCATED_PCM' if shifted else 'CONTENT_MISMATCH',
                    native_pcm_match=plain,prefix2_plus_truncated_match=shifted,owned_prefix_hex=prefix.hex(),
                    sent_sha256=hashlib.sha256(sent).hexdigest(),received_sha256=hashlib.sha256(got).hexdigest(),bytes=length)
                # This endpoint's SAMPLE is emitted only after the task RX
                # callback's complete pattern validation. Its sequence is the
                # adapter's public16-bit counter, NOT a decoded wire SDU byte.
                # Public TX/RX share this endpoint context generation; compare
                # with the RECEIVER's public source-generation, not native/RX
                # epochs or the peer's independent generation numbers.
                rows=re.findall(rb'^\[AUDIOPCM\] SAMPLE seq=(\d+) frame=(\d+) bytes=(\d+) crc=([0-9a-f]{8}) quality=(\d+) capture_us=(\d+) generation=(\d+) irq=0\r?$',selected[receiver],re.M)
                matches=[dict(sequence=int(s),frame=int(f),length=int(n),crc=int(c,16),quality=int(q),captured_us=int(u),generation=int(g))
                    for s,f,n,c,q,u,g in rows if int(s)==(counter&65535) and int(n)==length and
                    int(c,16)==zlib.crc32(got) and int(g)==rx_owner['source_generation'] and int(u)>0]
                row['formal_delivery_proven']=bool(plain and counter<65536 and len(matches)==1 and
                    len(rows)==selected[receiver].count(b'[AUDIOPCM] SAMPLE '))
                row['formal_callback_sample']=matches[0] if row['formal_delivery_proven'] else None
                row['sink_per_frame_proven']=False
        directions.append(row)
    checks['both_first_captures_paired']=all(x['paired'] for x in directions)
    return dict(version=1,scope='First native-buffer correlation plus separately matched first formal callback digest; an observation may prove FAILURE; no whole-stream/playout/air acceptance',
        source=str(path.resolve()),checks=checks,observation_pass=all(checks.values()),
        both_native_pcm_match=all(x.get('native_pcm_match',False) for x in directions),directions=directions,
        both_first_formal_callbacks_matched=all(x['formal_delivery_proven'] for x in directions),
        original_control_pass=original['pass'],map_pair=maps['pair'],boards=boards,
        header_owner_proven=False,physical_fetch_mechanism_proven=False,full_acceptance=False)


def linked_rx_status(assembly,build):
    """Selected exact call edges; not complete CFG/IRQ cost or RF semantics."""
    from kernel_context_evidence import image_layout,selected_functions,_sites
    layout=image_layout(build)
    names=('ws63_native_iob_rx_phase_record','ws63_rx_status_record','tx_ledger_report',
           'rx_status_report','ws63_native_iob_rx_status_read')
    fs=selected_functions(layout,assembly,names)
    edges=(('ws63_native_iob_rx_phase_record','ws63_rx_status_record'),
           ('tx_ledger_report','rx_status_report'),('rx_status_report','ws63_native_iob_rx_status_read'))
    checks={a+'->'+b:bool(_sites(fs[a]['instructions'],b)) for a,b in edges}
    if not all(checks.values()):raise ValueError('missing RX status observation call edge: '+repr(checks))
    return dict(version=1,checks=checks,functions=fs,elf_sha256=layout['elf_sha256'],
        scope='Selected exact call edges only; no complete CFG/IRQ cost, descriptor meaning, RF or application acceptance',full_acceptance=False)


def rx_status_observation(data,version,generation=None,handle=None):
    """Native masked error-signature distribution; names/causality UNKNOWN."""
    from secure_pcm_evidence import _row
    if type(version) is not int or version not in (0,1):raise ValueError('typed RX status revision required')
    present=b'[AUDIOPCM] RX_STATUS' in data or b'rx_status=' in data
    if not version:return dict(version=0,observation_consistent=not present,distribution_complete=False,
        full_acceptance=False,scope='Legacy absence only; no error distribution')
    if type(generation) is not int or not 0<generation<2**32 or type(handle) is not int or not 0<=handle<65536:
        return dict(version=version,observation_consistent=False,distribution_complete=False,
            error='owned child generation/handle required',full_acceptance=False)
    fields='version result handle generation descriptors errors missing_done bins overflow saturated mask done irq'
    h=_row(data,'RX_STATUS',fields,'PCM')
    phase=_row(data,'RX_PHASE','result generation descriptors errors missing_done saturated irq','PCM')
    names=('i','signature','count','irq');bins=[]
    for match in re.finditer(rb'\[AUDIOPCM\] RX_STATUS_BIN ([^\r\n]+)\r?\n',data):
        raw=match[1].split();keys=[v.split(b'=')[0] for v in raw]
        if len(keys)!=len(set(keys)):continue
        d=dict(v.split(b'=',1) for v in raw if b'=' in v)
        if all(k.encode() in d and re.fullmatch(rb'\d+',d[k.encode()]) for k in names):
            bins.append({k:int(d[k.encode()]) for k in names})
    checks=dict(one_boot=len(re.findall(rb'\[AUDIOPCM\] BOOT [^\r\n]*\brx_status=1(?: |\r?\n)',data))==1 and data.count(b'rx_status=')==1,
        header=bool(h),complete_rows=len(bins)==data.count(b'[AUDIOPCM] RX_STATUS_BIN '),
        owner=False,native_phase=False,accounting=False,signatures=False)
    known_missing=0;bits={str(i):0 for i in range(14) if 0x3b3f&(1<<i)}
    if h:
        checks['owner']=h['version']==1 and h['result']==h['irq']==0 and h['generation']==generation and h['handle']==handle
        checks['native_phase']=bool(phase and phase['result']==phase['irq']==0 and phase['generation']==generation and
            all(phase[k]==h[k] for k in ('descriptors','errors','missing_done','saturated')))
        checks['signatures']=(h['mask']==0x3b3f and h['done']==0x8000 and h['saturated'] in (0,1) and
            0<=h['bins']<=8 and len(bins)==h['bins'] and len({v['signature'] for v in bins})==len(bins) and
            all(v['i']==i and 0<v['count']<2**32 and v['irq']==0 and 0<=v['signature']<=0xffff and
                not v['signature']&~0xbb3f and v['signature']!=0x8000 for i,v in enumerate(bins)))
        for v in bins:
            if not v['signature']&0x8000:known_missing+=v['count']
            for bit in bits:
                if v['signature']&(1<<int(bit)):bits[bit]+=v['count']
        checks['accounting']=(0<=h['missing_done']<=h['errors']<=h['descriptors']<2**32 and
            0<=h['overflow']<=h['errors'] and sum(v['count'] for v in bins)+h['overflow']==h['errors'] and
            (not h['overflow'] or h['bins']==8) and known_missing<=h['missing_done']<=known_missing+h['overflow'])
    consistent=all(checks.values())
    return dict(version=version,scope='Owned scheduled descriptor signatures only; not named CRC/MIC, RF loss, trustworthy error timestamps, formal PCM or root cause',
        checks=checks,header=h,bins=bins,error_bits_lower_bound=bits,
        observation_consistent=consistent,distribution_complete=bool(consistent and not h['overflow'] and not h['saturated']),
        full_acceptance=False)


if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    parser=argparse.ArgumentParser(description='Read-only native TX envelope correlation; never full PCM acceptance')
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--tx-envelope',type=Path,help='completed single-stream campaign directory')
    group.add_argument('--rx-envelope',type=Path,help='completed paired TX/RX envelope diagnostic directory')
    args=parser.parse_args()
    try:report=native_rx_envelope_campaign(args.rx_envelope) if args.rx_envelope else native_tx_envelope_pair(args.tx_envelope)
    except (OSError,ValueError,KeyError,TypeError,IndexError) as error:
        report=dict(error=str(error),observation_pass=False,full_acceptance=False)
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['observation_pass'] else 1)
