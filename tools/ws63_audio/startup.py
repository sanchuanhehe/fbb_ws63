"""Startup profile/link/observation evidence; no device access or acceptance waiver."""
import re
from stack_audit import instructions


def paired_startup(expected):
    values=[v.get('pcm_startup') for v in expected.values()]
    if values==[None,None]:return None
    if len(values)!=2 or values[0]!=values[1] or values[0] not in ('legacy-delay','ready-gate'):
        raise ValueError('matching known startup profiles required')
    return values[0]


def linked_startup(image,assembly,symbols,policy):
    markers=re.findall(rb'pcm_startup=([^\x00]+)\x00',image)
    if markers!=[policy.encode()]:raise ValueError('startup image/profile mismatch')
    if policy=='legacy-delay':
        if ' ws63_boot_gate_arm' in symbols:raise ValueError('gate linked into legacy startup')
        return {'profile':policy,'scope':'linked policy only','full_acceptance':False}
    if policy!='ready-gate':raise ValueError('unknown startup profile')
    insns=instructions(assembly)
    def body(name):
        matches=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [tT] '+re.escape(name)+r'$',symbols,re.M)
        if len(matches)!=1:raise ValueError('ambiguous/missing text symbol '+name)
        start,size=(int(v,16) for v in matches[0])
        return [(a,op,args) for a,op,args in insns if start<=a<start+size]
    def calls(caller,callee):
        return [a for a,op,args in body(caller) if op in ('jal','jal16','j','j16','call','tail') and '<'+callee+'>' in args]
    clock=calls('app_main','systick_clock_set');hook=calls('app_main','ws63_audio_boot_clock_ready')
    checks={'clock_notification_after_set':len(clock)==len(hook)==1 and clock[0]<hook[0],
        'entry_arms_before_task':bool(calls('audio_entry','ws63_boot_gate_arm')),
        'task_polls_gate':bool(calls('audio_task','ws63_boot_gate_poll')),
        'arm_uses_native_registration':bool(calls('ws63_boot_gate_arm','bth_register_power_on_comp_cbk')),
        'arm_checks_owner':bool(calls('ws63_boot_gate_arm','get_bth_power_on_comp_callback_interface')),
        'vendor_reports_completion':bool(calls('bt_vendor_init','bt_mpc_check_notify_dev_info_state')),
        'completion_gets_registered_callback':bool(calls('bt_mpc_check_notify_dev_info_state','get_bth_power_on_comp_callback_interface'))}
    entry=calls('audio_entry','ws63_boot_gate_arm');created=calls('audio_entry','osal_kthread_create')
    checks['entry_arms_before_task']=len(entry)==len(created)==1 and entry[0]<created[0]
    if not all(checks.values()):raise ValueError('startup link boundary failed: '+str(checks))
    return {'profile':policy,'checks':checks,'scope':'selected ELF-sized call boundaries only; not startup sufficiency or hardware acceptance',
            'full_acceptance':False}


def startup_observation(data):
    pattern=(rb'\[AUDIO\] STARTUP pcm_startup=ready-gate result=(-?\d+) armed_us=(\d+) power_us=(\d+) '
        rb'clock_us=(\d+) ready_us=(\d+) power_status=(\d+) clock_hz=(\d+) power_count=(\d+) clock_count=(\d+) irq=0\r?\n')
    records=[];valid=True;seen=set()
    for match in re.finditer(pattern,data):
        result,armed,power,clock,ready,status,hz,pc,cc=map(int,match.groups())
        boot=data.rfind(b'[AUDIOPCM] BOOT ',0,match.start())
        good=(boot>=0 and boot not in seen and result==status==0 and pc==cc==1 and hz>0 and
              armed<=min(power,clock)<=max(power,clock)<=ready<armed+5000000)
        seen.add(boot)
        valid &= good
        records.append({'armed_us':armed,'power_us':power,'clock_us':clock,'ready_us':ready,
                        'clock_hz':hz,'wait_us':ready-armed,'valid':good})
    valid &= bool(records) and len(records)==data.count(b'[AUDIO] STARTUP pcm_startup=ready-gate ')
    return {'scope':'local boot prerequisite notifications only; not SLE enabled, RF ready or M0-M5 acceptance',
            'pass':valid,'boots':records,'full_acceptance':False}
