#!/usr/bin/env python3
"""Pinned ECC queue/scratch and constructor/completion call witnesses; no keys/RF."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from compiled_evidence import Functions,edge,literal
from prepare_overlay import ROOT,LIB,PIN,TOOL
from audit_timer import ROM_PIN
from provenance import repository_state
from stack_audit import instructions
from audit_crypto_producers import _archive_ranges,_call,_ins,_rom_ranges

ARCHIVE={k:('enc_ke_ecc_ram.c.obj',n) for k,n in (
    ('start','encrypt_start_ecc'),('execute','encrypt_execute_ecc'),('init','encrypt_init_ext'))}
# Function-only ranges: exclude the debug-constant area at138bc0..138c20.
ROM_RANGES={'submit':(0x138942,0x1389ee),'done':(0x138aec,0x138b48),
    'init':(0x138b8a,0x138b9e),'clear':(0x138b9e,0x138bbe),
    'process':(0x138c20,0x138c88)}
CHECKS=('strong_entries original_init_wrapped original_constructor_and_done_preserved '
    'original_ram_execution_preserved parent_gate epoch_gate lifecycle_init_gate lifecycle_reset_gate '
    'report_after_retirement bindings_reference_both_proxies native_layout_symbols '
    'no_new_allocator_task_or_output').split()


def archive_contract(parts):
    _archive_ranges(parts,ARCHIVE)
    def i(k,a,op,arg):return _ins(parts[k],a,op,arg)
    def c(k,a,n):return _call(parts[k],a,n)
    checks=dict(
        init_replaces_start_execute_at36_40=i('init',0xc,'sw','a4,36(a5)') and i('init',0x14,'sw','a4,40(a5)') and
            all(re.search(r'^\s*'+a+r': R_RISCV_48_LLUI\s+'+n+r'\s*$',parts['init'],re.M)
                for a,n in (('0','g_encrypt_key_exchange_tab'),('6','encrypt_start_ecc'),('e','encrypt_execute_ecc'))),
        scratch129_alloc_before_trigger=i('start',0x28,'li','a0,129') and c('start',0x2c,'dts_malloc') and
            i('start',0x3a,'sw','a0,0(s0)') and c('start',0x72,'dts_trigger_crypto_engine'),
        scratch_uses_native_current_pointer=all('g_current_ke_task_data' in parts[k] or '.LANCHOR0' in parts[k] for k in ('start','execute')),
        original_ecdh_calls_preserved=c('execute',0x26,'dts_ecdh_p256_gen_key') and c('execute',0x5c,'dts_ecdh_p256_dhkey'),
        scratch_free_then_zero_then_message=c('execute',0xa4,'dts_free') and i('execute',0xae,'sw','zero,0(s1)') and
            c('execute',0xb2,'fsm_msg_alloc') and i('execute',0xc8,'l.li','a2,0xb0050'))
    if not all(checks.values()):raise ValueError('pinned ECC archive changed: '+repr(checks))
    return checks


def rom_contract(parts):
    _rom_ranges(parts,ROM_RANGES)
    def i(k,a,op,arg):return _ins(parts[k],a,op,arg)
    checks=dict(
        constructor_alloc144=i('submit',0x138946,'li','a0,144') and i('submit',0x138950,'jal','ra,0x1366fc'),
        message_before_queue_publication=i('submit',0x13895a,'jal','ra,0x13f5c4') and
            i('submit',0x1389bc,'jal','ra,0x13474a') and i('submit',0x1389dc,'j','0x13f7d8'),
        kind_tag_callback132_136_140=i('submit',0x1389a4,'sb','a5,132(s0)') and
            i('submit',0x1389a8,'sw','s4,136(s0)') and i('submit',0x1389ac,'sw','s5,140(s0)'),
        done_pops_before_callback=i('done',0x138af8,'jal','ra,0x134790') and i('done',0x138b16,'lw','a5,140(s0)') and
            i('done',0x138b1a,'jalr','a5') and i('done',0x138b34,'j','0x136706'),
        native_done_lengths_64_or32=i('done',0x138b0e,'li','a1,64') and i('done',0x138b3c,'li','a1,32'),
        clear_resets_state_then_frees_list=i('clear',0x138bb0,'sb','zero,0(a5)') and i('clear',0x138bb4,'jal','ra,0x13f5dc'),
        process_exchange_state_done_then_start=i('process',0x138c6e,'bnei','a4,80,0x138c46') and
            i('process',0x138c7a,'lw','s1,12(a5)') and i('process',0x138c7c,'lw','a5,20(a5)') and
            i('process',0x138c5a,'jalr','a5') and i('process',0x138c5c,'jalr','s1'))
    if not all(checks.values()):raise ValueError('pinned ECC ROM changed: '+repr(checks))
    return checks


def linked(assembly,symbols):
    f=Functions(assembly,symbols);code=f.code
    init=code('__wrap_encrypt_init_ext');submit=code('ws63_native_ecc_submit');done=code('ws63_native_ecc_done')
    binding=code('ecc_binding',part=True)
    def symbol(n,address=None,kind=None,size=None):
        found=re.findall(r'^([0-9a-f]+)(?: ([0-9a-f]+))? ([A-Za-z]) '+re.escape(n)+r'$',symbols,re.M)
        return len(found)==1 and (address is None or int(found[0][0],16)==address) and (kind is None or found[0][2]==kind) and (size is None or bool(found[0][1]) and int(found[0][1],16)==size)
    checks=dict(
        strong_entries=all(symbol(n,kind='T') for n in ('__wrap_encrypt_init_ext','ws63_native_ecc_submit',
            'ws63_native_ecc_done','ws63_native_ecc_quiescent','ws63_native_ecc_lifecycle_ready')),
        original_init_wrapped=edge(code('bt_init'),'__wrap_encrypt_init_ext') and edge(init,'encrypt_init_ext') and
            not edge(code('bt_init'),'encrypt_init_ext'),
        original_constructor_and_done_preserved=edge(submit,'encrypt_set_ecc_task') and edge(done,'encrypt_done_ecc'),
        original_ram_execution_preserved=all(edge(code('encrypt_execute_ecc'),n) for n in ('dts_ecdh_p256_gen_key','dts_ecdh_p256_dhkey','dts_free','fsm_send_msg')) and
            edge(code('encrypt_start_ecc'),'dts_malloc'),
        parent_gate=edge(code('parent_auth_queues'),'ws63_native_ecc_quiescent'),
        epoch_gate=edge(code('ws63_crypto_epoch_retire'),'ws63_native_ecc_quiescent'),
        lifecycle_init_gate=edge(code('__wrap_encrypt_init'),'ws63_native_ecc_lifecycle_ready'),
        lifecycle_reset_gate=edge(code('aes_lifecycle',part=True),'ws63_native_ecc_lifecycle_ready'),
        report_after_retirement=edge(code('parent_auth_retired'),'ws63_native_ecc_boundary_get_stats'),
        bindings_reference_both_proxies=all(f.pointer(binding,n,None) for n in ('ws63_native_ecc_submit','ws63_native_ecc_done',
            'encrypt_start_ecc','encrypt_execute_ecc')) and literal(binding,0x138942) and literal(binding,0x138aec),
        native_layout_symbols=symbol('g_ecc_queue',0x182738,kind='A') and symbol('g_ecc_state',0x182744,kind='A') and
            symbol('g_current_ke_task_data',kind='B',size=4) and symbol('g_encrypt_key_exchange_tab',0x180318,kind='D',size=48),
        no_new_allocator_task_or_output=not any(edge(b,n) for b in (init,submit,done,code('ecc_snapshot',part=True)) for n in
            ('dts_malloc','dts_free','fsm_msg_alloc','LOS_MemFree','osal_kthread_create','osal_printk','audio_pcm_submit')))
    if set(checks)!=set(CHECKS) or not all(checks.values()):raise ValueError('compiled ECC boundary changed: '+repr(checks))
    return dict(version=1,checks=checks,scope='selected exact FUNC calls/table pointers; not full CFG, kernel-free, algorithm or future-generation fence',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def audit(out,elf,rom):
    if hashlib.sha256(LIB.read_bytes()).hexdigest()!=PIN or hashlib.sha256(rom.read_bytes()).hexdigest()!=ROM_PIN:
        raise ValueError('pinned library/ROM required')
    out.mkdir(parents=True,exist_ok=False);commands=[]
    def run(n,*args):
        cmd=[str(TOOL/('riscv32-linux-musl-'+n)),*map(str,args)];commands.append(cmd);return subprocess.check_output(cmd)
    obj=out/'enc_ke_ecc_ram.c.obj';obj.write_bytes(run('ar','p',LIB,obj.name));parts={}
    for k,(_,n) in ARCHIVE.items():
        parts[k]=run('objdump','-dr','--section=.text.'+n,obj).decode();(out/(k+'.archive.asm')).write_text(parts[k])
    original=archive_contract(parts);parts={}
    for k,(lo,hi) in ROM_RANGES.items():
        parts[k]=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            f'--start-address={lo}',f'--stop-address={hi}',rom).decode();(out/(k+'.rom.asm')).write_text(parts[k])
    original_rom=rom_contract(parts);nm=run('nm','-n','-S',elf).decode();asm=run('objdump','-d',elf).decode()
    (out/'symbols.txt').write_text(nm);(out/'linked.asm').write_text(asm)
    r=dict(repository=repository_state(),commands=commands,archive_checks=original,rom_checks=original_rom,linked=linked(asm,nm),
        inputs={str(p.resolve()):hashlib.sha256(p.read_bytes()).hexdigest() for p in (LIB,rom,elf)},
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)
    (out/'driver.py').write_bytes(Path(__file__).read_bytes());(out/'result.json').write_text(json.dumps(r,indent=2)+'\n');return r


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('name');p.add_argument('--elf',type=Path,required=True)
    p.add_argument('--rom',type=Path,required=True);a=p.parse_args()
    if Path(a.name).name!=a.name:p.error('new artifact directory required')
    r=audit(ROOT/'artifacts/ws63-audio'/a.name,a.elf,a.rom)
    print(json.dumps(dict(archive_checks=len(r['archive_checks']),rom_checks=len(r['rom_checks']),linked_checks=len(r['linked']['checks']),hardware_execution=False)))


if __name__=='__main__':main()
