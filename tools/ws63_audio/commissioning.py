"""Protocol-only PCM commissioning evidence; no device I/O or acceptance waiver."""
import re

POLICY='protocol-only'


def paired_policy(expected):
    values=[v.get('pcm_commissioning') for v in expected.values()]
    if values==[None,None]:return None  # Historical diagnostic-gated builds.
    if len(values)!=2 or values!=[POLICY,POLICY] or not all(v.get('pcm_session_audit') for v in expected.values()):
        raise ValueError('matching protocol-only PCM commissioning builds required')
    return POLICY


def linked_policy(image,disassembly,pcm):
    markers=re.findall(rb'pcm_commission=([^\x00]+)\x00',image)
    if markers!=([POLICY.encode()] if pcm else []):raise ValueError('linked commissioning policy mismatch')
    if not pcm:return
    match=re.search(r'^[0-9a-f]+ <ws63_audio_control_poll>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    if not match or '<ws63_native_ssap_call>' in match[1] or '<ws63_native_ssap_handle_exists>' in match[1]:
        raise ValueError('PCM control still calls the diagnostic invalid-handle transaction')
    sample=re.search(r'^[0-9a-f]+ <sample_clock_reference>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    if not sample or any('<'+name+'>' in sample[1] for name in ('osal_printk','print_clock_reference','log_parent','ws63_audio_control_log_map')):
        raise ValueError('live PCM reference sampling must not print')


def protocol_checks(data):
    """Single normal boot; recovery evidence remains separately scoped."""
    policies=re.findall(rb'\[AUDIOCTRL\] COMMISSION_POLICY pcm_commission=protocol-only irq=0\r?\n',data)
    begins=list(re.finditer(rb'\[AUDIOCTRL\] PCM_COMMISSION generation=1 scope=protocol-pending-not-started irq=0\r?\n',data))
    attached=list(re.finditer(rb'\[AUDIOPCM\] ATTACH session=1 parent=1 core_generation=1 irq=0\r?\n',data))
    configured=list(re.finditer(rb'\[AUDIOPCM\] EVENT type=0 op=0 result=0 state=1 sync=0 generation=1 irq=0\r?\n',data))
    cleanup=re.findall(rb'\[AUDIOCTRL\] END bound=1 native_disconnect=1 detach_failed=0 rx=(\d+) tx=(\d+) scope=pcm-control\r?\n',data)
    return {
        'pcm_protocol_policy':len(policies)==data.count(b'[AUDIOCTRL] COMMISSION_POLICY ')==1,
        'pcm_no_diagnostic_transaction':not any(tag in data for tag in (b'METHOD_SUBMIT ',b'METHOD_COMPLETE ',b'expected_rejection=')),
        'pcm_protocol_commission_order':len(begins)==data.count(b'[AUDIOCTRL] PCM_COMMISSION ')==len(attached)==len(configured)==1
            and attached[0].start()<begins[0].start()<configured[0].start(),
        'native_cleanup':len(cleanup)==data.count(b'[AUDIOCTRL] END ')==1 and all(int(n)>=2 for n in cleanup[0]),
    }


def paired_open_lead(expected):
    values=[b.get('iob_open_lead_events') for b in expected.values()]
    if values==[None,None]:return None
    if len(values)!=2 or values[0]!=values[1] or type(values[0]) is not int or values[0] not in (20,40):
        raise ValueError('matching IOB OPEN lead20/40 profiles required')
    return values[0]


def linked_open_lead(image,value):
    if type(value) is not int or value not in (20,40):raise ValueError('unknown IOB OPEN lead')
    if re.findall(rb'iob_open_lead_events=(\d+)\x00',image)!=[str(value).encode()]:
        raise ValueError('linked IOB OPEN lead mismatch')


def open_timing_observation(raw,value,experimental=False):
    if type(experimental) is not bool:raise ValueError("explicit experimental boolean required")
    profile=b"ws63-pcm-gfsk1m-v2-experimental" if experimental else b"ws63-pcm-gfsk1m-v1"
    pattern=(rb'\[AUDIOPCM\] OPEN_TIMING generation=(\d+) epoch=(\d+) role=([01]) '
        +(rb'radio_profile='+profile+b' ' if experimental else rb'(?:radio_profile=ws63-pcm-gfsk1m-v1 )?')
        +rb'iob_open_lead_events=(\d+) seen=(\d+) queued_us=(\d+) proposed_us=(\d+) accepted_us=(\d+) '
        rb'constructed_us=(\d+) ready_us=(\d+) reference=(\d+) instant=(\d+) irq=0\r?\n')
    fields='generation epoch role lead seen queued proposed accepted constructed ready reference instant'.split()
    matches=list(re.finditer(pattern,raw))
    # Historical records had no radio profile marker. Accept that exact old
    # shape, or the explicitly supported v1 shape; never ignore arbitrary text
    # or unknown profile names. All ordering/count/role checks below remain.
    rows=[{**dict(zip(fields,map(int,m.groups()))),
           'radio_profile':profile.decode() if b'radio_profile=' in m[0] else None}
          for m in matches]
    identities=[(raw[:m.start()].count(b'[AUDIOCTRL] BOOT '),r['generation'],r['epoch']) for m,r in zip(matches,rows)]
    valid=(type(value) is int and value in (20,40) and bool(rows) and
           len(rows)==raw.count(b'[AUDIOPCM] OPEN_TIMING ')==len(set(identities)))
    for r in rows:
        good=(r['generation']>0 and r['epoch']>0 and r['lead']==value and
              r['seen']==(31 if r['role']==0 else 29) and
              r['queued']<=r['constructed']<=r['ready']<2**64 and r['accepted']<=r['constructed'] and
              r['reference']<2**30 and r['instant']<2**30)
        if r['role']==0:good &= r['queued']<=r['proposed']<=r['accepted']
        else:good &= r['proposed']==r['reference']==0
        r['valid']=good;valid &= good
        if good:
            r['negotiated_to_constructed_us']=r['constructed']-r['accepted']
            r['constructed_to_ready_us']=r['ready']-r['constructed']
    return {'scope':'first OPEN metadata for reported channel lifetimes only; reset-lost/missing lifetimes and hardware guard margins not inferred',
            'pass':valid,'records':rows,'full_acceptance':False}
