import copy
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import contextlib
import io
from controller_clock_evidence import audit_selected,observation,NAMES,stamp_match


def selected():
    s={n:{'address':0x300000+i*0x100,'instructions':[]} for i,n in enumerate(NAMES)}
    def code(n,rows):s[n]['instructions']=[(s[n]['address']+i*4,op,arg) for i,(op,arg) in enumerate(rows)]
    code('gle_isr',[('nop','')]*5+[('jal16','300100 <__wrap_dts_gle_read_cur_clock>'),('mv','s4,a0')])
    code('__wrap_dts_gle_read_cur_clock',[
        ('l.li','a5,0x300000'),('addi','a5,a5,24'),('beq','a5,ra,300130 <branch>'),
        ('jal16','1000 <osal_in_interrupt>'),('jal16','2000 <uapi_tcxo_get_us>'),
        ('jal16','136576 <dts_gle_read_cur_clock>'),('jal16','2000 <uapi_tcxo_get_us>'),
        ('jal16','300200 <ws63_native_llcp_clock_observed>')])
    code('ws63_native_llcp_clock_observed',[('jal16','1000 <osal_in_interrupt>')])
    code('controller_observe',[('jal16','300300 <ws63_native_llcp_controller_clock>')])
    code('ws63_service_timing_submit',[('jal16','300400 <controller_observe>'),('jal16','300900 <ws63_native_llcp_task_clock_observed>')])
    for n in ('ws63_service_timing_project','ws63_service_timing_origin'):
        code(n,[('jal16','300900 <ws63_native_llcp_task_clock>')]+([('jal16','300400 <controller_observe>')] if n.endswith('project') else []))
    return s


def row(name,**values):return ('[AUDIOPCM] '+name+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\n').encode()


def fixture():
    shared=dict(version=1,parent=10,generation=2,capacity=4,age_limit_us=15000,span_limit_us=1000,execute=0,bound_verified=0,irq=0)
    scopes=b''.join(row('CONTROLLER_CLOCK_SCOPE',**shared,kind=k,calls=1 if k==0 else 0,usable=1 if k==0 else 0,
        empty=0,reference=0,age=0,pair=0,project=0,admission=0,samples=1 if k==0 else 0,
        max_age_us=8990 if k==0 else 0,max_span_us=10 if k==0 else 0) for k in range(2))
    point=row('CONTROLLER_CLOCK_POINT',version=1,kind=0,slot=0,parent=10,generation=2,ticket=55,result=0,reason=0,
        valid=1,now_us=10000,before_us=1000,after_us=1010,sequence=3,reference=3,current_reference=3,local=52,
        seen=3,stored=3,invalid=0,irq=0)
    ref=row('CONTROLLER_CLOCK_REFERENCE',version=1,kind=0,slot=0,parent=10,generation=2,ticket=55,
        remote=11,fine=121,reference_generation=10,sequence=3,event=12,local=50,remote_tick=10,local_fine=4,
        interval=80,observed_us=500,role=1,irq=0)
    return scopes+point+ref


class ControllerClockEvidenceTests(unittest.TestCase):
    def test_cli_rejects_unsafe_scopes_before_build(self):
        import build_audio
        for args in (['--pcm-controller-clock-capture'],
            ['--pcm-controller-clock-use'],
            ['--pcm-controller-clock-capture','--pcm-service-timing','--pcm-clock-deadline']):
            with TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)),\
                patch('sys.argv',['build_audio','unused',*args]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2)
                self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_exact_native_call_and_return_pc(self):
        r=audit_selected(selected());self.assertTrue(all(r['checks'].values()));self.assertFalse(r['execute'])
        for change in ('return_width','pc','rom','twice','unclaimed','tx','producer','getter'):
            s=copy.deepcopy(selected())
            if change=='return_width':s['gle_isr']['instructions'][-1]=(0x300016,'mv','s4,a0')
            if change=='pc':s['__wrap_dts_gle_read_cur_clock']['instructions'][1]=(0x300104,'addi','a5,a5,22')
            if change=='rom':s['__wrap_dts_gle_read_cur_clock']['instructions'][5]=(0x300114,'jal16','136578 <dts_gle_read_cur_clock>')
            if change=='twice':s['__wrap_dts_gle_read_cur_clock']['instructions'].append((0x300130,'jal16','136576 <dts_gle_read_cur_clock>'))
            if change=='unclaimed':s['gle_isr']['instructions'][5]=(0x300014,'jal16','136576 <dts_gle_read_cur_clock>')
            if change=='tx':s['ws63_service_timing_submit']['instructions'].pop()
            if change=='producer':s['ws63_native_llcp_clock_observed']['instructions'].append((0x300210,'jal16','1000 <printk>'))
            if change=='getter':s['ws63_native_llcp_controller_clock']['instructions'].append((0x300310,'jalr','a5'))
            with self.subTest(change=change),self.assertRaises(ValueError):audit_selected(s)

    def test_async_copy_is_observation_only(self):
        r=observation(fixture());self.assertTrue(r['observation_pass'],r['errors'])
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        self.assertLess(r['points'][0]['after_us'],r['points'][0]['now_us'])

    def test_provider_mode_is_explicit_and_has_no_selected_fallback(self):
        s=selected()
        for n in ('ws63_service_timing_submit','ws63_service_timing_project'):
            s[n]['instructions']=[v for v in s[n]['instructions'] if 'task_clock' not in v[2]]
        self.assertTrue(audit_selected(s,True)['execute'])
        s['controller_observe']['instructions'].append((0x300500,'jal16','300900 <ws63_native_clock_latch>'))
        with self.assertRaises(ValueError):audit_selected(s,True)
        data=fixture().replace(b'CONTROLLER_CLOCK_SCOPE version=1',b'CONTROLLER_CLOCK_SCOPE version=2').replace(b'execute=0',b'execute=1')
        self.assertTrue(observation(data,2)['observation_pass'])
        self.assertFalse(observation(data,1)['observation_pass'])
        self.assertFalse(observation(fixture(),2)['observation_pass'])

    def test_provider_stamp_requires_exact_snapshot_and_current_reference(self):
        p=observation(fixture())['points'][0];s=dict(p,token=p['ticket'])
        c=dict(before_us=1000,after_us=1010,local_tick=52)
        r=dict(owner=10,sequence=3,observed_us=500)
        self.assertTrue(stamp_match(s,c,r,10,2,55,0))
        for k,v in dict(current_reference=4,local=53,before_us=999,now_us=16011,sequence=0,
            parent=11,token=56,result=-4,valid=0,generation=3,reason=1).items():
            self.assertFalse(stamp_match(dict(s,**{k:v}),c,r,10,2,55,0),k)

    def test_counter_reference_age_and_integrity_fail_closed(self):
        data=fixture()
        for a,b in ((b'usable=1',b'usable=2'),(b'current_reference=3',b'current_reference=4'),
            (b'now_us=10000',b'now_us=16011'),(b'after_us=1010',b'after_us=2001'),
            (b'fine=121',b'fine=120'),(b'reference_generation=10',b'reference_generation=11'),
            (b'execute=0',b'execute=1'),(b'irq=0',b'irq=1'),(b'valid=1',b'valid=0')):
            with self.subTest(a=a):self.assertFalse(observation(data.replace(a,b))['observation_pass'])
        point=data.split(b'[AUDIOPCM] CONTROLLER_CLOCK_POINT ')[1].split(b'\n')[0]
        self.assertFalse(observation(data+b'[AUDIOPCM] CONTROLLER_CLOCK_POINT '+point+b'\n')['observation_pass'])
        self.assertFalse(observation(data.split(b'[AUDIOPCM] CONTROLLER_CLOCK_REFERENCE ')[0])['observation_pass'])
        self.assertFalse(observation(b'')['observation_pass'])
        self.assertFalse(observation(data+b'[AUDIOPCM] CONTROLLER_CLOCK_POINT broken')['observation_pass'])




def provider_fixture(raw):
    """Independent literal timing fixture with async RX pairs, no device data."""
    from controller_clock_evidence import _records
    from service_timing_evidence import FIELDS
    captures=_records(raw,'RX_TASK_CAPTURE','slot generation epoch result before_us after_us local_tick remote remote_fine irq')
    refs=_records(raw,'RX_TASK_REFERENCE','slot generation epoch owner sequence event remote local fine interval observed_us role irq')
    windows=_records(raw,'RX_TASK_WINDOW','slot generation epoch result host_us earliest_us latest_us delta_us margin_us horizon_us rate_ppm association_us read_us bound_verified irq')
    parent=captures[0]['generation'];stream=19;extra=[];pairs=[[],[]]
    for i,(c,r,w) in enumerate(zip(captures,refs,windows)):
        raw=raw.replace(('host_us='+str(w['host_us'])+' ').encode(),('host_us='+str(c['after_us']+20)+' ').encode())
        pairs[1].append((c,r,c['after_us']+21,0))
        stamp=dict(version=1,kind=1,slot=i,parent=parent,generation=stream,token=c['epoch'],result=0,reason=0,valid=1,
            now_us=c['after_us']+21,before_us=c['before_us'],after_us=c['after_us'],sequence=i+1,
            reference=r['sequence'],current_reference=r['sequence'],local=c['local_tick'],seen=i+1,stored=i+1,invalid=0,irq=0)
        extra.append(row('RX_CONTROLLER_CLOCK',**stamp))
    tx=_records(raw,'SERVICE_T_CAPTURE',FIELDS['SERVICE_T_CAPTURE'])
    tr=_records(raw,'SERVICE_T_REFERENCE',FIELDS['SERVICE_T_REFERENCE'])
    for c,r in zip(tx,tr):
        if c['kind']:continue
        i=c['slot'];c=dict(c,local_tick=c['local'],remote_fine=c['fine'])
        query=c['after_us']+1;pairs[0].append((c,r,query,c['ticket']))
        extra.append(row('SERVICE_T_CONTROLLER',version=1,kind=0,slot=i,parent=parent,generation=stream,
            token=c['ticket'],result=0,reason=0,valid=1,now_us=query,before_us=c['before_us'],after_us=c['after_us'],
            sequence=i+1,reference=r['sequence'],current_reference=r['sequence'],local=c['local_tick'],seen=i+1,stored=i+1,invalid=0,irq=0))
    for kind,items in enumerate(pairs):
        calls=4 if kind==0 else 300
        extra.append(row('CONTROLLER_CLOCK_SCOPE',version=2,kind=kind,parent=parent,generation=stream,calls=calls,usable=calls,
            empty=0,reference=0,age=0,pair=0,project=0,admission=0,samples=4,capacity=4,
            max_age_us=1 if kind==0 else 21,max_span_us=5,age_limit_us=15000,span_limit_us=1000,execute=1,bound_verified=0,irq=0))
        for i,(c,r,query,ticket) in enumerate(items):
            extra.append(row('CONTROLLER_CLOCK_POINT',version=1,kind=kind,slot=i,parent=parent,generation=stream,ticket=ticket,
                result=0,reason=0,valid=1,now_us=query,before_us=c['before_us'],after_us=c['after_us'],sequence=i+1,
                reference=r['sequence'],current_reference=r['sequence'],local=c['local_tick'],seen=i+1,stored=i+1,invalid=0,irq=0))
            extra.append(row('CONTROLLER_CLOCK_REFERENCE',version=1,kind=kind,slot=i,parent=parent,generation=stream,ticket=ticket,
                remote=c['remote'],fine=c['remote_fine'],reference_generation=parent,sequence=r['sequence'],event=r['event'],
                local=r['local'],remote_tick=r['remote'],local_fine=r['fine'],interval=r['interval'],observed_us=r['observed_us'],role=r['role'],irq=0))
    return raw+b''.join(extra)


class ControllerProviderJoinTests(unittest.TestCase):
    def test_retained_choices_and_rx_identities_require_provider_stamps(self):
        from test_service_timing_evidence import fixture as service_fixture
        from service_timing_evidence import service_timing_observation
        for role in (0,1):
            raw,wire=service_fixture(role);data=provider_fixture(raw)
            result=service_timing_observation(data,7,19,2,role,wire,False,1)
            self.assertTrue(result['observation_pass'],(result['checks'],result['errors']))
            self.assertFalse(service_timing_observation(data,7,19,2,role,wire)['observation_pass'])
            for a,b in ((b'RX_CONTROLLER_CLOCK',b'NO_RX_CONTROLLER_CLOCK'),
                (b'SERVICE_T_CONTROLLER',b'NO_SERVICE_T_CONTROLLER'),
                (b'current_reference=100',b'current_reference=101'),
                (b'token=2',b'token=3'),(b'execute=1',b'execute=0')):
                changed=data.replace(a,b,1)
                self.assertFalse(service_timing_observation(changed,7,19,2,role,wire,False,1)['observation_pass'],a)


class ControllerProviderRejectionTests(unittest.TestCase):
    def test_downstream_and_cache_failures_keep_their_real_causes(self):
        from test_wake_budget_evidence import reject_fixture
        from wake_budget_evidence import rejection_observation
        from controller_clock_evidence import _records
        for role in (0,1):
            raw,wire=reject_fixture(role)
            raw=raw.replace(b'SERVICE_REJECT_SCOPE ',b'SERVICE_REJECT_SCOPE version=1 clock_sample=0 ')
            raw=raw.replace(b'result=-8 current=',b'result=-8 raw_result=-8 current=')
            raw+=row('TX_OUTCOME',completed=0,unconfirmed=296,expired=4,cancelled=0,failed=0,irq=0)
            captures=_records(raw,'SERVICE_REJECT_CAPTURE','slot generation before_us after_us local remote fine irq')
            refs=_records(raw,'SERVICE_REJECT_REFERENCE','slot generation owner sequence event remote local fine interval observed_us role irq')
            for cache_failed in (False,True):
                data=raw;extra=[]
                if cache_failed:
                    data=data.replace(b'clock=0 select=4',b'clock=1 select=3').replace(b'expired=4',b'expired=3').replace(b'stale=0',b'stale=1')
                    data=data.replace(b'failed=0',b'failed=1')
                    lines=[]
                    for line in data.splitlines():
                        if b'SERVICE_REJECT slot=0 ' in line:
                            line=line.replace(b'stage=2',b'stage=1').replace(b'flags=3',b'flags=1').replace(b'result=-8',b'result=-7')
                        if any(tag+b' slot=0 ' in line for tag in (b'SERVICE_REJECT_CAPTURE',b'SERVICE_REJECT_REFERENCE')):continue
                        lines.append(line)
                    data=b'\n'.join(lines)+b'\n'
                for kind in (0,1):
                    extra.append(row('CONTROLLER_CLOCK_SCOPE',version=2,kind=kind,parent=7,generation=19,
                        calls=300 if kind==0 else 0,usable=(299 if cache_failed else 300) if kind==0 else 0,
                        empty=0,reference=0,age=0,pair=0,project=0,admission=int(cache_failed and kind==0),
                        samples=4 if kind==0 else 0,capacity=4,max_age_us=3 if kind==0 else 0,max_span_us=5 if kind==0 else 0,
                        age_limit_us=15000,span_limit_us=1000,execute=1,bound_verified=0,irq=0))
                for kind in (0,2):
                    for i,(c,r) in enumerate(zip(captures,refs)):
                        if cache_failed and i==0:
                            extra.append(row('CONTROLLER_CLOCK_POINT',version=1,kind=kind,slot=i,parent=7,generation=19,ticket=i+1,
                                result=-7,reason=6,valid=0,now_us=0,before_us=0,after_us=0,sequence=0,reference=0,current_reference=0,
                                local=0,seen=0,stored=0,invalid=0,irq=0));continue
                        extra.append(row('CONTROLLER_CLOCK_POINT',version=1,kind=kind,slot=i,parent=7,generation=19,ticket=i+1,
                            result=0,reason=0,valid=1,now_us=c['after_us']+3,before_us=c['before_us'],after_us=c['after_us'],
                            sequence=i+1,reference=r['sequence'],current_reference=r['sequence'],local=c['local'],seen=i+1,stored=i+1,invalid=0,irq=0))
                        extra.append(row('CONTROLLER_CLOCK_REFERENCE',version=1,kind=kind,slot=i,parent=7,generation=19,ticket=i+1,
                            remote=c['remote'],fine=c['fine'],reference_generation=7,sequence=r['sequence'],event=r['event'],
                            local=r['local'],remote_tick=r['remote'],local_fine=r['fine'],interval=r['interval'],observed_us=r['observed_us'],role=role,irq=0))
                data+=b''.join(extra)
                result=rejection_observation(data,7,19,role,wire,1,0,0,1)
                self.assertTrue(result['observation_pass'],(result['checks'],result['errors']))
                changed=data.replace(b'CONTROLLER_CLOCK_POINT version=1 kind=2 slot=1 parent=7 generation=19 ticket=2',
                    b'CONTROLLER_CLOCK_POINT version=1 kind=2 slot=1 parent=7 generation=19 ticket=3')
                self.assertFalse(rejection_observation(changed,7,19,role,wire,1,0,0,1)['observation_pass'])


if __name__=='__main__':unittest.main()
