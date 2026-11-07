"""Offline pre-channel PCM configuration evidence; never ISO/audio acceptance.

Construct standard table vectors independently of the firmware's C templates.
Require all requests, per-AP replies, actual reads and cross-board serving.
"""
import re
from pcm_profile import dimensions


def tlv(kind, value):
    return bytes((kind, len(value))) + value


def codec(period_us=10000, pcm_format=None):
    rate,depth,size=2,1,dimensions(period_us)
    if pcm_format is not None:
        f=pcm_format
        if (f['sample_rate_hz'] not in (16000,48000) or f['bits'] not in (16,24) or f['channels']!=1 or
            f['interval_us']!=period_us or f['signed_samples']!=1 or f['little_endian']!=1 or
            f['sdu_bytes']*1000000!=f['sample_rate_hz']*period_us*(f['bits']//8)):
            raise ValueError('selected mono PCM format required')
        rate=2 if f['sample_rate_hz']==16000 else 7;depth=f['bits']//8-1;size=f['sdu_bytes']
    fields = ((1, bytes((rate,))), (2, bytes((depth,))), (3, b'\x01'+bytes(8)),
              (4, b'\x01'), (5, b'\x01'), (6, size.to_bytes(2, 'little')), (7, b'\0'))
    parameters = b''.join(tlv(k, v) for k, v in fields)
    return bytes(5) + bytes((len(parameters),)) + parameters


def qos(period_us=10000, buffer_ms=60, maximum_sdu=None):
    return (bytes((0, 2, 1, 1, 0)) + period_us.to_bytes(3, 'little') +
            (dimensions(period_us) if maximum_sdu is None else maximum_sdu).to_bytes(2, 'little') +
            b'\0' + (20).to_bytes(2, 'little') + buffer_ms.to_bytes(2, 'little'))


def metadata(media):
    return tlv(1, b'\x01'+bytes(3)) + tlv(2, b'\x01') + tlv(3, bytes((1, media)))


def vectors(step, local_media, peer_media, period_us=10000):
    opcode = 2 if step in (0, 4) else 5 if step in (5, 10) else 1
    request = bytearray((opcode, 2)); response = bytearray((opcode, 2)); reads = {}
    for ap, media in ((1, peer_media), (2, local_media)):
        request.append(ap); response.append(ap)
        if opcode == 5:
            request.append(1)  # T/XS30003 table16, unlike table23 event entries
        if opcode == 1:
            m = 0 if step == 1 else (254 if media == 255 else media+1) if step == 2 else media
            fields = b'\x01'+codec(period_us) + b'\x02'+qos(period_us) + b'\x03'+metadata(m)
            if step == 6: fields = b'\x03'+metadata(media)
            if step == 7: fields = b'\x01'+codec(period_us)
            if step in (8, 9):
                q = bytearray(qos(period_us))
                if step == 8: q[5] += 1
                fields = b'\x02'+q
            request += len(fields).to_bytes(2, 'little') + fields
        response += (bytes((12,)) if step in (0, 4) else bytes((0x89, 1, 3)) if step in (1, 2)
                     else bytes((0x87, 3)) if step == 8 else bytes((0x81, 1, 1))+codec(period_us) if step == 6
                     else bytes((0x81, 2, 0, 2))+qos(period_us)[4:] if step == 7 else b'\0')
        if step in (2, 3, 5, 9, 10):
            fields = (tlv(1, codec(period_us))+tlv(2, qos(period_us))+tlv(3, metadata(media))) if step in (3, 9) else b''
            reads[ap] = bytes((ap, ap))+len(fields).to_bytes(2, 'little')+fields
    return bytes(request), bytes(response), reads


def config_checks(data, service, properties, event_release=False):
    def rows(pattern): return list(re.finditer(pattern+rb' irq=0\r?\n', data))
    # The bind scope follows irq, unlike payload lines.
    binds = list(re.finditer(rb'PCM_CONFIG_BIND generation=(\d+) method=(\d+) peer_method=(\d+) local_media=(\d+) peer_media=(\d+) irq=0 scope=prechannel-config-partial-MCP\r?\n', data))
    calls = rows(rb'PCM_CONFIG_CALL step=(\d+) handle=(\d+) length=(\d+) value=([0-9a-f]+)')
    replies = rows(rb'PCM_CONFIG_REPLY step=(\d+) length=(\d+) value=([0-9a-f]+)')
    served = rows(rb'PCM_CONFIG_SERVE handle=(\d+) error=0 ap1=(\d+) ap2=(\d+) request=([0-9a-f]+) response=([0-9a-f]+)')
    reads = rows(rb'PCM_AP_READ step=(\d+) ap=([12]) length=(\d+) value=([0-9a-f]+)')
    closes = rows(rb'PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0')
    transactions = 10 if event_release else 11
    done = list(re.finditer(rb'PCM_CONFIG_DONE transactions='+str(transactions).encode()+rb' reads=10 irq=0 scope=prechannel-not-ISO\r?\n', data))
    checks = {
        'config_bind': len(binds)==data.count(b'PCM_CONFIG_BIND ')==1,
        'config_calls': len(calls)==data.count(b'PCM_CONFIG_CALL ')==transactions,
        'config_replies': len(replies)==data.count(b'PCM_CONFIG_REPLY ')==transactions,
        'config_served': len(served)==data.count(b'PCM_CONFIG_SERVE ')==transactions,
        'config_readback': len(reads)==data.count(b'PCM_AP_READ ')==10,
        'config_done': len(done)==data.count(b'PCM_CONFIG_DONE ')==1,
        'config_closed': len(closes)==data.count(b'PCM_CONFIG_CLOSE ')==1,
        'config_identity': False, 'config_wire': False, 'config_server_state': False, 'config_order': False,
    }
    result = {}
    if not all(checks[k] for k in list(checks)[:7]): return checks, result
    gen, method, remote, local_media, peer_media = map(int, binds[0].groups())
    checks['config_identity'] = (gen==1 and method==service.get('local_method') and remote==service.get('peer_method')
                                 and local_media==1 and peer_media==properties.get('peer_media'))
    if not (1<=local_media<=255 and 1<=peer_media<=255): return checks, result
    expected = [vectors(n, local_media, peer_media) for n in range(11)]
    call_bytes = [bytes.fromhex(m[4].decode()) for m in calls]
    reply_bytes = [bytes.fromhex(m[3].decode()) for m in replies]
    read_expected = [(n, ap, value) for n, (_, _, values) in enumerate(expected) for ap, value in values.items()]
    checks['config_wire'] = (
        all(int(m[1])==i and int(m[2])==remote and int(m[3])==len(call_bytes[i]) and call_bytes[i]==expected[i][0] for i, m in enumerate(calls))
        and all(int(m[1])==i and int(m[2])==len(reply_bytes[i]) and reply_bytes[i]==expected[i][1] for i, m in enumerate(replies))
        and all((int(m[1]), int(m[2]), bytes.fromhex(m[4].decode()))==e and int(m[3])==len(e[2]) for m,e in zip(reads, read_expected)))
    states = (0, 0, 0, 7, 7, 0, 4, 5, 5, 7, 0)
    checks['config_server_state'] = all(int(m[1])==method and int(m[2])==int(m[3])==states[i]
        and bytes.fromhex(m[4].decode())==vectors(i, peer_media, local_media)[0]
        and bytes.fromhex(m[5].decode())==vectors(i, peer_media, local_media)[1] for i,m in enumerate(served))
    read_ids = [(int(m[1]),int(m[2])) for m in reads]
    checks['config_order'] = (read_ids==[(n,ap) for n,ap,_ in read_expected]
        and binds[0].start()<calls[0].start() and binds[0].start()<served[0].start()
        and all(calls[i].start()<replies[i].start()<(calls[i+1].start() if i+1<transactions else done[0].start()) for i in range(transactions))
        and all((data.find(b'PCM_EVENT_RX ') if event_release and int(m[1])==10 else replies[int(m[1])].start())<m.start()<
                (calls[int(m[1])+1].start() if int(m[1])+1<transactions else done[0].start()) for m in reads)
        and served[-1].start()<closes[0].start() and done[0].start()<closes[0].start()<data.find(b'END expected_rejection=1'))
    result = {'calls':[p.hex() for p in call_bytes], 'replies':[p.hex() for p in reply_bytes],
              'served_requests':[m[4].decode() for m in served], 'served_replies':[m[5].decode() for m in served]}
    return checks, result


def config_pair_matches(boards):
    rows = [b.get('service_config', {}) for b in boards.values()]
    return len(rows)==2 and all(rows) and all(rows[i]['calls']==rows[1-i]['served_requests'] and
        rows[i]['replies']==rows[1-i]['served_replies'] for i in (0, 1))
