"""Strict supplementary identity check of the sealed normal 309 task snapshot.

The original scorer accepts only sized text symbols and one thread per worker.
This image also has one ROM task and two users of the same flash entry.
Do not use the supplement for the isolated build, an unknown image, or a
different readback.  No live target or decoder calls here.
"""
from collections import Counter
from pathlib import Path
import json
import re

import boot_ab as pair
from boot_ab import A, ROOT, check, read, sha

SELF = Path(__file__).resolve()
A_SEAL = "84174af96832fe2c17a1d0f4d19c5d3c2e8b30865facb4991620041dcaa88ec4"
A_TASKS = "86ca5d4b1575524ee596533218484cb0f0c41bbe81334afc5e4dea308fee6007"
ACORE = ROOT/"src/drivers/chips/ws63/rom_config/acore/acore.sym"
ACORE_SHA = "5451007f7bd6d38156c2b44a3dc4a7f7471f0b6a31d05966ce04444cb1bdc3bf"
ROM_ENTRY = 0x128d80
FRW_ENTRY = 0x2ad746


def sites():
    """Only this exact linked manifest, already matched to ELF and XIP by roster.check."""
    path = pair.build(A)
    meta = json.loads(read(path/'manifest.json', pair.MANIFESTS[A]))

    def checked(name):
        return read(path/name, meta['files'][name]['sha256']).decode()

    nm, asm, link = map(checked, ('symbols.txt','linked.asm','ws63-audio.map'))
    check(re.findall(r'^00128d80 A (\S+)$',nm,re.M)==['frw_task_thread']
          and 'frw_task_thread = 0x128d80;' in read(ACORE, ACORE_SHA).decode().splitlines()
          and 'frw_task_thread = 0x128d80' in link, 'missing ROM ownership')
    check('002ad746 0000007c t frw_task_process' in nm.splitlines(), 'FRW identity')
    expected = {
        # Two distinct stack/name/context setups reach one common create stub.
        '2adcfe':'mv a1,s0', '2add00':'lui s4,0x2ad',
        '2add04':'jal ra,2addca <frw_thread_init+0x152>',
        '2add9c':'addi a1,s0,136', '2adda0':'jal ra,2addca <frw_thread_init+0x152>',
        '2addca':'addi a0,s4,1862 # 2ad746 <frw_task_process>',
        '2addce':'j16 a0eaf4 <osal_adapt_kthread_create>',
        '2add0a':'jal ra,2addd2 <frw_thread_init+0x15a>',
        '2adda6':'jal ra,2addd2 <frw_thread_init+0x15a>',
        '2addd2':'li a1,4', '2addd4':'j16 a0eb0c <osal_adapt_kthread_set_priority>',
        '2ecfd8':'l.li a0,0x128d80', '2ecfde':'jal ra,2a1e40 <osal_kthread_create>',
        '2ecffc':'li a1,5', '2ecffe':'jal ra,2a1eaa <osal_kthread_set_priority>',
        '2e3e82':'jal ra,2dc994 <uapi_wifi_init>', '2e3e86':'bnez a0,2e3e92 <wifi_host_task+0x16>',
        '2e3e8a':'jal ra,32f22a <tcpip_init>', '2e3e90':'popret {ra},16',
        '32f270':'l.li a1,0x2b291e', '32f27c':'jal ra,32e074 <sys_thread_new>'}
    found = {}
    for line in asm.splitlines():
        pc, _, rest = line.strip().partition(':')
        if pc in expected:
            check(pc not in found, 'ambiguous PC')
            found[pc] = ' '.join(rest.strip().split('\t',1)[1].split())
    check(found==expected,'worker call sites changed')
    return found


def workers(r):
    p=r['profile']
    check(p['manifest_sha256']==pair.MANIFESTS[A] and p['boot_version']==0 and
          r['resumed'] and r['irq_before']==r['irq_after']==p['irq']['dispatcher'] and
          r['irq_matches'] and r['point_verified'] is False,'expected original A snapshot and IRQ')
    fails={k for k,v in r['checks'].items() if v is not True}
    check(fails=={'all_live_entries_known','background_snapshot'},'other failed checks')
    live=r['live']
    check(len({v['tid'] for v in live})==len(live),'duplicate live task')
    unresolved=[v for v in live if len(v['symbols'])!=1]
    check(len(unresolved)==1 and unresolved[0]['symbols']==[] and
          [unresolved[0]['tid']]==r['unknown_or_aliased_tids'] and
          (unresolved[0]['entry'],unresolved[0]['priority'])==(ROM_ENTRY,5),
          'unexpected ROM worker or unknown task')
    count=Counter((v['entry'],v['priority']) for v in live)
    entries=p['entries']
    check(entries['frw_task_process']==FRW_ENTRY and
          all(v['symbols']==['frw_task_process'] for v in live if v['entry']==FRW_ENTRY),
          'unexpected FRW label')
    expected={'frw_task_process':(2,4),'radar_driver_task':(1,23),'radar_feature_task':(1,24),
              'tcpip_thread':(1,5),'schedule_loop':(1,11)}
    for name,(n,prio) in expected.items():
        check(count[entries[name],prio]==n and len(r['by_entry'][name])==n and
              sum(v['entry']==entries[name] for v in live)==n,'worker multiplicity '+name)
    check(r['by_entry']['wifi_host_task']==[] and
          not any(v['entry']==entries['wifi_host_task'] for v in live) and
          r['by_entry']['schedule_loop']==[r['host_binding']['tid']], 'boot or host binding')
    return dict(rom_worker='frw_task_thread',rom_tid=unresolved[0]['tid'],
                frw_tids=r['by_entry']['frw_task_process'],host_tid=r['host_binding']['tid'],
                initial_checks=r['checks'],initial_point_verified=False,
                wifi_initializer_persistent=False,post_stop_identity_verified=True,
                wifi_rf_activity=None,media_pass=None)


def review():
    # Caller has just revalidated every original file and regenerated the roster
    # from all 88 TaskCB words, live IRQ, UART and the original operator.
    read(A/'SHA256SUMS', A_SEAL)
    task=json.loads(read(A/'tasks.json', A_TASKS))
    return dict(a_seal=A_SEAL,task_sha256=A_TASKS,rom_symbols_sha256=ACORE_SHA,
                linked_sites=sites(),**workers(task))
