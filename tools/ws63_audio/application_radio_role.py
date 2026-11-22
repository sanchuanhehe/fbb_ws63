"""Explicit application/radio-role experiment, never inferred from board/node."""
import re
from secure_pcm_evidence import _row


def normal_stop_policy(build):
    version=build.get('pcm_normal_stop_version',0)
    if type(version) is not int or version not in (0,1):raise ValueError('typed normal STOP version0/1 required')
    if version and (any(type(build.get(k)) is not int or build[k]!=v for k,v in (
            ('pcm_stop_cancel_version',0),('pcm_application_radio_role_version',1),('pcm_client_radio_role',1),
            ('pcm_body_periodic_version',1),('pcm_body_restart_version',1),('pcm_body_media_update_version',1),
            ('pcm_relay_source_version',1),('pcm_ready_project_version',1))) or
            build.get('pcm_secure_experiment') is not True or any(build.get(k,0) for k in
                ('pcm_host_continuation_version','pcm_controller_clock_provider_version','pcm_stop_slow_version'))):
        raise ValueError('normal STOP requires exact secure retained T-client BODY MEDIA and no CANCEL/slow/clock variant')
    return version

def policy(build):
    version=build.get('pcm_application_radio_role_version',0)
    role=build.get('pcm_client_radio_role',-1)
    if type(version) is not int or version not in (0,1) or type(role) is not int or role not in ((0,1) if version else (-1,)):
        raise ValueError('typed application/radio role0/1 and explicit client G0/T1 required')
    normal=normal_stop_policy(build)
    if version and (any(build.get(k)!=v for k,v in (
        ('pcm_body_periodic_version',1),('pcm_body_restart_version',1),('pcm_stop_cancel_version',0 if normal else 2),
        ('pcm_relay_source_version',1),('pcm_ready_project_version',1))) or
        build.get('pcm_secure_experiment') is not True or build.get('pcm_host_continuation_version',0) or
        build.get('pcm_controller_clock_provider_version',0) or build.get('pcm_stop_slow_version',0)):
        raise ValueError('application/radio role requires original secure retained relay/ready BODY CANCEL')
    return version,role


def observation(data,build,node,ready_role):
    version,client=policy(build)
    if type(node) is not int or node not in (1,2) or type(ready_role) is not int or ready_role not in (0,1):
        raise ValueError('typed application node and actual READY radio role required')
    marker=b'[AUDIOCTRL] APPLICATION_RADIO_ROLE '
    if not version:return dict(selected=False,observation_pass=marker not in data,full_acceptance=False)
    r=_row(data,'APPLICATION_RADIO_ROLE','version node client expected actual acb generation result irq','CTRL')
    bound=re.findall(rb'\[AUDIOCTRL\] LLCP_BOUND acb=(\d+) role=(\d+) generation=(\d+) host_tid=(-?\d+)',data)
    expected=client^(node==2)
    checks=dict(one_cold_record=data.count(marker)==1 and bool(r),actual_bound=False,actual_READY=False,pre_media=False)
    if r:
        checks['actual_bound']=bool(r['version']==1 and r['node']==node and r['client']==client and
            r['expected']==r['actual']==expected and r['result']==1 and r['irq']==0 and r['generation']>0 and
            len(bound)==1 and tuple(map(int,bound[0][:3]))==(r['acb'],expected,r['generation']))
        checks['actual_READY']=ready_role==r['actual']==expected
        bind=data.find(b'[AUDIOCTRL] LLCP_BOUND ');mark=data.find(marker);ready=data.find(b'SERVICE_CHANNEL_READY ')
        checks['pre_media']=0<=bind<mark<ready
    return dict(selected=True,record=r,bound=[tuple(map(int,b)) for b in bound],checks=checks,
        observation_pass=all(checks.values()),full_acceptance=False,
        scope='cold normal SDK requested role vs actual LLCP/READY; native TX/RX/retained identity checked separately; no role overwrite/RF/quality claim')
