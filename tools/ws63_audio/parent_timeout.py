"""Initial parent timeout profile and sampled native readback; no device I/O.

These checks establish configuration identity only, never timer expiry, complete
session coverage, safe retirement, or PCM/recovery acceptance.
"""
import re


def validate_timeout(value):
    if type(value) is not int or value not in (2000, 5000):
        raise ValueError('parent timeout must be2000 or5000ms')
    return value


def verify_linked_timeout(image, value):
    validate_timeout(value)
    if re.findall(rb'parent_timeout_ms=([0-9]+)\x00', image) != [str(value).encode()]:
        raise ValueError('linked parent timeout differs from requested configuration')


def paired_timeout(expected):
    values = [v.get('parent_timeout_ms') for v in expected.values()]
    if len(values) != 2:
        raise ValueError('two parent timeout profiles required')
    if values == [None, None]:
        return None  # Historical manifests have no checked linked profile.
    if values[0] != values[1]:
        raise ValueError('parent timeout profiles must match on both builds')
    return validate_timeout(values[0])


def timeout_observation(raw, value):
    validate_timeout(value)
    boot = rb'\[AUDIOCTRL\] BOOT '
    epochs = re.split(boot, raw)[1:]
    requested = rb'\[AUDIOCTRL\] PARENT_TIMEOUT parent_timeout_ms=(\d+) native=(\d+) scope=requested-not-active irq=0\r?\n'
    parent = (rb'\[AUDIOCTRL\] PARENT sample=([12]) acb=\d+ generation=(\d+) role=[01] seq=\d+ '
              rb'interval=\d+ duration88=\d+ duration92=\d+ timeout_native=(\d+) addr_type=\d+ '
              rb'peer=[0-9a-f]{12} wire_map=[0-9a-f]{20} sed_map=[0-9a-f]{20} '
              rb'(?:protection=(\d+) map_pending=([01]) )?'
              rb'revalidated=1 prior_result=-?\d+ irq=0\r?\n')
    result = {'scope':'requested profile and sampled native timeout only; not timer/recovery acceptance',
              'requested_ms':value, 'epochs':[], 'pass':bool(epochs)}
    for epoch in epochs:
        profiles = re.findall(requested, epoch)
        rows = re.findall(parent, epoch)
        groups = {}
        for sample, generation, timeout, protection, pending in rows:
            groups.setdefault(int(generation), []).append((int(sample), int(timeout)))
        checks = {
            'requested_profile':profiles == [(str(value).encode(), str(value // 10).encode())]
                and epoch.count(b'[AUDIOCTRL] PARENT_TIMEOUT ') == 1,
            'complete_records':bool(rows) and len(rows) == epoch.count(b'[AUDIOCTRL] PARENT '),
            'sampled_native_value':bool(groups) and all(g > 0 and sorted(v) == [(1,value//10),(2,value//10)]
                                                       for g,v in groups.items()),
            'security_field_shape':all(not protection or 0<=int(protection)<=65535 for _,_,_,protection,_ in rows),
        }
        result['epochs'].append({'checks':checks,'generations':groups})
        result['pass'] = result['pass'] and all(checks.values())
    return result
