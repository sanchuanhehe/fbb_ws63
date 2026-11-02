"""Configured service/normal native channel evidence, never PCM acceptance.

Reuse independently constructed standard configuration vectors; require actual
served methods, native observation, ordered retirement and cross-board wire/map
agreement. Model transcripts and hardware logs remain separate inputs.
"""
import re
from service_config_evidence import vectors


def release_response_contract(data):
    """Versioned declaration for the existing single-parent-generation reader."""
    prefix=b'RELEASE_RESPONSE_CONTRACT '
    found=list(re.finditer(rb'\[AUDIOCTRL\] RELEASE_RESPONSE_CONTRACT generation=1 deferred=1 irq=0\r?\n',data))
    declared=prefix in data
    return declared,(not declared or len(found)==data.count(prefix)==1),found[0].start() if found else -1


def native_channel_rows(data):
    """Shared raw native lifecycle records; callers apply their own scope gates."""
    def rows(pattern): return list(re.finditer(pattern+rb'\r?\n', data))
    bind=rows(rb'SERVICE_CHANNEL_BIND generation=1 role=([01]) irq=0')
    ready=rows(rb'SERVICE_CHANNEL_READY generation=1 epoch=1 role=([01]) handle=(\d+) associated=3 tx=1 rx=1 observed_generation=1 status=(\d+) irq=0 wire=([0-9a-f]{112}) map=([0-9a-f]{20})')
    retired=rows(rb'SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued=(\d+) term_ack=(\d+) term_rx=(\d+) term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0')
    closed=rows(rb'PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0')
    return bind,ready,retired,closed


def channel_checks(data, node, role, service, properties):
    def rows(pattern): return list(re.finditer(pattern+rb'\r?\n', data))
    bind,ready,retired,closed=native_channel_rows(data)
    deferred_release,contract_valid,contract_at=release_response_contract(data)
    release_requests=rows(rb'SERVICE_MEDIA_REQUEST handle=(\d+) epoch=(\d+) error=0 value=(050201010201) irq=0')
    release_responses=rows(rb'SERVICE_MEDIA_REPLY epoch=(\d+) error=0 value=(050201000200) irq=0')
    calls=rows(rb'SERVICE_REMOTE_CALL opcode=(\d+) handle=(\d+) value=([0-9a-f]+) irq=0')
    replies=rows(rb'SERVICE_REMOTE_REPLY opcode=(\d+) handle=(\d+) value=([0-9a-f]+) irq=0')
    local=rows(rb'SERVICE_LOCAL opcode=(\d+) error=0 request=([0-9a-f]+) response=([0-9a-f]+) irq=0')
    served=rows(rb'PCM_CONFIG_SERVE handle=(\d+) error=0 ap1=7 ap2=7 request=([0-9a-f]+) response=([0-9a-f]+) irq=0')
    done=rows(rb'SERVICE_EXERCISE_DONE initiator=([01]) irq=0 scope=channel-only-no-PCM')
    initiator=node==1;count=3 if initiator else 0
    checks={'configured_bind':len(bind)==data.count(b'SERVICE_CHANNEL_BIND ')==1,
        'configured_ready':len(ready)==data.count(b'SERVICE_CHANNEL_READY ')==1,
        'configured_retired':len(retired)==data.count(b'SERVICE_CHANNEL_RETIRED ')==1,
        'configured_done':len(done)==data.count(b'SERVICE_EXERCISE_DONE ')==1,
        'configured_close':len(closed)==data.count(b'PCM_CONFIG_CLOSE ')==1,
        'configured_calls':len(calls)==data.count(b'SERVICE_REMOTE_CALL ')==count,
        'configured_replies':len(replies)==data.count(b'SERVICE_REMOTE_REPLY ')==count,
        'configured_local':len(local)==data.count(b'SERVICE_LOCAL ')==count,
        'configured_served':len(served)==data.count(b'PCM_CONFIG_SERVE ')==(0 if initiator else 2 if deferred_release else 3),
        'configured_no_fixture':not any(x in data for x in (b'PCM_CONFIG_CALL ',b'PCM_CONFIG_DONE ',b'PCM_PDU_OPEN ',b'PCM_SDU_RESULT ',b'IOB_PROFILE ')),
        'configured_wire':False,'configured_order':False,'configured_termination':False,'configured_identity':False,
        'configured_valid_native_rx':False}
    result={}
    if deferred_release:
        expected=int(not initiator)
        checks['configured_served'] &= (contract_valid and len(release_requests)==data.count(b'SERVICE_MEDIA_REQUEST ')==expected and
            len(release_responses)==data.count(b'SERVICE_MEDIA_REPLY ')==expected)
    if not all(checks[k] for k in list(checks)[:10]):return checks,result
    methods=(1,2,5)
    remote=[vectors(3,1,properties.get('peer_media',0))[0],bytes((2,2,1,2)),bytes((5,2,1,1,2,1))]
    local_expected=[vectors(3,properties.get('peer_media',0),1)[0],remote[1],remote[2]]
    responses=[bytes((op,2,1,0,2,0)) for op in methods]
    checks['configured_identity']=(int(bind[0][1])==int(ready[0][1])==role and int(done[0][1])==int(initiator))
    if deferred_release:checks['configured_identity'] &= contract_at<ready[0].start()
    status=int(ready[0][3])
    checks['configured_valid_native_rx']=0<=int(ready[0][2])<256 and status<65536 and bool(status&0x8000) and not status&0x3b3f
    if initiator:
        checks['configured_wire']=all(int(c[1])==op and int(c[2])==service.get('peer_method') and bytes.fromhex(c[3].decode())==expected
            for c,op,expected in zip(calls,methods,remote)) and all(
            int(c[1])==op and int(c[2])==service.get('peer_method') and bytes.fromhex(c[3].decode())==expected
            for c,op,expected in zip(replies,methods,responses)) and all(
            int(c[1])==op and bytes.fromhex(c[2].decode())==req and bytes.fromhex(c[3].decode())==rsp
            for c,op,req,rsp in zip(local,methods,local_expected,responses))
        local_open_order=(replies[1].start()<local[1].start()<ready[0].start() if role==0 else replies[0].start()<local[1].start()<calls[1].start())
        ordered=local[0].start()<calls[0].start() and local_open_order and all(c.start()<r.start() for c,r in zip(calls,replies)) and replies[0].start()<calls[1].start()<replies[1].start()<ready[0].start()<calls[2].start()<retired[0].start()<local[2].start()<done[0].start()
    else:
        checks['configured_wire']=all(int(c[1])==service.get('local_method') and bytes.fromhex(c[2].decode())==req and bytes.fromhex(c[3].decode())==rsp
            for c,req,rsp in zip(served,local_expected,responses))
        if deferred_release:
            req,rsp=release_requests[0],release_responses[0]
            checks['configured_wire'] &= int(req[1])==service.get('local_method') and req[2]==rsp[1] and int(req[2])>0
            ordered=served[0].start()<served[1].start()<ready[0].start()<req.start()<retired[0].start()<rsp.start()<done[0].start()
        else:ordered=served[0].start()<served[1].start()<ready[0].start()<served[2].start()<retired[0].start()<done[0].start()
    checks['configured_order']=ordered and bind[0].start()<ready[0].start()<retired[0].start()<done[0].start()<closed[0].start()
    checks['configured_termination']=tuple(map(int,retired[0].groups()))==((0,0,1) if initiator else (1,1,0))
    result={'wire':ready[0][4].decode(),'map':ready[0][5].decode(),
        'calls':[c[3].decode() for c in calls],'replies':[r[3].decode() for r in replies],
        'served':[s[2].decode() for s in served],'responses':[s[3].decode() for s in served]}
    if deferred_release and not initiator:
        result['served'].append(release_requests[0][3].decode());result['responses'].append(release_responses[0][2].decode())
    return checks,result


def channel_pair_matches(boards):
    by_node={b['node']:b.get('service_channel',{}) for b in boards.values()}
    if set(by_node)!={1,2} or not all(by_node.values()):return False
    a,b=by_node[1],by_node[2]
    return (a['wire']==b['wire'] and a['map']==b['map'] and int(a['map'],16)!=0 and
        a['calls']==b['served'] and a['replies']==b['responses'])
