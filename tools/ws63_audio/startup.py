"""Startup profile/link/observation evidence; no device access or acceptance waiver."""
import re
import struct
from stack_audit import instructions,sections


def paired_startup(expected):
    boot=[v.get('sle_only_boot_version',0) for v in expected.values()]
    if len(boot)!=2 or any(type(v) is not int or v not in (0,1,2) for v in boot) or boot[0]!=boot[1]:
        raise ValueError('matching typed boot task policies required')
    values=[v.get('pcm_startup') for v in expected.values()]
    if values==[None,None]:return None
    if len(values)!=2 or values[0]!=values[1] or values[0] not in ('legacy-delay','ready-gate'):
        raise ValueError('matching known startup profiles required')
    return values[0]


def isolated_host_binding(data, node):
    """Corroborate the relocated Host task ID within one selected UART boot."""
    ready = list(re.finditer(
        rb'^\[AUDIOCTRL\] READY node=(\d+) client=1 server=1 host_tid=(\d+)\r?$',
        data, re.M))
    ssap = list(re.finditer(
        rb'^\[AUDIOCTRL\] BOUND lcid=\d+ generation=1 host_tid=(\d+)\r?$',
        data, re.M))
    llcp = list(re.finditer(
        rb'^\[AUDIOCTRL\] LLCP_BOUND acb=(\d+) role=([01]) generation=1 host_tid=(\d+)\r?$',
        data, re.M))
    if not all(len(rows) == 1 for rows in (ready, ssap, llcp)):
        return None
    if any(data.count(b'[AUDIOCTRL] ' + tag + b' ') != 1
           for tag in (b'READY', b'BOUND', b'LLCP_BOUND')):
        return None
    ready_row, ssap_row, llcp_row = ready[0], ssap[0], llcp[0]
    actual_node, tid = map(int, ready_row.groups())
    acb, role, llcp_tid = map(int, llcp_row.groups())
    # Encrypted startup binds LLCP before SSAP. Both follow Host readiness.
    if (actual_node != node or not 0 < tid < 128 or not
            tid == int(ssap_row[1]) == llcp_tid or
            ready_row.start() >= min(ssap_row.start(), llcp_row.start())):
        return None
    return dict(acb=acb, role=role, tid=tid)


def linked_boot_tasks(elf,section_text,assembly,symbols,*,sle_only):
    """Decode the actual RV32 boot table and one boot initializer's call sites."""
    from compiled_evidence import Functions,edge
    from native_prepare_evidence import section_bytes
    if type(sle_only) is not bool:raise ValueError('typed SLE-only boot selection required')
    table=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [tr] g_app_tasks$',symbols,re.M)
    if len(table)!=1:raise ValueError('one sized boot task table required')
    start,size=(int(v,16) for v in table[0])
    if not size or size%16 or size>16*16:raise ValueError('unexpected RV32 boot task table size')
    indexed=sections(section_text)
    def selected(address,length):
        rows=[s for s in indexed if 'AX' in s['flags'] and s['address']<=address and
              address+length<=s['address']+s['size']]
        if len(rows)!=1:raise ValueError('boot task data outside unique file-backed section')
        section=rows[0];offset=address-section['address']
        return section_bytes(elf,section)[offset:offset+length]

    f=Functions(assembly,symbols)
    entries={a:n for a,size,n in f.symbols if size}
    tasks=[]
    for string,stack,priority,entry in struct.iter_unpack('<4I',selected(start,size)):
        raw=selected(string,16);name,separator,_=raw.partition(b'\0')
        if not separator or not name or not stack or priority>31 or entry not in entries:
            raise ValueError('invalid boot task row')
        tasks.append(dict(name=name.decode('ascii'),stack=stack,priority=priority,
                         entry=entry,symbol=entries[entry]))
    expected=(('app','app_main'),('log','log_main'),('bt','bt_thread_handle'),
              ('bt_sdk','bt_acore_task_main'),('bth_sdk','sdk_msg_thread'),
              ('bt_service','btsrv_task_body'),('at','uapi_at_msg_main'))
    if not sle_only:
        expected+=(('wifi','wifi_host_task'),('radar_driver','radar_driver_task'),
                   ('radar_feature','radar_feature_task'))
    if tuple((t['name'],t['symbol']) for t in tasks)!=expected:
        raise ValueError('boot task table disagrees with selected isolation')
    boot=f.code('main')
    checks={name:edge(boot,name) for name in ('init_dev_addr','cmu_xo_trim_init')}
    if not all(checks.values()):raise ValueError('shared device address or clock initializer missing')
    if sle_only:
        for name in ('wifi_host_task','radar_driver_task','radar_feature_task'):
            f.code(name)
        checks['background_link_roots']=True
    return dict(sle_only=sle_only,table_address=start,table_bytes=size,tasks=tasks,checks=checks,
                scope='linked startup rows and shared initializer calls',full_acceptance=False)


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
