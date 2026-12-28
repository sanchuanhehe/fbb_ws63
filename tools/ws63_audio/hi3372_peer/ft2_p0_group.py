"""Offline G-only FT2/P0 group review. Caller supplies one identity-checked terminal snapshot."""
import compare_native_parent as cp
import compare_services as services
import ft2_read


def _same(record,**fields):
    return all(type(record.get(k)) is type(v) and record[k]==v for k,v in fields.items())


def controller(link,group,c):
    """Review this 0x2811 profile without substituting FT1 bytes into the common reader."""
    a=cp.controller_receipt(group,c)
    a.update(transport_verified=False,fault_remove_receipts=False)
    if not (_same(link,linked=True,generation=1,local_conn=1) and
            link['authentication']==dict(completion='completed',status=0,info_present=True) and
            _same(group,initialized=True,generation=1,connection=1,set=8,group=0,wrong=0,init_rc=0,
                  host_new=1,creates=1,host_set=8,host_member=0) and
            _same(c,initialized=True,generation=1,connection=1,version=5,role=0,role_rc=0,register_rc=0,
                  conflict=0,group_handle=0,member_handle=162,member=0,count=1)):
        return dict(a,outcome='unverified_group_owner')
    wire=ft2_read.profile(0).hex()
    if not (_same(c,set_len=36,set_wire=wire,sent_len=36,sent_wire=wire) and
            c['set_transport']==dict(calls=1,length=41,returns=1,status=0,
                                     wire='a111282400'+wire,truncated=False)):
        return dict(a,outcome='unverified_ft2_p0_set_transport')
    a['transport_verified']=True

    def completed(prefix,payload):
        return (a[prefix+'_dli_ingress'].get('matches_host_retirement') is True and
                all(c[prefix+'_'+k]==dict(events=1,reason=reason,length=len(payload)//2,
                                           prefix=payload,truncated=False)
                    for k,reason in (('ingress',2),('result',0))))

    if not (_same(c,set_rc=0,set_done=1,set_status=0) and completed('set','112801000801a200')):
        return dict(a,outcome='unverified_2811_receipt')
    a['configured']=True
    if not (_same(group,deinit_rc=0xffffffff,removes=1,host_gone=1) and group['phase'] in (4,8) and
            _same(c,remove_len=1,remove_set=8,remove_done=1,remove_rc=0,remove_status=0) and
            c['remove_transport']==dict(calls=1,length=6,returns=1,status=0,wire='a10428010008',truncated=False)
            and completed('remove','0428010008')):
        return dict(a,outcome='unverified_2804_or_host_removal')
    if group['phase']==8:
        return dict(a,fault_remove_receipts=True,outcome='fault_group_command_and_host_removal_only')
    return dict(a,confirmed=True,retired=True,outcome='native_controller_group_programmed_and_retired')


def lifetime(fetch):
    """Local command, Host and path evidence. No T, normal joint exit, RF or performance verdict."""
    link=services.forward(services.decode_services(fetch('services')),services.decode(fetch('connection')),
                          expected_address=services.FANGGE_ADDRESS_ISOLATED_309)
    group=cp.native_group_record(fetch('native-group'))
    c=cp.native_controller_record(fetch('native-controller'))
    a=controller(link,group,c)
    out=dict(controller=a,phase=group.get('phase'),local_release=None,
             normal_release=None,t_reception=None,media_pass=None,rf=None)
    if not a['configured']:
        return out
    m=cp.native_member_record(fetch('native-member'))
    h=cp.native_member_hci_record(fetch('native-member-hci'))
    p=cp.host_path_record(fetch('host-paths'),guarded=True)
    channel=cp.native_open_record(fetch('native-open'))
    if not all(x.get('initialized') for x in (m,h,p,channel)):
        return out
    host=ft2_read.host_retirements(h,m,generation=1)
    pair=ft2_read.read_pair(fetch('ft2-events'),c,h,pilot=0,generation=1)
    checks=dict(phase4=a['retired'],host=host['host_callbacks_matched'],dli=pair['pair_fields_match'],
                order=cp.labels_before_create(h),down=_same(m,down=1,last_state=2,host_clear=1),
                paths=_same(p,generation=1,connection=1,set=8,label=0,handle=162,group_handle=0,
                            pending=0,ready=True,retired=True,confirmed=True,complete=True,conflicts=0),
                channel=_same(channel,generation=1,connection=1,client=link['client_id'],method=17,
                              source=1,sink=2,pending=0,invalid=0,opened=1,member_up=1,released=1,
                              member_retired=1,open=dict(call_rc=0,responses=1,value='020201000200'),
                              release=dict(call_rc=0,responses=1,value='050201000200')))
    return dict(out,checks=checks,local_release=all(v is True for v in checks.values()))
