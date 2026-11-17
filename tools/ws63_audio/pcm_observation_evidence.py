"""Bounded callback-set and local/global pool evidence, never ACB attribution."""
import re
from pcm_profile import dimensions
from lifecycle_evidence import pcm_pdu_digest

PLAYOUT_REASONS='age order gap spacing cursor phase bounds argument'.split()


def native_tx_origin_observation(data,generation):
    """Four exact local source observations; no cross-board time conversion."""
    from secure_pcm_evidence import _row
    if type(generation) is not int or not 0<generation<2**32:
        raise ValueError('explicit owned native generation required')
    fields={
        'TX_ORIGIN':'slot generation source_generation ticket valid generated_us deadline_us submitted_us programmed_us irq',
        'SOURCE_SAMPLE':'slot generation ticket index generated_us before_us accepted_us irq',
        'SOURCE_SCHEDULE':'slot generation ticket index scheduled_us generated_us deadline_us irq',
        'TX_STARTUP':'slot parent generation ticket submitted_us programmed_us irq'}
    groups={};checks={'four_unique_records':True,'owned_identities':False,
        'exact_source_observation':False,'local_time_order':False,'unchanged_nominal_expiry':False}
    for name,names in fields.items():
        rows=re.findall(rb'^\[AUDIOPCM\] '+name.encode()+rb' ([^\r\n]+)\r?$',data,re.M)
        parsed=[_row(b'[AUDIOPCM] '+name.encode()+b' '+row+b'\n',name,names,'PCM') for row in rows]
        valid=(len(rows)==data.count(b'[AUDIOPCM] '+name.encode()+b' ')==4 and
            all(r is not None for r in parsed) and
            [r['slot'] for r in parsed]==list(range(4)) and len({r['ticket'] for r in parsed})==4)
        checks['four_unique_records'] &= valid
        groups[name]=parsed
    samples=[]
    if checks['four_unique_records']:
        identities=exact=order=expiry=True
        for o,s,c,t in zip(*(groups[k] for k in fields)):
            identities &= (o['generation']==t['parent']==generation and
                0<o['source_generation']==s['generation']==c['generation']==t['generation']<2**32 and
                0<o['ticket']==s['ticket']==c['ticket']==t['ticket']<2**32 and
                0<=s['index']==c['index']<2**32 and o['valid']==1 and
                o['irq']==s['irq']==c['irq']==t['irq']==0)
            exact &= (o['generated_us']==s['generated_us']==c['generated_us'] and
                o['submitted_us']==t['submitted_us'] and o['programmed_us']==t['programmed_us'])
            # Dispatch may preempt the submitting task before it observes the
            # API return. Do not invent accepted<=native-submitted ordering.
            order &= (all(0<=v<2**64 for r in (o,s,c,t) for k,v in r.items() if k.endswith('_us')) and
                c['scheduled_us']<=s['generated_us']<=s['before_us']<=s['accepted_us'] and
                o['generated_us']<=o['submitted_us']<=o['programmed_us']<o['deadline_us'])
            expiry &= o['deadline_us']==c['deadline_us']==c['scheduled_us']+100000
            samples.append({'ticket':o['ticket'],'source_generation':o['source_generation'],
                'scheduled_to_completion_observation_us':s['generated_us']-c['scheduled_us'],
                'completion_observation_to_native_submit_us':o['submitted_us']-o['generated_us'],
                'completion_observation_to_program_us':o['programmed_us']-o['generated_us']})
        checks.update(owned_identities=identities,exact_source_observation=exact,
            local_time_order=order,unchanged_nominal_expiry=expiry)
    return {'scope':'four task-side exact source-generation observations and original nominal expiry; post-generator clock read may include preemption, NOT generator CPU duration, radio calibration or end-to-end latency',
        'observation_pass':all(checks.values()),'checks':checks,'records':groups,
        'samples':samples,'full_acceptance':False}


def native_tx_counter_observation(data,new_packets,generation,stream_generation=None):
    """Normal-lifetime private counter window; NOT nonce/RF/application proof.

    Explicit stream_generation binds TX_STARTUP.parent separately. Absence
    retains the historical single-generation record contract/output shape.
    """
    from secure_pcm_evidence import _row
    if type(new_packets) is not int or new_packets not in (1,2):
        raise ValueError('explicit private1/2-new-PDU window required')
    if type(generation) is not int or not 0<generation<2**32:
        raise ValueError('explicit owned native generation required')
    if stream_generation is not None and (type(stream_generation) is not int or not 0<stream_generation<2**32):
        raise ValueError('explicit stream generation required')
    r=_row(data,'TX_COUNTER_SCOPE','generation groups quota_waits faults new_packets used batch_high descriptor_base wire_base irq','PCM')
    l=_row(data,'TX_LEDGER','generation valid submitted programmed returned collected cancelled expired security free queued inflight done irq','PCM')
    checks={'single_records':bool(r and l),'counter_bounds':False,'same_generation':False,
            'owned_window':False,'normal_resource_retirement':False,'four_distinct_samples':False}
    samples=[]
    rows=re.findall(rb'^\[AUDIOPCM\] TX_STARTUP ([^\r\n]+)\r?$',data,re.M)
    for row in rows:
        sample=_row(b'[AUDIOPCM] TX_STARTUP '+row+b'\n','TX_STARTUP',
            ('slot parent generation ticket raw packet wire irq' if stream_generation is not None else
             'slot generation ticket raw packet wire irq'),'PCM')
        if sample is not None:samples.append(sample)
    if r and l:
        checks['counter_bounds']=(all(0<=r[k]<2**32 for k in 'generation groups quota_waits faults'.split()) and
            all(0<=r[k]<2**39 for k in ('descriptor_base','wire_base')) and
            all(0<=l[k]<2**32 for k in 'submitted programmed returned collected cancelled expired security'.split()))
        checks['same_generation']=generation==r['generation']==l['generation'] and r['irq']==l['irq']==0
        checks['owned_window']=(r['new_packets']==new_packets and 1<=r['used']<=new_packets and
            1<=r['batch_high']<=new_packets and r['groups']>0 and r['faults']==0 and
            r['descriptor_base']==r['wire_base']+new_packets and r['wire_base']%new_packets==0 and
            r['descriptor_base']+new_packets<=2**39 and 0<l['programmed']<=r['groups']*new_packets)
        checks['normal_resource_retirement']=(l['valid']==1 and l['returned']==l['programmed'] and
            l['submitted']==l['collected']==l['returned']+l['cancelled']+l['expired']+l['security'] and
            l['free']==2 and l['queued']==l['inflight']==l['done']==0)
        checks['four_distinct_samples']=(len(samples)==len(rows)==data.count(b'[AUDIOPCM] TX_STARTUP ')==4 and
            [s['slot'] for s in samples]==list(range(4)) and len({s['ticket'] for s in samples})==4 and
            all((s['generation']==r['generation'] if stream_generation is None else
                 s['parent']==generation and s['generation']==stream_generation) and
                s['raw']==1 and s['irq']==0 and 0<s['ticket']<2**32 and
                0<=s['wire']<s['packet']<2**39 and s['packet']-s['wire']==new_packets for s in samples) and
            all(b['wire']>a['wire'] for a,b in zip(samples,samples[1:])))
    return {'scope':'normal private PDU window snapshot, safe retirement ledger and four raw counter witnesses; NOT every nonce capture, multi-SDU timing, air result or peer delivery',
            'observation_pass':all(checks.values()),'checks':checks,'record':r,'ledger':l,
            'samples':samples,'full_acceptance':False}


def pcm_open_preflight_observation(data,generation,epoch):
    """Last OPEN capture on ONE local clock; not a latency or causality proof."""
    from secure_pcm_evidence import _row
    if any(type(v) is not int or not 0<v<2**32 for v in (generation,epoch)):
        raise ValueError('explicit positive generation and OPEN epoch required')
    r=_row(data,'OPEN_PREFLIGHT','generation epoch checks reference entered_us observed_us sampled_us result irq','PCM')
    checks={'single_record':r is not None,'owned_epoch':False,'executed_task_snapshot':False,
            'counter_and_time_bounds':False,'clock_order_and_age':False,'translation_succeeded':False}
    if r:
        checks['owned_epoch']=r['generation']==generation and r['epoch']==epoch
        checks['executed_task_snapshot']=r['checks']>0 and r['irq']==0
        checks['counter_and_time_bounds']=(all(0<=r[k]<2**32 for k in 'generation epoch checks reference'.split()) and
            all(0<r[k]<2**64 for k in 'entered_us observed_us sampled_us'.split()) and
            -2**31<=r['result']<2**31 and r['reference']>0)
        checks['clock_order_and_age']=(r['sampled_us']>=r['entered_us'] and
            0<=r['sampled_us']-r['observed_us']<=100000)
        checks['translation_succeeded']=r['result']==0
    valid=bool(r and checks['counter_and_time_bounds'] and checks['executed_task_snapshot'])
    return {'scope':'last successful parent capture and local translation only; NOT native publication, air outcome, historical root cause or cross-board latency',
            'record_available':r is not None,'executed':bool(r and 0<r['checks']<2**32),
            'observation_pass':all(checks.values()),'checks':checks,'record':r,
            'reference_newer_than_entry':bool(r['observed_us']>r['entered_us']) if valid else None,
            'capture_elapsed_us':r['sampled_us']-r['entered_us'] if valid and r['sampled_us']>=r['entered_us'] else None,
            'reference_age_us':r['sampled_us']-r['observed_us'] if valid and r['sampled_us']>=r['observed_us'] else None,
            'full_acceptance':False}


def pcm_storage_observation(reset_data,capacity,capability='unchanged'):
    """Task storage report precedes PCM BOOT; caller supplies recorded reset window."""
    from secure_pcm_evidence import _row
    if type(capacity) is not int or capacity not in (640,1440):raise ValueError('explicit storage capacity required')
    if capability not in ('unchanged','pcm1440-experimental') or capability!='unchanged' and capacity!=1440:
        raise ValueError('explicit storage/capability selection required')
    r=_row(reset_data,'STORAGE','pcm_pool_max_sdu tx_slots rx_slots irq','PCM')
    boot=reset_data.find(b'[AUDIOPCM] BOOT ');position=reset_data.find(b'[AUDIOPCM] STORAGE ')
    checks={'one_record':r is not None,'single_boot_after_storage':
        reset_data.count(b'[AUDIOPCM] BOOT ')==1 and 0<=position<boot,
        'reported_storage_matches':bool(r and r['pcm_pool_max_sdu']==capacity and
            r['tx_slots']==8 and r['rx_slots']==12 and r['irq']==0 and r.get('capability')==capability)}
    return {'scope':'reported task storage ABI in recorded reset epoch only; NOT allocation bounds, free slots, image attestation or radio capability',
            'record_available':r is not None,'observation_pass':all(checks.values()),
            'checks':checks,'record':r,'full_acceptance':False}


def pcm1440_observation(data,role,expected_format):
    """Formal callback counts + four CRC witnesses, NOT full RF acceptance."""
    import zlib
    from secure_pcm_evidence import _row
    contract={'sample_rate_hz':48000,'interval_us':10000,'sdu_bytes':1440,'bits':24,
              'channels':1,'signed_samples':1,'little_endian':1}
    if (type(role) is not int or role not in (0,1) or type(expected_format) is not dict or
        expected_format!=contract or any(type(v) is not int for v in expected_format.values())):
        raise ValueError('explicit mono48k24/10ms/1440B metadata required')
    tags={'FORMAT':'rate_hz bits channels signed bytes period_us pcm_1440_session irq',
          'TRACE':'generation origin_us end_us samples irq',
          'END':'node fault submitted received consumed bad duplicate zero irq',
          'STATS':'rx_bytes tx_used rx_used credits'}
    records={k:_row(data,k,v,'PCM') for k,v in tags.items()}
    pattern=rb'^\[AUDIOPCM\] SAMPLE seq=(\d+) frame=(\d+) bytes=(\d+) crc=([0-9a-f]{8}) quality=(\d+) capture_us=(\d+) generation=(\d+) irq=0\r?$'
    raw=re.findall(pattern,data,re.M);samples=[]
    for seq,frame,length,crc,quality,at,gen in raw:
        seq,frame,length,quality,at,gen=map(int,(seq,frame,length,quality,at,gen))
        base=0x8002 if role==0 else 0x1001
        # Independent Python byte packing; no call to firmware's generator or
        # inverse. Body size is fixed by the explicit mono candidate contract.
        first=base+frame*480
        crc_expected=zlib.crc32(b''.join(((first+i)&0xffffff).to_bytes(3,'little') for i in range(480)))
        samples.append({'sequence':seq,'frame':frame,'bytes':length,'quality':quality,'capture_us':at,
                        'generation':gen,'crc':int(crc,16),'expected_crc':crc_expected})
    checks={'complete_single_records':all(r is not None for r in records.values()),
            'format_matches':False,'callback_byte_accounting':False,'formal_counts_and_pool_drain':False,'trace_identity':False,
            'four_callback_crc_witnesses':False}
    f,t,e,s=(records[k] for k in tags)
    if f:
        checks['format_matches']=all(f[k]==v for k,v in {'rate_hz':48000,'bits':24,'channels':1,'signed':1,
            'bytes':1440,'period_us':10000,'pcm_1440_session':1,'irq':0}.items()) and f.get('endian')=='LE'
    if e and s:
        checks['callback_byte_accounting']=(e['node']==role+1 and e['bad']==e['duplicate']==e['irq']==0 and
            0<=e['consumed']<=e['received']<2**32 and 0<=e['submitted']<2**32 and 0<=e['zero']<2**32 and
            s['rx_bytes']==e['received']*1440)
        checks['formal_counts_and_pool_drain']=(e['node']==role+1 and e['fault']==e['bad']==e['duplicate']==e['irq']==0 and
            4<=e['received']<2**32 and 0<e['consumed']<=e['received'] and 0<e['submitted']<2**32 and
            0<=e['zero']<2**32 and s['rx_bytes']==e['received']*1440 and s['tx_used']==s['rx_used']==0 and s['credits']==2)
    if t:
        checks['trace_identity']=(0<t['generation']<2**32 and 0<t['origin_us']<t['end_us']<2**64 and t['samples']==4 and t['irq']==0)
        checks['four_callback_crc_witnesses']=(len(samples)==len(re.findall(rb'\[AUDIOPCM\] SAMPLE ',data))==4 and
            len({(x['generation'],x['sequence']) for x in samples})==4 and
            len({x['frame'] for x in samples})==4 and all(
                x['generation']==t['generation'] and 0<=x['sequence']<65536 and 0<=x['frame']<524288 and
                x['bytes']==1440 and 0<=x['quality']<=2 and t['origin_us']<=x['capture_us']<=t['end_us'] and
                x['crc']==x['expected_crc'] for x in samples))
    format_counts=checks['format_matches'] and checks['callback_byte_accounting']
    elapsed=records['TRACE']['end_us']-records['TRACE']['origin_us'] if checks['trace_identity'] else None
    callback_bytes=records['STATS']['rx_bytes'] if format_counts else None
    return {'scope':'single formal1440B callback epoch, application byte/error counts and four independent CRC witnesses; NOT every payload capture, latency, delivery-rate, security or M5 acceptance',
            'observation_pass':all(checks.values()),'checks':checks,'records':records,'samples':samples,
            'formal_callback_bytes':callback_bytes,
            'valid_consumed_business_bytes':records['END']['consumed']*1440 if format_counts else None,
            'local_trace_elapsed_us':elapsed,
            'formal_callback_bytes_per_s_local_tcxo':callback_bytes*1000000/elapsed if elapsed and callback_bytes is not None else None,
            'rate_scope':'callback bytes over this board\'s TRACE interval; nominal uncalibrated local TCXO, not steady-state/RF throughput or cross-board time',
            'zero_filled':records['END']['zero'] if records['END'] else None,'full_acceptance':False}


def native_rx_flow_observation(data):
    """Local descriptor/copy/admission times; never formal delivery or RF time."""
    from secure_pcm_evidence import _row
    fields={'RX_FLOW':'result polls busy descriptors queued dequeued admitted stale saturated generation handle event length first_stale_gate last_gate irq',
        'RX_FLOW_RADIO':'descriptor_first_us descriptor_last_us queue_first_us queue_last_us descriptor_last_event irq',
        'RX_FLOW_HOST':'poll_first_us poll_last_us dequeue_first_us dequeue_last_us admit_first_us admit_last_us stale_first_us stale_last_us irq',
        'RX_NATIVE':'descriptors queued delivered stale used irq'}
    records={k:_row(data,k,v,'PCM') for k,v in fields.items()}
    checks={'complete_single_records':all(r is not None for r in records.values()),
        'task_and_widths':False,'queue_accounting':False,'native_accounting':False,'local_clock_order':False}
    extension=_row(data,'RX_DRAIN_NATIVE','version blocked_descriptors discarded_copies irq','PCM')
    max_gate=6
    if b'[AUDIOPCM] RX_DRAIN_NATIVE ' in data:
        checks['pause_extension']=bool(extension and set(extension)==set('version blocked_descriptors discarded_copies scope irq'.split()) and
            extension['version']==1 and extension['irq']==0 and extension['scope']=='component-lifetime-not-air' and
            all(0<=extension[k]<2**32 for k in ('blocked_descriptors','discarded_copies')))
        if checks['pause_extension']:max_gate=7
    f,r,h,n=(records[k] for k in fields)
    if checks['complete_single_records']:
        counters='polls busy descriptors queued dequeued admitted stale'.split()
        checks['task_and_widths']=(f['result']==f['saturated']==f['irq']==r['irq']==h['irq']==n['irq']==0 and
            all(0<=f[k]<2**32 for k in counters) and 0<=f['generation']<2**32 and
            0<=f['handle']<65535 and 0<=f['event']<65536 and 0<=r['descriptor_last_event']<65536 and
            0<=f['length']<=1440 and 0<=f['first_stale_gate']<=max_gate and 0<=f['last_gate']<=max_gate)
        checks['queue_accounting']=(f['admitted']+f['stale']==f['dequeued']<=f['queued'] and
            bool(f['stale'])==bool(f['first_stale_gate']) and
            (f['last_gate']<=max_gate if f['stale'] else f['last_gate']==0) and
            (f['generation']>0 and f['length']>0 if f['queued'] else
             f['generation']==f['handle']==f['event']==f['length']==0))
        checks['native_accounting']=(f['descriptors']==n['descriptors'] and f['queued']==n['queued'] and
            f['admitted']==n['delivered'] and f['stale']<=n['stale'] and f['queued']-f['dequeued']==n['used'])
        pairs=((r,'descriptor',f['descriptors']),(r,'queue',f['queued']),(h,'poll',f['polls']),
               (h,'dequeue',f['dequeued']),(h,'admit',f['admitted']),(h,'stale',f['stale']))
        valid=all(0<x[k+'_first_us']<=x[k+'_last_us']<2**64 if count else
                  x[k+'_first_us']==x[k+'_last_us']==0 for x,k,count in pairs)
        if f['dequeued']:
            valid=valid and f['polls']>0 and r['queue_first_us']<=h['dequeue_first_us'] and h['poll_first_us']<=h['dequeue_first_us']
            for tag,count in (('admit',f['admitted']),('stale',f['stale'])):
                if count:valid=valid and h['dequeue_first_us']<=h[tag+'_first_us']<=h[tag+'_last_us']<=h['dequeue_last_us']
        checks['local_clock_order']=valid
    consistent=all(checks.values())
    return {'scope':'local component-lifetime descriptor processing, copy completion and task admission only; NOT RF timestamp, application delivery, calibrated E2E or root cause',
        'observation_consistent':consistent,'checks':checks,'records':records,'full_acceptance':False,
        'first_queue_to_dequeue_us':h['dequeue_first_us']-r['queue_first_us'] if consistent and f['dequeued'] else None,
        'first_stale_gate_name':{0:'none',1:'binding_missing',2:'fault_already_latched',3:'stop_requested',
            4:'generation_mismatch',5:'child_not_live',6:'parent_not_live',7:'component_admission_paused'}.get(f['first_stale_gate']) if f else None}


def layered_pcm_observation(data, role):
    """One retired, unfragmented epoch: reconcile counters, never infer RF ACK."""
    from secure_pcm_evidence import _row
    if type(role) is not int or role not in (0,1):
        raise ValueError('role must be G0/T1')
    fields={
        'END':'node fault submitted received consumed bad duplicate zero irq',
        'TX_LEDGER':'generation valid submitted programmed returned cancelled expired security collected free queued inflight done irq',
        'RX_NATIVE':'descriptors errors valid queued delivered released overflow invalid stale used irq',
        'RX_SERVICE':'seen foreign prestart stopped faulted stale invalid pushed push_failed irq',
        'RX_RADIO_DELIVERY':'generation dropped resyncs lost irq',
        'RX_PERIODIC':'fragments accepted delivered duplicates stale invalid expired overflow cancelled used irq',
        'RX_PERIODIC_TOTAL':'epochs active accepted delivered duplicates stale invalid expired overflow cancelled used irq',
        'RX_PUBLIC':'ingress accepted delivered consumed reject_state reject_stale reject_invalid reject_late reject_duplicate reject_full cancel_before cancel_after expire_before expire_after used irq',
        'CONSUMPTION':'consumed zero skipped expired verified unverified local_max_us calibrated_max_us irq',
        'SERVICE_CHANNEL_RETIRED':'generation fault owner_fault native tx rx associated queued inflight term_queued term_ack term_rx term_failed rx_used txpd buffers irq',
    }
    records={tag:_row(data,tag,names,'CTRL' if tag=='SERVICE_CHANNEL_RETIRED' else 'PCM')
             for tag,names in fields.items()}
    checks={'single_complete_records':all(r is not None for r in records.values()),
            'counter_bounds_and_task_context':False,'single_retired_epoch':False,
            'tx_resource_accounting':False,'native_rx_drain':False,
            'service_partition':False,'unfragmented_periodic_delivery':False,
            'public_ingress_partition':False,'public_callback_partition':False,
            'public_consumption_partition':False,'formal_endpoint_counts':False}
    if checks['single_complete_records']:
        end,tx,native,service,radio,periodic,total,public,sink,retired=(records[t] for t in fields)
        checks['counter_bounds_and_task_context']=(
            all(r['irq']==0 and all(0<=r[k]<2**64 for k in fields[tag].split())
                for tag,r in records.items()) and
            all(all(r[k]<2**32 for k in fields[tag].split()) for tag,r in records.items()
                if tag not in ('RX_PUBLIC','CONSUMPTION','RX_PERIODIC_TOTAL')))
        checks['single_retired_epoch']=(
            end['node']==role+1 and end['fault']==retired['fault']==retired['owner_fault']==0 and
            0<tx['generation']==radio['generation']==retired['generation']<2**32 and
            total['epochs']==1 and total['active']==0 and
            all(retired[k]==0 for k in 'native tx rx associated queued inflight term_failed rx_used txpd buffers'.split()) and
            retired['term_ack']+retired['term_rx']>0)
        checks['tx_resource_accounting']=(tx['valid']==1 and tx['free']==2 and
            tx['queued']==tx['inflight']==tx['done']==0 and tx['returned']==tx['programmed'] and
            tx['submitted']==tx['collected']==tx['returned']+tx['cancelled']+tx['expired']+tx['security'] and
            end['submitted']==tx['submitted'])
        checks['native_rx_drain']=(native['descriptors']==native['valid']+native['errors'] and
            native['queued']==native['delivered']==native['released']==service['seen'] and
            native['used']==native['overflow']==native['invalid']==native['stale']==0)
        checks['service_partition']=(service['seen']==radio['dropped']+
            sum(service[k] for k in 'foreign prestart stopped faulted stale invalid pushed push_failed'.split()))
        # For one PDU per SDU, these counters share a unit. Do not reuse this
        # equality for fragmented/expired/invalid callbacks or multiple epochs.
        checks['unfragmented_periodic_delivery']=(periodic['fragments']==1 and
            all(total[k]==periodic[k] for k in 'accepted delivered duplicates stale invalid expired overflow cancelled used'.split()) and
            total['accepted']==total['delivered']==service['pushed']==public['ingress'] and
            all(total[k]==0 for k in 'duplicates stale invalid expired overflow cancelled used'.split()) and
            service['push_failed']==0)
        checks['public_ingress_partition']=(public['ingress']==public['accepted']+
            sum(public[k] for k in 'reject_state reject_stale reject_invalid reject_late reject_duplicate reject_full'.split()))
        checks['public_callback_partition']=(public['used']==0 and public['accepted']==
            public['delivered']+public['cancel_before']+public['expire_before'])
        checks['public_consumption_partition']=(public['used']==0 and public['delivered']==
            public['consumed']+public['cancel_after']+public['expire_after'])
        checks['formal_endpoint_counts']=(end['received']==public['delivered'] and
            end['consumed']==public['consumed']==sink['consumed']==sink['verified']+sink['unverified'] and
            end['zero']==sink['zero'] and sink['expired']<=sink['zero'] and
            (sink['verified']>0 or sink['calibrated_max_us']==0))
    complete=all(checks.values())
    return {'scope':'single normal retired unfragmented epoch counter reconciliation only; NOT delivery ratio, RF result, calibrated E2E or full acceptance',
            'role':role,'accounting_consistent':complete,'checks':checks,'records':records,
            'formal_content_clean':bool(complete and records['END']['bad']==records['END']['duplicate']==0),
            'no_native_rx_errors':bool(complete and records['RX_NATIVE']['errors']==0),
            'no_zero_fill':bool(complete and records['CONSUMPTION']['zero']==0),
            'tx_air_result':'UNCONFIRMED','full_acceptance':False}


def _playout_sample_reason(r):
    """Recompute the first failed bound using only captured local inputs."""
    period=r['period_us'];arrival=r['arrival_us'];now=r['observed_us'];due=r['due_us']
    limit=2**64-1
    if period not in (10000,20000):return None
    if now<arrival or now-arrival>period or arrival>limit-60000:return 0
    if not r['previous_valid']:return None  # An anchor is accepted, not ignored.
    steps=(r['sequence']-r['previous_sequence'])&65535
    if not steps or steps>=32768 or arrival<=r['previous_us']:return 1
    if steps>32 or arrival-r['previous_us']>1000000:return 2
    expected=steps*period
    if abs(arrival-r['previous_us']-expected)>period//2+expected//100:return 3
    ahead=(r['sequence']-r['next_sequence'])&65535
    if ahead>32 or due<=now or due>limit-ahead*period:return 4
    error=arrival+60000-(due+ahead*period)
    if abs(error)>period//2:return 5
    total=error+r['fraction'];step=abs(total)//64
    if total<0:step=-step  # C signed division truncates toward zero.
    step=max(-period//1000,min(period//1000,step))
    if (step<0 and -step>=due-now) or (step>0 and due>limit-step):return 6
    return None


def playout_sample_observation(data):
    """First-per-reason value snapshots, not every failure or RF timing."""
    fields='reason generation observation period_us sequence next_sequence previous_sequence previous_valid fraction arrival_us observed_us previous_us due_us'.split()
    pattern=(r'\[AUDIOPCM\] PLAYOUT_SAMPLE '+' '.join(f+r'=(-?\d+)' for f in fields)+r' irq=0\r?\n').encode()
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    scopes=re.findall(rb'\[AUDIOPCM\] PLAYOUT_SAMPLE_SCOPE capacity=8 stored=(\d+) query_errors=(\d+) scope=core-lifetime-first-per-reason irq=0\r?\n',data)
    counts=re.findall((r'\[AUDIOPCM\] PLAYOUT_REJECT '+' '.join(n+r'=(\d+)' for n in PLAYOUT_REASONS)+r' scope=local-phase-only irq=0\r?\n').encode(),data)
    totals=re.findall(rb'\[AUDIOPCM\] PLAYOUT_CLOCK observations=(\d+) ignored=(\d+) [^\r\n]* irq=0\r?\n',data)
    checks={'scope':len(scopes)==data.count(b'[AUDIOPCM] PLAYOUT_SAMPLE_SCOPE ')==1,
            'complete_rows':len(rows)==data.count(b'[AUDIOPCM] PLAYOUT_SAMPLE '),
            'counter_records':len(counts)==data.count(b'[AUDIOPCM] PLAYOUT_REJECT ')==1 and
                len(totals)==data.count(b'[AUDIOPCM] PLAYOUT_CLOCK ')==1,
            'capacity_and_query':False,'reason_coverage':False,'field_bounds':True,'reason_reproduced':True}
    if len(scopes)==1:
        checks['capacity_and_query']=int(scopes[0][0])==len(rows)<=8 and int(scopes[0][1])==0
    if len(counts)==len(totals)==1:
        values=list(map(int,counts[0]));observations,ignored=map(int,totals[0])
        checks['reason_coverage']=(all(v<2**64 for v in values) and 0<=ignored<=observations<2**64 and
            sum(values)==ignored and len({r['reason'] for r in rows})==len(rows) and
            {r['reason'] for r in rows}=={i for i,v in enumerate(values) if v} and
            len({r['observation'] for r in rows})==len(rows) and
            all(0<r['observation']<=observations for r in rows))
    for r in rows:
        bounded=(0<=r['reason']<8 and 0<r['generation']<2**32 and 0<r['observation']<2**64 and
            r['period_us'] in (10000,20000) and r['previous_valid'] in (0,1) and -63<=r['fraction']<=63 and
            all(0<=r[f]<65536 for f in ('sequence','next_sequence','previous_sequence')) and
            all(0<=r[f]<2**64 for f in ('arrival_us','observed_us','previous_us','due_us')))
        checks['field_bounds'] &= bounded
        found=_playout_sample_reason(r) if bounded else None
        checks['reason_reproduced'] &= found==r['reason'] and found is not None
        r['recomputed_reason']=None if found is None else PLAYOUT_REASONS[found]
        ahead=(r['sequence']-r['next_sequence'])&65535
        r['projected_phase_error_us']=(r['arrival_us']+60000-r['due_us']-ahead*r['period_us']) if bounded and ahead<=32 else None
    return {'scope':'first rejection per reason during core lifetime; local pre-adjust inputs only, NOT full error trace, RF or calibrated E2E',
            'pass':all(checks.values()),'checks':checks,'rows':rows,'full_acceptance':False}


def consumption_observation(data):
    """Full-width lifetime accounting; not a calibrated/complete PCM verdict."""
    names='consumed zero skipped expired verified unverified local_max_us calibrated_max_us'.split()
    pattern=(r'\[AUDIOPCM\] CONSUMPTION '+' '.join(n+r'=(\d+)' for n in names)+
             r' scope=core-lifetime irq=0\r?\n').encode()
    rows=[dict(zip(names,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    public=re.findall(rb'\[AUDIOPCM\] RX_PUBLIC [^\r\n]* consumed=(\d+) [^\r\n]* irq=0\r?\n',data)
    checks={'one_record':len(rows)==data.count(b'[AUDIOPCM] CONSUMPTION ')==1,
            'public_row':len(public)==data.count(b'[AUDIOPCM] RX_PUBLIC ')==1,
            'partition':False,'public_consumed':False}
    if len(rows)==1:
        r=rows[0]
        checks['partition']=(all(v<2**64 for v in r.values()) and
            r['consumed']==r['verified']+r['unverified'] and r['expired']<=r['zero'] and
            (r['verified']!=0 or r['calibrated_max_us']==0))
        checks['public_consumed']=len(public)==1 and r['consumed']==int(public[0])
    valid=all(checks.values())
    return {'scope':'core lifetime consumption accounting; zero fill and skipped slots are NOT delivered PCM; no E2E clock proof',
            'pass':valid,'checks':checks,'rows':rows,'full_acceptance':False,
            'no_skipped_consumption':valid and rows[0]['skipped']==0,
            'no_zero_fill':valid and rows[0]['zero']==0}


def playout_clock_observation(data, enabled, period_us=10000):
    """Single reported PCM epoch, local slew accounting only; not clock proof."""
    fields=('observations','ignored','advance_us','delay_us')
    pattern=(r'\[AUDIOPCM\] PLAYOUT_CLOCK '+' '.join(f+r'=(\d+)' for f in fields)+
             r' scope=local-phase-only irq=0\r?\n').encode()
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    policies=re.findall(rb'pcm_playout_policy=([a-z0-9-]+)',data)
    expected=b'bounded-local-phase-v1' if enabled else b'fixed'
    checks={'supported_period':period_us in (10000,20000),
            'one_record':len(rows)==data.count(b'[AUDIOPCM] PLAYOUT_CLOCK ')==1,
            'declared_policy':policies==[expected],
            'bounded_counts':bool(rows) and all(all(0<=r[f]<2**64 for f in fields) and
                r['ignored']<=r['observations'] and
                r['advance_us']+r['delay_us']<=(r['observations']-r['ignored'])*(period_us//1000)
                for r in rows),
            'fixed_is_fixed':enabled or all(not any(r.values()) for r in rows)}
    result={'scope':'receiver-local phase observation and slew bounds only; NOT calibrated E2E, RF or PCM quality',
            'checks':checks,'rows':rows,'full_acceptance':False}
    # Older firmware has no reason partition. Keep its report unchanged; a
    # present partition must be complete and balance the existing ignored sum.
    if b'[AUDIOPCM] PLAYOUT_REJECT ' in data:
        names=PLAYOUT_REASONS
        pattern=(r'\[AUDIOPCM\] PLAYOUT_REJECT '+' '.join(n+r'=(\d+)' for n in names)+
                 r' scope=local-phase-only irq=0\r?\n').encode()
        reasons=[dict(zip(names,map(int,m.groups()))) for m in re.finditer(pattern,data)]
        checks['reject_partition']=(len(reasons)==data.count(b'[AUDIOPCM] PLAYOUT_REJECT ')==len(rows)==1 and
            all(v<2**64 for v in reasons[0].values()) and sum(reasons[0].values())==rows[0]['ignored'])
        result['reject_rows']=reasons
    result['pass']=all(checks.values())
    return result


def source_rejection_observation(data, policy='half', observed_origin=False):
    """Post-rejection task snapshots, not atomic failure/airtime/clock proof."""
    if type(observed_origin) is not bool:raise ValueError('explicit source clock semantics required')
    scope=re.findall(rb'\[AUDIOPCM\] SOURCE_REJECT_SCOPE records=(\d+) rejected=(\d+) capacity=8 irq=0\r?\n',data)
    names='slot generation index period_us result generated_us attempted_us observed_us tx_used credits reference_result producer_us due_us'.split()
    pattern=rb'\[AUDIOPCM\] SOURCE_REJECT '+b' '.join(k.encode()+rb'=(-?\d+)' for k in names)+rb' irq=0\r?\n'
    rows=[dict(zip(names,map(int,m))) for m in re.findall(pattern,data)]
    ends=re.findall(rb'\[AUDIOPCM\] END [^\r\n]* rejected=(\d+) ',data)
    checks={'one_scope':len(scope)==data.count(b'[AUDIOPCM] SOURCE_REJECT_SCOPE ')==1,
            'complete_records':len(rows)==data.count(b'[AUDIOPCM] SOURCE_REJECT '),
            'bounded_counts':False,'fields':True,'reference':policy in ('half','lead5ms20'),'source_order':True}
    origin=None
    if observed_origin:
        from secure_pcm_evidence import _row
        origin=_row(data,'SOURCE_ORIGIN','generation origin_us pending waiting period_us irq','PCM')
        checks['observed_origin_identity']=(not rows or bool(origin and origin['irq']==origin['pending']==origin['waiting']==0 and
            0<origin['generation']<2**32 and 0<=origin['origin_us']<2**64))
    if len(scope)==len(ends)==1:
        count,total=map(int,scope[0])
        checks['bounded_counts']=count==len(rows)==min(total,8) and total==int(ends[0])<=0xffffffff
    for i,r in enumerate(rows):
        period=r['period_us'];g=r['generated_us'];before=r['attempted_us'];after=r['observed_us']
        checks['fields'] &= (r['slot']==i and 0<r['generation']<=0xffffffff and
            0<=r['index']<=0xffffffff and period in (10000,20000) and
            -13<=r['result']<0 and -13<=r['reference_result']<=0 and
            (0<=g if observed_origin else 0<g) and g<=before<=after<1<<64 and g>=r['index']*period and
            0<=r['tx_used']<=2 and 0<=r['credits']<=2 and r['tx_used']+r['credits']==2)
        if i:
            old=rows[i-1]
            checks['source_order'] &= (r['generation']>=old['generation'] and
                (r['generation']!=old['generation'] or (r['index']>old['index'] and period==old['period_us'] and
                    (g>old['generated_us'] if observed_origin else
                     g-old['generated_us']==(r['index']-old['index'])*period))) and
                before>=old['observed_us'])
        if observed_origin and origin:
            nominal=origin['origin_us']+r['index']*period
            checks['observed_origin_identity'] &= (origin['generation']==r['generation'] and
                origin['period_us']==period and nominal<=g and nominal<2**64)
            r['nominal_to_generation_observation_us']=g-nominal
        lead=5000 if policy=='lead5ms20' else period//2
        checks['reference'] &= policy in ('half','lead5ms20') and (policy!='lead5ms20' or period==20000)
        if r['reference_result']==0:
            checks['reference'] &= (0<r['producer_us']<=after and 0<r['due_us']<1<<64 and
                r['due_us']-r['producer_us'] in (period-lead,2*period-lead))
        else:
            checks['reference'] &= r['producer_us']==r['due_us']==0
        r['observation_span_us']=after-before
        r['producer_age_at_observation_us']=after-r['producer_us'] if r['reference_result']==0 else None
        # It is legitimate to be preempted after the read-only query. A due
        # time now in the past is evidence, not permission to move the source.
        r['preparation_due_delta_us']=r['due_us']-after if r['reference_result']==0 else None
    return {'pass':all(checks.values()),'checks':checks,'rows':rows,
            'scope':'first eight post-rejection local task snapshots; public pool and producer preparation reference only, not atomic cause, native slot identity, RF opportunity, calibrated E2E or PCM acceptance'}


def retired_credit_gap_observation(data,native_generation,stream_generation,pcm_bytes):
    """Join one retained ticket interval to same-board refusal observations."""
    from secure_pcm_evidence import _row
    if (any(type(g) is not int or not 0<g<2**32 for g in (native_generation,stream_generation)) or
        type(pcm_bytes) is not int or pcm_bytes not in (320,640,1440)):
        raise ValueError('explicit native/stream generation and supported observation size required')
    r=_row(data,'TX_RESIDENCY','generation samples invalid ticket bytes event submitted_us programmed_us returned_us collected_us result irq','PCM')
    ledger=_row(data,'TX_LEDGER','generation valid submitted programmed returned collected cancelled expired security free queued inflight done irq','PCM')
    scope=_row(data,'TX_STARTUP_SCOPE','parent generation count irq','PCM')
    rejected=source_rejection_observation(data,observed_origin=True)
    checks={'unique_records':bool(r and ledger and scope),'owned_generations':False,
        'retirement_ledger':False,'sample_bounds':False,'source_records':rejected['pass'],
        'observed_source_contract':native_tx_origin_observation(data,native_generation)['observation_pass']}
    origin=None
    if b'[AUDIOPCM] TX_RESIDENCY_ORIGIN ' in data:
        origin=_row(data,'TX_RESIDENCY_ORIGIN','generation source_generation ticket valid irq','PCM')
        checks['sample_generation_record']=bool(origin and r and origin['irq']==0 and origin['valid']==1 and
            origin['generation']==native_generation and origin['ticket']==r['ticket'] and
            0<origin['source_generation']<=stream_generation)
    if r and ledger and scope:
        checks['owned_generations']=(scope['parent']==r['generation']==ledger['generation']==native_generation and
            scope['generation']==stream_generation and scope['count']==4 and scope['irq']==r['irq']==ledger['irq']==0 and
            all(row['generation']==stream_generation for row in rejected['rows']))
        checks['retirement_ledger']=(ledger['valid']==1 and ledger['free']==2 and
            ledger['queued']==ledger['inflight']==ledger['done']==0 and
            0<r['samples']==ledger['returned']==ledger['programmed']<2**32 and
            ledger['submitted']==ledger['collected']==ledger['returned']+ledger['cancelled']+ledger['expired']+ledger['security'] and
            all(0<=ledger[k]<2**32 for k in ('submitted','collected','cancelled','expired','security')))
        checks['sample_bounds']=(r['invalid']==0 and r['bytes']==pcm_bytes and 0<r['ticket']<2**32 and
            0<=r['event']<65536 and r['result'] in (-14,-9) and
            0<=r['submitted_us']<=r['programmed_us']<=r['returned_us']<=r['collected_us']<2**64)
    witnesses=[]
    if all(checks.values()):
        for row in rejected['rows']:
            t=row['attempted_us']
            if (row['result']==-5 and row['tx_used']==2 and row['credits']==0 and r['returned_us']<=t<r['collected_us'] and
                (origin is None or origin['source_generation']==stream_generation)):
                witnesses.append({'source_index':row['index'],'native_ticket':r['ticket'],
                    'since_retirement_at_attempt_us':t-r['returned_us'],
                    'remaining_to_collection_us':r['collected_us']-t,
                    'native_hold_us':r['returned_us']-r['programmed_us'],
                    'done_wait_us':r['collected_us']-r['returned_us']})
    identity=('the residency row lacks its own stream-generation field, so no cross-stream identity claim' if origin is None else
        'the sampled ticket carries its own source generation; only matching-stream intervals can witness a rejection')
    return {'scope':'ONE same-device/native-owner sampled programmed-ticket retirement-to-Host-take interval overlapping NO_CREDIT attempts; '+identity+'; post-refusal public snapshots are not atomic full occupancy or proof of RF cause/peer delivery',
        'integrity_pass':all(checks.values()),'checks':checks,'witnesses':witnesses,
        'sample':r,'sample_stream_generation':origin['source_generation'] if origin else None,
        'ledger':ledger,'source_rejections':rejected,'full_acceptance':False}


def source_credit_observation(data,native_generation,stream_generation):
    """Latest-stream bounded Host collection counters, not a fix/air verdict."""
    from secure_pcm_evidence import _row
    if any(type(g) is not int or not 0<g<2**32 for g in (native_generation,stream_generation)):
        raise ValueError('explicit native/stream generation required')
    r=_row(data,'SOURCE_CREDIT','generation polls checks collected restored errors irq','PCM')
    ledger=_row(data,'TX_LEDGER','generation valid collected irq','PCM')
    held=_row(data,'TX_RESIDENCY','generation ticket irq','PCM')
    origin=_row(data,'TX_RESIDENCY_ORIGIN','generation source_generation ticket valid irq','PCM')
    checks={'unique_records':bool(r and ledger and held and origin),'owned_generations':False,
        'bounded_work':False,'actual_retirements':False,'healthy_source_collection':False}
    if r and ledger and held and origin:
        checks['owned_generations']=(r['generation']==stream_generation and
            ledger['generation']==held['generation']==origin['generation']==native_generation and
            origin['ticket']==held['ticket'] and 0<origin['ticket']<2**32 and
            origin['valid']==1 and 0<origin['source_generation']<=stream_generation and
            r.get('scope')=='latest-stream' and r['irq']==ledger['irq']==held['irq']==origin['irq']==0)
        checks['bounded_work']=(all(0<=r[k]<2**32 for k in 'polls checks collected restored errors'.split()) and
            0<r['polls'] and r['checks']<=r['polls'] and
            r['collected']<=2*r['checks'] and r['restored']<=2*r['checks'])
        checks['actual_retirements']=ledger['valid']==1 and 0<=r['collected']<=ledger['collected']<2**32
        checks['healthy_source_collection']=r['errors']==0
    ok=all(checks.values())
    return {'scope':'latest-stream task collection counters; zero checks/takes do not prove the race was exercised, and restored credit need not all come from newly taken native results; no RF/PCM/throughput acceptance',
        'observation_pass':ok,'checks':checks,'record':r,'residency_origin':origin,
        'zero_credit_path_exercised':bool(ok and r['checks']),
        'native_collection_exercised':bool(ok and r['collected']),
        'credits_observed_returned':bool(ok and r['restored']),'full_acceptance':False}


def radio_task_clock_observation(data,generation,role):
    """Two task coarse-latch/TCXO brackets, never a verified clock-error bound."""
    from secure_pcm_evidence import _row
    if type(generation) is not int or not 0<generation<2**32 or type(role) is not int or role not in (0,1):
        raise ValueError('explicit owner generation and G0/T1 role required')
    fields={'CLOCK_TASK':'sample generation role result local_tick before_us after_us resolution_us irq',
        'CLOCK_TASK_REFERENCE':'sample generation seq event remote local fine interval observed_us mapped mapped_fine irq'}
    report=_row(data,'CLOCK_REPORT','generation samples error irq','CTRL')
    rows={};checks={'two_unique_samples':True,'owned_task_captures':False,'brackets_and_reference_age':False,
        'exact_radio_projection':False,'forward_progress':False,
        'deferred_owned_report':bool(report and report['generation']==generation and report['samples']==2 and
            report['error']==report['irq']==0 and report.get('scope')=='deferred-after-media-quiet')}
    for tag,names in fields.items():
        raw=re.findall(rb'^\[AUDIOCTRL\] '+tag.encode()+rb' ([^\r\n]+)\r?$',data,re.M)
        parsed=[_row(b'[AUDIOCTRL] '+tag.encode()+b' '+line+b'\n',tag,names,'CTRL') for line in raw]
        checks['two_unique_samples'] &= (len(parsed)==data.count(b'[AUDIOCTRL] '+tag.encode()+b' ')==2 and
            all(r is not None for r in parsed) and [r['sample'] for r in parsed]==[1,2])
        rows[tag]=parsed
    samples=[];delta=None
    if checks['two_unique_samples']:
        owned=bracket=projection=True
        for c,r in zip(rows['CLOCK_TASK'],rows['CLOCK_TASK_REFERENCE']):
            owned &= (c['generation']==r['generation']==generation and c['role']==role and
                c['result']==c['irq']==r['irq']==0 and c['resolution_us']==125 and c.get('quality')=='uncalibrated' and
                0<r['seq']<2**32 and 0<=r['event']<2**16 and 0<r['interval']<2**16 and
                all(0<=v<2**30 for v in [c['local_tick'],r['remote'],r['local'],r['mapped']]) and
                0<=r['fine']<125 and 0<=r['mapped_fine']<125 and
                (role==1 or (r['local']==r['remote'] and r['fine']==0)))
            bracket &= (0<r['observed_us']<=c['before_us']<=c['after_us']<2**64 and
                c['after_us']-c['before_us']<=1000 and c['after_us']-r['observed_us']<=100000)
            diff=(c['local_tick']-r['local'])%(2**30)
            if diff>=2**29:diff-=2**30
            displacement=diff*125-r['fine']
            mapped=(r['remote']*125+displacement)%((2**30)*125)
            projection &= (abs(displacement)<=1000000 and
                r['mapped']*125+r['mapped_fine']==mapped)
            samples.append({'capture_width_us':c['after_us']-c['before_us'],
                'reference_age_us':c['after_us']-r['observed_us'],
                'local_coarse_resolution_us':125,'reference_sequence':r['seq']})
        checks.update(owned_task_captures=owned,brackets_and_reference_age=bracket,exact_radio_projection=projection)
        a,b=rows['CLOCK_TASK'];ar,br=rows['CLOCK_TASK_REFERENCE']
        ticks=(b['local_tick']-a['local_tick'])%(2**30)
        checks['forward_progress']=(a['after_us']<b['before_us'] and 0<ticks<2**29 and
            br['seq']>ar['seq'] and br['interval']==ar['interval'] and
            0<(br['event']-ar['event'])%65536<32768)
        if all(checks.values()):
            # Both unobserved coarse phases may differ. These interval
            # residuals describe this pair, not a guaranteed future rate.
            nominal=ticks*125
            local_lo=max(0,b['before_us']-a['after_us']-2)
            local_hi=b['after_us']-a['before_us']+2
            delta={'coarse_elapsed_us':nominal,'tcxo_elapsed_window_us':[local_lo,local_hi],
                'coarse_phase_window_us':[nominal-125,nominal+125],
                'tcxo_minus_coarse_window_us':[local_lo-nominal-125,local_hi-nominal+125],
                'scope':'two observed brackets with125us coarse phase and2us read quantization allowances; NOT a future oscillator/TCXO/G synchronization bound'}
    return {'scope':'actual task coarse latch and TCXO brackets plus retained ACB projection; NOT calibrated time, SDU origin, A/R execution, drift guarantee or E2E acceptance',
        'observation_pass':all(checks.values()),'checks':checks,'records':rows,'samples':samples,
        'elapsed_observation':delta,'oscillator_bound_verified':False,'full_acceptance':False}


def rx_state_observation(data):
    """Partition public state rejection; counts do not certify packet delivery."""
    fields='total fault radio_lost stopping ready other'.split()
    pattern=rb'\[AUDIOPCM\] RX_STATE_REJECT '+b' '.join(k.encode()+rb'=(\d+)' for k in fields)+rb' irq=0\r?\n'
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    public=list(re.finditer(rb'\[AUDIOPCM\] RX_PUBLIC [^\r\n]* reject_state=(\d+) [^\r\n]* irq=0\r?\n',data))
    checks={'unique':len(rows)==data.count(b'[AUDIOPCM] RX_STATE_REJECT ')==1,
            'public_row':len(public)==data.count(b'[AUDIOPCM] RX_PUBLIC ')==1,'partition':False,'same_total':False}
    if len(rows)==1:
        checks['partition']=all(v<2**64 for v in rows[0].values()) and rows[0]['total']==sum(rows[0][k] for k in fields[1:])
        checks['same_total']=len(public)==1 and int(public[0][1])==rows[0]['total']
    return {'pass':all(checks.values()),'checks':checks,'rows':rows,
            'scope':'primary rejection gate: fault, radio loss, STOPPING, READY without accepted START, other inactive state; not air loss or permission to reopen admission'}


def radio_sync_observation(data):
    """Validate terminal native supervision records, not reacquisition or PCM."""
    fields='result generation closed missing losses recovered invalid lost expired'.split()
    pattern=(r'\[AUDIOPCM\] RX_RADIO '+' '.join(f+r'=(-?\d+)' for f in fields)+r' irq=0\r?\n').encode()
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    retired=[int(g) for g in re.findall(rb'\[AUDIOPCM\] TX_RAW_SCOPE generation=(\d+) returned=\d+ overflow=\d+ irq=0\r?\n',data)]
    scope_count=data.count(b'[AUDIOPCM] TX_RAW_SCOPE ')
    checks={'complete':bool(rows) and len(rows)==data.count(b'[AUDIOPCM] RX_RADIO '),
            'unique_generations':len({r['generation'] for r in rows})==len(rows),
            'retired_scope_coverage':not scope_count or (len(retired)==scope_count and
                len(set(retired))==len(retired) and set(retired)=={r['generation'] for r in rows}),
            'owner_and_bounds':True,'state_accounting':True}
    for r in rows:
        checks['owner_and_bounds'] &= (r['result']==0 and r['generation']>0 and
            all(0<=r[f]<2**32 for f in fields[1:]) and r['lost'] in (0,1) and r['expired'] in (0,1))
        checks['state_accounting'] &= (r['missing']<=r['closed'] and
            r['losses']==r['recovered']+r['lost'] and r['losses']*32<=r['closed'] and
            (r['missing']>=32)==bool(r['lost']) and (not r['expired'] or r['lost']==1))
    return {'scope':'terminal native synchronization counters only; NOT RF reacquisition, application delivery or M0-M5',
            'checks':checks,'pass':all(checks.values()),'rows':rows,'full_acceptance':False}


def source_origin_observation(data,period_us=10000,lead_us=None):
    dimensions(period_us);lead=period_us//2 if lead_us is None else lead_us
    if type(lead) is not int or lead not in ((5000,10000) if period_us==20000 else (5000,)):
        raise ValueError('unsupported local PCM source preparation policy')
    phase=period_us-lead
    """Initial local phase records only; no claim of air timing or drift lock."""
    fields='generation producer_us origin_us pending waiting period_us lead_us'.split()
    pattern=(r'\[AUDIOPCM\] SOURCE_ORIGIN '+' '.join(f+r'=(\d+)' for f in fields)+r' irq=0\r?\n').encode()
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    checks={'complete':bool(rows) and len(rows)==data.count(b'[AUDIOPCM] SOURCE_ORIGIN '),
            'unique_generations':len({r['generation'] for r in rows})==len(rows),
            'selected_phase':True,'first_source':True}
    for r in rows:
        checks['selected_phase'] &= (r['generation']>0 and r['pending']==r['waiting']==0 and
            r['period_us']==period_us and r['lead_us']==lead and
            0<=r['producer_us']<r['origin_us']<2**64-lead and r['origin_us']-r['producer_us'] in (phase,phase+period_us))
        sample=re.findall((r'\[AUDIOPCM\] SOURCE_SAMPLE slot=0 generation='+str(r['generation'])+
            r' ticket=(\d+) index=(\d+) generated_us=(\d+) before_us=(\d+) accepted_us=(\d+) irq=0\r?\n').encode(),data)
        valid=len(sample)==1
        if valid:
            ticket,index,generated,before,accepted=map(int,sample[0])
            valid=(ticket>0 and index==0 and generated==r['origin_us']<=before<=accepted<2**64)
            r['first_source_late_us']=before-generated
            r['predicted_producer_us']=r['origin_us']+lead
            r['accepted_to_prediction_us']=r['predicted_producer_us']-accepted
        checks['first_source'] &= valid
    policies=re.findall(rb'pcm_source_policy=([^ \r\n]+)',data)
    if policies or lead!=period_us//2:
        checks['build_policy_marker']=policies==([b'lead5ms20'] if lead!=period_us//2 else [b'half'])
    return {'scope':'initial local origin selection only; NOT actual air timing, ongoing phase lock, E2E or M0-M5',
            'pass':all(checks.values()),'checks':checks,'rows':rows,'full_acceptance':False}


def tx_residency_observation(data,period_us=10000):
    """Same-ticket native ownership interval; never air result or public latency."""
    size=dimensions(period_us)
    fields='generation samples invalid ticket bytes event submitted_us programmed_us returned_us collected_us result'.split()
    pattern=(r'\[AUDIOPCM\] TX_RESIDENCY '+' '.join(f+r'=(-?\d+)' for f in fields)+r' irq=0\r?\n').encode()
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    ledgers=[tuple(map(int,m.groups())) for m in re.finditer(
        rb'\[AUDIOPCM\] TX_LEDGER generation=(\d+) valid=1 submitted=\d+ programmed=\d+ returned=(\d+) [^\r\n]* irq=0\r?\n',data)]
    checks={'complete':bool(rows) and len(rows)==data.count(b'[AUDIOPCM] TX_RESIDENCY '),
            'unique_generations':len({r['generation'] for r in rows})==len(rows),
            'ledger_coverage':bool(ledgers) and len(ledgers)==data.count(b'[AUDIOPCM] TX_LEDGER ') and
                len({g for g,_ in ledgers})==len(ledgers) and {g for g,_ in ledgers}=={r['generation'] for r in rows},
            'accounting':True,'record_bounds':True,'local_timestamp_order':True,'no_invalid_timestamps':True}
    returned=dict(ledgers)
    for r in rows:
        checks['accounting'] &= r['samples']+r['invalid']==returned.get(r['generation'])
        checks['record_bounds'] &= (0<r['generation']<2**32 and
            0<=r['samples']<2**32 and 0<=r['invalid']<2**32)
        checks['no_invalid_timestamps'] &= r['invalid']==0
        if not r['samples']:
            checks['record_bounds'] &= all(r[f]==0 for f in fields[3:])
            continue
        checks['record_bounds'] &= (0<r['ticket']<2**32 and r['bytes']==size and
            0<=r['event']<65536 and r['result'] in (-14,-9))
        ordered=0<=r['submitted_us']<=r['programmed_us']<=r['returned_us']<=r['collected_us']<2**64
        checks['local_timestamp_order'] &= ordered
        if ordered:
            r['native_queue_us']=r['programmed_us']-r['submitted_us']
            r['native_hold_us']=r['returned_us']-r['programmed_us']
            r['done_wait_us']=r['collected_us']-r['returned_us']
            r['total_us']=r['collected_us']-r['submitted_us']
            r['exceeds_two_periods']=r['total_us']>2*period_us
    return {'scope':'longest observed programmed ticket submit-to-Host-collect per native generation; '
            'NOT concurrent-credit occupancy, public callback latency, air ACK, peer delivery or M0-M5',
            'checks':checks,'pass':all(checks.values()),'rows':rows,'full_acceptance':False}


def startup_timing_observation(data,period_us=10000):
    size=dimensions(period_us)
    """Join bounded same-device source/native records by ticket, never air ACK.

    Sequence gaps are reported separately from source index gaps. No timestamp
    from the other board is subtracted and a missing record is not an empty SDU.
    """
    def rows(tag,fields):
        pattern=(r'\[AUDIOPCM\] '+tag+' '+' '.join(f+r'=(-?\d+)' for f in fields)+r' irq=0\r?\n').encode()
        return [dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    scopes=rows('TX_STARTUP_SCOPE','parent generation count'.split())
    tx=rows('TX_STARTUP','slot parent generation ticket bytes raw packet wire event submitted_us programmed_us returned_us collected_us result'.split())
    source=rows('SOURCE_SAMPLE','slot generation ticket index generated_us before_us accepted_us'.split())
    checks={'records_complete':bool(scopes) and len(scopes)==data.count(b'[AUDIOPCM] TX_STARTUP_SCOPE ') and
            len(tx)==data.count(b'[AUDIOPCM] TX_STARTUP ') and len(source)==data.count(b'[AUDIOPCM] SOURCE_SAMPLE '),
            'unique_scopes':len({s['generation'] for s in scopes})==len(scopes),
            'four_samples_per_scope':len(tx)==len(source)==4*len(scopes),
            'ticket_identity':True,'local_timestamp_order':True,'absolute_source_period':True,
            'native_program_records':True}
    groups=[]
    for scope in scopes:
        g=scope['generation'];src=[r for r in source if r['generation']==g];native=[r for r in tx if r['generation']==g]
        valid=(scope['parent']>0 and g>0 and scope['count']==len(src)==len(native)==4 and
               {r['slot'] for r in src}=={r['slot'] for r in native}==set(range(4)) and
               len({r['ticket'] for r in src})==len({r['ticket'] for r in native})==4 and
               {r['ticket'] for r in src}=={r['ticket'] for r in native} and
               all(r['index']>=0 for r in src) and
               all(r['parent']==scope['parent'] and r['ticket']>0 for r in native))
        checks['ticket_identity'] &= valid
        if not valid:continue
        src.sort(key=lambda r:r['slot']);by_ticket={r['ticket']:r for r in native};joined=[]
        for s in src:
            n=by_ticket[s['ticket']]
            checks['local_timestamp_order'] &= (0<=s['generated_us']<=s['before_us']<=s['accepted_us']<=
                n['submitted_us']<=n['programmed_us']<=n['returned_us']<=n['collected_us'])
            checks['native_program_records'] &= (n['raw']==1 and n['bytes']==size and
                0<=n['packet']<2**40 and 0<=n['wire']<2**40 and 0<=n['event']<65536)
            joined.append({'source':s,'native':n,'public_to_native_us':n['submitted_us']-s['accepted_us'],
                'native_queue_us':n['programmed_us']-n['submitted_us'],
                'program_to_retire_us':n['returned_us']-n['programmed_us'],
                'retire_to_collect_us':n['collected_us']-n['returned_us']})
        steps=[]
        for a,b in zip(joined,joined[1:]):
            index=b['source']['index']-a['source']['index']
            checks['absolute_source_period'] &= index>0 and b['source']['generated_us']-a['source']['generated_us']==index*period_us
            steps.append({'source_index_delta':index,'native_wire_delta':b['native']['wire']-a['native']['wire'],
                'program_delta_us':b['native']['programmed_us']-a['native']['programmed_us'],
                'native_submit_delta_us':b['native']['submitted_us']-a['native']['submitted_us']})
        groups.append({'parent':scope['parent'],'generation':g,'samples':joined,'steps':steps})
    return {'scope':'first four fully programmed source/native samples per recorded stream, local clock only; NOT air result, delivery, E2E or M0-M5',
            'pass':all(checks.values()),'checks':checks,'streams':groups,'full_acceptance':False}


def tx_raw_observation(data):
    """Integrity of raw bit13 samples; never a flush/ACK or delivery verdict."""
    def rows(tag, fields):
        pattern=(r'\[AUDIOPCM\] '+tag+' '+' '.join(f+r'=(\d+)' for f in fields)+r' irq=0\r?\n').encode()
        return [dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    scopes=rows('TX_RAW_SCOPE','generation returned overflow'.split())
    samples=rows('TX_RAW_SOURCE','slot pc context samples b13_00 b13_01 b13_10 b13_11 or8 or10'.split())
    checks={'scope_record':len(scopes)==data.count(b'TX_RAW_SCOPE ')==1,
            'source_records':0<len(samples)<=4 and len(samples)==data.count(b'TX_RAW_SOURCE '),
            'sources_unique':len({(s['pc'],s['context']) for s in samples})==len(samples),
            'slots_unique':len({s['slot'] for s in samples})==len(samples),
            'row_counts':bool(samples) and all(s['samples']>0 and s['samples']==sum(s[f'b13_{i}'] for i in ('00','01','10','11'))
                and s['slot']<4 and s['context']<4 and s['pc']>0 and s['or8']<=65535 and s['or10']<=65535
                and bool(s['or8']&0x2000)==bool(s['b13_01']+s['b13_11']) for s in samples),
            'all_retirements_collected':False,'no_source_overflow':False}
    if len(scopes)==1:
        checks['all_retirements_collected']=sum(s['samples'] for s in samples)+scopes[0]['overflow']==scopes[0]['returned']
        checks['no_source_overflow']=scopes[0]['overflow']==0
    return {'scope':'raw observation integrity only; bit13 meaning and air outcome UNCONFIRMED',
            'checks':checks,'pass':all(checks.values()),'scopes':scopes,'sources':samples,
            'programmed_bit13_set':sum(s['b13_10']+s['b13_11'] for s in samples),
            'retired_bit13_set':sum(s['b13_01']+s['b13_11'] for s in samples)}


def observation_checks(data, enabled):
    present=b'PCM_CALLBACK_SET ' in data or b'PCM_TX_POOL ' in data
    checks={'pcm_observation_manifest':bool(enabled)==present};result={}
    if not enabled:return checks,result
    bitmap=list(re.finditer(rb'PCM_CALLBACK_SET frames=80 seen=([0-9a-f]{20}) missing=(\d+) irq=0 scope=validated-task-callback-pattern\r?\n',data))
    fields='stage txpd buffers owned_txpd owned_buffers free queued inflight completed'.split()
    pattern=('PCM_TX_POOL '+' '.join(f+r'=(\d+)' for f in fields)+r' irq=0 scope=global-and-local-not-ACB-attribution\r?\n').encode()
    records=list(re.finditer(pattern,data));rows=[dict(zip(fields,map(int,m.groups()))) for m in records]
    totals=re.findall(rb'PCM_PDU_RESULT sent=\d+ native_done=\d+ expired=\d+ cancelled=\d+ rx=(\d+) bytes=(\d+) ',data)
    checks.update(pcm_callback_set_record=len(bitmap)==data.count(b'PCM_CALLBACK_SET ')==1,
                  pcm_pool_records=len(rows)==data.count(b'PCM_TX_POOL ')==4,
                  pcm_callback_set_count=False,pcm_callback_set_complete=False,pcm_callback_set_digest=False,
                  pcm_local_reservations=False,pcm_observation_order=False)
    if len(bitmap)==1:
        bits=int(bitmap[0][1],16);missing=[n+1 for n in range(80) if not bits>>n&1]
        result.update(missing_sequences=missing,received_sequences=[n+1 for n in range(80) if bits>>n&1])
        checks['pcm_callback_set_count']=(int(bitmap[0][2])==len(missing) and len(totals)==1
            and int(totals[0][0])==bits.bit_count() and int(totals[0][1])==320*bits.bit_count())
        checks['pcm_callback_set_complete']=not missing
        digest=re.findall(rb'PCM_PDU_DIGEST peer_role=([01]) fnv1a=([0-9a-f]{8}) bytes=(\d+) irq=0 scope=task-callback-bytes\r?\n',data)
        checks['pcm_callback_set_digest']=(len(digest)==data.count(b'PCM_PDU_DIGEST ')==1
            and int(digest[0][2])==320*bits.bit_count()
            and digest[0][1]==pcm_pdu_digest(int(digest[0][0]),result['received_sequences']))
    if len(rows)==4:
        result['pools']=rows
        checks['pcm_local_reservations']=(all(r['stage']==i and r['owned_txpd']==r['owned_buffers']==r['free']==(2 if i in (1,2) else 0)
            and r['queued']==r['inflight']==r['completed']==0 for i,r in enumerate(rows)))
        result['global_plus_local_txpd']=[r['txpd']+r['owned_txpd'] for r in rows]
        result['global_plus_local_buffers']=[r['buffers']+r['owned_buffers'] for r in rows]
        result['other_owner_attribution']='unproven; no ACB ownership or global pool repair inferred'
    if len(bitmap)==1 and len(records)==4:
        checks['pcm_observation_order']=(0<=data.find(b'PCM_SDU_RESULT ')<bitmap[0].start()<records[0].start()
            and records[-1].start()<data.find(b'PCM_PDU_VERDICT '))
    return checks,result


def connection_notification_observation(data):
    """Single-boot native state-message lifetime; not recovery/PCM acceptance."""
    fields='submitted completed rejected pending high faults producer consumer'.split()
    pattern=(r'\[AUDIOCTRL\] CONNECTION_RETIRED '+
        ' '.join(f+r'=(\d+)' for f in fields)+r' scope=connection-state-only irq=0\r?\n').encode()
    records=list(re.finditer(pattern,data))
    rows=[dict(zip(fields,map(int,m.groups()))) for m in records]
    contexts=re.findall(rb'CONNECTION_CONTEXT producer_tid=(\d+) generation=\d+ queued_error=(-?\d+) irq=0\r?\n',data)
    hosts=re.findall(rb'READY node=\d+ client=\d+ server=\d+ host_tid=(\d+)\r?\n',data)
    checks={
        'one_retirement':len(rows)==data.count(b'CONNECTION_RETIRED ')==1,
        'native_accounting':bool(rows) and all(r['submitted']==r['completed']>=2 and
            r['rejected']==r['pending']==r['faults']==0 and 0<r['high']<=40 for r in rows),
        'producer_matches_host':len(hosts)==1 and bool(rows) and all(r['producer']==int(hosts[0])>0 for r in rows),
        'consumer_matches_callback':len(contexts)>=2 and bool(rows) and
            all(int(t)==rows[0]['consumer']>0 and int(e)==0 for t,e in contexts),
        'native_retirement_after_down':len(records)==1 and bool(re.search(
            rb'\[AUDIOCTRL\] CONNECTION id=\d+ state=2 ',data[:records[0].start()])),
    }
    return {'scope':'connection-state notification drain only; NOT all-Host quiescence, recovery or PCM acceptance',
            'pass':all(checks.values()),'checks':checks,'rows':rows}


def native_counter_observation(data):
    """Zero-origin one-packet native counter ledger; not application delivery."""
    fields='result generation starts cancels wraps high low fault'.split()
    pattern=(r'\[AUDIOPCM\] NATIVE_COUNTER '+
             ' '.join(f+r'=(-?\d+)' for f in fields)+r' irq=0\r?\n').encode()
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    checks={'one_record':len(rows)==data.count(b'NATIVE_COUNTER ')==1,
            'valid_owner':len(rows)==1 and rows[0]['generation']>0,
            'no_fault':len(rows)==1 and rows[0]['result']==rows[0]['fault']==0,
            'accounted':False}
    if len(rows)==1:
        r=rows[0]
        checks['accounted']=(all(0<=r[f]<2**32 for f in ('starts','cancels','wraps')) and
            r['starts']+r['cancels']>0 and 0<=r['low']<65536 and
            0<=r['high']<2**23 and r['high']==r['wraps'] and
            r['starts']+r['cancels']==(r['high']<<16)+r['low'])
    return {'scope':'native event carry accounting only; NOT PCM delivery, air outcome or secure nonce validation',
            'pass':all(checks.values()),'checks':checks,'rows':rows}


def hci_timer_observation(data):
    """Cumulative selected timer retirement counters, not timeout/activation proof."""
    fields='created create_failed queued executed cancelled deleted stale failures pending high owner'.split()
    prefix=b'[AUDIOCTRL] HCI_TIMERS_RETIRED '
    pattern=(re.escape(prefix)+b' '.join(f.encode()+rb'=(\d+)' for f in fields)+
             rb' scope=selected-command-timers irq=0\r?\n')
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    # Pair with the owner retirement inventory: a missing last snapshot must
    # not be hidden by an earlier clean record from a previous connection.
    owner_count=data.count(b'[AUDIOCTRL] HCI_COMMANDS_RETIRED ')
    checks={'complete':bool(rows) and len(rows)==data.count(prefix)==owner_count,
            'bounded':all(all(0<=r[f]<2**32 for f in fields) and r['high']<=8 for r in rows),
            'quiescent':bool(rows) and all(r['failures']==r['pending']==0 for r in rows),
            'accounting':all(r['created']<=r['deleted']<=r['created']+r['create_failed'] and
                             r['executed']+r['cancelled']<=r['queued'] and
                             (r['owner']>0 if r['created']+r['create_failed'] else r['owner']==0)
                             for r in rows),
            'cumulative':all(all(a[f]<=b[f] for f in fields if f not in ('owner','pending')) and
                             (a['owner']==0 or a['owner']==b['owner'])
                             for a,b in zip(rows,rows[1:]))}
    return {'scope':'selected timer retirement records only; no all-Host fence, native timeout, parameter activation or PCM acceptance',
            'pass':all(checks.values()),'checks':checks,'rows':rows,
            'creation_exercised':any(r['created'] for r in rows),
            'timeout_exercised':any(r['executed'] for r in rows),'full_acceptance':False}


def source_alignment_observation(data):
    """Validate versioned latest-query/first-error metadata, never stream success.

    A row is a bounded snapshot, not a trace of all preceding attempts. Failure
    decisions are valid observations and remain failures in `decision`; an
    internally consistent record does not turn a failed PCM run into a pass.
    """
    names=('version parent session cycle generation period_us attempts busy missed_origin saturated queried '
           'first_before_us before_us after_us producer_us origin_us wake_us deadline_us '
           'query_result decision arm_result').split()
    errors='version parent session generation phase line result observed_us'.split()
    scopes={'SOURCE_ALIGNMENT':('latest-query-per-start-local-tcxo',names),
            'FIRST_FAILURE':('first-owner-task-endpoint-error-source-bound',errors)}
    groups={};complete=True
    for tag,(scope,fields) in scopes.items():
        pattern=(r'^\[(AUDIOPCM(?:_RETIRED)?)\] '+tag+' '+
                 ' '.join(k+r'=(-?\d+)' for k in fields)+
                 r' scope='+scope+r' irq=0\r?\n').encode()
        rows=[]
        for m in re.finditer(pattern,data,re.M):
            rows.append({'prefix':m[1].decode(),**dict(zip(fields,map(int,m.groups()[1:])))})
        markers=re.findall((rb'^\[AUDIOPCM(?:_RETIRED)?\] '+tag.encode()+rb' '),data,re.M)
        complete &= bool(rows) and len(rows)==len(markers)
        groups[tag]=rows
    checks={'complete_versioned_rows':complete,'scalar_bounds':True,
            'latest_query_decision':True,'first_error_bounds':True,'not_saturated':True,
            'failed_source_has_first_error':True,
            'unique_snapshots':all(len(rows)==len({tuple(r[k] for k in
                (('prefix','parent','session','cycle') if tag=='SOURCE_ALIGNMENT' else ('prefix','parent','session')))
                for r in rows}) for tag,rows in groups.items())}
    for r in groups['SOURCE_ALIGNMENT']:
        results=('query_result','decision','arm_result')
        bounds=(r['version']==1 and r['parent']>0 and r['session']>0 and
                all((-2**31<=r[k]<=0) if k in results else
                    (0<=r[k]<2**64 if k.endswith('_us') and k!='period_us' else 0<=r[k]<2**32)
                    for k in names) and r['queried'] in (0,1) and r['saturated'] in (0,1) and
                r['busy']<=r['attempts'] and r['missed_origin']<=r['busy'])
        checks['scalar_bounds'] &= bounds
        checks['not_saturated'] &= r['saturated']==0
        valid=bounds
        if r['attempts']:
            valid &= r['generation']>0 and r['period_us']>0 and r['deadline_us']>0
            if r['decision']==0:
                valid &= (r['queried']==1 and r['query_result']==r['arm_result']==0 and
                          0<r['first_before_us']<=r['before_us']<=r['after_us']<r['deadline_us'] and
                          0<r['producer_us']<=r['after_us']<r['origin_us'] and
                          r['origin_us']-r['after_us']<=r['period_us']*3//2 and r['wake_us']==0)
            elif r['decision']==-4:  # AUDIO_E_BUSY; result stays explicit, never an RF verdict
                valid &= (r['queried']==1 and r['query_result'] in (0,-4) and
                          0<r['before_us']<=r['after_us']<r['wake_us']<=r['deadline_us'] and r['busy']>0 and
                          (r['query_result']!=0 or r['before_us']<r['origin_us']<=r['after_us']))
        else:
            valid &= not r['queried'] and all(r[k]==0 for k in
                     ('first_before_us','before_us','after_us','producer_us','origin_us','wake_us','deadline_us',*results))
        checks['latest_query_decision'] &= bool(valid)
    for r in groups['FIRST_FAILURE']:
        checks['first_error_bounds'] &= (r['version']==1 and r['parent']>0 and r['session']>0 and
            all((0<=r[k]<2**64 if k=='observed_us' else -2**31<=r[k]<=0 if k=='result'
                 else 0<=r[k]<2**32) for k in errors) and
            ((r['result']==0 and r['generation']==r['phase']==r['line']==r['observed_us']==0) or
             (r['result']<0 and r['line']>0 and r['observed_us']>0)))
    for r in groups['SOURCE_ALIGNMENT']:
        if r['decision'] not in (0,-4) or (r['wake_us'] and r['arm_result']!=0):
            checks['failed_source_has_first_error'] &= any(e['result']<0 and all(e[k]==r[k] for k in
                ('prefix','parent','session')) for e in groups['FIRST_FAILURE'])
    return {'scope':'latest initial-source query and first endpoint task error only; not full trace, hardware causality, resource retirement, RF or PCM acceptance',
            'observation_pass':all(checks.values()),'checks':checks,'rows':groups,
            'earlier_attempts_not_recorded':sum(max(0,r['attempts']-1) for r in groups['SOURCE_ALIGNMENT']),
            'failed_latest_decisions':sum(r['decision'] not in (0,-4) for r in groups['SOURCE_ALIGNMENT']),
            'retry_arm_failures':sum(bool(r['wake_us']) and r['arm_result']!=0 for r in groups['SOURCE_ALIGNMENT']),
            'first_errors':[r for r in groups['FIRST_FAILURE'] if r['result']!=0],
            'full_acceptance':False}
