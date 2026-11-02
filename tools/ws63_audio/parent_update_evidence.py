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


def update_observation(raw, initial_us, role,target_us=10000):
    validate_initial_interval(target_us)
    validate_initial_interval(initial_us)
    def rows(tag, fields):
        pattern = rb'\[AUDIOCTRL\] '+tag.encode()+b' '+b' '.join(
            f'{f}=(-?\\d+)'.encode() for f in fields.split())+rb' irq=0\r?\n'
        return [(m.start(), dict(zip(fields.split(), map(int, m.groups()))))
                for m in re.finditer(pattern, raw)]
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
