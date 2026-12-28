"""Review-only, in-memory T evidence. No operator entry point or permission to access G."""
import hashlib
import re
import rq01_result as result
import parent_auth_evidence as auth
import hci_event_evidence as events
import crypto_message_evidence as messages
from discovery_evidence import handoff_retirement
from pcm_observation_evidence import connection_notification_observation, hci_timer_observation


def review_fault_parked(raw: bytes) -> dict:
    """Only the reviewed generation-2 no-RX fault. Caller must bind the entire reset slice."""
    q, need = result.qr, result.v.need
    need(type(raw) is bytes and not q.quiet_t(raw), 'not a T fault slice')
    try:
        f = result._silence(raw)  # authentic marker, both STARTs, first STOP, 2x map, full TX ticket census
        x, y = f['t_sources']
        a, b = f['t_receivers']   # second row is the actual QUERY_WINDOW_RX, valid is a flag
        tx1, tx2, rx = x['retired_tickets'], y['retired_tickets'], a['callbacks']
        need(x['full_source'] and 0 < tx2 < tx1 and 0 < rx == a['valid'] == a['consumed'] <= tx1
             and b['received'] == b['delivered'] == b['consumed'] == b['zero'] == 0 and
             b['unique_indices'] == [] and f['stop_count'] == 1 and f['normal_release'] is False,
             'wrong first source, incomplete first STOP or non-silent second window')
    except result.INVALID as exc:
        raise ValueError('unverified retained-member timeout') from exc
    n = tx1 + tx2
    need(q.drains.board(raw,1)['observation_pass'] and q.drains.rx_board(raw,1,1,1)['observation_pass']
         and q.custody_observation(raw,1,1)['observation_pass'], 'drain or RX copy ownership')
    need(handoff_retirement(raw,2)['observation_pass'] and connection_notification_observation(raw)['pass']
         and hci_timer_observation(raw)['pass'] and auth.observe_security_queue(raw)['pass']
         and auth.observe_security_timers(raw)['pass'] and all(f(raw)['observation_pass'] for f in
         (events.observe,events.observe_context,events.observe_nodes,events.observe_worker,messages.observe)),
         'unretired callbacks, timers or selected messages')
    # Preserve the complete old fault_exit ordering. Require exact record framing and unique keys.
    positions = {}
    def seen(tag, **expected):
        prefix = ('[AUDIO'+tag.replace(' ','] ',1)+' ').encode()
        matches = list(re.finditer(rb'^'+re.escape(prefix)+rb'([^\r\n]+)\r?\n',raw,re.M))
        conn = tag == 'CTRL CONNECTION'
        need(len(matches) == raw.count(prefix) == (2 if conn else 1),'framing '+tag)
        row = matches[expected['state']-1 if conn else 0]
        if conn: tag += str(expected['state'])
        pairs = [t.partition(b'=') for t in row[1].split(b' ')]
        need(all(sep and re.fullmatch(rb'[A-Za-z0-9_]+',k) and re.fullmatch(rb'[-A-Za-z0-9_.]+',v)
                 for k,sep,v in pairs), 'tokens '+tag)
        fields = {k:v for k,_,v in pairs}
        need(len(fields) == len(pairs), 'duplicate field '+tag)
        if b'irq' in fields or tag not in ('CTRL FAIL','CTRL FAIL_CLEANUP'): expected['irq']=0
        for k,v in expected.items():
            need(fields.get(k.encode())==str(v).encode(),'wrong '+tag+' '+k)
        need(not positions or row.start()>max(positions.values()),'order '+tag)
        positions[tag]=row.start()
        return row.end()

    seen('CTRL CONNECTION',id=0,state=1,reason=0)
    need(raw.index(q._BOOT)<positions['CTRL CONNECTION1'],'connection before boot')
    seen('CTRL QUERY_NATIVE_AUTH_READY',generation=1,conn=0,acb=0,auth_seen=1,pair_seen=1,sealed=1,protection=3840)
    seen('CTRL SERVICE_CHANNEL_READY',generation=1,epoch=1,role=1,handle=1,tx=1,rx=1,associated=3)
    need(positions['CTRL SERVICE_CHANNEL_READY']<result.maps._rows(raw,'EVENT')[-1][0]<
         result.maps._one(raw,'STOP_TAIL')[0], 'unexpected STOP record order')
    seen('PCM STOP_TAIL',generation=1,token=5,associated=1,native_quiet=1,result=0)
    seen('PCM STOP_FAILURE',version=1,generation=1,token=5,result=0,seen=0,overflow=0)
    seen('PCM END',node=2,fault=-8,submitted=n,received=rx,consumed=rx)
    seen('PCM RETIRED_REPORT_CAPTURE',session=1,parent=1,stored=1,held=1,dropped=0,captured_us=y['public_end_us'])
    seen('CTRL FAIL',where='pcm_endpoint',code='0xfffffff8',stage=8)
    seen('CTRL FAIL_CLEANUP',request='0x0')
    seen('CTRL CONNECTION',id=0,state=2,reason=17)
    seen('CTRL QUERY_RESPONDER_END',version=2,generation=1,state=99,conn=0,down=1,reason=17,foreign=0,
         invalid=0,first_control=17,pair_events=1,pair_status=0,auth_events=1,auth_status=0,auth_info=1)
    seen('CTRL PCM_CONFIG_CLOSE',generation=1,active=0,ap1=0,ap2=0)
    seen('CTRL SERVICE_CHANNEL_FAULT_RETIRED',generation=1,epoch=1,state=6,fault=-3,native_fault=-9,
         native_retired=1,parent_alive=0,native=0,owner_fault=0,tx=0,rx=0,associated=0,queued=0,
         inflight=0,rx_used=0,txpd=0,buffers=0,tx_queued=0,tx_inflight=0,tx_done=0)
    seen('CTRL QUERY_VENDOR_CHILD',version=1,generation=1,epoch=1,handle=1,phy_result=0,installed=1,scheduled=1)
    seen('CTRL PREBIND_RETIRED',generation=1,queued=1,delivered=1,discarded=0)
    seen('CTRL TM_RETIRED',generation=1,queued=43,delivered=43,discarded=0,cancelled=0,rejected=0)
    for role,count in [('CONNECTION',2),('SERVICE_NOTIFICATIONS',24),('SECURITY_NOTIFICATIONS',2),
                       ('PARAMETER_NOTIFICATIONS',1)]:
        seen('CTRL '+role+'_RETIRED',submitted=count,completed=count,rejected=0,faults=0,pending=0)
    seen('CTRL HCI_QUEUE_RETIRED',generation=1,acb=0,queued=43,executed=43,rejected=0,pending=0,invalid=0,
         discarded=0,cancelled=0,context_errors=0)
    seen('CTRL SECURITY_HCI_RETIRED',version=2,generation=1,command_pending=0,timer_pending=0,
         command_faults=0,timer_faults=0)
    seen('CTRL FAULT_CONTROL_RETIRED',generation=1,conn=0,lcid=0,local_db='retained',state='faulted')
    pools = dict(tx_used=0,rx_used=0,credits=2)
    seen('PCM REARM_POOLS',parent=1,native_rx=0,txpd=0,buffers=0,queued=0,inflight=0,completed=0,**pools)
    seen('PCM REARM_RETIRED',parent=1,session=1,fault=-8,core_generation=3,submitted=n,received=rx,state='parked',**pools)
    seen('CTRL FAULT_ENDPOINT_PARKED',generation=1,reconnect='not_started')
    seen('CTRL QUERY_VENDOR_CONTEXT',version=1,generation=1,acb=0,group=8,label=0,member=0,retired=1,error=0,
         precursor=1,proposal=1,ticks=80,sdu_g=320,sdu_t=320,instant=q._one(raw,'OPEN_TIMING')['instant'])
    seen('CTRL BMIC_INPUT_RETIRED',version=1,generation=1,epoch=1,acb=0,iob=1,installed=1,checked=1,matched=1,retired=1)
    seen('CTRL SECURITY_TIMER_RETIRED',generation=1,pending=0,stale=0,failures=0,create_failed=0)
    seen('CTRL SECURITY_COMMAND_QUEUE_RETIRED',generation=1,pending=0,stale=0,failures=0,rejected=0)
    seen('CTRL SECURITY_CRYPTO_EPOCH_RETIRED',version=1,generation=1,acb=0,phase=3,binds=1,closed=1,retired=1,
         foreign=0,unscoped=0,denied=0,callback_blocked=0,faults=0)
    seen('CTRL SECURITY_CRYPTO_MESSAGES_RETIRED',generation=1,pending=0,dispatching=0,freeing=0,faults=0)
    seen('CTRL PARENT_MATERIAL_RETIRED',generation=1,fault=-9,cleared=1,scope='private-copy-only')
    seen('CTRL PARENT_AUTH_RETIRED',generation=1,fault=-9,notification_error=0,scope='adapter-not-full-SM')
    seen('PCM TX_RAW_SCOPE',generation=1,returned=n,overflow=0)
    seen('PCM TX_RETIRE_TRACK',version=2,parent=1,epoch=1,handle=1,count=n,first_count=tx1,overflow=0)
    seen('PCM TX_LEDGER',generation=1,submitted=n,programmed=n,returned=n,collected=n,valid=1,free=2,
         expired=0,cancelled=0,security=0,queued=0,inflight=0,done=0)
    seen('PCM TX_DRAIN_SCOPE',generation=1,started=1,ended=1,held=0,collisions=0)
    seen('PCM RX_NATIVE',queued=rx,delivered=rx,released=rx,used=0)
    seen('PCM RX_DRAIN_SCOPE',generation=1,sequence=1,epoch=1,started=1,ended=1,held=0,initialized=0,periodic_used=0)
    seen('PCM RX_DRAIN_NATIVE',version=1,blocked_descriptors=0,discarded_copies=0)
    seen('PCM RX_CUSTODY',parent=1,offered=rx,freed=rx,copy_retired=rx,quarantined=0,used=0,borrowed=0,
         binds=1,unbinds=1,active_bindings=0)
    seen('PCM RX_SERVICE',seen=rx,pushed=rx,push_failed=0)
    seen('PCM RX_PERIODIC_TOTAL',epochs=2,active=0,used=0,accepted=rx,delivered=rx)
    seen('PCM QUERY_FAULT_DETAIL',version=1,parent=1,child=1,handle=1,tx_final=1,raw=1,ledger=1,radio=1)
    seen('PCM CORE_FAULT',parent=1,session=1,generation=2,result=-8,token=6)
    seen('PCM CORE_FAULT_RX',version=1,parent=1,generation=2,accepted=rx,delivered=rx,radio_lost=0)
    seen('PCM FIRST_FAILURE',version=1,parent=1,session=1,generation=2,phase=4,result=-8)
    seen('PCM FAULT_SOURCE_RUN',generation=2,fault=-8,generated=tx2,captured_us=y['public_end_us'])
    seen('PCM QUERY_TX_FINAL',parent=1,generation=2,valid=1,submitted=tx2,dispatch=tx2,unconfirmed=tx2,**pools)
    seen('DISC SCOPE',version=3,generation=1,phase=5,fault=0,removed=1,queued=0)
    seen('DISC END',eligible=0)
    end = seen('CTRL DEVICE_SERVER_HANDOFF',version=2,generation=1,parent=0,type=0,deferred=1,
               known_peer_only=1,radio_removed=1,address=result.v.services.FANGGE)
    need(result.maps._rows(raw,'QUERY_RX_MAP')[-1][0] < positions['DISC SCOPE'] and
         b'[AUDIO' not in raw[end:] and not re.search(rb'(?m)^(?:boot\.|APP\|dbg uart init ok\.)',raw[raw.index(q._PCM):]),
         'incomplete window reports, late activity or second boot')
    return dict(failed_window=True,normal_release=False,media_pass=False,reusable=False,
                t_quiet='fault_parked_not_reusable',no_rx_us=f['no_rx_us'],tx_sources=[tx1,tx2],rx_sources=[rx,0],
                uart_slice_sha256=hashlib.sha256(raw).hexdigest(),fault_lines={k:1+raw.count(b'\n',0,i) for k,i in positions.items()},
                scope='Retired T records only. No G access, no reset or retry, no future-producer fence.')
