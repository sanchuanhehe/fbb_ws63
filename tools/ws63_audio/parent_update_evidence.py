"""Initial parent profile and normal update evidence; read-only, not PCM acceptance."""
import re


def validate_initial_interval(value):
    if type(value) is not int or value not in (10000, 20000):
        raise ValueError('initial parent interval must be10000 or20000us')
    return value


def linked_initial_interval(image, value):
    validate_initial_interval(value)
    if re.findall(rb'initial_parent_interval_us=(\d+)\x00', image) != [str(value).encode()]:
        raise ValueError('linked initial parent interval differs from requested profile')


def paired_initial_interval(expected):
    values = [b.get('initial_parent_interval_us') for b in expected.values()]
    if values == [None, None]:
        return None  # Historical builds without this experiment.
    if len(values) != 2 or values[0] != values[1]:
        raise ValueError('matching initial parent intervals required')
    return validate_initial_interval(values[0])


def _rows(raw, tag, fields):
    pattern = rb'\[AUDIOCTRL\] '+tag.encode()+b' '+b' '.join(
        f'{f}=(-?\\d+)'.encode() for f in fields.split())+rb' irq=0\r?\n'
    return [(m.start(), dict(zip(fields.split(), map(int, m.groups()))))
            for m in re.finditer(pattern, raw)]

def update_observation(raw, initial_us, role,target_us=10000):
    validate_initial_interval(target_us)
    validate_initial_interval(initial_us)
    def rows(tag,fields):return _rows(raw,tag,fields)
    req = rows('PARENT_UPDATE_REQUEST', 'generation conn acb from_interval interval timeout')
    applied = rows('PARENT_UPDATE_APPLIED', 'generation conn notified api status interval latency timeout before_seq after_seq requested_us poll_us observed_us confirmed_us')
    ready = rows('PARENT_PREPARED', 'generation conn acb role interval sequence requested')
    retired = rows('PARENT_UPDATE_RETIRED', 'generation requested ready fault')
    expected_request = int(initial_us != target_us and role == 0)
    marker = (f'[AUDIOCTRL] PARENT_INTERVAL initial_parent_interval_us={initial_us} '
              f'native={initial_us//125} target_us={target_us} scope=requested-not-active irq=0').encode()
    checks = {
        'one_boot': raw.count(b'[AUDIOCTRL] BOOT ') == 1,
        'requested_profile': raw.count(marker) == raw.count(b'[AUDIOCTRL] PARENT_INTERVAL ') == 1,
        'one_ready_and_retired': len(ready) == raw.count(b'[AUDIOCTRL] PARENT_PREPARED ') ==
            len(retired) == raw.count(b'[AUDIOCTRL] PARENT_UPDATE_RETIRED ') == 1,
        'expected_request_path': len(req) == len(applied) == expected_request and
            len(req) == raw.count(b'[AUDIOCTRL] PARENT_UPDATE_REQUEST ') and
            len(applied) == raw.count(b'[AUDIOCTRL] PARENT_UPDATE_APPLIED '),
        'applied_and_retired_identity': False,
        'before_pcm_start': False,
        'real_update_completion': not expected_request,
        'no_control_failure': b'[AUDIOCTRL] FAIL ' not in raw,
    }
    if len(ready) == len(retired) == 1:
        ri, r = ready[0]; ti, t = retired[0]
        checks['applied_and_retired_identity'] = (role in (0, 1) and r['role'] == role and
            r['generation'] == t['generation'] > 0 and r['interval'] == target_us//125 and r['sequence'] > 0 and
            r['requested'] == t['requested'] == expected_request and t['ready'] == 1 and t['fault'] == 0 and ri < ti)
        starts = list(re.finditer(rb'\[AUDIOPCM\] EVENT type=0 op=3 result=0 state=4 sync=0 generation=\d+ irq=0\r?\n', raw))
        checks['before_pcm_start'] = len(starts) == 1 and ri < starts[0].start() < ti
        if expected_request and len(req) == len(applied) == 1:
            qi, q = req[0]; ai, a = applied[0]
            checks['real_update_completion'] = (qi < ai < ri and
                q['generation'] == a['generation'] == r['generation'] and
                q['conn'] == a['conn'] == r['conn'] and q['acb'] == r['acb'] and
                q['from_interval'] == initial_us//125 and q['interval'] == a['interval'] == target_us//125 and
                q['timeout'] == a['timeout'] > 0 and a['notified'] == 1 and
                a['api'] == a['status'] == a['latency'] == 0 and
                a['after_seq'] == r['sequence'] and a['before_seq'] != a['after_seq'] and
                # observed_us is stamped by evt_task_gle_acb_save_time_info,
                # then copied by the Host snapshot. It can precede poll entry
                # or arrive between poll entry and its IRQ exclusion. Neither
                # ordering establishes application clock calibration.
                0 < a['requested_us'] <= a['poll_us'] <= a['confirmed_us'] and
                a['requested_us'] <= a['observed_us'] <= a['confirmed_us'] and
                a['confirmed_us'] - a['observed_us'] <= 100000 and
                a['confirmed_us'] - a['requested_us'] < 2000000)
    return {'scope': ('one initial20ms-to10ms update or baseline no-op, task readiness and retirement only; not10ms-to20ms,640B,full reconfiguration or PCM acceptance' if target_us==10000 else 'one requested20ms parent target; task readiness/retirement only, not640B delivery or full reconfiguration'),
            'pass': all(checks.values()), 'checks': checks, 'initial_us': initial_us,
            'role': role, 'request': [r for _, r in req], 'applied': [r for _, r in applied],
            'prepared': [r for _, r in ready], 'retired': [r for _, r in retired],
            'full_acceptance': False}


def period_switch_observation(raw,role):
    """Two normal parent updates, local timing/identity only; never PCM acceptance."""
    fields={
        'PARENT_RECONFIGURE':'generation epoch conn from_interval interval requested_us deadline_us',
        'PARENT_RECONFIGURED':'generation epoch conn interval revision poll_us observed_us',
        'PARENT_UPDATE_REQUEST':'generation conn acb from_interval interval timeout',
        'PARENT_UPDATE_APPLIED':'generation conn notified api status interval latency timeout before_seq after_seq requested_us poll_us observed_us confirmed_us',
        'PARENT_PREPARED':'generation conn acb role interval sequence requested',
        'PARENT_UPDATE_RETIRED':'generation requested ready fault'}
    rows={k:_rows(raw,k,v) for k,v in fields.items()}
    begin=rows['PARENT_RECONFIGURE'];done=rows['PARENT_RECONFIGURED'];prepared=rows['PARENT_PREPARED']
    request=rows['PARENT_UPDATE_REQUEST'];applied=rows['PARENT_UPDATE_APPLIED'];retired=rows['PARENT_UPDATE_RETIRED']
    cfg=list(re.finditer(rb'\[AUDIOPCM\] EVENT type=0 op=1 result=0 state=2 sync=0 generation=(\d+) irq=0\r?\n',raw))
    starts=list(re.finditer(rb'\[AUDIOPCM\] EVENT type=0 op=3 result=0 state=4 sync=0 generation=(\d+) irq=0\r?\n',raw))
    checks={'one_boot':raw.count(b'[AUDIOCTRL] BOOT ')==1,
        'row_integrity':all(len(v)==raw.count(b'[AUDIOCTRL] '+k.encode()+b' ') for k,v in rows.items()),
        'shape':role in (0,1) and len(begin)==len(done)==2 and len(prepared)==3 and len(retired)==1 and
            len(request)==len(applied)==(2 if role==0 else 0),
        'public_order':len(cfg)==len(starts)==3 and [int(m[1]) for m in cfg]==[1,3,5] and [int(m[1]) for m in starts]==[1,3,5],
        'identity_activation':False,'native_completion':False,'retired':False,
        'no_fault':not any(x in raw for x in (b'[AUDIOCTRL] FAIL ',b'TRACE_FAULT ',b'APP|exception:',b'SP error!'))}
    if checks['shape'] and checks['public_order']:
        checks['identity_activation']=True;checks['native_completion']=True
        pi,p0=prepared[0];identity=(p0['generation'],p0['conn']);acb=p0['acb']
        checks['identity_activation'] &= identity[0]>0 and p0['role']==role and p0['interval']==80 and p0['requested']==0 and pi<cfg[0].start()<starts[0].start()
        for i,((bi,b),(di,d)) in enumerate(zip(begin,done)):
            ri,r=prepared[i+1];previous=prepared[i][1];target=(160,80)[i];old=(80,160)[i]
            checks['identity_activation'] &= (b['generation'],b['conn'])==(d['generation'],d['conn'])==(r['generation'],r['conn'])==identity and b['epoch']==d['epoch']>0 and (not i or b['epoch']>begin[i-1][1]['epoch']) and b['from_interval']==old and b['interval']==d['interval']==r['interval']==target and r['role']==role and r['acb']==acb and r['requested']==(1 if role==0 else 0) and r['sequence']!=previous['sequence'] and d['revision']==(i+1 if role==0 else 0)
            checks['public_order'] &= starts[i].start()<bi<di<ri<cfg[i+1].start()<starts[i+1].start()
            checks['identity_activation'] &= (0<b['requested_us']<=d['poll_us']<b['deadline_us']<2**64 and b['deadline_us']-b['requested_us']==2000000 and b['requested_us']<=d['observed_us']<b['deadline_us'] and max(0,d['poll_us']-d['observed_us'])<=100000)
            if role==0:
                qi,q=request[i];ai,a=applied[i]
                checks['native_completion'] &= (bi<qi<ai<di and (q['generation'],q['conn'])==(a['generation'],a['conn'])==identity and q['acb']==acb and q['from_interval']==old and q['interval']==a['interval']==target and q['timeout']==a['timeout']>0 and a['notified']==1 and a['api']==a['status']==a['latency']==0 and a['before_seq']!=a['after_seq']==r['sequence'] and b['requested_us']<=a['requested_us']<=a['poll_us']==d['poll_us']<=a['confirmed_us']<b['deadline_us'] and a['requested_us']<=a['observed_us']==d['observed_us']<=a['confirmed_us'] and a['confirmed_us']-a['observed_us']<=100000)
        ti,t=retired[0]
        checks['retired']=t['generation']==identity[0] and t['requested']==(1 if role==0 else 0) and t['ready']==1 and t['fault']==0 and starts[-1].start()<ti
    return {'pass':all(checks.values()),'checks':checks,'role':role,
        'rows':{k:[v for _,v in r] for k,r in rows.items()},'full_acceptance':False,
        'scope':'normal80/160/80 parent activation and task readiness/retirement, local clocks only; T has no separate confirmation timestamp; not complete PCM/ownership/latency/security acceptance'}
