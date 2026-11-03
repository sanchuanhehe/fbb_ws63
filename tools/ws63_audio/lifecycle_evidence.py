"""Strict evidence for opt-in IOB lifecycle and periodic PCM PDU exercises."""
import re


def channel_owner_checks(data):
    """Request/association/retirement witnesses, not a configured SSAP OPEN."""
    patterns={
        'open':rb'IOB_OWNER_OPEN epoch=1 generation=1 accepted=1 native_owned=0 irq=0',
        'ready':rb'IOB_OWNER_READY epoch=1 generation=1 native_owned=1 irq=0 scope=link-not-PCM',
        'closed':rb'IOB_OWNER_CLOSED epoch=1 generation=1 native_owned=0 retired=1 fault=0 irq=0',
    }
    rows={k:list(re.finditer(p+rb'\r?\n',data)) for k,p in patterns.items()}
    checks={'channel_owner_'+k:len(v)==1 for k,v in rows.items()}
    checks['channel_owner_count']=data.count(b'IOB_OWNER_')==3
    checks['channel_owner_order']=False
    if all(len(v)==1 for v in rows.values()):
        checks['channel_owner_order']=(0<=data.find(b'IOB_WIRE ')<rows['open'][0].start()<data.find(b'IOB_START role=')<
            rows['ready'][0].start()<data.find(b'IOB_OBSERVED ')<rows['closed'][0].start()<data.find(b'IOB_END '))
    return checks


def periodic_counter_digest(first):
    value = 2166136261
    for sequence in range(1, 81):
        for byte in sequence.to_bytes(2, 'little') + (first+sequence-1).to_bytes(8, 'little'):
            value = ((value ^ byte) * 16777619) & 0xffffffff
    return f'{value:08x}'


def periodic_sdu_checks(data):
    matches = list(re.finditer(rb'PCM_META_SUMMARY tx_first=(\d+) tx_last=(\d+) rx_first=(\d+) rx_last=(\d+) tx_hash=([0-9a-f]{8}) rx_hash=([0-9a-f]{8}) invalid=0 irq=0 scope=native-counter-ABI\r?\n', data))
    checks = {'sdu_metadata_summary': len(matches) == data.count(b'PCM_META_SUMMARY ') == 1,
              'sdu_counter_stream': False, 'sdu_callback_result': False, 'sdu_bounded_samples': False,
              'sdu_evidence_order': False}
    rows = {}
    if len(matches) != 1: return checks, rows
    m = matches[0]
    rows = dict(zip(('tx_first','tx_last','rx_first','rx_last'), map(int, m.groups()[:4])))
    rows.update(zip(('tx_hash','rx_hash'), (v.decode() for v in m.groups()[4:])))
    checks['sdu_counter_stream'] = all(0 <= rows[d+'_first'] <= 65535-79 and
        rows[d+'_last'] == rows[d+'_first']+79 and rows[d+'_hash'] == periodic_counter_digest(rows[d+'_first']) for d in ('tx','rx'))
    sdu_fields = 'accepted delivered duplicate stale invalid expired overflow used cancelled first last irq'.split()
    sdu = list(re.finditer(('PCM_SDU_RESULT '+' '.join(f+r'=(\d+)' for f in sdu_fields)+r' scope=periodic-air-SDU-not-service\r?\n').encode(),data))
    checks['sdu_callback_result'] = len(sdu) == data.count(b'PCM_SDU_RESULT ') == 1 and dict(zip(sdu_fields,map(int,sdu[0].groups()))) == {
        'accepted':80,'delivered':80,'duplicate':0,'stale':0,'invalid':0,'expired':0,'overflow':0,'used':0,'cancelled':0,
        'first':rows['rx_first'],'last':rows['rx_last'],'irq':0}
    fields = 'sample rx sequence counter program event group control irq'.split()
    samples = list(re.finditer(('PCM_META '+' '.join(f+r'=(\d+)' for f in fields)+r'\r?\n').encode(),data))
    valid = len(samples) == data.count(b'PCM_META ') == 16
    for number, sample in enumerate(samples):
        r = dict(zip(fields,map(int,sample.groups())))
        direction, index = divmod(number,8)
        first = rows['rx_first' if direction else 'tx_first']
        valid &= (r['rx']==direction and r['sample']==index and r['sequence']==index+1 and
                  r['counter']==r['event']==first+index and r['irq']==0)
        valid &= (r['program']==0 and r['group']==first+index and (r['control']>>3)&31==0) if direction else (
                   r['program']==first+index+1 and r['group']==0 and r['control']==0)
    checks['sdu_bounded_samples'] = valid
    checks['sdu_evidence_order'] = (len(sdu)==1 and len(samples)==16 and
        0 <= data.find(b'PCM_PDU_RESULT ') < m.start() < sdu[0].start() < samples[0].start() <
        samples[-1].start() < data.find(b'IOB_END '))
    return checks, rows


def periodic_pair_matches(boards):
    pair = [v.get('periodic_sdu',{}) for v in boards.values()]
    if len(pair)!=2 or not all(pair): return False
    return all(pair[a]['tx_'+field]==pair[1-a]['rx_'+field] for a in (0,1) for field in ('first','last','hash'))


def pcm_retirement_checks(data, required):
    """Resource retirement does not turn a negative PCM verdict into a pass."""
    rows=list(re.finditer(rb'PCM_PDU_VERDICT result=(-?\d+) retired=1 irq=0\r?\n',data))
    checks={'pcm_retirement_manifest':bool(required)==(b'PCM_PDU_VERDICT ' in data)}
    if not required:return checks
    checks.update(pcm_retirement_record=False,pcm_verdict_ok=False,pcm_retirement_order=False)
    if len(rows)==data.count(b'PCM_PDU_VERDICT ')==1:
        row=rows[0];checks['pcm_retirement_record']=True
        checks['pcm_verdict_ok']=int(row[1])==0
        positions=[data.find(b'PCM_PDU_RESULT '),data.find(b'PCM_SDU_RESULT '),row.start(),
                   data.find(b'IOB_END '),data.find(b'PARENT_RETIRED '),
                   data.find(b'LLCP_END '),data.find(b'END expected_rejection=')]
        checks['pcm_retirement_order']=all(a>=0 and a<b for a,b in zip(positions,positions[1:]))
        if int(row[1])!=0:
            failure=list(re.finditer(rb'FAIL where=pcm_verdict_after_cleanup code=0x([0-9a-f]+) stage=10\r?\n',data))
            checks['pcm_failed_after_cleanup']=(len(failure)==1 and failure[0].start()>positions[-1] and
                int(failure[0][1],16)==(int(row[1])&0xffffffff))
    return checks


def pcm_pdu_digest(peer_role, sequences=range(1,81)):
    """Independent LE16 ramp stream reference; no firmware code imported."""
    value = 2166136261
    for sequence in sequences:
        for sample in range(sequence*160, (sequence+1)*160):
            for byte in (sample + 32768 * peer_role).to_bytes(2, 'little'):
                value = ((value ^ byte) * 16777619) & 0xffffffff
    return f'{value:08x}'.encode()


def pcm_pdu_checks(data, role):
    """Task RX content checks, not complete audio service/latency acceptance."""
    opened = list(re.finditer(rb'PCM_PDU_OPEN result=0 bytes=320 frames=80 interval_us=10000 credits=2 irq=0 scope=periodic-PDU-not-service-acceptance\r?\n', data))
    fields = 'sent native_done expired cancelled rx bytes invalid duplicate reordered rx_irq span_ms txpd_before txpd_after buffers_before buffers_after irq'.split()
    results = list(re.finditer(('PCM_PDU_RESULT ' + ' '.join(f + r'=(\d+)' for f in fields) + r'\r?\n').encode(), data))
    checks = {'pcm_open': len(opened) == data.count(b'PCM_PDU_OPEN ') == 1,
              'pcm_result': len(results) == data.count(b'PCM_PDU_RESULT ') == 1,
              'pcm_content': False, 'pcm_completion_accounting': False,
              'pcm_pool_restored': False, 'pcm_submit_span': False, 'pcm_order': False}
    digest = list(re.finditer(rb'PCM_PDU_DIGEST peer_role=([01]) fnv1a=([0-9a-f]{8}) bytes=25600 irq=0 scope=task-callback-bytes\r?\n', data))
    checks['pcm_callback_digest'] = (role in (0, 1) and len(digest) == data.count(b'PCM_PDU_DIGEST ') == 1 and
        int(digest[0][1]) == 1-role and digest[0][2] == pcm_pdu_digest(1-role))
    if len(results) == 1:
        row = dict(zip(fields, map(int, results[0].groups())))
        checks['pcm_content'] = all(row[k] == v for k, v in {
            'sent': 80, 'rx': 80, 'bytes': 25600, 'invalid': 0, 'duplicate': 0,
            'reordered': 0, 'rx_irq': 0, 'irq': 0}.items())
        checks['pcm_completion_accounting'] = row['native_done'] + row['expired'] + row['cancelled'] == 80
        checks['pcm_pool_restored'] = (row['txpd_before'] == row['txpd_after'] >= 2 and
                                       row['buffers_before'] == row['buffers_after'] >= 2)
        # Task submission span only. This cannot establish RF rate or latency.
        checks['pcm_submit_span'] = 780 <= row['span_ms'] <= 850
        checks['pcm_order'] = (len(opened) == 1 and 0 <= data.find(b'IOB_START ') < opened[0].start() <
                               results[0].start() < data.find(b'IOB_END ') < data.find(b'CONNECTION id=', data.find(b'IOB_END ')))
        checks['pcm_digest_order'] = len(digest) == 1 and results[0].start() < digest[0].start() < data.find(b'IOB_END ')
    return checks


def lifecycle_checks(data, role, parent_loss=False,pcm_pdu=False):
    checks = {}
    rows = {}
    positions = {}
    specs = {
        'start': ('IOB_START ', ('role handle result native installed scheduled retained admission generation remote local fine phase reservation irq')),
        'observed': ('IOB_OBSERVED ', 'role handle generation coarse fine status irq'),
        'stop': ('IOB_STOP_SUBMIT ', 'role handle result irq'),
        'end': ('IOB_END ', 'role handle unbound parent_alive sed_type queued delivered used term_tx term_ack term_rx term_failed valid invalid unexpected_payloads irq'),
    }
    for name, (tag, fields) in specs.items():
        suffix = ' scope=raw-valid-frame-not-PCM' if name == 'observed' else ''
        pattern = tag + ' '.join(field + r'=(-?\d+)' for field in fields.split()) + suffix + r'\r?\n'
        matches = list(re.finditer(pattern.encode(), data))
        wanted = 0 if name == 'stop' and (role == 1 or parent_loss) else 1
        checks['iob_' + name + '_count'] = len(matches) == wanted and data.count(tag.encode()) == wanted
        if len(matches) == 1:
            rows[name] = dict(zip(fields.split(), map(int, matches[0].groups())))
            positions[name] = matches[0].start()
    scope=b'normal-lifecycle-parent-loss' if parent_loss else b'normal-lifecycle-periodic-PDU' if pcm_pdu else b'normal-lifecycle-empty-frames'
    checks['iob_profile'] = data.count(b'IOB_PROFILE ') == 1 and len(re.findall(
        rb'IOB_PROFILE ws63-audio-iob-lifecycle-1 scope='+scope+rb'\r?\n', data)) == 1
    maps = re.findall(rb'IOB_START_MAP ([0-9a-f]{20})\r?\n', data)
    checks['iob_start_map'] = len(maps) == 1 and data.count(b'IOB_START_MAP ') == 1 and int(maps[0], 16) != 0 and int.from_bytes(bytes.fromhex(maps[0].decode()), 'little') < 2**76
    if len(maps) == 1: rows['map'] = maps[0].decode()
    s, o, e = (rows.get(k, {}) for k in ('start', 'observed', 'end'))
    checks['iob_start_fields'] = bool(s) and all(s[k] == v for k, v in {
        'role': role, 'result': 0, 'native': 0, 'installed': 1, 'scheduled': 1,
        'retained': 0, 'admission': 0, 'generation': 1, 'irq': 0,
        'reservation': 46 if role == 0 else 50, 'phase': 2500}.items()) and (
        0 <= s['handle'] < 32 and 0 <= s['remote'] < 2**30 and 0 <= s['local'] < 2**30 and 0 <= s['fine'] < 125)
    checks['iob_valid_observation'] = bool(o) and o['role'] == role and o['handle'] == s.get('handle') and (
        o['generation'] == 1 and o['irq'] == 0 and 0 <= o['coarse'] < 2**30 and 0 <= o['fine'] <= 125 and
        0 <= o['status'] < 65536 and bool(o['status'] & 0x8000) and not (o['status'] & 0x3b3f))
    checks['iob_native_cleanup'] = bool(e) and all(e[k] == v for k, v in {
        'role': role, 'handle': s.get('handle'), 'unbound': 1, 'parent_alive': int(not parent_loss), 'sed_type': 0, 'queued': 80 if pcm_pdu else 0,
        'delivered': 80 if pcm_pdu else 0, 'used': 0, 'term_tx': int(role == 0 and not parent_loss), 'term_ack': int(role == 0 and not parent_loss),
        'term_rx': int(role == 1 and not parent_loss), 'term_failed': 0, 'unexpected_payloads': 0, 'irq': 0}.items()) and e['valid'] >= 1
    stop = rows.get('stop', {})
    checks['iob_stop_fields'] = parent_loss or role == 1 or bool(stop) and all(stop[k] == v for k, v in {
        'role': role, 'handle': s.get('handle'), 'result': 0, 'irq': 0}.items())
    event = b'LLCP_EVENT generation=1 event=' + (b'1' if role == 0 else b'0') + b' opcode=34 result=0 irq=0'
    checks['iob_actual_control_event'] = data.count(event) == 1 and len(re.findall(event+rb'\r?\n',data)) == 1
    required = ('start', 'observed', 'stop', 'end') if role == 0 and not parent_loss else ('start', 'observed', 'end')
    ordered = [positions.get(k, -1) for k in required]
    checks['iob_lifecycle_order'] = all(n >= 0 for n in ordered) and all(a < b for a, b in zip(ordered, ordered[1:]))
    checks['iob_event_before_start'] = event in data and positions.get('start', -1) > data.find(event)
    disconnected = list(re.finditer(rb'CONNECTION id=\d+ state=2 reason=\d+ irq=0', data))
    if parent_loss:
        fault=b'LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0'
        checks['iob_parent_lost_before_cleanup']=len(disconnected)==1 and data.count(fault)==1 and 0<=data.find(fault)<positions.get('end',-1)
        drop=list(re.finditer(rb'IOB_PARENT_DROP result=0 irq=0\r?\n',data))
        wanted=int(role==0)
        checks['iob_parent_drop_count']=len(drop)==wanted and data.count(b'IOB_PARENT_DROP ')==wanted
        checks['iob_parent_drop_order']=role==1 or len(drop)==1 and positions.get('observed',-1)<drop[0].start()<positions.get('end',-1)
        cascade=re.findall(rb'IOB_CASCADE queued=1 alloc_failed=(\d+) irq=0\r?\n',data)
        checks['iob_cascade']=len(cascade)==1 and data.count(b'IOB_CASCADE ')==1
        if len(cascade)==1: rows['cascade_alloc_failed']=int(cascade[0])
    else:
        checks['iob_cleanup_before_parent_disconnect'] = len(disconnected) == 1 and 0 <= positions.get('end', -1) < disconnected[0].start()
        checks['iob_no_cascade']=b'IOB_CASCADE ' not in data and b'IOB_PARENT_DROP ' not in data
    checks['iob_no_abort'] = b'IOB_ABORT ' not in data
    return checks, rows


def service_db_checks(data, properties=False, configuration=False, protocol_commission=False):
    """Typed discovery only; no method execution or audio service admission."""
    submit=list(re.finditer(rb'SERVICE_DB_SUBMIT server=(\d+) provisional=(\d+) result=0 irq=0 scope=typed-registration-not-audio-service\r?\n',data))
    local=list(re.finditer(rb'SERVICE_DB_LOCAL result=0 method=(\d+) event=(\d+) irq=0\r?\n',data))
    found=list(re.finditer(rb'SERVICE_DB_DISCOVERY type=([45]) status=(\d+) count=1 method=(\d+) event=(\d+) first=(\d+) last=(\d+) irq=0\r?\n',data))
    checks={'service_submit':len(submit)==data.count(b'SERVICE_DB_SUBMIT ')==1,
            'service_local':len(local)==data.count(b'SERVICE_DB_LOCAL ')==1,
            'service_remote':len(found)==data.count(b'SERVICE_DB_DISCOVERY ')==2,
            'service_order':False,'service_handles':False,'service_primary_wire':False,'service_standard_uuid':False}
    row={}
    if len(local)==1:
        row['local_method'],row['local_event']=map(int,local[0].groups())
    if len(found)==2 and len(local)==1 and len(submit)==1:
        a,b=[tuple(map(int,x.groups())) for x in found]
        checks['service_handles']=(16<=row['local_method']<row['local_event']<=65535 and
            a[0]==4 and b[0]==5 and a[1]==0 and b[1]==0 and
            a[2]==b[2] and a[3]==0 and 16<=a[4]<a[2]<b[3]<=a[5]<=65535 and a[4:]==b[4:])
        checks['service_order']=(submit[0].start()<local[0].start()<data.find(b'READY ')<
            data.find(b'DISCOVERY client=')<found[0].start()<found[1].start()<data.find(b'PCM_COMMISSION ' if protocol_commission else b'METHOD_SUBMIT '))
        row.update(peer_method=b[2],peer_event=b[3])
        primary=list(re.finditer(rb'SERVICE_DB_FOUND first=(\d+) last=(\d+) len=2 uuid=37bea880fc7011eab720000000000506 irq=0\r?\n',data))
        checks['service_standard_uuid']=(len(primary)==data.count(b'SERVICE_DB_FOUND ')==1 and tuple(map(int,primary[0].groups()))==a[4:])
        wire=list(re.finditer(rb'SERVICE_DB_WIRE lcid=\d+ length=9 pdu=([0-9a-f]{18}) irq=0\r?\n',data))
        # Independent table58/59 decode: standard0605, real native handle range,
        # method+event bits12; old native property-only bit2 must fail.
        expected=bytes([5,3])+a[4].to_bytes(2,'little')+a[5].to_bytes(2,'little')+bytes([5,6,12])
        if properties:
            second=re.findall(rb'PCM_PROPERTY_SERVICE uuid=0606 first=(\d+) last=(\d+) irq=0',data)
            wire=list(re.finditer(rb'SERVICE_DB_WIRE lcid=\d+ length=16 pdu=([0-9a-f]{32}) irq=0\r?\n',data))
            expected=expected[:-1]+bytes([14])
            if len(second)==1:
                lo,hi=map(int,second[0]);expected+=lo.to_bytes(2,'little')+hi.to_bytes(2,'little')+bytes([6,6,2])
        if configuration:
            third=re.findall(rb'PCM_PROPERTY_SERVICE uuid=0614 first=(\d+) last=(\d+) irq=0',data)
            wire=list(re.finditer(rb'SERVICE_DB_WIRE lcid=\d+ length=23 pdu=([0-9a-f]{46}) irq=0\r?\n',data))
            if len(third)==1:
                lo,hi=map(int,third[0]);expected+=lo.to_bytes(2,'little')+hi.to_bytes(2,'little')+bytes([0x14,6,2])
        checks['service_primary_wire']=(len(wire)==1 and bytes.fromhex(wire[0].group(1).decode())==expected and wire[0].start()<found[0].start())
    return checks,row


def service_db_pair_matches(boards):
    rows=[b.get('service_db',{}) for b in boards.values()]
    return len(rows)==2 and all(rows) and all(
        rows[0].get('local_'+kind)==rows[1].get('peer_'+kind) and
        rows[1].get('local_'+kind)==rows[0].get('peer_'+kind) for kind in ('method','event'))


def tx_timing_checks(data):
    """One board's TCXO observations only; never subtract peer clocks."""
    fields='sample sequence counter submit program returned irq'.split()
    pattern=('PCM_TX_TIME '+' '.join(f+r'=(\d+)' for f in fields)+r' scope=local-tcxo-not-e2e\r?\n').encode()
    rows=[dict(zip(fields,map(int,m))) for m in re.findall(pattern,data)]
    checks={'tx_time_count':len(rows)==data.count(b'PCM_TX_TIME ')==8,
            'tx_time_order':len(rows)==8,
            'tx_time_metadata':len(rows)==8}
    meta={int(a):(int(b),int(c)) for a,b,c in re.findall(rb'PCM_META sample=(\d+) rx=0 sequence=(\d+) counter=(\d+) ',data)}
    observations=[]
    for i,r in enumerate(rows):
        checks['tx_time_order'] &= (r['sample']==i and r['sequence']==i+1 and r['irq']==0 and 0<r['submit']<=r['program']<=r['returned'])
        checks['tx_time_metadata'] &= meta.get(i)==(r['sequence'],r['counter'])
        r['queue_wait_us']=r['program']-r['submit']
        r['native_hold_us']=r['returned']-r['program']
        if i:
            prev=rows[i-1]
            checks['tx_time_order'] &= (r['counter']>prev['counter'] and r['submit']>=prev['submit'] and r['program']>prev['program'])
            r['submit_delta_us']=r['submit']-prev['submit']
            r['program_delta_us']=r['program']-prev['program']
            if r['counter']!=prev['counter']+1:
                observations.append({'sequence':r['sequence'],'counter_delta':r['counter']-prev['counter'],
                    'submit_delta_us':r['submit_delta_us'],'program_delta_us':r['program_delta_us'],
                    'submit_after_previous_program_plus_10ms_us':r['submit']-prev['program']-10000})
    return checks,{'clock':'one-board TCXO; no e2e latency or RF timestamp claim','samples':rows,'counter_gaps':observations}


def pcm_source_checks(data,prefill,stall,timing):
    checks={'pcm_prefill_manifest':bool(prefill)==(b'PCM_PREFILL ' in data),
            'pcm_stall_manifest':bool(stall)==(b'PCM_SOURCE_STALL ' in data)}
    if prefill:
        fields='origin eligible buffer_us period_us credits irq'.split()
        rows=[dict(zip(fields,map(int,m))) for m in re.findall(('PCM_PREFILL '+' '.join(f+r'=(\d+)' for f in fields)+r' scope=local-tx-not-e2e\r?\n').encode(),data)]
        samples=timing.get('samples',[])
        checks['pcm_prefill_gate']=False
        if len(rows)==data.count(b'PCM_PREFILL ')==1 and len(samples)==8:
            r=rows[0]
            checks['pcm_prefill_gate']=(r['buffer_us']==20000 and r['period_us']==10000 and r['credits']==2 and r['irq']==0 and r['eligible']==r['origin']+20000 and
                all(r['origin']+(t['sequence']-1)*10000<=t['submit']<=t['program']<r['origin']+(t['sequence']-1)*10000+40000 and t['program']>=r['eligible'] for t in samples))
    if stall:
        rows=re.findall(rb'PCM_SOURCE_STALL from=(\d+) until=(\d+) irq=0 scope=test-source-only\r?\n',data)
        checks['pcm_source_stall_executed']=len(rows)==data.count(b'PCM_SOURCE_STALL ')==1 and int(rows[0][1])-int(rows[0][0])==10000
    return checks


def pcm_capability_bytes(maximum_sdu):
    """Independent standard capability vector shared by initial/post-auth reads."""
    if type(maximum_sdu) is not int or maximum_sdu not in (320, 640):
        raise ValueError('unknown capability maximum')
    return bytes.fromhex('01000000000014010204000201020301010401020501010602')+maximum_sdu.to_bytes(2,'little')+bytes.fromhex('0101000000')


def property_checks(data, configuration=False, *, configuration_readbacks=True,maximum_sdu=320):
    if type(maximum_sdu) is not int or maximum_sdu not in (320,640):raise ValueError("unknown capability maximum")
    """Actual peer read bytes, independent table vectors; not configuration/PCM acceptance."""
    ids=(0x1015,0x1016,0x1019,0x101a,0x1077,0x101f,0x1020,0x1078)
    if configuration:ids+=(0x1063,0x106f)
    count=len(ids)
    local=re.findall(rb'PCM_PROPERTY_LOCAL uuid=([0-9a-f]{4}) handle=(\d+) irq=0\r?\n',data)
    reads=re.findall(rb'PCM_PROPERTY_READ uuid=([0-9a-f]{4}) handle=(\d+) length=(\d+) value=([0-9a-f]+) irq=0\r?\n',data)
    served=re.findall(rb'PCM_PROPERTY_SERVE handle=(\d+) request=\d+ status=0 length=(\d+) result=0 irq=0\r?\n',data)
    ranges=re.findall(rb'PCM_PROPERTY_SERVICE uuid=(060[56]|0614) first=(\d+) last=(\d+) irq=0\r?\n',data)
    checks={'property_local_count':len(local)==data.count(b'PCM_PROPERTY_LOCAL ')==count,
            'property_read_count':len(reads)==data.count(b'PCM_PROPERTY_READ ')==count,
            'property_serve_count':len(served)==data.count(b'PCM_PROPERTY_SERVE ')==count+(10 if configuration and configuration_readbacks else 0),
            'property_service_ranges':len(ranges)==data.count(b'PCM_PROPERTY_SERVICE ')==(3 if configuration else 2),
            'property_values':False,'property_handles':False,'property_serve_handles':False}
    own={int(u,16):int(h) for u,h in local};peer={int(u,16):int(h) for u,h,_,_ in reads}
    row={'local':{str(k):v for k,v in own.items()},'peer':{str(k):v for k,v in peer.items()}}
    if len(own)!=count or len(peer)!=count or set(own)!=set(ids) or set(peer)!=set(ids):return checks,row
    regions={int(u,16):(int(lo),int(hi)) for u,lo,hi in ranges}
    service_ids={0x605,0x606,0x614} if configuration else {0x605,0x606}
    def region(u):return 0x605 if u in ids[:2] else 0x614 if u in (0x1063,0x106f) else 0x606
    checks['property_handles']=(len(set(own.values()))==len(set(peer.values()))==count and set(regions)==service_ids
        and all(0<h<=65535 for h in own.values()) and all(regions[region(u)][0]<h<=regions[region(u)][1] for u,h in peer.items()))
    media=[bytes.fromhex(v.decode()) for u,_,_,v in reads if int(u,16)==0x106f]
    if configuration:row['peer_media']=media[0][0] if len(media)==1 and len(media[0])==1 else 0
    def expected(u,handles):
        if u==0x1063:return b'WS63 PCM source'
        if u==0x106f:return bytes([row['peer_media'] if handles is peer else 1])
        if u in ids[:2]:return bytes([1 if u==0x1015 else 2]*2+[0,0])
        if u in (0x1019,0x101f):
            source=u==0x1019
            return bytes([1 if source else 2,0x21])+handles[0x101a if source else 0x1020].to_bytes(2,'little')+handles[0x1077 if source else 0x1078].to_bytes(2,'little')
        if u in (0x101a,0x1020):return pcm_capability_bytes(maximum_sdu)
        return bytes([1,0,0,0])
    checks['property_values']=([int(u,16) for u,_,_,_ in reads]==list(ids) and all(int(n)==len(bytes.fromhex(v.decode())) and bytes.fromhex(v.decode())==expected(int(u,16),peer) for u,_,n,v in reads))
    extra=[(own[u],n) for u in ids[:2] for n in (4,74,4,74,4)] if configuration and configuration_readbacks else []
    checks['property_serve_handles']=(sorted((int(h),int(n)) for h,n in served)==sorted([(h,len(expected(u,own))) for u,h in own.items()]+extra))
    return checks,row


def property_pair_matches(boards):
    rows=[b.get('properties',{}) for b in boards.values()]
    return len(rows)==2 and all(rows) and rows[0].get('local')==rows[1].get('peer') and rows[1].get('local')==rows[0].get('peer')
