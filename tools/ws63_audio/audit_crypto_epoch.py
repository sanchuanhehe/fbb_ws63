#!/usr/bin/env python3
"""Pinned parent KDF admission/closure witnesses; not a native generation fence."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from compiled_evidence import Functions,edge
from prepare_overlay import LIB,PIN,ROOT,TOOL
from provenance import repository_state
from stack_audit import instructions

CHECKS=('strong_epoch_entries bound_at_parent_arm closed_before_material_retirement '
    'callback_identity_is_native parent_liveness_bind_and_close ram_admission ram_publish_recheck '
    'ram_callback_guard aes_admission aes_publish_recheck aes_callback_guard '
    'retirement_rechecks_owned_work report_after_retirement no_new_allocator_task_or_output').split()


def linked(assembly,symbols):
    f=Functions(assembly,symbols);code=f.code
    admit=code('ws63_crypto_epoch_admit');bind=code('ws63_crypto_epoch_bind');close=code('ws63_crypto_epoch_close')
    retire=code('ws63_crypto_epoch_retire');parent=code('ws63_parent_auth_retire')
    checks=dict(
        strong_epoch_entries=all(bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T '+n+r'$',symbols,re.M)) for n in
            ('ws63_crypto_epoch_admit','ws63_crypto_epoch_bind','ws63_crypto_epoch_close','ws63_crypto_epoch_retire',
             'ws63_crypto_epoch_callback','ws63_crypto_epoch_current')),
        bound_at_parent_arm=edge(code('ws63_parent_auth_arm'),'ws63_crypto_epoch_bind'),
        # These are direct FUNC call witnesses, NOT a general all-path ordering
        # proof. Close/retire/material order also has production-C host models.
        closed_before_material_retirement=all(edge(parent,n) for n in
            ('ws63_crypto_epoch_close','parent_auth_queues','ws63_crypto_epoch_retire','ws63_parent_crypto_retire')),
        callback_identity_is_native=f.pointer(admit,'lm_gle_acb_retrieve_sk',None),
        parent_liveness_bind_and_close=edge(bind,'ws63_native_llcp_parent_alive') and edge(close,'ws63_native_llcp_parent_alive'),
        ram_admission=edge(code('ws63_crypto_task_begin'),'ws63_crypto_epoch_admit'),
        ram_publish_recheck=edge(code('ws63_crypto_task_publish'),'ws63_crypto_epoch_current'),
        ram_callback_guard=edge(code('encrypt_done_sm3'),'ws63_crypto_epoch_callback'),
        aes_admission=edge(code('ws63_native_aes_submit'),'ws63_crypto_epoch_admit'),
        aes_publish_recheck=edge(code('ws63_native_aes_submit'),'ws63_crypto_epoch_current'),
        aes_callback_guard=edge(code('ws63_native_aes_callback_proxy'),'ws63_crypto_epoch_callback'),
        retirement_rechecks_owned_work=all(edge(retire,n) for n in ('ws63_native_crypto_tasks_quiescent',
            'ws63_native_aes_tasks_quiescent','ws63_native_aes_quiescent','ws63_native_crypto_worker_quiescent','ws63_native_crypto_messages_quiescent')+
            (('ws63_native_task_heap_quiescent',) if any(n=='ws63_native_task_heap_quiescent' for _,_,n in f.symbols) else ())+
            (('ws63_native_ecc_quiescent',) if any(n=='ws63_native_ecc_quiescent' for _,_,n in f.symbols) else ())),
        report_after_retirement=edge(code('parent_auth_retired'),'ws63_native_crypto_epoch_get_stats'),
        no_new_allocator_task_or_output=not any(edge(body,n) for body in (admit,bind,close,retire,
            code('ws63_crypto_epoch_current'),code('ws63_crypto_epoch_callback')) for n in
            ('dts_malloc','fsm_msg_alloc','LOS_MemAlloc','osal_kthread_create','osal_printk')),
    )
    if set(checks)!=set(CHECKS) or not all(checks.values()):raise ValueError('compiled parent KDF epoch changed: '+repr(checks))
    return dict(version=1,checks=checks,scope='selected exact compiled call/pointer sites only; not all CFG/old messages/engine/future-generation closure',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def archive_contract(text):
    if (text.count('Disassembly of section .text.lm_gle_acb_set_sk_hash_task:')!=1 or
        len(re.findall(r'^00000000 <lm_gle_acb_set_sk_hash_task>:$',text,re.M))!=1):
        raise ValueError('exact original KDF constructor required')
    rows=instructions(text)
    checks=dict(tag_00500000_from_lui_not_05000000=(2,'lui','s1,0x500') in rows,
        tag_includes_acb=(0x18,'or','s1,s1,a0') in rows,
        owner_passed_as_a3=(0x96,'mv','a3,s1') in rows,
        actual_callback_relocation=bool(re.search(r'^\s*90: R_RISCV_48_LLUI\s+lm_gle_acb_retrieve_sk\s*$',text,re.M)),
        ram_and_aes_selected_calls=all(bool(re.search(r'^\s*'+address+r': R_RISCV_CALL\s+'+name+r'\s*$',text,re.M))
            for address,name in (('2e','encrypt_set_hash_task'),('66','encrypt_set_key_deriv_algo_task'))))
    if not all(checks.values()):raise ValueError('original native KDF owner/callback changed: '+repr(checks))
    return checks


def audit(out,elf):
    if hashlib.sha256(LIB.read_bytes()).hexdigest()!=PIN:raise ValueError('pinned Controller required')
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(tool,*args):
        cmd=[str(TOOL/('riscv32-linux-musl-'+tool)),*map(str,args)];commands.append(cmd);return subprocess.check_output(cmd)
    obj=out/'lm_gle_acb_srv_enc.c.obj';obj.write_bytes(run('ar','p',LIB,obj.name))
    original=run('objdump','-dr','--section=.text.lm_gle_acb_set_sk_hash_task',obj).decode()
    (out/'parent-kdf.asm').write_text(original);original_checks=archive_contract(original)
    symbols=run('nm','-n','-S',elf).decode();assembly=run('objdump','-d',elf).decode()
    (out/'symbols.txt').write_text(symbols);(out/'linked.asm').write_text(assembly)
    result=dict(repository=repository_state(),commands=commands,archive_checks=original_checks,
        linked=linked(assembly,symbols),inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in (LIB,elf)},
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)
    (out/'driver.py').write_bytes(Path(__file__).read_bytes());(out/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name');p.add_argument('--elf',required=True,type=Path);a=p.parse_args()
    if Path(a.name).name!=a.name:p.error('new artifact directory required')
    q=audit(ROOT/'artifacts/ws63-audio'/a.name,a.elf);print(json.dumps(dict(archive_checks=len(q['archive_checks']),linked_checks=len(q['linked']['checks']),hardware_execution=False)))


if __name__=='__main__':main()
