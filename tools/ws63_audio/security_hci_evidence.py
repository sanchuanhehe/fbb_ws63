#!/usr/bin/env python3
"""Read-only encryption command/timer custody; NOT Controller fence or recovery."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from secure_pcm_evidence import _row
from pcm_observation_evidence import hci_timer_observation
from pcm_session_evidence import pcm_boot_epoch
from stack_audit import instructions
from verify_evidence import verify
from empty_update_evidence import rows

FIELDS=('version generation command_submitted command_retired timer_started timer_create_failed timer_finished '
    'timer_timeout command_pending timer_pending command_faults timer_faults irq')
COMMAND='submitted retired removed cleared pending high faults owner'


def linked(assembly,symbols):
    """Exact FUNC boundaries/literals and direct edges, not a whole CFG proof."""
    parsed=instructions(assembly)
    def code(name,part=False):
        matches=[]
        for line in symbols.splitlines():
            p=line.split()
            if len(p)==4 and p[2] in ('T','t') and (p[3]==name or part and p[3].startswith(name+'.')):
                matches.append((int(p[0],16),int(p[1],16),p[3]))
        if len(matches)!=1:raise ValueError('missing/ambiguous security FUNC '+name)
        start,size,label=matches[0]
        body=[x for x in parsed if start<=x[0]<start+size]
        if not size or not body:raise ValueError('empty security FUNC '+label)
        return body
    def edge(body,name):return any(op in ('jal','jal16','call','tail','j','j16') and
        re.search(r'<'+re.escape(name)+r'>$' ,arg) for _,op,arg in body)
    def literal(body,value,register=None):
        for _,op,arg in body:
            if op not in ('li','l.li'):continue
            fields=arg.split(',')
            if len(fields)!=2 or register and fields[0]!=register:continue
            try:
                if int(fields[1],0)==value:return True
            except ValueError:pass
        return False
    def timeout_comparison(body):
        if literal(body,0x1c03):return True
        # RV32 compiler can compare opcode+(-0x1c03)==0 instead of loading
        # the positive constant. Reconstruct LUI/ADDI with intervening writes
        # invalidating a register; require the immediate add/seqz pair too.
        constants={}
        for i,(_,op,arg) in enumerate(body):
            p=arg.split(',');dest=p[0]
            try:
                if op in ('li','l.li') and len(p)==2:constants[dest]=int(p[1],0)&0xffffffff;continue
                if op=='lui' and len(p)==2:constants[dest]=(int(p[1],0)<<12)&0xffffffff;continue
                if op=='addi' and len(p)==3 and p[1] in constants:
                    constants[dest]=(constants[p[1]]+int(p[2],0))&0xffffffff;continue
            except ValueError:pass
            if op=='add' and len(p)==3 and i+1<len(body):
                a,b=p[1:];negative=(-0x1c03)&0xffffffff
                if ((constants.get(a)==negative and b not in constants) or
                    (constants.get(b)==negative and a not in constants)):
                    _,next_op,next_arg=body[i+1]
                    if next_op=='seqz' and next_arg==dest+','+dest:return True
            if op not in ('beq','bne','beqz','bnez','bltui','j','j16','ret','sb','sh','sw'):constants.pop(dest,None)
        return False
    aa=code('gle_aa_enable_encryption');sender=code('gle_hci_command_send')
    checks=dict(sm_to_aa=edge(code('gle_sm_cmd_enable_encryption'),'gle_aa_enable_encryption'),
        aa_to_command=edge(aa,'gle_hci_cmd_send_proc'),raw_id_in_a0=literal(aa,0x119c03,'a0'),
        command_to_owner=edge(code('gle_hci_cmd_send_proc'),'gle_hci_command_send'),
        owner_preserves_queue=edge(sender,'native_gle_hci_command_send'),
        raw_id_selected=literal(sender,0x119c03),timeout_id_selected=timeout_comparison(code('timer_selected',True)))
    if not all(checks.values()):raise ValueError('encryption call/literal audit failed '+repr(checks))
    return dict(version=1,scope='selected compiled call sites/literals only; not execution or all producer fencing',checks=checks,full_acceptance=False)


def observe(data):
    qs=rows(data,'SECURITY_HCI_RETIRED',FIELDS.split()+['scope'],('scope',))
    cs=rows(data,'HCI_COMMANDS_RETIRED',COMMAND.split()+['scope','irq'],('scope',))
    q=qs[0] if len(qs)==1 else None;c=cs[0] if len(cs)==1 else None
    ps=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    p=ps[0] if len(ps)==1 else None
    timer=hci_timer_observation(data)
    checks=dict(typed_record=False,exact_parent=False,command_retired=False,timer_retired=False,
        global_owners_quiet=False,counters_within_totals=False)
    if q and c and p:
        checks['typed_record']=(set(q)==set(FIELDS.split())|{'scope'} and q['version']==1 and
            q['scope']=='encryption-command-not-controller-fence' and q['irq']==0 and
            all(type(q[k]) is int and 0<=q[k]<2**32 for k in FIELDS.split()))
        checks['exact_parent']=(0<q['generation']==p['generation']<2**32 and p['irq']==0 and
            p['scope']=='adapter-not-full-SM')
        checks['command_retired']=q['command_submitted']==q['command_retired']
        checks['timer_retired']=(q['timer_started']+q['timer_create_failed']==q['timer_finished'] and
            q['timer_timeout']<=q['timer_finished'])
        checks['global_owners_quiet']=(q['command_pending']==q['timer_pending']==q['command_faults']==q['timer_faults']==0 and
            c['scope']=='selected-command-nodes-v2' and c.get('irq')==0 and
            0<=c['submitted']==c['retired']==c['removed']+c['cleared']<2**32 and c['pending']==c['faults']==0 and
            all(0<=c[k]<2**32 for k in COMMAND.split()) and
            (0<c['owner'] and 0<c['high']<=8 if c['submitted'] else c['owner']==c['high']==0) and timer['pass'])
        if len(timer['rows'])==1:
            t=timer['rows'][0]
            checks['counters_within_totals']=(q['command_submitted']<=c['submitted'] and q['command_retired']<=c['retired'] and
                q['timer_started']<=t['created'] and q['timer_create_failed']<=t['create_failed'] and
                q['timer_finished']<=t['created']+t['create_failed'] and q['timer_timeout']<=t['executed'])
    snapshot=all(checks.values());command=bool(q and q['command_submitted']>0);armed=bool(q and q['timer_started']>0)
    return dict(version=2,checks=checks,record=q,commands=c,timers=timer,parent=p,
        retirement_snapshot_pass=snapshot,encryption_command_exercised=command,armed_timer_exercised=armed,
        encryption_timeout_exercised=bool(q and q['timer_timeout']>0),
        observation_pass=snapshot and command and armed,status='OBSERVED' if snapshot and command and armed else
            'NOT_EXERCISED' if snapshot else 'FAIL_OR_MISSING',parent_fault=p.get('fault') if p else None,
        controller_producer_fence_proved=False,secure_recovery_proved=False,full_acceptance=False)


def campaign(path):
    path=Path(path);meta=json.loads((path/'campaign.json').read_text());boards={};inputs={}
    for sn,e in meta['expected_boards'].items():
        build=Path(e['build']);m=json.loads((build/'manifest.json').read_text())
        if (type(e.get('security_hci_owner_version')) is not int or e['security_hci_owner_version']!=1 or
            type(m.get('security_hci_owner_version')) is not int or m['security_hci_owner_version']!=1 or
            not verify(build/'manifest.json','build')['pass']):raise ValueError('verified typed security HCI build/capture1 required')
        audit=json.loads((build/'security-hci-link-audit.json').read_text())
        if audit.get('version')!=1 or not all(audit['checks'].values()):raise ValueError('missing compiled security HCI audit')
        raw=(path/(sn+'.uart.bin')).read_bytes();data,_=pcm_boot_epoch(raw[meta.get('reset_offsets',{}).get(sn,0):])
        boot=_row(data,'BOOT','node','PCM')
        if not boot or type(e.get('node')) is not int or boot['node']!=e['node'] or m['control_node']!=e['node']:
            raise ValueError('wrong or ambiguous actual PCM boot node')
        boards[sn]=observe(data);inputs[sn]=dict(raw_sha256=hashlib.sha256(raw).hexdigest(),selected_sha256=hashlib.sha256(data).hexdigest())
    return dict(version=2,scope=__doc__,boards=boards,inputs=inputs,observation_pass=len(boards)==2 and
        all(x['observation_pass'] for x in boards.values()),full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path);a=p.parse_args()
    try:q=campaign(a.campaign)
    except (ValueError,OSError,KeyError,TypeError) as e:q=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(q,indent=2));return 0 if q['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
