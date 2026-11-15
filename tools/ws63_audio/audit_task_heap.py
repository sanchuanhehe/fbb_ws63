#!/usr/bin/env python3
"""Selected RAM/AES actual-kernel-return witnesses, not a full heap safety proof."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from compiled_evidence import Functions,edge
from prepare_overlay import ROOT,TOOL
from provenance import repository_state

CHECKS=('strong_task_heap_entries native_backend_routes_tasks shared_router_claims_both '
    'router_calls_real_kernel router_finishes_both_after_kernel ram_allocation_receipt '
    'ram_prepares_and_checks_free ram_kernel_claim_and_finish aes_allocation_receipt '
    'aes_local_prepares_and_checks_free aes_native_prepares_and_checks_free aes_kernel_claim_and_finish '
    'parent_gate epoch_gate retired_report no_new_allocator_task_or_print').split()


def kernel_sites(body):
    """Direct call or bounded in-FUNC move-only tail thunk. Not a CFG proof."""
    found=[a for a,o,v in body if edge([(a,o,v)],'LOS_MemFree')]
    by_address={a:i for i,(a,_,_) in enumerate(body)}
    for site,op,arg in body:
        if op not in ('jal','jal16'):continue
        m=re.fullmatch(r'(?:ra,)?([0-9a-f]+) <ws63_native_task_heap_free\+0x[0-9a-f]+>',arg)
        if not m or int(m[1],16) not in by_address:continue
        start=by_address[int(m[1],16)]
        for a,o,v in body[start:start+8]:
            if o in ('j','j16') and edge([(a,o,v)],'LOS_MemFree'):
                found.append(site);break
            if o not in ('mv','nop'):break
    return sorted(set(found))


def linked(assembly,symbols):
    f=Functions(assembly,symbols);code=f.code
    route=code('ws63_native_task_heap_free');ram=code('free_owned',part=True);aes=code('aes_task_free',part=True)
    irq=code('ws63_native_aes_irq')
    def sites(body,n):return [a for a,o,v in body if edge([(a,o,v)],n)]
    kernel=kernel_sites(route);finish=sites(route,'ws63_crypto_task_heap_finish')+sites(route,'ws63_aes_task_heap_finish')
    checks=dict(
        strong_task_heap_entries=all(bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T '+n+r'$',symbols,re.M)) for n in
            ('ws63_native_task_heap_free','ws63_crypto_task_heap_claim','ws63_crypto_task_heap_finish',
             'ws63_aes_task_heap_claim','ws63_aes_task_heap_finish','ws63_native_task_heap_quiescent')),
        native_backend_routes_tasks=edge(code('__wrap_LOS_MemFree'),'ws63_native_task_heap_free'),
        shared_router_claims_both=all(edge(route,n) for n in ('ws63_crypto_task_heap_claim','ws63_aes_task_heap_claim')),
        router_calls_real_kernel=edge(route,'LOS_MemFree') and not edge(route,'__wrap_LOS_MemFree'),
        router_finishes_both_after_kernel=bool(kernel) and bool(finish) and min(kernel)<min(finish) and
            all(edge(route,n) for n in ('ws63_crypto_task_heap_finish','ws63_aes_task_heap_finish')),
        ram_allocation_receipt=edge(code('ws63_crypto_task_attach'),'ws63_task_heap_attach'),
        ram_prepares_and_checks_free=all(edge(ram,n) for n in ('ws63_task_heap_prepare','dts_free','ws63_task_heap_ok')),
        ram_kernel_claim_and_finish=all(edge(code('ws63_crypto_task_heap_claim'),n) for n in ('ws63_task_heap_match','ws63_task_heap_claim')) and
            edge(code('ws63_crypto_task_heap_finish'),'ws63_task_heap_finish'),
        aes_allocation_receipt=edge(code('ws63_native_aes_submit'),'ws63_task_heap_attach'),
        aes_local_prepares_and_checks_free=all(edge(aes,n) for n in ('ws63_task_heap_prepare','dts_free','ws63_task_heap_ok','aes_retired')),
        aes_native_prepares_and_checks_free=all(edge(irq,n) for n in ('ws63_task_heap_prepare','encrypt_done_aes','ws63_task_heap_ok','aes_retired')),
        aes_kernel_claim_and_finish=all(edge(code('ws63_aes_task_heap_claim'),n) for n in ('ws63_task_heap_match','ws63_task_heap_claim')) and
            edge(code('ws63_aes_task_heap_finish'),'ws63_task_heap_finish'),
        parent_gate=edge(code('parent_auth_queues'),'ws63_native_task_heap_quiescent'),
        epoch_gate=edge(code('ws63_crypto_epoch_retire'),'ws63_native_task_heap_quiescent'),
        retired_report=edge(code('parent_auth_retired'),'ws63_native_task_heap_get_stats'),
        no_new_allocator_task_or_print=not any(edge(body,n) for body in (route,code('ws63_task_heap_prepare'),
            code('ws63_task_heap_claim'),code('ws63_task_heap_finish'),code('ws63_native_task_heap_quiescent'))
            for n in ('LOS_MemAlloc','dts_malloc','fsm_msg_alloc','osal_kthread_create','osal_printk')),
    )
    if set(checks)!=set(CHECKS) or not all(checks.values()):raise ValueError('compiled task kernel-free custody changed: '+repr(checks))
    return dict(version=1,checks=checks,scope='selected exact FUNC calls, not complete CFG/allocator/ISR or future-producer proof',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def audit(out,elf):
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(tool,*args):
        cmd=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,args)];commands.append(cmd);return subprocess.check_output(cmd).decode()
    nm=run('nm','-n','-S',elf);asm=run('objdump','-d',elf);(out/'symbols.txt').write_text(nm);(out/'linked.asm').write_text(asm)
    result=dict(repository=repository_state(),commands=commands,linked=linked(asm,nm),elf_sha256=hashlib.sha256(elf.read_bytes()).hexdigest(),
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)
    (out/'driver.py').write_bytes(Path(__file__).read_bytes());(out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name');p.add_argument('--elf',required=True,type=Path);a=p.parse_args()
    if Path(a.name).name!=a.name:p.error('new artifact directory required')
    q=audit(ROOT/'artifacts/ws63-audio'/a.name,a.elf);print(json.dumps(dict(checks=len(q['linked']['checks']),hardware_execution=False)))


if __name__=='__main__':main()
