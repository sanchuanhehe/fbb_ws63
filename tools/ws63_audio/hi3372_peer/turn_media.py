"""Limited, pre-NMI media evidence. Never an operator, a reboot guard or a normal verdict."""
import restart_slots as slots
import restart_turn as turn
from turn_fault import records, sha, BASE, q, need, fields

v=slots.review
pair=v.pair
maps=v.maps


def station_media(raw):
    """Re-use the original parsers for the *complete* records that precede the missing CTRL END."""
    need(not q.quiet_t(raw) and b'[AUDIOCTRL] END ' not in raw,'not the bounded fault prefix')
    up,down=q._rows(raw,'CTRL CONNECTION',2,id=0)
    q._check(up,state=1,reason=0)
    q._check(down,state=2,reason=16)
    auth=q._one(raw,'CTRL QUERY_NATIVE_AUTH_READY',generation=1,conn=0,acb=0,auth_seen=1,
                pair_seen=1,protection=3840,sealed=1)
    bind=q._one(raw,'CTRL SERVICE_CHANNEL_BIND',generation=1,role=1)
    attach=q._one(raw,'ATTACH',core_generation=1,**q._OWNER)
    ev,ready,retired=q._wire(raw)
    config=q._one(raw,'CTRL PCM_CONFIG_CLOSE',generation=1,active=0,ap1=0,ap2=0)
    notices=[q._one(raw,'CTRL '+name,pending=0,faults=0,rejected=0) for name in
             ('CONNECTION_RETIRED','SERVICE_NOTIFICATIONS_RETIRED','SECURITY_NOTIFICATIONS_RETIRED')]
    need(all(n['submitted']==n['completed'] for n in notices),'notifications outstanding')
    ledger=q._pools(raw)
    capture,done,windows=q._resources(raw,ledger)
    child=q._one(raw,'CTRL QUERY_VENDOR_CHILD',version=1,generation=1,epoch=1,handle=1,
                 phy_result=0,installed=1,scheduled=1)
    installer=q._one(raw,'CTRL BMIC_INPUT_RETIRED',version=1,generation=1,epoch=1,acb=0,iob=1,
                     installed=1,checked=1,matched=1,retired=1)
    cleared=q._one(raw,'CTRL PARENT_MATERIAL_RETIRED',generation=1,fault=0,cleared=1,
                   scope='private-copy-only')
    parent=q._one(raw,'CTRL PARENT_AUTH_RETIRED',generation=1,fault=0,notification_error=0)
    close=q._one(raw,'CTRL LLCP_END',close=0,destroyed=1,queued=0,submitted=0,received=0)
    vendor=q._one(raw,'CTRL QUERY_VENDOR_CONTEXT',version=1,generation=1,acb=0,group=8,label=0,
                  precursor=1,proposal=1,member=0,ticks=80,sdu_g=320,sdu_t=320,error=0,retired=1)
    q._ordered(up,auth,bind,attach,ev[0],ev[1],ready,retired,ev[-1],capture,down,config,*notices,
               ledger['tx'],child,done,installer,cleared,parent,close,vendor)
    instant=vendor['instant']
    timing=q._one(raw,'OPEN_TIMING',epoch=1,generation=1,role=1,instant=instant)
    starts=q._one(raw,'QUERY_START_SCOPE',version=1,parent=1,stream=1,open=1,instant=instant)
    q._ordered(config,starts,timing,ledger['tx'])
    need(starts['count'] in (2,3) and 0<timing['ready_us']<=starts['associated_us']<=windows[0]['source']['start_us'],
         'missing READY or unbound START')
    t=dict(quiet=False,complete=False,ledger=ledger,windows=windows,start_scope=starts)
    q._decisions(raw,t)
    q._data(raw,t)
    t['retire_track']=q._track(raw,t)
    return t,ready,child


def associate(fetch,raw,t,ready,child):
    """Bind the retained B2 to the live installation. No reconstructed handoff/map report."""
    cp=v.cp
    g=v.g
    link=v.services.forward(v.services.decode_services(fetch('services')),v.services.decode(fetch('connection')),
                            expected_address=v.services.FANGGE_ADDRESS_ISOLATED_309)
    group=g.native_group_record(fetch('native-group'))
    ctl=g.native_controller_record(fetch('native-controller'))
    member=g.native_member_record(fetch('native-member'))
    paths=g.host_path_record(fetch('host-paths'),guarded=True)
    channel=g.native_open_record(fetch('native-open'))
    trace=g.native_member_hci_record(fetch('native-member-hci'))
    fields(group,phase=4,creates=1,removes=1,host_new=1,host_gone=1,wrong=0,connection=1,set=8,group=0)
    controller=cp.inspect_controller(link,group,ctl,bandwidth=1)
    fields(controller,confirmed=True,retired=True)
    allocation=(group['set'],group['group'],ctl['member_handle'])
    opening=cp.inspect_open(raw,link,channel,member,allocation,query_media=True)
    fields(opening,ssap_open=True)
    need(link['linked'] and cp.labels_before_create(trace) and
         allocation==(paths['set'],paths['group_handle'],paths['handle'])==(8,0,0xa2)
         and group['generation']==paths['generation'] and
         all(paths[k]==member[k] for k in ('generation','connection','set','label','handle')),
         'unbound G group/member or label order')
    # The post-retirement handoff was not emitted. Use both parent samples for peer identity
    # and do not classify these as a DEVICE_SERVER_HANDOFF or service discovery pass.
    a,b=cp.ws63_events(raw,'PARENT')
    for i,row in enumerate((a,b)):
        fields(row,sample=str(i+1),acb='0',generation='1',role='1',peer='eeef339b8d5c',protection='3840',
               interval='80',map_pending='0',revalidated='1')
    station=dict(generation=int(a['generation']),handoff_address=a['peer'])
    ingress=cp.inspect_vendor_open_ingress(raw,station,opening,expected_version='2')
    fields(ingress,complete=True)
    ctx=cp.inspect_vendor_context(raw,ingress)
    fields(ctx,confirmed=True)
    fields(cp.inspect_b2_queue(raw,ingress,ctx),confirmed=True)
    first,last=ingress['records']
    fields(first,opcode='00b0',length='60')
    fields(last,opcode='00b2',length='36')
    b0,b2=bytes.fromhex(first['pdu']),bytes.fromhex(last['pdu'])
    instant=t['start_scope']['instant']
    wire=bytes.fromhex(ready['wire'])
    pid=child['pid']
    need(len(wire)==56 and wire[:6]==b2[3:5]+b2[6:10] and b2[3:6]==bytes((8,0,0)) and
         b0[4:6]==b2[3:5] and b0[9:12]==b0[12:15]==wire[22:25]==wire[25:28]==bytes.fromhex(pid)[::-1]
         and int.from_bytes(b2[6:10],'little')==instant and a['wire_map']==b2[11:21].hex(),
         'retained B0/B2/child mismatch')
    bnd=dict(g_generation=paths['generation'],g_connection=paths['connection'],g_handle=paths['handle'],
             g_local_group=paths['group_handle'],external_set=paths['set'],member_slot=0,label=paths['label'],
             t_acb=0,pid=pid,instant=instant,peer=a['peer'])
    fields(bnd,label=0,g_connection=1)
    t['identity']=dict(group=8,label=0,member_slot=0,instant=instant,peer=a['peer'],local_method=17,remote_method=22)
    plan,=cp.ws63_events(raw,'QUERY_VENDOR_PLAN')
    fields(plan,generation='1',epoch='1',acb='0',pid=pid,instant=str(instant),parent_crc=child['sed_crc'],last_check='0')
    fields(child,expected_crc=child['sed_crc'])
    q._one(raw,'CTRL QUERY_VENDOR_RADIO',version=3,generation=1,acb=0,pid=pid,period_g=10000,period_t=10000,
           pdu_g=327,pdu_t=327,slot_g=13,slot_t=13,frame=0,bw=1,pilot=3,stage=6,result=0)
    return dict(binding=bnd,b0=b0.hex(),b2=b2.hex(),group_removed=True,
                t_handoff_report=None,t_radio_map_report=None,peer_source='T parent samples 1 and 2',
                g_controller_status=controller['confirmed'],g_open_and_release=opening['confirmed'])


def hops(raw,a,count):
    """Local T mask model only. No inference of G tune, TX, or physical capture."""
    b=a['binding']
    m=maps.board(raw,dict(service_channel_map_binding_version=1,vendor_child_map_version=1,
                          service_channel_first_parent_version=1,vendor_b2_map_version=1))
    p=m['plan']
    need(all(m['checks'][k] for k in ('same_installation','native_readback','event_order',
         'plan_matches_original_ready','bounded_complete_records','reservation_identity','changes_accounted')),
         'incomplete actual T installation')
    fields(p,anchor=b['instant'],parent=1,child=1,role=1,group=80,reservation=3750,installation=1)
    fields(m['header'],events=count,role=1,fault=0,switches=0)
    q._one(raw,'CTRL VENDOR_B2_FENCE',version=1,generation=1,acb=0,child=1,group=8,label=0,
           checks=count,updates=0,overflow=0)
    phy=q._one(raw,'PHY_OBSERVE',generation=1,result=0,handle=1,mismatches=0,profile=2,
               format_tx=0,format_rx=0,bw_tx=1,bw_rx=1,sync2=0,sync3=0)
    mask=int.from_bytes(bytes.fromhex(p['map']),'little')
    live=int.from_bytes(maps.native_sed_map(bytes.fromhex(a['b2'])[11:21]),'little')
    need(mask==live & maps.TWO_MHZ and mask and phy['checks']>=count and phy['sed92']&0x6707==0x0101 and
         phy['sync0']|phy['sync1']<<16==maps.encode(int(b['pid'],16),0),'wrong T projection')
    seed=phy['sync0']^phy['sync1']
    rf=[2402+maps.RF[maps.physical(maps.prn((p['anchor']+i*80)&maps.MASK,seed),mask)] for i in range(count)]
    return dict(centres_mhz=rf,mask=p['map'],checks=m['checks'],same_map_switches=0)


def review():
    row,data,raw=records()
    # The AP0 transport deliberately leaves the two application verdicts unset.
    # The NMI prevents a normal verdict regardless of the G resource checks.
    fields(row,g_parent_down=True,normal_release=None,failed_window=True,media_pass=None,
           confirmed=False,reusable=False)
    need(len(data)==50,'G object count')
    t,ready,child=station_media(raw)
    fetch=data.__getitem__
    a=associate(fetch,raw,t,ready,child)
    b=a['binding']
    s=slots.decode(data[slots.RECORD])
    g=pair.ge.observe_restart(fetch,second_psn=s['newbase'])
    first,second=g['windows']
    projection=slots.project(s,instant=b['instant'],generation=b['g_generation'],
        first_begin=first['fangge']['source_begin'],second_begin=second['fangge']['source_begin'],
        observed=second['rx_lead']['observed'],generated=second['fangge']['first_generated'])
    control=pair._binding(g,t,*pair._last_control(fetch),True)
    fields(control,control_pair=True,g_member_linked=True,g_paths_installed=True)
    need(all(g['resources'].values()) and g['transport']['media_completions']['balanced']
         and first['checks']['stop'] and second['checks']['stop'],'incomplete G local lifecycle')
    native=v.rx_summary(raw)
    prefix,span,census=turn.retire._coverage(raw,native)
    axes=turn.ledger.receive_axis(prefix,census,span,t['windows'])
    association=hops(raw,a,native['descriptors'])
    windows=[]
    for i,(gw,tw) in enumerate(zip(g['windows'],t['windows'],strict=True)):
        src=pair._g_source(i,g,gw,second_psn=s['newbase'])
        receiver=pair._g_rx(i,gw)
        back=pair._t_source(i,t,tw,True)
        fields(src,host_hci_a4_match=True)
        fields(back,all_submitted=True)
        rows=[r for r in t['retire_track']['rows'] if r['generation']==i+1]
        fields(tw['tx'],unconfirmed=300,credits=2,tx_used=0,credit_errors=0)
        r=turn.retire._window(i,gw,tw,receiver,rows,prefix,span,b)
        need(len(r['tickets'])==300 and src['sdk_indices']==list(range(300)) and
             set(tw['map']['t_indices'])<=set(src['sdk_indices']),'mismatched source bitmap')
        windows.append(dict(number=i+1,tx_psn_base=src['psn_base'],tickets=r['tickets'],rx_axis=axes[i],
              g_to_t=turn.ledger.direction(src,tw['rx'],fangge_tx=True),
              t_to_g=turn.ledger.direction(back,receiver,fangge_tx=False),
              t_ramp_base=tw['map']['sequence_base'],t_duplicate=tw['map']['row']['dup'],
              g_duplicate=receiver['duplicates'],t_retirement=turn.ledger.classify(r['tickets'])))
    return raw,dict(normal_release=False,failed_window=True,media_pass=False,reusable=False,
        omitted_fields=['CTRL END','DISC SCOPE','DEVICE_SERVER_HANDOFF','QUERY_RESPONDER_END','QUERY_VENDOR_RADIO_MAP'],
        trial=row['trial'],plan_sha256=row['plan_sha256'],g_sha256=sha(BASE/'result.json'),
        t_sha256=row['terminal_trace']['t_full_sha256'],t_prefix=row['terminal_trace']['prefix_sha256'],
        g_resources=g['resources'],g_credit=g['transport']['media_completions'],t_credit=t['ledger']['tx'],
        t_channel_retired=True,tx_air='UNCONFIRMED',association=a,slots=projection,control=control,
        rf=0,windows=windows,rx=census), t,native,association
