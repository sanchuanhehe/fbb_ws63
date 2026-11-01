"""Standard1018 release NTF evidence; no ISO/PCM lifecycle success inference."""
import re


def event_checks(data, service):
    patterns = {
        'bind': rb'PCM_EVENT_BIND generation=1 local=(\d+) peer=(\d+) irq=0',
        'tx': rb'PCM_EVENT_TX generation=1 handle=(\d+) code=3 mask=3 ap1=0 ap2=0 irq=0 scope=queued-prechannel-release',
        'rx': rb'PCM_EVENT_RX generation=1 handle=(\d+) code=3 mask=3 applied=3 remaining=0 irq=0 scope=prechannel-release',
        'wire_tx': rb'PCM_EVENT_WIRE direction=tx lcid=(\d+) length=10 pdu=([0-9a-f]+) irq=0',
        'wire_rx': rb'PCM_EVENT_WIRE direction=rx lcid=(\d+) length=10 pdu=([0-9a-f]+) irq=0',
        'done': rb'PCM_EVENT_DONE sent=1 received=1 remote=0 ap1=0 ap2=0 irq=0',
    }
    records = {k:list(re.finditer(pattern+rb'\r?\n',data)) for k,pattern in patterns.items()}
    checks = {'event_'+k:len(v)==1 for k,v in records.items()}
    checks['event_record_count'] = data.count(b'PCM_EVENT_')==6
    checks.update(event_handles=False,event_wire=False,event_order=False)
    if not all(checks['event_'+k] for k in records):return checks,{}
    r={k:v[0] for k,v in records.items()}
    local,peer=map(int,r['bind'].groups())
    checks['event_handles']=(local==service.get('local_event') and peer==service.get('peer_event')
                             and int(r['tx'][1])==local and int(r['rx'][1])==peer)
    if not (16<=local<=65535 and 16<=peer<=65535):return checks,{}
    wire=lambda h:bytes((15,7))+h.to_bytes(2,'little')+bytes((4,0,3,2,1,2))
    tx=bytes.fromhex(r['wire_tx'][2].decode());rx=bytes.fromhex(r['wire_rx'][2].decode())
    checks['event_wire']=(tx==wire(local) and rx==wire(peer) and r['wire_tx'][1]==r['wire_rx'][1])
    reads=[data.find(f'PCM_AP_READ step=10 ap={ap} length=4 value=0{ap}0{ap}0000 irq=0'.encode()) for ap in (1,2)]
    # TX application record means queue reservation; native-transport acceptance
    # is separately required. Peer callback must follow actual wire ingress.
    checks['event_order']=(r['bind'].start()<r['tx'].start()<r['wire_tx'].start()<r['done'].start()
        and r['bind'].start()<r['wire_rx'].start()<r['rx'].start()<reads[0]<reads[1]<r['done'].start()
        and r['done'].start()<data.find(b'PCM_CONFIG_CLOSE '))
    return checks,{'wire_tx':tx.hex(),'wire_rx':rx.hex(),'local':local,'peer':peer}


def event_pair_matches(boards):
    rows=[b.get('service_events',{}) for b in boards.values()]
    return len(rows)==2 and all(rows) and all(rows[i]['wire_tx']==rows[1-i]['wire_rx'] for i in (0,1))
