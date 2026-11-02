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
