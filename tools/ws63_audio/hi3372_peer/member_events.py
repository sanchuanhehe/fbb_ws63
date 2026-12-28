"""Offline peer_member_events.h v1. Only public G indications from a paired OPEN.

Pairs are ordered G->T, T->G. A complete match covers selected control fields
only. It says nothing about per-packet execution, delivery or a rejection cause.
"""
import struct


HEADER = struct.Struct('<IHH6BH')
ROW = struct.Struct('<HH36s')
SIZE = HEADER.size + 2*ROW.size


def _le(data, offset, count=2):
    return int.from_bytes(data[offset:offset+count], 'little')


def _event(p, label):
    # Packed DLI bodies, not aligned bmic objects. In particular, frame != pilot.
    base, delay, phy = (1,9,21) if label else (2,12,18)
    item = dict(status=p[0], conn=_le(p,base), handle=_le(p,base+2),
                latency_us=[_le(p,delay,3),_le(p,delay+3,3)],
                phy=list(p[phy:phy+2]), mcs=list(p[phy+2:phy+4]))
    if label:
        return dict(item, set=p[5], member_id=p[6], interval=_le(p,7), bn=list(p[15:17]),
                    ft=list(p[17:19]), count=p[19], label=p[20], frame=list(p[25:27]),
                    max_sdu=[_le(p,27),_le(p,29)], max_pdu=[_le(p,31),_le(p,33)], nse=p[35])
    return dict(item, active_index=p[1], group_us=_le(p,6,3), member_us=_le(p,9,3),
                pilot=list(p[22:24]), nse=p[24], bn=list(p[25:27]), ft=list(p[27:29]),
                max_pdu=[_le(p,29),_le(p,31)], interval=_le(p,33))


def _receipt(checks, trace, bodies):
    rows = [x for x in trace['entries'] if x['stage']=='retire' and x['opcode'] in (0xa80f,0xa812)]
    checks['retirement_order'] = [x['opcode'] for x in rows] == [0xa80f,0xa812]
    for key,opcode,body in zip(('label_prefix','established_prefix'), (0xa80f,0xa812), bodies):
        matches = [x for x in rows if x['opcode']==opcode]
        checks[key] = None if body is None else (len(matches)==1 and matches[0]['detail']==0
            and matches[0]['length']==len(body) and matches[0]['prefix']==body[:8].hex())


def _profile(checks, label, established, binding, control, choice):
    """Cross-check fixed 2 MHz profile against the existing validated T B0, B2 and G 2811."""
    op, ctl = control['open'], control['controller']
    record, reply = ctl['record'], ctl['raw_set']
    b0,b2 = op['vendor_ingress']['records']
    ctx, = op['vendor_context']['records']
    radio, = op['vendor_radio']['profile']
    w, b, created = (bytes.fromhex(s) for s in (record['sent_wire'],b0['pdu'],b2['pdu']))
    checks['profile_extent'] = (len(w),len(b),len(created)) == (36,60,36)
    if not checks['profile_extent']:
        return
    checks['group'] = (ctl['configured'] and ctl['transport_verified'] and ctl['set_opcode']==0x2811
        and record['set_wire']==record['sent_wire'] and record['generation']==binding['g_generation']
        and (record['connection'],record['group_handle'],record['member_handle'])==(1,0,0xa2)
        and (reply['status'],reply['returned_set'],reply['returned_member_count'],
             reply['returned_member_handle'])==(0,8,1,0xa2))
    checks['transaction'] = (op['vendor_ingress']['complete'] and op['vendor_context']['confirmed']
        and op['vendor_radio']['confirmed'] and op['vendor_install']['confirmed']
        and (b0['opcode'],b2['opcode'])==('00b0','00b2') and b2['pdu']==binding['b2']
        and b[:4]==bytes.fromhex('b0003800') and created[:3]==bytes.fromhex('b20021')
        and all((x['generation'],x['acb'])==(str(choice['generation']),str(binding['t_acb']))
                for x in (b0,b2,ctx,radio)) and choice['acb']==binding['t_acb']
        and b0['protection']==b2['protection']=='3840' and radio['pid']==binding['pid']
        and (radio['stage'],radio['result'])==('6','0')
        and int(ctx['instant'])==_le(created,6,4)==binding['instant'])
    periods = _le(b,15,5)
    packed = _le(b,50,10)
    ref = dict(b0_period_us=[periods&0xfffff,periods>>20],
               b0_slot_ticks=[packed>>52&511,packed>>64&511],
               b0_group_us=_le(b,45,3), b0_member_us=_le(b,42,3),
               t_parent_relative_phase_us=int(op['vendor_radio']['maps'][0]['phase_us']),
               t_instant=int(ctx['instant']),t_kdf=choice['key_deriv_algo'])
    if label is None or established is None:
        checks['parameters'] = None
        return ref
    l, e = label, established
    checks['identity'] = (l['status']==e['status']==0 and l['conn']==e['conn']==1
        and l['handle']==e['handle']==0xa2 and l['set']==w[0]==b[4]==created[3]==int(ctx['group'])==8
        and l['member_id']==b[5]==created[4]==int(ctx['label'])==binding['label']==0
        and l['count']==b[33]==1 and l['label']==b[34]==0
        and e['active_index']==created[5]==int(ctx['member'])==binding['member_slot']==0)
    checks['interval'] = (l['interval']==e['interval']==_le(w,10)==40
        and l['interval']*2==_le(b,6)==int(ctx['ticks'])==80
        and [int(radio['period_'+s]) for s in 'gt']==ref['b0_period_us']==[_le(w,2,3),_le(w,5,3)]==[10000]*2)
    # bmic 0x54d0a and 0x54d10 load +80/+76. B0 0x591c0 and 0x591c6 emit +76/+80.
    checks['sync_fields'] = e['group_us']==ref['b0_group_us'] and e['member_us']==ref['b0_member_us']
    checks['latency_fields_agree'] = l['latency_us']==e['latency_us']
    checks['frame'] = l['frame']==list(w[26:28])==[b[48]&15,b[48]>>4]==[int(radio['frame'])]*2==[0,0]
    checks['phy'] = l['phy']==e['phy']==list(w[28:30])==[b[49]&3,b[49]>>2&3]==[int(radio['bw'])]*2==[1,1]
    checks['mcs'] = l['mcs']==e['mcs']==list(w[30:32])==[0,0]
    checks['pilot'] = e['pilot']==list(w[32:34])==[b[49]>>4&3,b[49]>>6]==[int(radio['pilot'])]*2==[3,3]
    checks['nse_bn_ft'] = (l['nse']==e['nse']==w[17]==b[41]==1
        and l['bn']==e['bn']==list(w[34:36])==[b[20]&15,b[20]>>4]==[1,1]
        and l['ft']==e['ft']==list(w[8:10])==list(b[21:23])==[1,1])
    checks['sdu'] = (l['max_sdu']==[_le(w,18),_le(w,20)]==[packed&8191,packed>>13&8191]
                     ==[int(ctx['sdu_'+s]) for s in 'gt']==[320,320])
    checks['pdu'] = (l['max_pdu']==e['max_pdu']==[_le(w,22),_le(w,24)]==[packed>>26&8191,packed>>39&8191]
                     ==[int(radio['pdu_'+s]) for s in 'gt']==[327,327])
    checks['slot_ticks'] = ref['b0_slot_ticks']==[int(radio['slot_'+s]) for s in 'gt']==[13,13]
    return ref


def member_events(raw, binding, control, auth, choice, first_tx, *, version=1):
    """Join the v1 record to paired_media, member_auth, T suite choice and first TX A4.

    Call only after the original evidence checks. Unsupported rows are not echoed.
    False indicates a conflict, None indicates unavailable supporting evidence.
    """
    if type(version) is not int or version!=1 or not isinstance(raw,(bytes,bytearray)) or len(raw)!=SIZE:
        raise ValueError('unexpected member events version or extent')
    gen,conn,handle,group,algo,kdf,mode,seen,invalid,pad = HEADER.unpack_from(raw)
    observed = dict(generation=gen,conn=conn,handle=handle,set=group,crypto_algo=algo,
                    key_deriv_algo=kdf,integr_chk_ind=mode,seen=seen,invalid=invalid,reserved=pad)
    checks = dict(complete_flags=seen==7, valid_flags=not invalid, reserved=pad==0)
    bodies = []
    for i,(key,code,length) in enumerate((('label',0x61,36),('established',0x62,35))):
        kind,n,body = ROW.unpack_from(raw,HEADER.size+i*ROW.size)
        valid = (kind,n)==(code,length) and not any(body[length:])
        checks[key+'_layout'] = valid if seen & (2<<i) else (False if kind or n or any(body) else None)
        p = body[:n] if checks[key+'_layout'] else None
        bodies.append(p)
        observed[key] = dict(type=kind,length=n,fields=_event(p,i==0) if p else None)
    op = control['open']
    trace, paths = op['member_hci'], op['host_paths']
    checks['owner'] = (control['protected'] and op['label_before_create'] and trace['complete'] and not trace['overflow']
        and gen==binding['g_generation']==trace['generation']==paths['generation']!=0
        and conn==binding['g_connection']==trace['conn']==paths['connection']==1
        and handle==binding['g_handle']==trace['handle']==paths['handle']==0xa2
        and group==binding['external_set']==trace['set']==paths['set']==8
        and binding['g_local_group']==paths['group_handle']==0 and paths['label']==binding['label']==0)
    indication = auth['indication']
    checks['parent_cm'] = None if not indication or not (seen&1) else (
        auth['state']==0x11 and (auth['generation'],auth['conn'])==(gen,conn)
        and algo==indication['crypto_algo']==choice['crypto_algo'] and algo in (1,2)
        and mode==indication['integr_chk_ind']==choice['integr_chk_ind']==0 and choice['protection']==0xf00)
    checks['kdf'] = None if not (seen&1) else kdf in (1,2) and kdf==choice['key_deriv_algo']
    _receipt(checks,trace,bodies)
    ref = _profile(checks,observed['label']['fields'],observed['established']['fields'],binding,control,choice)
    ops = paths['operations'][:2]
    checks['paths'] = (paths['same_member'] and paths['ready'] and not paths['conflicts']
        and [x['name'] for x in ops]==['set_tx','set_rx']
        and all(x['confirmed'] and x['opcode']==0x280d and x['direction']==x['callback']['direction']==i
            and (x['callback']['connection'],x['callback']['set'],x['callback']['label'],x['callback']['status'])
            ==(conn,group,binding['label'],0)
            and x['command']==(bytes([0xa2,0,i])+bytes(10)).hex() and x['completion']=='0d280100a200'
            for i,x in enumerate(ops)))
    checks['first_a4'] = None if not first_tx or not first_tx['length'] else (
        (first_tx['generation'],first_tx['conn'],first_tx['member'],first_tx['set'],first_tx['slot'])
        ==(gen,conn,handle,group,binding['member_slot']) and first_tx['complete_vector']
        and first_tx['psn_matches_ramp'] and first_tx['returned']==1 and first_tx['transport_return']==0
        and (first_tx['length'],first_tx['dli_extent'],first_tx['sdu_field'])==(329,324,320)
        and first_tx['pb']==first_tx['ts']==first_tx['psn']==0 and first_tx['prefix']=='a4a200440100004001')
    allowed = checks['label_layout'] is not False and checks['established_layout'] is not False
    return dict(version=version, raw_hex=raw.hex() if allowed else None, observed=observed, reference=ref,
                checks=checks, issues=[k for k,v in checks.items() if v is False],
                unknown=[k for k,v in checks.items() if v is None], complete=all(v is True for v in checks.values()),
                scope='parent CM and member control fields only', engine_execution=None, status_8010_is_mic=None)
