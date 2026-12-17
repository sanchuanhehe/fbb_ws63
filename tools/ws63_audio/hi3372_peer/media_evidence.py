"""Decode retained application records for the single guarded FangGe media image.

Read-only. Local source intervals, control, callbacks, sink and credit are
independent observations. Never infer a packet ACK, RF header or clock offset.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

from member_queue import member_queue
from read_connection import decode_services
from credit_tail import decode_tail
from secure_pcm_evidence import _row, fault_source_observation
from tx_handoff import decode_dispatch, decode_handoff, source_tail
from media_txpd import bind_map, read_trace, relate
from observe_3372 import (MEDIA_PROFILES, HOST_ICB_SIGNED, HOST_DOWN_SIGNED, HOST_FLOW_IMAGES, HOST_FIXED_IMAGES, HOST_TAIL_IMAGES, HOST_OWNER_IMAGES, native_member_record,
                          HOST_HANDOFF_SIGNED, HOST_HANDOFF_ELF, HOST_DISPATCH_SIGNED, HOST_DISPATCH_ELF, HOST_CANCEL_SIGNED,
                          records_for, check_install_pair, check_refresh_receipt, read_objects,
                          native_open_record, host_path_record)
from observe_309 import verified_announcer


def fields(raw, off, names, code='I'):
    keys = names.split()
    return dict(zip(keys, struct.unpack_from('<' + str(len(keys)) + code, raw, off)))


def checked(raw, size, magic, offset=0, *, version=1):
    if len(raw) != size:
        raise ValueError('short snapshot')
    if not any(raw):
        return False
    if struct.unpack_from('<3I', raw, offset) != (magic, version, size):
        raise ValueError('record identity or version')
    return True


def indices(raw, off):
    bits = int.from_bytes(raw[off:off+40], 'little')
    if bits >> 300:
        raise ValueError('out of window ramp')
    return [i for i in range(300) if (bits >> i) & 1]


ICB_FIELDS = ('delivered refused short_header unsupported_fragment timestamped '
              'invalid_length status0 status1 status2 status3 duplicate stale stopping wrong_context busy')


def _bad_sdu_length(counts, pending):
    # Only post-status length rejects increment both status0 and invalid_length.
    return counts['status0'] - pending - sum(
        counts[k] for k in ('delivered','refused','duplicate','stale','busy'))


def _start_counts(fg, counts, pending):
    """v2 wrapper decisions while holding the same dispatch lock as the sample."""
    if 'before_start' not in fg:
        return True
    if not fg['streaming']:
        return not pending and not any(n for k,n in counts.items() if k not in ('stopping','wrong_context'))
    # Only one offer can be outstanding. fsm_free may still hold other ICBs
    # whose decisions are already final. Length errors straddle status parsing.
    return 0 <= pending <= 1 and 0 <= _bad_sdu_length(counts,pending) <= counts['invalid_length']


def media(raw):
    version = 2 if raw[4:8] == b'\x02\0\0\0' else 1
    if not checked(raw, 960, 0x4d414350, version=version):
        return None
    v = fields(raw, 12, 'generation conn member')
    v.update(fields(raw, 24, 'source_begin first_generated last_generated source_end first_callback last_consume', 'Q'))
    v.update(fields(raw, 72, 'linked bound reply streaming generated accepted expired no_credit sdk_reject last_sdk '
                    'callbacks valid invalid repeat full late consumed zeros cancelled peak_late_us '
                    'initial_credit stop_credit final_credit stopped retired fault'))
    v['source_elapsed_us'] = (v['source_end'] - v['source_begin']
                              if 0 < v['source_begin'] <= v['source_end'] else None)
    v['generation_span_us'] = (v['last_generated'] - v['first_generated']
                                if 0 < v['first_generated'] <= v['last_generated'] else None)
    v['tx_indices'], v['rx_indices'], v['sink_indices'] = [indices(raw, off) for off in (176,216,256)]
    psn = struct.unpack_from('<300H', raw, 296)
    v['rx_dli_by_ramp'] = [[i, psn[i]] for i in v['rx_indices']]
    v['icb'] = fields(raw, 896, ICB_FIELDS)
    if version == 2:
        v['before_start'] = struct.unpack_from('<I', raw, 956)[0]
        if (any(v[k] not in (0,1) for k in ('linked','bound','reply')) or
                v['before_start'] and not v['bound'] or v['reply'] and not v['bound'] or
                v['bound'] and not v['linked'] or
                v['streaming'] not in (0, 3) or
                v['streaming'] and not v['reply'] or not _start_counts(v,v['icb'],0) or
                not v['streaming'] and any((v['callbacks'], v['first_callback'], v['valid'],
                                            v['consumed'], v['rx_indices'], v['sink_indices'],
                                            v['generated'], v['accepted'], v['tx_indices']))):
            raise ValueError('uncommitted START or missing binding')
    # Snapshots retain the zero-initialised slots on early exit. Only
    # successful local_stop/local_quiet prove the corresponding reads.
    v['available'] = dict(initial_credit=bool(v['linked']), stop_credit=bool(v['stopped']),
                          final_credit=bool(v['retired']), icb=bool(v['bound'] and v['retired']))
    v['balanced'] = (v['available']['icb'] and
                     len(v['tx_indices']) == v['accepted'] and len(v['rx_indices']) == v['valid'] and
                     len(v['sink_indices']) == v['consumed'] and
                     set(v['sink_indices']) <= set(v['rx_indices']) and
                     v['callbacks'] == v['valid'] + v['invalid'] + v['repeat'] and
                     v['callbacks'] == v['icb']['delivered'] + v['icb']['refused'])
    return v


def complete_sink(fg):
    """Local consumption of the fixed 300-slot FangGe capture, never end-to-end latency."""
    if not fg or not fg['balanced'] or fg['consumed']!=300 or fg['zeros']:
        return False
    if 'before_start' not in fg:
        return True  # v1 has only the historical count gate
    # The first offer dates slot 0 only for a complete stream without retries.
    # Both v2 builds use 60 ms prefill and 10 ms slots, including STOP drain.
    if not fg['first_callback'] or fg['repeat'] or fg['icb']['refused']:
        return False
    final_due=fg['first_callback']+60000+299*10000
    return 0 <= fg['last_consume']-final_due <= fg['peak_late_us'] < 10000


def rx_lead(raw, fg):
    """G's local RX-first snapshot. Its cutoff is before generating, not an RF timestamp."""
    if not checked(raw, 64, 0x444c5852):
        return dict(initialized=False, complete=False)
    row = fields(raw, 12, 'generation conn member')
    if (not fg or not row['generation'] or row['member'] > 4095 or
            any(fg[k] != v for k, v in row.items())):
        raise ValueError('crossed RX lead identity')
    row.update(fields(raw, 24, 'begin due observed', 'Q'))
    row.update(fields(raw, 48, 'callbacks valid consumed opened'))
    if (not row['begin'] or row['due'] != row['begin'] + 400000 or row['opened'] not in (0, 1)
            or not row['consumed'] <= row['valid'] <= row['callbacks']
            or any(row[k] > fg[k] for k in ('callbacks','valid','consumed'))
            or row['callbacks'] - row['valid'] > fg['callbacks'] - fg['valid']):
        raise ValueError('inconsistent RX lead snapshot')
    if not row['opened']:
        if any(row[k] for k in ('observed','callbacks','valid','consumed')) or any(
                fg[k] for k in ('source_begin','first_generated','generated','accepted')):
            raise ValueError('source without RX lead gate')
        return dict(row, initialized=True, complete=False)
    slip = row['observed'] - row['due']
    if (fg['streaming'] != 3 or fg['source_begin'] != row['due'] or not 0 <= slip < 10000 or
            (fg['generated'] and fg['first_generated'] < row['observed']) or
            (not fg['generated'] and (fg['first_generated'] or fg['accepted']))):
        raise ValueError('RX lead timing or START')
    return dict(row, initialized=True, complete=True, slip_us=slip,
                first_generation_after_gate_us=fg['first_generated']-row['observed'] if fg['generated'] else None)


def endpoint_result(raw, cmd, ap, opening, paths):
    """An unstarted endpoint has no media header. local_quiet can still sample one global u8."""
    if (len(raw) == 960 and raw[160] and not any(raw[:160]) and not any(raw[161:]) and
            cmd and 'fresh' in cmd and not any(cmd[k] for k in ('started','ran','stopped','remote_stop')) and
            cmd['armed'] == 1 and cmd['generation'] > 0 and
            cmd['generation'] == ap.get('generation') == opening.get('generation') == paths.get('generation') and
            cmd['conn'] == ap.get('conn') == opening.get('connection') == paths.get('connection') and
            cmd['member'] == ap.get('member') == paths.get('handle') and
            ap.get('retired') == opening.get('released') == opening.get('member_retired') == 1 and
            paths.get('retired') and not paths.get('conflicts')):
        # No initial value, no media generation, and no member credit verdict.
        return None, {'prestart_global_credit': raw[160]}
    return media(raw), {}


def local_audio(raw):
    if not checked(raw,52,0x4c414350):
        return {}
    ap = fields(raw,12,'generation conn accepted published associated retired failed')
    ap.update(fields(raw,40,'method source sink member','H'))
    ap.update(fields(raw,48,'local_media peer_media set slot','B'))
    return ap


def boundary(raw, ap, fg):
    """One-boot diagnostics only. Never substitute these reads for final retirement."""
    if not checked(raw,544,0x424d4350):
        raise ValueError('missing media boundary')
    identity = fields(raw,12,'generation conn member set slot')
    if (not identity['generation'] or identity['member'] > 4095 or not fg or
            any(ap.get(k) != v for k,v in identity.items()) or
            any(identity[k] != fg[k] for k in ('generation','conn','member'))):
        raise ValueError('crossed boundary identity')
    samples = {}
    previous = None
    buckets = ('malformed','unbound','foreign','matched')
    for i, name in enumerate(('source_linked','duplex_exit','local_stop_exit','peer_stop_exit')):
        off = 32 + 128*i
        if not any(raw[off:off+128]):
            samples[name] = None
            continue
        v = fields(raw,off,'observed_us','Q')
        v.update(fields(raw,off+8,'phase authorized global_credit linked stopped entries malformed '
                                 'unbound foreign matched overflow generation member in_flight stopping'))
        if (v['phase'] != i+1 or v['linked'] != 1 or not v['observed_us'] or
                any(v[k] > 1 for k in ('authorized','stopped','stopping')) or
                v['global_credit'] > 255 or v['overflow'] or
                v['entries'] != sum(v[k] for k in buckets) or v['in_flight'] > v['matched'] or
                (previous and any(v[k] < previous[k] for k in ('observed_us', *buckets)))):
            raise ValueError('invalid media observation at '+name)
        v['counts'] = fields(raw,off+68,ICB_FIELDS)
        if v['generation']:
            if (v['generation'],v['member']) != (identity['generation'],identity['member']):
                raise ValueError('foreign active ICB binding')
        elif v['member'] or v['in_flight'] or any(v['counts'].values()):
            raise ValueError('ICB counters without binding')
        else:
            v['counts'] = None
        samples[name] = previous = v
    return dict(identity=identity, samples=samples, complete=all(samples.values()),
                scope='local snapshots, boot-wide ingress and global credit only, no retirement verdict')


def _first_disposition(prefix, size, c, pending):
    """Necessary count for offer_member's first parsed ICB, not proof of delivery."""
    if size < 8:
        return c['short_header']
    flags,dli,_,sdu = struct.unpack_from('<4H',prefix)
    if flags & 0x4000:
        return c['timestamped']
    if flags & 0x3000:
        return c['unsupported_fragment']
    bad_sdu = _bad_sdu_length(c,pending)
    if dli & 0xc000 or dli != size-4:
        return c['invalid_length'] - bad_sdu
    if sdu >> 14:
        return c['status'+str(sdu >> 14)]
    if size != 328 or sdu != 320:
        return bad_sdu
    # No prior offer or accepted PSN on the first match. Any initial PSN is legal.
    return c['delivered'] + c['refused'] + pending


def icb_accounting(trace, fg, first):
    """Single binding from the new image. Terminal counters exist only after quiet."""
    if not trace or not trace['complete'] or not fg:
        return dict(consistent=False, issue='missing_phase')
    samples = trace['samples']
    bound = bool(fg['bound'])
    # The decision freezes this count before all three bound samples.
    early = fg.get('before_start', 0)
    def settled(c):
        # status0 includes both deliveries and rejections. Other statuses
        # terminate the packet without a second disposition.
        return early + sum(n for key,n in c.items() if key != 'status0')

    previous = None
    observed = []
    for name, row in samples.items():
        expected = bound and name != 'source_linked'
        c = row['counts']
        if expected != (c is not None) or (not expected and (row['matched'] or row['stopping'])):
            return dict(consistent=False, issue='binding', phase=name)
        if c is None:
            continue
        n = row['matched']
        pending = n-settled(c)
        if (not 0 <= pending <= row['in_flight'] or not _start_counts(fg,c,pending) or
                not c['delivered']+c['refused'] <= c['status0'] <= n-early or
                (previous and any(c[k]<previous[k] for k in previous))):
            return dict(consistent=False, issue='counts', phase=name)
        previous = c
        if n:
            observed.append((name,c,pending,n))

    last = samples['peer_stop_exit']['matched']
    if 'before_start' in fg and bound and fg.get('stopped'):
        # A successful STOP already waited for borrowers. A new ICB may
        # still be owned until fsm_free, but can only increment stopping.
        local,peer = samples['local_stop_exit'],samples['peer_stop_exit']
        frozen = local['counts']
        for row in (local,peer):
            if (not row['stopped'] or not row['stopping'] or
                    row['matched'] != settled(row['counts'])):
                return dict(consistent=False, issue='stop_gate')
        for c in [peer['counts']] + ([fg['icb']] if fg['available']['icb'] else []):
            if any(c[k] != frozen[k] for k in frozen if k != 'stopping'):
                return dict(consistent=False, issue='decision_after_stop')
    final = None
    if fg['available']['icb']:
        c = fg['icb']
        final = settled(c)
        if (not bound or final < last or not _start_counts(fg,c,0) or
                any(c[k]<previous[k] for k in previous) or
                not c['delivered']+c['refused'] <= c['status0'] <= final-early):
            return dict(consistent=False, issue='terminal_counts')
        if final:
            observed.append(('terminal',c,0,final))
    # A late first match after peer_stop_exit can still precede path removal.
    if first is not None:
        prefix = bytes.fromhex(first['prefix'])
        handle = int.from_bytes(prefix[:2],'little') & 4095
        if (not bound or not 2 <= first['bytes'] <= 65535 or final == 0 or
                ('before_start' in fg and len(prefix) != min(16,first['bytes'])) or
                first['generation'] != fg['generation'] or handle != fg['member']):
            return dict(consistent=False, issue='first_identity')
        # v1 did not record the START decision. v2 records the prefix *before*
        # the early/context gates. A first match after all reads has no verdict.
        if 'before_start' in fg and not early:
            for index,(name,c,pending,n) in enumerate(observed):
                if index == 0 and c['wrong_context']:
                    break  # The first match might never have reached the parser.
                # STOP is sticky. It can explain the first match only if no parser ran.
                if n != c['stopping'] and not _first_disposition(prefix,first['bytes'],c,pending):
                    return dict(consistent=False, issue='first_disposition', phase=name)
    elif last or final:
        return dict(consistent=False, issue='missing_first')
    return dict(consistent=True, bound=bound, last_matched=last, terminal_settled=final,
                first_match=first is not None)


def methods(raw):
    extended = len(raw) == 144
    if not checked(raw, 144 if extended else 84, 0x534d4350, version=2 if extended else 1):
        return None
    v = fields(raw,12,'generation conn armed started ran stopped closed remote_stop')
    operations = [('start',44),('stop',64)]
    if extended:
        operations.append(('fresh',84))
        v.update(fields(raw,104,'member rechecked'))
        v.update(fields(raw,112,'begin_us first_end_us fresh_us end_us','Q'))
    for k,offset in operations:
        rc,count,n,value = struct.unpack_from('<3I6s',raw,offset)
        if n > 6:
            raise ValueError('AS response extent')
        v[k] = dict(rc=rc, responses=count, value=value[:n].hex())
    # channel_method can return before setting rc. In the pinned image
    # the BSS default of zero alone cannot establish a submitted request.
    v['stop_submit_confirmed'] = bool(v['stop']['responses'] and v['stop']['rc']==0)
    return v


def start_decisions(raw, cmd, paths):
    """Only subtract 309 TCXO times. Match G responses by member and method order."""
    out = dict(complete=False, decisions=[])
    def rows(prefix, fields):
        items=[]
        for line in raw.splitlines(keepends=True):
            if not line.startswith(prefix):
                continue
            row=re.fullmatch(re.escape(prefix) + fields + rb' irq=0\r?\n',line)
            if not row:
                raise ValueError('malformed decision evidence')
            items.append(tuple(int(n) for n in row.groups()))
        return items
    try:
        (parent,stream,epoch,instant,associated,count,overflow),=rows(
            b'[AUDIOPCM] QUERY_START_SCOPE ',
            rb'version=1 parent=(\d+) stream=(\d+) open=(\d+) instant=(\d+) associated_us=(\d+) count=(\d+) overflow=(\d+)')
        (generation,opening,ready,anchor),=rows(b'[AUDIOPCM] OPEN_TIMING ',
            rb'generation=(\d+) epoch=(\d+) role=1 [^\r\n]+ ready_us=(\d+) reference=\d+ instant=(\d+)')
        data=rows(b'[AUDIOPCM] QUERY_START_DECISION ',
            rb'parent=(\d+) index=(\d+) operation=(\d+) prepared_us=(\d+) associated=(\d+) ready=(\d+) queued=(\d+) result=(\d+)')
    except ValueError:
        return dict(out,issue='missing_or_malformed')
    out.update(parent=parent,stream=stream,epoch=epoch,instant=instant,associated_us=associated,
               native_ready_us=ready,count=count,overflow=overflow)
    if (not parent or not stream or not epoch or (parent,epoch,instant)!=(generation,opening,anchor)
            or not 0<ready<=associated or overflow or not 1<=count<=2 or count!=len(data)):
        return dict(out,issue='scope')
    if (not cmd or cmd.get('rechecked')!=count-1 or not cmd.get('armed') or
            (cmd['generation'],cmd['conn'],cmd['member'])!=
            (paths.get('generation'),paths.get('connection'),paths.get('handle'))):
        return dict(out,issue='peer')
    for i,(g,index,op,at,mask,valid,queued,status) in enumerate(data):
        if g!=parent or i!=index or not at or (i and at<=data[i-1][3]):
            return dict(out,issue='identity_or_order')
        refused=(mask,valid,queued,status)==(0,0,0,12) and at<=associated
        admitted=(mask,valid,queued,status)==(3,1,1,0) and at>=associated and op==epoch+1
        if not (refused or admitted) or (i+1<count and not refused):
            return dict(out,issue='decision')
        reply=cmd['fresh' if i else 'start']
        out['decisions'].append(dict(index=i,prepared_us=at,relative_to_association_us=at-associated,
            queued=bool(queued),prepared_result=status,peer_response=reply['value']))
        if reply!=dict(rc=0,responses=1,value='030102%02x'%status):
            return dict(out,issue='peer_response')
        if queued:
            for tag,value in (('REQUEST handle=17','030102'),('REPLY','03010200')):
                match=f'[AUDIOCTRL] SERVICE_MEDIA_{tag} epoch={op} error=0 value={value} irq=0'.encode()
                entries=[line for line in raw.splitlines(keepends=True) if line.rstrip(b'\r\n')==match]
                if len(entries)!=1 or not entries[0].endswith(b'\n'):
                    return dict(out,issue='missing_async_result')
    return dict(out,complete=True)


def start_reply(cmd, paths):
    """Retain the first refusal. Neither a shared handle nor an SDK return proves acceptance."""
    if not cmd or cmd['started'] != 1:
        return False
    success = dict(rc=0, responses=1, value='03010200')
    if 'fresh' not in cmd:
        return cmd['start'] == success
    if (cmd['armed'] != 1 or cmd['member'] != paths.get('handle') or
            cmd['generation'] != paths.get('generation') or cmd['conn'] != paths.get('connection') or
            not 0 < cmd['begin_us'] <= cmd['first_end_us'] <= cmd['end_us'] < cmd['begin_us']+2000000):
        return False
    if cmd['rechecked'] == 0:
        return (cmd['start'] == success and cmd['first_end_us'] == cmd['end_us'] and
                cmd['fresh_us'] == 0 and cmd['fresh'] == dict(rc=0xffffffff, responses=0, value=''))
    return (cmd['rechecked'] == 1 and cmd['first_end_us'] <= cmd['fresh_us'] <= cmd['end_us'] and
            cmd['start'] == dict(rc=0, responses=1, value='0301020c') and cmd['fresh'] == success)


def request(raw):
    if not checked(raw, 128, 0x434d4350, 16):
        return None
    v = fields(raw,28,'phase generation conn timeout_ms offered taken actions action_ok posted posted_ok expired '
                      'cancelled duplicate occupied stale ambiguous failed reply_rc')
    v.update(fields(raw,0,'armed_us received_us','Q'))
    v.update(fields(raw,100,'seen last_id','H'))
    v.update(fields(raw,104,'request_generation token'))
    v.update(fields(raw,112,'request_conn method request_id','H'))
    if raw[118] > 4:
        raise ValueError('reverse request extent')
    v['request'] = raw[119:119+raw[118]].hex()
    return v


def unique_start_slot(rev):
    """The reverse SSAP slot retains only the latest request ID and body."""
    return bool(rev and rev['seen'] and rev['request']=='030102' and rev['last_id']==rev['request_id']
                and all(rev[k]==1 for k in ('token','offered','taken','actions','action_ok','posted','posted_ok'))
                and not any(rev[k] for k in ('failed','expired','ambiguous','cancelled','stale','reply_rc')))


def reverse_after_issue(cmd, rev):
    """Use the local issue, not the later return of the forward response wait."""
    if not cmd or not rev or cmd.get('rechecked') not in (0, 1):
        return False
    issue = cmd['fresh_us'] if cmd['rechecked'] else cmd['begin_us']
    return 0 < rev['armed_us'] <= cmd['begin_us'] <= issue <= rev['received_us']


def systick_origin(us, hz):
    """First representable tick of floor(ticks * 1e6 / hz), or None."""
    if not us or not hz:
        return None
    ticks = (us*hz+999999)//1000000
    if ticks*1000000 < 1<<64 and ticks*1000000//hz == us:
        return ticks
    return None


def media_clock(raw, rev, trace):
    """The first armed request is latched separately from the reusable control slot."""
    if len(raw) != 40:
        raise ValueError('media clock extent')
    if not any(raw):
        return None
    v = fields(raw,0,'generation hz')
    v.update(fields(raw,8,'arm_tcxo_us request_tcxo_us request_us','Q'))
    v.update(fields(raw,32,'seen backward'))
    hz = v['hz']
    first = v['request_us']
    armed = rev['armed_us'] if rev else None
    latest = rev['received_us'] if rev else None
    source = trace['samples']['source_linked'] if trace else None
    linked = source['observed_us'] if source else None

    # A later request (e.g. STOP) overwrites received_us and the slot. Neither
    # is a substitute for the first timestamp. The START reply has its own gate.
    v['checks'] = dict(
        binding=bool(rev and trace and v['generation'] == rev['generation'] ==
                     trace['identity']['generation'] > 0 and rev['conn'] == trace['identity']['conn']),
        fixed_scale=all(systick_origin(t,hz) is not None for t in (armed,first,latest,linked)),
        source_linked=bool(armed and linked and armed <= linked),
        request_after_arm=bool(armed and v['seen'] == 1 and not v['backward'] and first >= armed),
        admitted=bool(rev and rev['seen'] == 1 and rev['timeout_ms'] == 2000 and
                      rev['request_generation'] == v['generation'] and rev['request_conn'] == rev['conn'] and
                      rev['token'] == rev['offered'] > 0 and
                      (latest == first if rev['offered'] == 1 else latest >= first)))
    v['consistent'] = all(v['checks'].values())
    v['tcxo_backward'] = v['request_tcxo_us'] < v['arm_tcxo_us'] if v['seen'] == 1 else None
    v.update(armed_us=armed, source_linked_us=linked, latest_received_us=latest,
             scope='local SysTick admission only, TCXO for comparison, no reply or delivery inference')
    return v


def icb(raw):
    if len(raw)!=24:
        raise ValueError('first ICB extent')
    if not any(raw):
        return None
    gen,n = struct.unpack_from('<II',raw)
    v = dict(generation=gen, bytes=n, prefix=raw[8:8+min(n,16)].hex())
    if n >= 4:
        flags,length = struct.unpack_from('<HH',raw,8)
        v.update(handle=flags&4095,pb=(flags>>12)&3,ts=(flags>>14)&1,dli_length=length&16383)
        if not v['ts'] and not v['pb'] and n>=8:
            seq,status = struct.unpack_from('<HH',raw,12)
            v.update(sequence=seq,length=status&16383,status=status>>14)
    return v


def first_tx_icb(raw, paths):
    """Decode the first matching Host call, including the vendor return on failure."""
    if not checked(raw,400,0x54494350):
        return None
    v=fields(raw,12,'generation conn set slot member')
    v.update(fields(raw,32,'observed_us','Q'))
    v.update(fields(raw,40,'length returned rc short_id foreign unowned irq'))
    n=v['length']
    if v['returned']>1 or v['irq']>1 or any(v[k]==0xffffffff for k in ('short_id','foreign','unowned')):
        raise ValueError('invalid first TX receipt')
    rc=v.pop('rc')
    v['transport_return']=rc if v['returned'] else None
    v['complete_vector']=False
    if not n:
        if v['returned'] or v['generation'] or any(raw[68:]):
            raise ValueError('partial TX identity')
        return v
    if not paths.get('initialized') or any(v[k]!=paths[p] for k,p in
            (('generation','generation'),('conn','connection'),('set','set'),('slot','label'),('member','handle'))):
        raise ValueError('TX observation from different Host path')
    data=raw[68:68+min(n,329)]
    flags=int.from_bytes(data[1:3],'little')
    if not 3<=n<=65535 or data[0]!=0xa4 or (flags&4095)!=v['member']:
        raise ValueError('invalid TX type or member')
    v.update(pb=(flags>>12)&3, ts=(flags>>14)&1, truncated=n>len(data),
             captured_sha256=hashlib.sha256(data).hexdigest(), prefix=data[:9].hex())
    if n>=5:
        v['dli_extent']=int.from_bytes(data[3:5],'little')
    if n<9 or flags>>12:
        return v
    v['psn'],v['sdu_field']=struct.unpack_from('<HH',data,5)
    if (n,v['dli_extent'],v['sdu_field'])!=(329,324,320):
        return v
    # Independent from the DLI PSN. This bounded source never wraps its ramp.
    index=(int.from_bytes(data[9:11],'little')-0x1001)//160
    if 0<=index<300 and data[9:]==struct.pack('<160H',*range(0x1001+index*160,0x1001+(index+1)*160)):
        v.update(ramp_index=index, complete_vector=True, psn_matches_ramp=v['psn']==index)
    return v


def tx_handoff(tx, identity, fg):
    if not tx or not tx['length']:
        return False
    if any(tx[k]!=v for k,v in identity.items()):
        raise ValueError('crossed media/first TX identity')
    return (tx['complete_vector'] and tx['psn_matches_ramp'] and tx['ramp_index'] in fg['tx_indices']
            and not tx['irq'] and 0 < fg['source_begin'] <= tx['observed_us'] and tx['transport_return']==0)


def media_completions(raw, paths, fg):
    """Host event 9 for one member. Each event can return several credits.
    The global credit snapshot can also recover through a different path.
    Neither observation supplies an ACK, a particular SDU or a callback.
    """
    if not checked(raw,160,0x39434350):
        return None
    v = fields(raw,12,'generation conn set slot member_handle group_handle '
                      'seen foreign group_only malformed missing conflict saturated '
                      'member_events raw_total paired applied clamped delta_error irq zero')
    sample = 'flags before_pending before_credit after_pending after_credit applied'
    v['first'], v['last'] = fields(raw,104,sample), fields(raw,128,sample)
    v.update(fields(raw,152,'last_count returns'))
    event, extent, handle, first_count = struct.unpack_from('<3HB',raw,96)
    n, first, last = v['member_events'], v['first'], v['last']
    v['first_wire'] = raw[96:103].hex() if n else None
    v['first_count'] = first_count if n else None
    same = bool(paths.get('initialized') and fg and v['generation'] and
                v['member_handle'] != v['group_handle'] and
                (v['generation'],v['conn'],v['member_handle']) ==
                (fg['generation'],fg['conn'],fg['member']) and
                all(v[k] == paths.get(p) for k,p in
                    (('generation','generation'),('conn','connection'),('set','set'),
                     ('slot','label'),('member_handle','handle'),('group_handle','group_handle'))))
    counts = (not v['saturated'] and
              v['seen'] == n+v['foreign']+v['group_only']+v['malformed'] and
              n == v['returns'] == v['paired']+v['missing']+v['conflict']+v['delta_error'])

    # CREDIT_BEFORE | CREDIT_AFTER | CREDIT_BALANCED. Clamps, IRQ reads
    # and absent snapshots must not satisfy the normal receipt contract.
    def delta(row, count):
        return (row['flags'] == 7 and 0 < count == row['applied'] <= row['before_pending'] <= 255
                and row['before_pending']-count == row['after_pending']
                and row['before_credit']+count == row['after_credit'] <= 255)

    if n == 1:
        extent_ok = first == last and first_count == v['last_count'] == v['raw_total']
    else:
        middle = v['raw_total']-first_count-v['last_count']
        extent_ok = n >= 2 and n-2 <= middle <= 255*(n-2)
    accepted = fg['accepted'] if same and fg['linked'] else None
    v['checks'] = dict(
        same_member=same,
        counts=counts,
        first_event=bool(n and (event,extent,handle,raw[103]) == (9,3,v['member_handle'],0)),
        clean=not any(v[k] for k in ('malformed','missing','conflict','saturated','clamped','delta_error','irq','zero')),
        deltas=extent_ok and delta(first,first_count) and delta(last,v['last_count']),
        member_returns=bool(n and v['paired'] == n and v['raw_total'] == v['applied'] == accepted),
        pending_drained=bool(n and last['flags'] & 2 and last['after_pending'] == 0))
    v['balanced'] = all(v['checks'].values())
    v['accepted'] = accepted
    v['accepted_minus_applied'] = accepted-v['applied'] if accepted is not None and counts else None
    v['global_credit_restored'] = (fg['initial_credit'] == fg['final_credit'] > 0
                                   if same and fg['linked'] and fg['retired'] else None)
    v['scope'] = 'Host member event 9 only, global credit recovery unattributed, no per-SDU ACK or delivery'
    return v


RXPD_FIELDS = {
    'RXPD_SCOPE': 'version result generation handle cookie descriptors missing head omitted bins overflow irq',
    'RXPD_HEAD': 'n event index status word',
    'RXPD_ERROR': 'n event index status word count',
}
RXPD_DONE, RXPD_MASK = 0x8000, 0x3b3f
RXPD_PREFIX = b'[AUDIOPCM] '


def rxpd_row(tag, data):
    """Decode the literal +26 word only. A rejected slot may contain stale metadata."""
    names = RXPD_FIELDS[tag].split()
    parts = data.split()
    if len(parts) != len(names):
        return None
    row = {}
    for name, part in zip(names, parts):
        key, _, value = part.partition(b'=')
        if key != name.encode() or not re.fullmatch(rb'-?[0-9]{1,10}', value):
            return None
        row[name] = int(value)
        if not (-0x80000000 if name == 'result' else 0) <= row[name] <= 0xffffffff:
            return None
    if tag != 'RXPD_SCOPE':
        if row['index'] > 255 or max(row['event'], row['status'], row['word']) > 65535:
            return None
        done = bool(row['status'] & RXPD_DONE)
        row.update(done=done, rejected=not done or bool(row['status'] & RXPD_MASK),
                   signature=row['status'] & (RXPD_DONE | RXPD_MASK),
                   raw11=row['word'] >> 5 if done else None,
                   low5=row['word'] & 31 if done else None)
    return row


def fault_tx_final(raw):
    """Resolve only a single parked 309 source and fully retired native TX batch."""
    tag = b'[AUDIOPCM] FAULT_TX_FINAL'
    fields = ('version parent session generation slot captured_us initial_used submitted dispatch '
              'invalid completed unconfirmed expired cancelled failed irq')
    final = _row(raw, 'FAULT_TX_FINAL', fields, 'PCM')
    source = fault_source_observation(raw, 10000)
    end = _row(raw, 'END', 'node submitted sent tx_error irq', 'PCM')
    ledger = _row(raw, 'TX_LEDGER', 'generation valid submitted programmed returned cancelled '
                  'expired security collected free queued inflight done irq', 'PCM')
    stamp = _row(raw, 'TX_RESIDENCY_ORIGIN', 'generation source_generation valid ticket irq', 'PCM')
    result = dict(record=final, accounted=False, cancelled_before_dispatch=None,
                  scope='Single local fault summary. No ticket assignment, RF or RELEASE verdict.')
    line = next((line for line in raw.splitlines(keepends=True) if line.startswith(tag)), b'')
    if (not final or not end or not ledger or not stamp or
            not source['observation_pass'] or not source['source_exercised'] or
            raw.count(tag) != 1 or not line.endswith(b'\n') or
            raw.find(tag) < raw.find(b'[AUDIOPCM] FAULT_SOURCE_RUN ') or
            line.rstrip(b'\r\n') != tag + b''.join(f' {k}={final[k]}'.encode() for k in fields.split()) or
            final['version'] != 1 or final['irq'] != 0 or
            any(not 0 <= v < (1 << 64) for v in final.values())):
        return result
    run = source['record']
    same = (final['session'] == 1 and final['slot'] == 0 and
            all(final[k] == run[k] for k in ('parent', 'session', 'generation', 'slot', 'captured_us'))
            and final['parent'] == ledger['generation'] == stamp['generation']
            and final['generation'] == stamp['source_generation'] and stamp['ticket'] > 0
            and stamp['valid'] == ledger['valid'] == 1 and stamp['irq'] == ledger['irq'] == 0)
    # dispatch samples count calls to the backend, not acceptance by native TX.
    # A refusal, expiry or missing native return precludes attributing the gap.
    sent = final['dispatch']
    native = (sent > 0 and all(ledger[k] == sent for k in
              ('submitted', 'programmed', 'returned', 'collected')) and ledger['free'] == 2
              and not any(ledger[k] for k in ('queued', 'inflight', 'done', 'cancelled', 'expired', 'security')))
    public = (end['node'] == 2 and 0 <= end['sent'] <= final['completed'] and
              0 <= end['tx_error'] <= final['unconfirmed'] + final['cancelled'] and
              final['initial_used'] <= 2 and
              end['sent'] + end['tx_error'] + final['initial_used'] == final['submitted'] and
              end['submitted'] == final['submitted'] == sent + final['cancelled'] and
              sent == final['completed'] + final['unconfirmed'] and
              not any(final[k] for k in ('invalid', 'expired', 'failed')))
    result.update(same_source=same, native_retired=native, public_balanced=public)
    if same and native and public:
        result.update(accounted=True, cancelled_before_dispatch=final['cancelled'])
    return result


TX_PD_FIELDS = {
    'TX_STARTUP_SCOPE': 'parent generation count irq',
    'TX_PD': 'slot parent source ticket handle index pd p0 f armed prog4 prog8 prog24 irq',
    'TX_HEAD': 'slot ticket observed cb event result head end sed26 sed100 sed156 irq',
    'TX_WORDS': 'slot ticket w4 w8 w10 w18 w22 w24 retire_event r8 r10 pc ctx irq',
    'TX_STARTUP': 'slot parent generation ticket bytes raw packet wire event submitted_us programmed_us returned_us collected_us result irq',
    'TX_ORIGIN': 'slot generation source_generation ticket valid generated_us deadline_us submitted_us programmed_us irq',
    'TX_ACCEPT': 'slot generation source_generation ticket valid copy_begin_us before_us after_us deadline_us bytes irq',
}


def tx_pd_startup(raw):
    """Selection and retirement only. Never infer actual RF or an ACK."""
    result = dict(complete=False, selected=False, samples=[], rf_confirmed=False)
    rows = []
    for line in raw.splitlines(keepends=True):
        if not line.startswith(RXPD_PREFIX):
            continue
        name, _, body = line[len(RXPD_PREFIX):].partition(b' ')
        tag = name.decode(errors='replace')
        if tag not in TX_PD_FIELDS:
            continue
        fields = TX_PD_FIELDS[tag].split()
        items = body.split()
        if len(items) != len(fields) or not line.endswith(b'\n'):
            return dict(result, error='truncated ' + tag)
        row = {}
        for key, part in zip(fields, items):
            field, _, value = part.partition(b'=')
            if key.encode() != field or not re.fullmatch(rb'-?[0-9]{1,20}', value):
                return dict(result, error='malformed ' + tag)
            row[key] = int(value)
            if key == 'result':
                valid = -(1 << 31) <= row[key] < 1 << 31
            else:
                bits = 64 if key.endswith('_us') or key in ('packet', 'wire') else (
                    32 if key in ('parent', 'source', 'generation', 'source_generation', 'ticket', 'pc') else 16)
                valid = 0 <= row[key] < 1 << bits
            if not valid:
                return dict(result, error='range ' + key)
        if row['irq']:
            return dict(result, error='interrupt report')
        rows.append((tag, row))
    if [tag for tag, _ in rows] != ['TX_STARTUP_SCOPE'] + list(TX_PD_FIELDS)[1:] * 4:
        return dict(result, error='missing, duplicate or reordered startup block')
    scope = rows[0][1]
    ready = _row(raw, 'SERVICE_CHANNEL_READY', 'generation epoch role handle tx rx irq', 'CTRL')
    start = _row(raw, 'QUERY_START_SCOPE', 'parent stream open overflow irq', 'PCM')
    if not (ready and start and ready['generation'] == start['parent'] == scope['parent']
            and ready['epoch'] == start['open'] > 0 and start['stream'] == scope['generation']
            and ready['role'] == ready['tx'] == ready['rx'] == 1
            and ready['irq'] == start['irq'] == start['overflow'] == 0):
        return dict(result, error='unbound follower or OPEN')
    handle = ready['handle']
    result.update(scope=scope, handle=handle, epoch=ready['epoch'])
    tickets, bindings, released = set(), {}, {}
    base = None
    for i in range(4):
        group = [r for _, r in rows[1+6*i:7+6*i]]
        p, h, w, s, o, a = group
        ticket = s['ticket']
        event = s['event']
        if not (scope['count'] == 4 and handle == p['handle'] and ticket and ticket not in tickets
                and all((row['slot'], row['ticket']) == (i, ticket) for row in group)
                and scope['parent'] == p['parent'] == s['parent'] > 0
                and scope['generation'] == s['generation'] == a['generation'] == o['generation'] > 0
                and p['source'] == scope['generation'] == o['source_generation'] == a['source_generation'] > 0
                and h['cb'] == h['event'] == event and h['observed'] == p['armed'] == 1
                and s['raw'] == o['valid'] == a['valid'] == 1 and w['pc']
                and a['deadline_us'] == o['deadline_us'] and w['ctx'] <= 3
                and 0 < o['generated_us'] <= a['copy_begin_us'] <= a['before_us'] == s['submitted_us']
                == o['submitted_us'] <= a['after_us'] <= s['programmed_us'] == o['programmed_us']
                <= s['returned_us'] <= s['collected_us']):
            return dict(result, error=f'unbound startup slot {i}', rejected=group)
        if i:
            previous = result['samples'][-1]['native']
            delta = (event - previous['event']) & 65535
            if not (0 < delta < 32768 and s['programmed_us'] > previous['programmed_us']):
                return dict(result, error=f'ambiguous event order at slot {i}', rejected=group)
        if released.get(p['index'], 0) > a['copy_begin_us']:
            return dict(result, error=f'overlapping slot ownership at slot {i}', rejected=group)
        released[p['index']] = s['collected_us']
        tickets.add(ticket)
        address = p['pd'] - 28 * p['index']
        if base is None:
            base = address
        binding = (p['p0'], p['f'])
        if (address != base or address < 0 or not p['pd'] or p['pd'] + 28 > 65536
                or bindings.setdefault(p['index'], binding) != binding
                or len(bindings) > 2 or len(set(bindings.values())) != len(bindings)):
            return dict(result, error=f'unstable ownership at slot {i}', rejected=group)
        length = w['w24'] & 0x7ff
        checks = dict(address=p['p0'] + 2 == p['f'] == p['prog4'] == w['w4']
                      and p['f'] % 4 == 0 and p['f'] + length <= 65536,
                      length=a['bytes'] == s['bytes'] == 320 and length == (p['prog24'] & 0x7ff) == 324,
                      selected=h['result'] == 0 and h['head'] == p['pd'] == h['end'] != 0,
                      slot_budget=h['sed100'] == 26 and (h['sed156'] & 511) == 13)
        result['samples'].append(dict(slot=i, ticket=ticket, event=event, checks=checks,
            descriptor=p, installed=h, words=w, native=s, origin=o, accepted=a,
            length=length, retire_delta=(w['retire_event'] - event) & 65535,
            preceding_owned_head=False, next_program_to_return_us=None))
    for left, right in zip(result['samples'], result['samples'][1:]):
        if (right['event'] - left['event']) & 65535 == 1:
            left['next_program_to_return_us'] = left['native']['returned_us'] - right['native']['programmed_us']
            # Same T clock only. This shows which previously programmed
            # descriptor was still the head, never which node RF fetched.
            prior_pd = left['descriptor']['pd']
            h = right['installed']
            right['preceding_owned_head'] = bool(
                left['next_program_to_return_us'] > 0 and h['result'] == 0
                and prior_pd != right['descriptor']['pd'] and prior_pd == h['head'] == h['end'])
    result.update(complete=True, selected=all(all(x['checks'].values()) for x in result['samples']))
    return result


def ws63(raw):
    # Missing or multiple terminal summaries cannot establish one generation.
    records = {}
    rxpd_order = []
    for line in raw.splitlines(keepends=True):
        if line.startswith(RXPD_PREFIX + b'RXPD_'):
            tag, _, data = line[len(RXPD_PREFIX):].partition(b' ')
            name = tag.decode(errors='replace')
            row = rxpd_row(name, data) if name in RXPD_FIELDS and line.endswith(b'\n') else None
            # The owner emits one complete block between these two summaries.
            bracketed = 'RX_LENGTH' in records and 'RX_NATIVE' not in records
            rxpd_order.append(name if row and bracketed else None)
            if row:
                records.setdefault(name, []).append(row)
            continue
        if not line.endswith(b'\n'):
            continue
        m = re.fullmatch(rb'\[AUDIOPCM\] (END|STATS|RX_PUBLIC|SOURCE_RUN|CONSUMPTION|TX_OUTCOME|'
                         rb'RX_DELIVERY_REJECTED|FAULT_SOURCE_RUN|CORE_FAULT|CORE_FAULT_RX|TX_LEDGER|'
                         rb'TX_STARTUP|RX_NATIVE|RX_BOUNDARY|RX_LENGTH|RX_PHASE|RX_ERROR|RX_ERROR_ROW|RX_STATUS|RX_STATUS_BIN|'
                         rb'RX_CUSTODY|RX_PERIODIC|RX_SERVICE|REARM_RETIRED) (.*)',line.strip())
        if not m:
            continue
        row = {k.decode():int(v) for k,v in re.findall(rb'(\w+)=(-?\d+)(?= |$)',m[2])}
        records.setdefault(m[1].decode(),[]).append(row)
    run = records.get('SOURCE_RUN',[]) + records.get('FAULT_SOURCE_RUN',[])
    if len(run)==1:
        r = run[0]
        if (r.get('clock_errors')==0 and 0<r.get('first_us',0)<=r.get('last_us',0)<=r.get('stop_observed_us',0)):
            records['generation_span_us'] = r['last_us']-r['first_us']
            records['first_to_stop_us'] = r['stop_observed_us']-r['first_us']
    if len(records.get('CORE_FAULT',[]))==1:
        fault = records['CORE_FAULT'][0]
        if (fault.get('seen')==fault.get('clock_valid')==fault.get('origin')==1 and
            fault.get('result')==-8 and 0<fault.get('last_rx_us',0)<=fault.get('observed_us',0)):
            records['rx_watchdog_us'] = fault['observed_us']-fault['last_rx_us']
    records['descriptor_suffix_inference'] = descriptor_suffix(records)
    if 'RX_BOUNDARY' in records:
        records['boundary_accounted'] = boundary_accounted(records)
    if 'RX_LENGTH' in records:
        records['length_accounted'] = length_accounted(records)
    if rxpd_order:
        records['rxpd_accounted'] = rxpd_accounted(records, rxpd_order)
    if b'[AUDIOPCM] FAULT_TX_FINAL' in raw:
        records['fault_tx_final'] = fault_tx_final(raw)
    return records


def boundary_accounted(rows):
    """Single binding only. A clean accounting of parser calls can coexist
    with zero usable SDUs and must not change the media acceptance gates."""
    tags = ('RX_BOUNDARY','RX_PHASE','RX_NATIVE','RX_CUSTODY')
    if any(len(rows.get(k, [])) != 1 for k in tags):
        return False
    b,p,n,c = (rows[k][0] for k in tags)
    fields = 'valid zero lt4 four gt4 first_gt4 event forwarded unowned no_content'.split()
    if any(not 0 <= b.get(k,-1) <= 0xffffffff for k in fields):
        return False
    return bool(b.get('version') == 1 and b.get('cookie',0)>0 and b.get('handle',-1)>=0 and
                b.get('generation') == p.get('generation') and b.get('generation',0)>0 and
                b.get('result') == b.get('ambiguous') == b.get('irq') == p.get('result') ==
                p.get('saturated') == c.get('saturated') == 0 and c.get('binds') == 1 and
                b['valid'] == n.get('valid') == b['zero']+b['lt4']+b['four']+b['gt4'] ==
                b['forwarded']+b['unowned']+b['no_content'] and b['forwarded'] == c.get('offered') and
                ((b['gt4'] and 4 < b['first_gt4'] <= 2047 and b['event']<=65535) or
                 (not b['gt4'] and not b['first_gt4'] and not b['event'])))


def length_accounted(rows):
    """The pinned native parser exits on zero, dispatches on nonzero.
    Unqueried descriptors remain separate, even when their raw size was 0."""
    if not boundary_accounted(rows) or len(rows.get('RX_LENGTH',[])) != 1:
        return False
    b,r = rows['RX_BOUNDARY'][0],rows['RX_LENGTH'][0]
    if any(r.get(k)!=b[k] for k in ('version','result','generation','handle','cookie','irq')):
        return False
    if any(not 0<=r.get(k,-1)<=0xffffffff for k in
           ('queried','returned_zero','unchanged','minus_four','other','first_returned','nonzero')):
        return False
    if not (0<=r.get('first_raw',-1)<=2047 and 0<=r.get('event',-1)<=65535 and
            0<=r.get('nonzero_event',-1)<=65535 and max(r['first_returned'],r['nonzero'])<=65535):
        return False
    queried,zero = r['queried'],r['returned_zero']
    return (zero<=queried<=b['valid'] and r['unchanged']+r['minus_four']+r['other']==queried and
            queried-zero==b['forwarded']+b['unowned'] and bool(r['nonzero'])==(queried>zero) and
            (queried>0 or not (r['first_raw'] or r['first_returned'] or r['event'])) and
            (not r['first_returned'] or
             (r['first_returned'],r['event'])==(r['nonzero'],r['nonzero_event'])))


def rxpd_accounted(rows, order):
    """Validate the bounded head and error histogram of one retired binding.
    Only clean rows can corroborate RX_BOUNDARY. No RXPD proves a peer SDU.
    """
    tags = ('RXPD_SCOPE', 'RX_STATUS', 'RX_ERROR')
    if not rows.get('length_accounted') or any(len(rows.get(t, [])) != 1 for t in tags):
        return False
    s, status, errors = (rows[t][0] for t in tags)
    b, p, native = (rows[t][0] for t in ('RX_BOUNDARY','RX_PHASE','RX_NATIVE'))
    head, bins = rows.get('RXPD_HEAD', []), rows.get('RXPD_ERROR', [])
    total = s['descriptors']
    if (not total or s['overflow'] or s['missing'] or s['handle'] > 65535 or
            any(s[k] != b[k] for k in ('version','result','generation','cookie','handle','irq')) or
            len(head) != min(16,total) or s['head'] != len(head) or s['omitted'] != total-len(head) or
            s['bins'] != len(bins) or len(bins) > 8 or
            order != ['RXPD_SCOPE']+['RXPD_HEAD']*len(head)+['RXPD_ERROR']*len(bins)):
        return False
    count = total-b['valid']
    if not (0 <= count == native.get('masked') == errors.get('seen') and
            status.get('version') == 1 and status.get('handle') == s['handle'] and
            status.get('generation') == errors.get('generation') == s['generation'] and
            status.get('result') == status.get('overflow') == status.get('saturated') == errors.get('result') == 0 and
            status.get('mask') == RXPD_MASK and status.get('done') == RXPD_DONE and
            all(r.get('descriptors') == total and r.get('errors') == count and
                r.get('missing_done') == r.get('irq') == 0 for r in (native,p,status))):
        return False

    # Each bin retains the first literal sample. Later hits compare the
    # rejection mask and upper 11 bits only, as in rxpd_observe().
    def key(r):
        return r['signature'], r['raw11']
    by_key, by_status = {}, Counter()
    last = 0
    for r in bins:
        if (not r['done'] or not r['rejected'] or not last < r['n'] <= total or
                not r['count'] or key(r) in by_key):
            return False
        last = r['n']
        by_key[key(r)] = r
        by_status[r['signature']] += r['count']
    expected = [dict(i=i, signature=k, count=v, irq=0) for i,(k,v) in enumerate(by_status.items())]
    if (sum(by_status.values()) != count or status.get('bins') != len(expected) or
            rows.get('RX_STATUS_BIN',[]) != expected):
        return False
    # Bins first seen beyond the head must fit the remaining ordinals.
    suffix = 0
    for r in reversed(bins):
        suffix += r['count']
        if r['n']+suffix-1 > total:
            return False

    length = rows['RX_LENGTH'][0]
    seen, clean = Counter(), Counter()
    for i,r in enumerate(head,1):
        if not r['done'] or r['n'] != i:
            return False
        if r['rejected']:
            first = by_key.get(key(r))
            if not first or (not seen[key(r)] and any(first[k] != v for k,v in r.items())):
                return False
            seen[key(r)] += 1
            continue
        raw = r['raw11']
        if (not clean and length['queried'] == b['valid'] and
                (raw,r['event']) != (length['first_raw'],length['event'])):
            return False
        if raw > 4 and not clean['gt4'] and (raw,r['event']) != (b['first_gt4'],b['event']):
            return False
        kind = 'zero' if not raw else 'lt4' if raw < 4 else 'four' if raw == 4 else 'gt4'
        clean[kind] += 1
    return (all(n <= b[k] for k,n in clean.items()) and
            all(seen[k] <= r['count'] and bool(seen[k]) == (r['n'] <= len(head))
                for k,r in by_key.items()))


def descriptor_suffix(rows):
    """The pinned ISR keeps the first four errors while the child SED is
    readable. If all clean descriptors are accounted for before error four,
    the rest must be errors. No reconstruction of their individual signatures."""
    tags = ('RX_NATIVE','RX_PHASE','RX_ERROR','RX_STATUS')
    if any(len(rows.get(k,[]))!=1 for k in tags):
        return None
    native,phase,errors,status = (rows[k][0] for k in tags)
    total=phase.get('descriptors')
    count=phase.get('errors')
    samples=rows.get('RX_ERROR_ROW',[])
    bins=rows.get('RX_STATUS_BIN',[])
    if not (total and count and total>=count>=4 and len(samples)==errors.get('samples')==4 and
            status.get('result')==phase.get('result')==errors.get('result')==0 and
            phase.get('generation')==errors.get('generation')==status.get('generation') and
            phase.get('generation') and phase.get('event_step')==1 and
            phase.get('saturated')==status.get('overflow')==status.get('saturated')==0 and
            phase.get('missing_done')==status.get('missing_done')==native.get('missing_done')==0 and
            total==status.get('descriptors')==native.get('descriptors') and
            native.get('valid')==total-count and len(bins)==status.get('bins') and
            count==status.get('errors')==errors.get('seen')==native.get('errors')==native.get('masked') and
            sum(b.get('count',0) for b in bins)==count and errors.get('omitted')==count-4):
        return None
    last=0
    for i,r in enumerate(samples):
        if not (r.get('i')==i and last<r.get('n',0)<=total and r.get('event')==r.get('scheduled')==r['n']-1
                and r.get('status',0)&0x8000 and r.get('status',0)&0x3b3f):
            return None
        last=r['n']
    if (last-4!=total-count or phase.get('first')!=samples[0]['n'] or phase.get('last')!=total or
        phase.get('last_event')!=total-1):
        return None
    return dict(from_ordinal=last, first_observed_event=samples[-1]['event'],
                consecutive_descriptors=total-last+1, clean_before=total-count,
                condition='first four error rows, valid child SED throughout, one generation',
                scope='descriptors only, no attribution to individual payloads')


def follower_checks(rows, *, require_rxpd=False):
    """One unambiguous terminal generation, no credit-as-RF inference."""
    def one(tag):
        group = rows.get(tag, [])
        return group[0] if len(group)==1 else {}
    def match(tag, **values):
        row = one(tag)
        return all(row.get(k)==v for k,v in values.items())
    checks = dict(
        generated=match('SOURCE_RUN', generated=300, first_index=0, last_index=299, clock_errors=0)
                  and rows.get('generation_span_us',0)>0,
        accepted=match('END', node=2, submitted=300, skipped=0, rejected=0, irq=0),
        callbacks=match('END', node=2, received=300, bad=0, duplicate=0, irq=0)
                  and match('RX_PUBLIC', delivered=300, accepted=300, cancel_before=0, cancel_after=0,
                            expire_before=0, expire_after=0),
        consumption=match('END', consumed=300, zero=0) and
                    match('CONSUMPTION', consumed=300, zero=0, skipped=0, expired=0),
        pools=match('STATS', tx_used=0, rx_used=0, credits=2),
        error_free=match('END', fault=0, irq=0))
    if require_rxpd or 'rxpd_accounted' in rows:
        checks['rxpd'] = rows.get('rxpd_accounted') is True
    return checks


def member_tail(raw, completed, member):
    """Check the independent DOWN receipt before assigning the last event."""
    result = decode_tail(raw, completed)
    if not result['initialized']:
        return result
    match = (member.get('initialized') and member.get('last_state') == 2
             and member.get('up') == member.get('down') == member.get('host_linked') == 1
             and member.get('foreign') == member.get('failed') == member.get('create_rc') == 0
             and all(result[k] == member.get(field) for k, field in (
                 ('generation','generation'), ('conn','connection'), ('set','set'),
                 ('slot','label'), ('member_handle','handle'), ('down_reason','last_reason'))))
    result['checks']['native_down'] = bool(match)
    if not match:
        result.update(consistent=False, order='unknown', delta_observed=None)
    return result


def loss_tail(raw, completed, tail, fg):
    """Reconcile post-DOWN event and packet totals. Never change the live ledger."""
    if len(raw) != 12:
        raise ValueError('loss tail size')
    v = fields(raw, 0, 'checked returned first_bad')
    v.update(reconciled=False, scope='post-DOWN Host returns only')
    if (not completed or not fg or not tail['consistent'] or
            tail['order'] != 'down_before_event' or not tail['delta_observed']):
        return v
    v['reconciled'] = bool(completed['raw_total'] == fg['accepted'] == completed['accepted']
                           and _late_credit_counts(v, completed, tail, fg['initial_credit']))
    return v


def _late_credit_counts(v, completed, tail, initial):
    # This only checks event counts and the credit transition. Each caller
    # binds the expected raw total to its own independent evidence.
    c, n, k = completed, completed['member_events'], completed['last_count']
    rows = tail['samples']
    down, before, after = (rows[key] for key in ('down','before','after'))
    prefix, late = n - v['checked'], v['returned']
    return bool(
        not v['first_bad'] and all(c['checks'][s] for s in ('same_member','counts','first_event'))
        and not any(c[s] for s in ('malformed','missing','saturated','clamped','delta_error','irq','zero'))
        and 0 < v['checked'] == c['conflict'] <= n and not c['last']['flags']
        and n == c['returns'] and c['paired'] == prefix == down['member_events'] == down['returns']
        and c['applied'] == down['raw_total'] == c['raw_total']-late
        and all(r['flags'] & 128 for r in rows.values())
        and k <= late <= initial and down['pending'] == late and down['credit'] == initial-late
        and before['pending'] == k and before['credit'] == initial-k
        and not after['pending'] and after['credit'] == initial)


def terminal_loss(fangge, controller):
    """Correlate local cancellation and real event 9 without crediting a missing A4."""
    fg, dispatch, a4 = (fangge[k] for k in ('endpoint','dispatch','handoff'))
    c, tail, late = (fangge[k] for k in ('completed','tail','loss'))
    owners, member, group = (fangge[k] for k in ('owners','member','group'))
    scope = 'One local Host return only. Event 9 is a member total. No RF, per-packet ACK or reuse verdict.'
    result = dict(scope=scope, disposition='unknown', local_psn=None, a4_reconciled=False,
                  fault_remove=False, quarantine=False)
    if not (fg and a4 and dispatch and dispatch['comparable']):
        return result
    sdk, entered = fg['tx_indices'], a4['entered']
    complete = (sdk == dispatch['host'] == dispatch['hci'] == dispatch['returned'] and
                len(sdk) == fg['accepted'] == dispatch['host_calls'] == dispatch['hci_calls'] and
                a4['checks']['all_returned_ok'] and not a4['first_error_rc'] and
                entered == a4['returned_ok'] and not a4['late'] and
                a4['seen'] == a4['entered_count'] == a4['returned_count'] == len(entered))
    if not complete:
        return result
    raw = bool(controller.get('configured') and controller.get('fault_remove_receipts') and
               group['phase'] == 8 and group['host_gone'] == group['removes'] == 1 and
               owners['same_member'] and owners['both_cancelled'] and
               owners['flags'] == dict(stop=True,cancel=True,invalid=False) and
               not any(owners['group_counts']) and owners['list_empty'])
    result.update(fault_remove=raw, quarantine=bool(raw and not member['host_clear'] and
                  not fangge['paths']['retired']))
    if sdk == entered and not dispatch['missed']:
        result['disposition'] = 'not_exercised'
    elif (len(sdk) >= 2 and entered == sdk[:-1] and dispatch['returned_without_a4'] == [sdk[-1]]
          and dispatch['first_psn'] == sdk[-1] and dispatch['first_flags'] == 11
          and dispatch['down_at_return'] == dispatch['missed'] == 1
          and dispatch['first_state'] == dispatch['first_pending'] == 0
          and dispatch['first_credit'] == fg['initial_credit'] > 0):
        result.update(disposition='post_down_local_cancel', local_psn=sdk[-1])
    else:
        return result
    if not (c and tail['consistent'] and c['accepted'] == len(sdk)
            and c['raw_total'] == len(entered) and c['member_events'] == c['returns'] > 0
            and all(c['checks'][k] for k in ('same_member','counts','first_event'))):
        return result
    down = tail['samples']['down']
    if tail['order'] == 'down_before_event' and tail['delta_observed']:
        settled = _late_credit_counts(late, c, tail, fg['initial_credit'])
    elif tail['order'] == 'down_after_event':
        settled = (c['checks']['clean'] and c['checks']['deltas'] and c['checks']['pending_drained']
                   and c['applied'] == len(entered) and c['paired'] == c['returns']
                   and down['flags'] & 128 and not down['pending'] and down['credit'] == fg['initial_credit'])
    else:
        settled = False
    result['a4_reconciled'] = bool(settled)
    return result


def fault_owners(read, paths, member):
    """Local post-window objects only. No Controller release or reusable-credit claim."""
    fmt = struct.Struct('<IHBxBBHH2xIIB3x')
    raw = read('owner-paths')
    if len(raw) != 2 * fmt.size:
        raise ValueError('incomplete local path pair')
    fields = 'generation connection label type set group_handle handle direction state cancelled'.split()
    owners = [dict(zip(fields, row, strict=True)) for row in fmt.iter_unpack(raw)]
    flags = {}
    for label in ('stop', 'cancel', 'invalid'):
        value, = struct.unpack('<B', read('owner-' + label))
        if value > 1:
            raise ValueError('invalid owner flag')
        flags[label] = bool(value)
    counts = struct.unpack('<HH', read('owner-groups'))
    endpoints = struct.unpack('<II', read('owner-list'))
    identity = ('generation', 'connection', 'label', 'set', 'handle')
    same = bool(paths.get('initialized') and member.get('initialized') and
                all(p['type'] == 0 and p['direction'] == i and p['group_handle'] == paths['group_handle']
                    and all(p[k] == paths[k] == member[k] for k in identity) for i, p in enumerate(owners)))
    return dict(paths=owners, group_counts=counts, list_empty=not any(endpoints), flags=flags, same_member=same,
                both_cancelled=bool(same and flags['cancel'] and
                                    all(p['cancelled'] == 1 and p['state'] == 2 for p in owners)))


def source_slots(fg, handoff, trace, clock, checks, *, image=HOST_HANDOFF_ELF, dispatch=None):
    """Infer only unambiguous pre-submit gaps on the two reviewed fault paths.

    hi3372_local_duplex (0x7005f0c4..0x7005f1a0) increments expired for
    skipped slots AND for generation at/after the next absolute slot. Only
    the latter increments generated. The normal 3s exit adds unused slots
    separately, so do not use this inference on a full-length run.
    """
    if not (fg and handoff and trace and trace['complete'] and clock and clock['consistent']
            and all(checks.get(k) for k in ('same_member', 'open_member', 'dual_path', 'start_reply',
                                             'reverse_start', 'first_tx_handoff'))
            and all(handoff['checks'].get(k) for k in ('bound', 'clean', 'entered_matches_sdk', 'all_returned_ok'))):
        return None
    exit_row = trace['samples']['duplex_exit']
    identity = trace['identity']
    if (not exit_row or clock['generation'] != fg['generation']
            or any(identity[k] != handoff[k] for k in ('generation', 'conn', 'member', 'set', 'slot'))
            or any(identity[k] != fg[k] for k in ('generation', 'conn', 'member'))
            or any(exit_row[k] != fg[k] for k in ('generation', 'member'))
            or fg['streaming'] != 3 or fg['fault'] != 1 or fg['stopped'] or fg['retired']
            or fg['no_credit'] or fg['sdk_reject'] or fg['last_sdk']):
        return None
    if image == HOST_DISPATCH_ELF:
        # Require both task paths for every accepted PSN before reasoning
        # about a missing slot. Event 9 is an independent quantity ledger.
        if (not dispatch or not dispatch['comparable'] or not checks.get('source_order')
                or any(dispatch[k] != handoff[k] for k in ('generation','conn','member','set','slot','group_handle'))
                or any(dispatch[k] != fg['tx_indices'] for k in ('host','hci','returned'))):
            return None
    elif image != HOST_HANDOFF_ELF or dispatch is not None:
        return None
    period = 10_000
    base, first, last, end = (fg[k] for k in ('source_begin','first_generated','last_generated','source_end'))
    accepted = fg['tx_indices']
    if (not 0 < base <= first <= last <= end <= exit_row['observed_us'] or end-base >= 300*period
            or not accepted or accepted != handoff['entered'] or accepted != handoff['returned_ok']
            or len(accepted) != fg['accepted'] or accepted != sorted(set(accepted))
            or (first-base)//period != accepted[0]):
        return None
    generated_late = fg['generated'] - fg['accepted']
    # With one late generation and no skips, a contiguous bitmap fixes the
    # missing index at the end. The completion timestamp alone cannot do so.
    if generated_late == 1 and fg['expired'] == 1 and accepted == list(range(len(accepted))):
        index = len(accepted)
        skipped = []
    elif generated_late == 0:
        index = accepted[-1]
        skipped = sorted(set(range(index)) - set(accepted))
        if len(skipped) != fg['expired'] or (last-base)//period != index:
            return None
    else:
        return None
    deadline = base + (index+1)*period
    if index >= 300 or (last >= deadline) != bool(generated_late):
        return None
    profile = 'TX_DISPATCH' if image == HOST_DISPATCH_ELF else 'HANDOFF'
    return dict(version=1, evidence='inferred', elf_sha256=image,
                period_us=period, skipped_before_generation=skipped, last_source_index=index,
                last_generated_us=last, slot_deadline_us=deadline, deadline_delta_us=last-deadline,
                expired_after_generation=[index] if generated_late else [],
                last_reached_submit=not generated_late,
                scope=f'Local {profile} slot inference from counters, SDK/A4 bitmaps and SysTick. '
                      'No CPU-time, preemption, credit, packet delivery or RF attribution.')



def paired_media(read, uart):
    """Replay the bound OPEN, first parent map and START. Caller checks raw image and UART identities."""
    import observe_3372 as g
    from iob_control_evidence import require
    import compare_native_parent as cp
    import compare_services as services
    import compare_source_identity as source
    import live_map
    from map_replay import native_sed_map

    link = services.forward(services.decode_services(read('services')), services.decode(read('connection')),
                            expected_address=services.FANGGE_ADDRESS_ISOLATED_309)
    station = services.reverse(uart)
    identity = source.control_identity(read('control'), read('ap-read'), g.source_record(read('source-identity')))
    group = g.native_group_record(read('native-group'))
    controller = g.native_controller_record(read('native-controller'))
    member = g.native_member_record(read('native-member'))
    paths = g.host_path_record(read('host-paths'), guarded=True)
    channel = g.native_open_record(read('native-open'))
    allocation = (group['set'],group['group'],controller['member_handle'])
    opening = cp.inspect_open(uart, link, channel, member, allocation, query_media=True)
    ingress = cp.inspect_vendor_open_ingress(uart, station, opening, expected_version='2')
    context = cp.inspect_vendor_context(uart, ingress)
    radio = cp.inspect_vendor_radio(uart, ingress, context, require_crc=True)
    hci = g.native_member_hci_record(read('native-member-hci'))
    same = all(paths[k] == member[k] for k in ('generation','connection','set','label','handle'))
    opening.update(vendor_ingress=ingress, vendor_context=context, vendor_radio=radio,
                   host_paths=dict(paths,same_member=same and allocation == (
                       paths['set'],paths['group_handle'],paths['handle'])),
                   member_hci=hci, label_before_create=cp.labels_before_create(hci))
    install = cp.inspect_vendor_install(uart, opening, guarded=True, require_raw_sed=True)
    opening['vendor_install'] = install
    # Protected at OPEN. Do not substitute this for a clean parent teardown.
    auth, = cp.ws63_events(uart,'QUERY_NATIVE_AUTH_READY')
    protected = (link['linked'] and station['link_connected'] == 1 and ingress['complete'] and
                 auth['auth_seen'] == auth['sealed'] == '1' and auth['protection'] == '3840')
    control = dict(open=opening, control_identity=identity, protected=protected,
                   controller=cp.inspect_controller(link,group,controller,bandwidth=1),
                   b2_queue=cp.inspect_b2_queue(uart,ingress,context))
    # Use the first binding only. Full retirement replay retains its stricter fault scope.
    maps = live_map.board(uart, dict(service_channel_map_binding_version=1,vendor_child_map_version=1,
                                     service_channel_first_parent_version=1,vendor_b2_map_version=1))
    require(all(maps['checks'][k] for k in ('same_installation','native_readback','first_map_binding',
                'first_parent_witness','vendor_child_map','vendor_b2_map','reservation_identity')),
            'unverified T first map')
    plan = maps['plan']
    parent, = maps['first_parent_witnesses']
    binding = live_map.transaction(control, dict(
        parent=plan['parent'],epoch=plan['child'],handle=plan['handle'],instant=plan['anchor'],
        pid=bytes.fromhex(plan['wire'])[22:25][::-1].hex(),
        edges=[dict(parent_sed=native_sed_map(bytes.fromhex(parent['new'])).hex())]))
    phy, = install['rows']['PHY_OBSERVE']
    sync = live_map.encode(int(binding['pid'],16), 0)
    require([int(phy['sync'+str(i)]) for i in range(4)] == [sync & 65535,sync >> 16,0,0] and
            plan['group'] == 80, 'T readback differs from child ID or interval')
    tx = tx_pd_startup(uart)
    require((tx['epoch'],tx['handle'],tx['samples'][0]['native']['parent']) ==
            (plan['child'],plan['handle'],plan['parent']), 'T ownership differs from the installed plan')
    cmd = methods(read('media-methods'))
    require(start_reply(cmd,paths) and start_decisions(uart,cmd,paths)['complete'],
            'no complete START')
    fg,_ = endpoint_result(read('media'),cmd,local_audio(read('local-audio')),channel,paths)
    completed = media_completions(read('media-completions'),paths,fg)
    tail = member_tail(read('media-credit-tail'),completed,member)
    handoff = decode_handoff(read('tx-handoff'),paths,fg,completed)
    dispatch = decode_dispatch(read('tx-dispatch'),handoff)
    t_rows = ws63(uart)
    report = dict(binding=binding, start=True,
                fangge=dict(endpoint=fg,member=member,group=group,paths=paths,completed=completed,tail=tail,
                            loss=loss_tail(read('media-loss-tail'),completed,tail,fg),
                            owners=fault_owners(read,paths,member),handoff=handoff,dispatch=dispatch),
                ws63=t_rows, normal_release=opening['confirmed'], rf_samples=0,
                ws63_retained={tag:cp.ws63_events(uart,tag) for tag in
                    ('CHILD_SETUP_RETIRED','SERVICE_CHANNEL_FAULT_RETIRED','PARENT_AUTH_RETIRED')},
                ws63_pools=_row(uart,'REARM_POOLS','parent tx_used rx_used credits native_rx txpd '
                                      'buffers queued inflight completed irq','PCM'),
                performance_eligible=False, business_pass=False)
    return report, control, tx, plan, sync


def group_install_points(raw,binding,lead,fg,sync):
    """Replay four G task checks. No local timestamps are compared across boards."""
    head = struct.Struct('<8I')
    point = struct.Struct('<2Q5I8H4B')
    if len(raw) != 256:
        raise ValueError('wrong GROUP_INSTALL record extent')
    if not any(raw):
        return dict(complete=False,reason='no task sample',points=[])
    tag,version,size,gen,conn,member,count,invalid = head.unpack_from(raw)
    if ((tag,version,size) != (0x31435349,1,len(raw)) or not 1 <= count <= 4 or invalid>count or
            (gen,conn,member) != (binding['g_generation'],binding['g_connection'],binding['g_handle']) or
            (gen,conn,member) != (fg['generation'],fg['conn'],fg['member']) or
            (gen,conn,member) != (lead['generation'],lead['conn'],lead['member']) or
            (conn,member,binding['external_set'],binding['member_slot']) != (1,0xa2,8,0) or
            any(raw[head.size+point.size*count:])):
        raise ValueError('unbound GROUP_INSTALL receipt')
    labels = {0:'no_observation',1:'same_installed_input',2:'ft1_relation',3:'other_relation'}
    samples=[]
    for i in range(count):
        values=point.unpack_from(raw,head.size+i*point.size)
        begin,end,accepted,first,last,parent,child,tl,tm,th,rl,rm,rh,pc,cc,h,rel,valid,reason=values
        if (valid not in (0,1) or reason>9 or valid != int(reason==0) or rel not in labels or
                bool(valid)!=bool(rel) or accepted!=(0,0,1,32)[i] or accepted>fg['accepted'] or
                th>127 or rh>127):
            raise ValueError('bad G attempt, width or validity')
        item=dict(point=i,begin_us=begin,end_us=end,accepted=accepted,
                  valid=bool(valid),reason=reason,relationship=labels[rel])
        samples.append(item)
        if not valid:
            continue
        if (not 0<begin<=end or first!=last or child!=sync or
                parent in (0,child,0xffffffff) or pc&0xf00!=0xf00 or cc&0xf00!=0xf00):
            raise ValueError('unbound G event or SED')
        item.update(duration_us=end-begin,event=first,parent_sync=parent,child_sync=child,
                    tx_base=tl|(tm<<16)|(th<<32),rx_base=rl|(rm<<16)|(rh<<32),
                    parent_control=pc,child_control=cc,header=h)
    if sum(not p['valid'] for p in samples) != invalid:
        raise ValueError('inconsistent installation failure count')
    complete=bool(count==4 and not invalid and lead['complete'] and
                  len({p['parent_sync'] for p in samples})==1 and
                  all(0 <= (q['event']-p['event'])%2**32 < 2**31 and
                      p['end_us']<=q['begin_us'] for p,q in zip(samples,samples[1:])) and
                  lead['begin']<=samples[0]['begin_us']<lead['begin']+200000<=samples[1]['begin_us'] and
                  samples[1]['end_us']<=lead['observed']<=fg['first_generated']<=samples[2]['begin_us'] and
                  samples[3]['end_us']<=fg['source_end'])
    return dict(complete=complete,invalid=invalid,points=samples,
                common_relation=samples[0]['relationship'] if complete and
                    len({p['relationship'] for p in samples})==1 else None,
                scope='Installed fields only. No proof of engine inputs, RF identity or application delivery.')


def member_remote_features(raw, binding):
    """Bound CM observations only. Neither callback authenticates the peer."""
    if not checked(raw, 64, 0x31464d43):
        return dict(complete=False, reason='no CM initialization')
    r = fields(raw, 12, 'generation conn private_status')
    r.update(fields(raw, 24, 'standard_us private_us', 'Q'))
    r.update(fields(raw, 40, 'seen unbound standard_order private_order standard_duplicates '
                             'private_duplicates company subversion', 'H'))
    cached, present, valid, g, t, bit, nonzero, overflow = raw[56:]
    standard, vendor = r['standard_order'], r['private_order']
    bound = bool(standard or vendor)
    duplicates = r['standard_duplicates'] + r['private_duplicates']
    if (max(raw[57:]) > 1 or bool(cached) != bool(nonzero) or
            (overflow and r['seen'] != 0xffff) or
            r['seen'] != r['unbound'] + bool(standard) + bool(vendor) + duplicates or
            (bound and (standard == vendor or min(standard or 65536, vendor or 65536) > r['unbound'] + 1))):
        raise ValueError('invalid CM flags or callback accounting')
    for name, order, other in (('standard', standard, vendor), ('private', vendor, standard)):
        count = r[name + '_duplicates']
        if ((not order and (count or r[name + '_us'])) or
                order + count + int(other > order) > r['seen']):
            raise ValueError('impossible CM callback order')
    if (bound and (r['generation'] != 1 or r['generation'] != binding.get('g_generation') or
                   r['conn'] > 0xffff or r['conn'] != binding.get('g_connection'))) or (
            not bound and (r['generation'] or r['conn'] != 0xffffffff)):
        raise ValueError('unbound CM observation')
    if ((not standard and present) or (not present and (r['company'] or r['subversion'] or cached or g or t))
            or (not vendor and r['private_status'] != 0xffffffff) or (valid and r['private_status'])
            or (not valid and bit)):
        raise ValueError('CM report without its source')
    # Preserve the first callback even when a later report cannot be inspected.
    # Zero cached version also occurs if the version completion is still pending.
    r.update(standard_present=bool(present), cached_version=cached or None,
             unicast_g=bool(g) if present else None, unicast_t=bool(t) if present else None,
             private_valid=bool(valid), private_3_20=bool(bit) if valid else None,
             overflow=bool(overflow), complete=bool(present and valid and cached and r['standard_us']
                 and r['private_us'] and not (duplicates or overflow or r['unbound'])),
             scope='G connection manager callbacks and cached fields only')
    return r


def member_rate(raw,binding,clock):
    """Reconstruct the selected rate with the two original tick samples. No cross-clock subtraction."""
    if len(raw)!=72:
        raise ValueError('member rate extent')
    if not any(raw):
        return dict(complete=False,selected_hz=None,reason='no arm receipt')
    magic,version,length=struct.unpack_from('<3I',raw)
    if (magic,version,length)!=(0x314b434d,1,72):
        raise ValueError('member rate version')
    r=fields(raw,12,'generation conn local_hz selected_hz reason')
    r.update(fields(raw,56,'tick check','Q'))
    a,b=(fields(raw,i,'magic hz finished') for i in (32,44))
    hz,first,last=a['hz'],r['tick'],r['check']
    reason=next((i for i,ok in enumerate((
        a['magic']==b['magic']==0xdeaddead, a['finished']==b['finished']==1,
        0<hz==b['hz'], 33185<=hz<=34161, 0<first<=last and last*1000000 < 1<<64),1)
        if not ok),0)
    same=(r['generation']==binding.get('g_generation') and r['generation']>0
          and r['conn']==binding.get('g_connection'))
    if not same or r['reason']!=reason or r['selected_hz']!=(0 if reason else hz):
        raise ValueError('unbound or contradictory member rate receipt')
    r.update(before=a,after=b,bracket_ticks=(last-first if last>=first else None),
             complete=bool(not reason and clock and clock['consistent'] and
                           clock['generation']==r['generation'] and clock['hz']==hz and
                           systick_origin(clock['armed_us'],hz)==first),
             scope='SDK publication and selected local time scale only, no oscillator or peer calibration')
    return r


def member_counter_samples(raw, group, binding, selected_hz):
    """Decode the companion to group_install_points from the same guarded boot.

    The existing install record supplies identity and the owner/event brackets.
    The companion has no independent generation tag. Keep all four raw slots,
    even on early exit, and never bridge a missing or inconsistent point.
    """
    from syncword_reference import encode
    head, counters = struct.Struct('<4I'), struct.Struct('<2I11H2B')
    stride = head.size + 2*counters.size
    if len(raw) != 4*stride:
        raise ValueError('wrong member samples extent')
    owner = dict(g_connection=1, g_local_group=0, g_handle=0xa2, external_set=8, label=0, member_slot=0)
    instant, pid = binding.get('instant'), binding.get('pid')
    mask = (1 << 30)-1
    if (any(type(binding.get(k)) is not int or binding[k] != v for k,v in owner.items()) or
            type(binding.get('g_generation')) is not int or not 0 < binding['g_generation'] < 1 << 32 or
            type(instant) is not int or not 0 <= instant <= mask or
            not isinstance(pid, str) or not re.fullmatch('[0-9a-fA-F]{6}', pid) or len(group['points']) > 4):
        raise ValueError('unbound member samples')
    sync = encode(int(pid,16), 0)
    # Frozen arm guard in peer_source_identity.c, not a general clock specification.
    selected_valid = type(selected_hz) is int and 33185 <= selected_hz <= 34161
    rx = ('clean_nonempty','bit0','bit5','other','clean')
    events = ('starts','code9','code67','removed','code8')
    names = ('scheduled','window') + rx + events + ('last_nonzero','route','insert_failed')

    def read(off):
        return dict(zip(names, counters.unpack_from(raw, off), strict=True))

    def subsets(c):
        return c['clean_nonempty'] <= c['clean'] and c['bit5'] <= c['other']

    def classify(c):
        # +152 is included in +160, and +156 in +158. Neither error
        # branch calls the ROM length getter. Zero means zero returned.
        rejected = c['bit0'] + c['other']
        return dict(clean_nonempty=c['clean_nonempty'], clean_empty=c['clean']-c['clean_nonempty'],
                    rejected=rejected, classified=c['clean']+rejected)

    def stats_issue(bound, first, last, schedule):
        if not bound:
            return 'unbound point'
        if first != last:
            return 'different member reads'
        if not schedule:
            return 'schedule mismatch'
        if not 0 < first['window'] <= mask:
            return 'missing or invalid statistics window'
        if first['route'] not in (0,1,2,3,254):
            return 'unknown route'
        # Protected ROM result is u16(raw13 - 4) for raw13 != 0.
        if (not subsets(first) or bool(first['clean_nonempty']) != bool(first['last_nonzero'])
                or first['last_nonzero'] > 0x1fff-4):
            return 'inconsistent counters or length'
        return None

    def interval(a, b, p, q):
        if not (a['bound'] and b['bound']):
            return 'unbound point'
        advance = (b['event'] - a['event']) % (1 << 32)
        if (p['end_us'] > q['begin_us'] or p['parent_sync'] != q['parent_sync'] or
                not 0 < advance*80 < 1 << 29):
            return 'crossed or ambiguous interval'
        x, y = a['last'], b['first']
        b['event_advance'] = advance
        if x['scheduled'] <= mask and y['scheduled'] <= mask:
            b['scheduled_ticks'] = (y['scheduled'] - x['scheduled']) & mask
        if not (a['schedule_match'] and b['schedule_match'] and b['scheduled_ticks'] == 80*advance):
            return 'schedule mismatch'
        if not (a['statistics_valid'] and b['statistics_valid']):
            return 'unusable statistics'
        if x['window'] != y['window']:
            return 'changed statistics window'
        if x['route'] != y['route'] or p['header'] != q['header']:
            return 'changed route or header'
        d = {k:y[k]-x[k] for k in rx + events + ('insert_failed',)}
        if (min(d.values()) < 0 or not subsets(d) or
                (not d['clean_nonempty'] and x['last_nonzero'] != y['last_nonzero'])):
            return 'counter discontinuity'
        # Single-slot diagnostic only. Starts precede guards. +426 can
        # wrap and includes the terminal failed insertion on exhaustion.
        residual = advance - sum(d[k] for k in events[1:]) - d['insert_failed']
        b['delta'] = dict(d, **classify(d), advance_residual=residual)
        return None

    points = []
    samples = group['points'] + [{} for _ in range(4-len(group['points']))]
    for i,p in enumerate(samples):
        off = i*stride
        event, magic, hz, finished = head.unpack_from(raw, off)
        first = read(off+head.size)
        last = read(off+head.size+counters.size)
        present = any(raw[off:off+stride])
        bound = (present and p.get('valid') is True and p['point'] == i and
                 p['accepted'] == (0,0,1,32)[i] and p['event'] == event and p['child_sync'] == sync)
        expected = (instant + 80*event) & mask
        schedule = first['scheduled'] == last['scheduled'] == expected if bound else None
        published = bound and magic == 0xdeaddead and finished == 1 and hz != 0
        publication = dict(magic=magic, hz=hz, finished=finished, valid=published,
                           matches_selected=hz == selected_hz if published and selected_valid else None)
        # +148 changes before the periodic clear. Neither a matching reference
        # nor two identical reads prove a single atomic Controller update.
        issue = stats_issue(bound, first, last, schedule)
        item = dict(point=i, event=event, present=present, bound=bound, publication=publication,
                    first=first, last=last, double_read_equal=first == last if present else None,
                    expected_schedule=expected if bound else None, schedule_match=schedule,
                    statistics_valid=issue is None, statistics_issue=issue, counts=classify(first) if not issue else None,
                    event_advance=None, scheduled_ticks=None, delta=None, delta_issue='no previous sample')
        if i:
            item['delta_issue'] = interval(points[-1], item, samples[i-1], p)
        points.append(item)
    # A known disagreement remains evidence even if another slot is missing.
    pubs = [p['publication'] for p in points if p['publication']['valid']]
    stable = False if len({r['hz'] for r in pubs}) > 1 else (True if len(pubs) == 4 else None)
    match = None
    if selected_valid:
        if any(not r['matches_selected'] for r in pubs):
            match = False
        elif len(pubs) == 4:
            match = True
    return dict(points=points, selected_hz=selected_hz, selected_valid=selected_valid, publication_stable=stable,
                publication_matches_selected=match,
                complete=bool(group['complete'] and match and all(p['delta'] is not None for p in points[1:])),
                scope='G member statistics only. Clean lengths use the ROM return. Error lengths, actual '
                      'event execution, physical clock frequency and Host delivery remain unknown.')


HOST_CANCEL_SEAL = '904b6ae07e95d693983b5612f782a29b10ca8872324a9083e7b9abc7ae30a58d'


GROUP_INSTALL_SEAL = 'cce0007bd3bb43c0d7c4b61040d2619468e2fdaa83f32bca9d2c2dc8a63823e2'
LINK_CHECK_SEAL = '6ce1274fe0c24f4d4de577cb7e3af76faa2cd37802dbd8c3075a73d5f876d878'
IV_LAST_SEAL = '63dfee463eb5a3f7aa4bf296451d5af985d16635979bad95e27baef710fac35e'
MEMBER_CLOCK_SEAL = 'f9d09b257eafacff36de3ef81be0995b3b992db23b87cb55a2998f2c060776b1'
TX_RETIRE_SEAL = 'da0098522491fd925e4918445540137eb4b121e47d61eb79f2f1005e3e3bfc46'


# Only the completed endpoint archive's SHA256SUMS may be pinned here.
CCM_DUAL_SEAL = '5e7d5fefa2bd414181a8e68bc6a7589e55a08abad8b993c0c04fde2c6c774990'
PARENT_IV_SEAL = 'a93c7b14fdeded214e9fd709de114a9e8087ab5ca8b9d07b21b85b4531f29f0e'
AC1_SEAL = 'cdd457042f23bf09f2f37c6611687244f36a2eadb90106c5bc120a8f11c859b1'
MEMBER_AUTH_SEAL = 'bd6a64991bf3fa9867446e208594611f87aff62c95102b1f83d2215499742575'
MEMBER_QUEUE_SEAL = '1acb421952db135a8c3d158f56513c9fac2d5745f09c442e4082a8bb059ea69e'
MEMBER_HISTORY_SEAL = '7d92c293e6f8919ca069b71c3205398ad328c52b1dc7657254235aa8208f0895'


def cancel_inputs(root, g, t, uart, read):
    """Bind both independent reset boundaries and all fixed post-run objects."""
    import observe_3372 as peer
    from observe_309 import HOST_CANCEL_TRIAL
    from iob_control_evidence import require, sha
    iv_last = root == peer.ARTIFACTS/peer.IV_LAST_TRIAL
    links = iv_last or root == peer.ARTIFACTS/peer.LINK_CHECK_TRIAL
    retire = root == peer.ARTIFACTS/peer.TX_RETIRE_TRIAL
    history = root == peer.ARTIFACTS/peer.MEMBER_HISTORY_TRIAL
    queue = root == peer.ARTIFACTS/peer.MEMBER_QUEUE_TRIAL
    dual = root == peer.ARTIFACTS/peer.CCM_DUAL_TRIAL
    parent_input = root == peer.ARTIFACTS/peer.PARENT_IV_TRIAL
    ac1 = parent_input or root == peer.ARTIFACTS/peer.AC1_TRIAL
    auth = dual or ac1 or root == peer.ARTIFACTS/peer.MEMBER_AUTH_TRIAL
    measured = auth or queue or history or retire or root == peer.ARTIFACTS/peer.MEMBER_CLOCK_TRIAL
    check = measured or links or root == peer.ARTIFACTS/peer.GROUP_INSTALL_TRIAL
    installation = (peer.ARTIFACTS/peer.MEMBER_AUTH_TRIAL if ac1 else
                    peer.ARTIFACTS/peer.MEMBER_CLOCK_TRIAL if retire else
                    peer.ARTIFACTS/peer.GROUP_INSTALL_TRIAL if links else root)
    if check:
        seal, release_id = GROUP_INSTALL_SEAL, peer.GROUP_INSTALL_RELEASE
        folder_name, flag, objects = 'hi3372-group-install-20261213/checked', 'group-install-1', 40
        if links:
            seal = IV_LAST_SEAL if iv_last else LINK_CHECK_SEAL
        if dual:
            from tx_retire_relation import edge_profile
            seal, check_plan = edge_profile(root.name)
            release_id = peer.CCM_SELECTOR_RELEASE
            folder_name, flag, objects = 'hi3372-ccm-select-20261216/checked', 'ccm-selector-1', 45
        elif auth:
            seal = PARENT_IV_SEAL if parent_input else AC1_SEAL if ac1 else MEMBER_AUTH_SEAL
            release_id = peer.MEMBER_AUTH_RELEASE
            folder_name, flag, objects = 'hi3372-member-auth-20261214/checked', 'member-auth-1', 44
        elif queue:
            seal, release_id = MEMBER_QUEUE_SEAL, peer.MEMBER_QUEUE_RELEASE
            folder_name, flag, objects = 'hi3372-member-queue-20261214/checked', 'member-queue-1', 44
        elif history:
            seal, release_id = MEMBER_HISTORY_SEAL, peer.MEMBER_HISTORY_RELEASE
            folder_name, flag, objects = 'hi3372-member-history-20261214/checked', 'member-history-1', 44
        elif measured:
            seal, release_id = (TX_RETIRE_SEAL if retire else MEMBER_CLOCK_SEAL), peer.MEMBER_CLOCK_RELEASE
            folder_name, flag, objects = 'hi3372-member-clock-20261214/checked', 'member-clock-1', 42
    else:
        require(root == peer.ARTIFACTS/HOST_CANCEL_TRIAL, 'unknown cancellation trial')
        seal, release_id = HOST_CANCEL_SEAL, peer.HOST_CANCEL_RELEASE
        folder_name, flag, objects = 'hi3372-terminal-host-cancel-20261213/shared', 'host-cancel-1', 39
    require(sha((root/'SHA256SUMS').read_bytes()) == seal, 'unsealed paired trial')
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'], cwd=root, check=True)
    out = root/'observed-3372'
    plan = (root/'plan.json').read_bytes()
    boot = (out/'normal-restart.log').read_bytes()
    gates = json.loads((out/'tcl-preflight.json').read_bytes())
    armed = int((out/'armed').read_text())
    marker = json.loads((root/'observe/announce-request.json').read_bytes())
    peer.accept_marker(marker,armed,g['marker_seen_ns'])
    auxiliary = root/'passive-transition'
    if dual:
        check_plan(json.loads(plan))
        require(not auxiliary.is_symlink() and (not auxiliary.exists() or auxiliary.is_dir()),
                'invalid auxiliary location')
    require((dual or not auxiliary.exists())
            and (root/'flash309').exists() == (links or retire or queue or ac1 or dual) and not (out/'live-map-go').exists()
            and json.loads((root/'observe-exits.json').read_bytes()) == dict(ws63=0,fangge=0)
            and gates['window']==root.name and gates['stage']=='before-init'
            and gates['signed']==release_id.signed and gates['flags']==flag
            and gates['plan_sha256']==sha(plan) and gates['armed_ns']==armed
            and g['serial']==peer.PROBE and g['marker']==marker and marker['serial']==t['serial']=='23121309'
            and g['boot_exit']==g['snapshot_exit']==0 and g['vendor_install_boot_sha256']==sha(boot)
            and boot.splitlines().count(b'PEER_STAGE_OK=boot')==1
            and boot.count(('serial='+peer.PROBE).encode())==1
            and t['reset_boundary']['offset'] <= marker['uart_offset']
            and uart.startswith(marker['text'].encode(),marker['uart_offset'])
            and g['marker_seen_ns'] <= g['pmu_launch_ns'] < g['record_capture_ns'],
            'unbound ordinary Host cancellation boot or UART')
    proof = installation/'flash3372'
    release = peer.service_install(proof,peer.ARTIFACTS/folder_name/'application.elf')
    start = installation/'hi3372-boot-records'
    receipt = json.loads((start/'result.json').read_bytes())
    require(release == release_id and
            peer.normal_boot(installation/'first-boot',proof,release)==receipt['boot_rx'] and
            receipt['signed']==release_id.signed, 'missing cold installation or boot')
    if dual:
        peer._ccm_idle(start, proof, release.layout, receipt)
    else:
        peer._handoff_witnesses(start,proof,receipt,release.layout,objects)
        peer.check_idle_records(start,release.layout)
    peer._handoff_witnesses(out,proof,g,release.layout,objects)
    active = uart[t['reset_boundary']['offset']:]
    report, control, tx, radio_plan, sync = paired_media(read, active)
    extra = {}
    if check:
        endpoint = report['fangge']['endpoint']
        require(control['protected'], 'unverified parent protection')
        extra['group_install'] = group_install_points(read('install-check'),report['binding'],
                                                       rx_lead(read('rx-lead'),endpoint),endpoint,sync)
        if links or measured:
            from iob_control_evidence import link_setup_observation
            extra['link_setup'] = link_setup_observation(active,report['binding'],radio_plan,sync,
                                                        extra['group_install'],parent_input=parent_input)
    return dict(**extra,window=root.name,manifest=seal,controller=control['controller'],
                binding=report['binding'],start=report['start'],
                terminal_loss=terminal_loss(report['fangge'],control['controller']),
                normal_release=report['normal_release'], ws63_retained=report['ws63_retained'],
                ws63_pools=report['ws63_pools'], tx_selection=tx, diagnostic_only=True, performance_eligible=False)


def review(trial, *, source_tail_elf=None, source_slots_elf=None, explain_tx_selection=False):
    from observe_309 import AC1_TRIAL, MEMBER_AUTH_TRIAL, PARENT_IV_TRIAL, CCM_DUAL_TRIAL
    protected = (AC1_TRIAL, MEMBER_AUTH_TRIAL, PARENT_IV_TRIAL, CCM_DUAL_TRIAL)
    if Path(trial).name in protected:
        from tx_retire_relation import edge_profile
        edge_profile(Path(trial).name)
    root = Path(trial).resolve()
    if root.name in protected and root != Path(trial).absolute():
        raise ValueError('redirected member auth archive')
    if root.name == CCM_DUAL_TRIAL:
        from tx_retire_relation import BASE, read_window
        if root != BASE/CCM_DUAL_TRIAL:
            raise ValueError('different CCM_DUAL location')
        read_window(root.name, {}, seal=CCM_DUAL_SEAL)
    plan = json.loads((root/'plan.json').read_text())
    signed = plan['signed']
    for name, elf in (('source tail', source_tail_elf), ('source slots', source_slots_elf)):
        if elf is None:
            continue
        allowed = {HOST_HANDOFF_SIGNED: HOST_HANDOFF_ELF}
        if name == 'source slots':
            allowed[HOST_DISPATCH_SIGNED] = HOST_DISPATCH_ELF
        if (signed not in allowed or plan.get('elf') != allowed[signed] or
                hashlib.sha256(elf.read_bytes()).hexdigest() != allowed[signed]):
            raise ValueError(f'{name} requires the matching audited image and ELF')
    if signed not in MEDIA_PROFILES:
        raise ValueError('unknown media image')
    release = MEDIA_PROFILES[signed][0]
    # Require every observation in the signed layout, regardless of which files survived.
    layout = dict(records_for(release.layout))
    check_install_pair(signed,(plan.get('ws63_signed'),plan.get('ws63_package')),plan)
    d = root/'observed-3372'
    g = json.loads((d/'result.json').read_text())
    t = json.loads((root/'observe/result.json').read_text())
    uart = (root/'observe/23121309.uart.bin').read_bytes()
    meta = verified_announcer(root)
    check_refresh_receipt(root,g)
    if (g['hi3372_signed_sha256'] != signed or meta!=g['paired_ws63'] or
        any(t.get(k)!=v for k,v in meta.items()) or t['serial']!='23121309' or
        g.get('snapshot_exit')!=0 or t.get('query_media') is not True or
        t.get('nominal_source_ms')!=3000 or t.get('window_seconds')!=30 or
        not (0 <= t['reset_boundary']['offset'] < len(uart)) or
        meta['image']!=plan['ws63_signed'] or meta['package_sha256']!=plan['ws63_package'] or
        t['uart_sha256']!=hashlib.sha256(uart).hexdigest() or t['boot_count']!=1 or
        any(g.get(k)!=v for k,v in read_objects(d,release.layout).items())):
        raise ValueError('crossed image, window or record hash')
    def read(name):
        return (d/(name+'.bin')).read_bytes()
    cmd = methods(read('media-methods'))
    rev = request(read('media-control'))
    opening = native_open_record(read('native-open'))
    paths = host_path_record(read('host-paths'),guarded=True)
    ws = ws63(uart[t['reset_boundary']['offset']:])
    ap = local_audio(read('local-audio'))
    fg, supplemental = endpoint_result(read('media'), cmd, ap, opening, paths)
    # v1 replays keep their historical gates. In v2 totals cannot prove
    # that a later request in the one-slot control record was the START.
    attributable = not (fg and 'before_start' in fg) or (
        unique_start_slot(rev) and reverse_after_issue(cmd, rev))
    checks = dict(open_member=bool(opening.get('opened') and opening.get('member_up') and
                                  not opening.get('invalid') and not opening.get('pending')),
                  dual_path=bool(paths.get('ready') and not paths.get('conflicts')),
                  start_reply=start_reply(cmd,paths),
                  reverse_start=bool(attributable and rev and rev['request']=='030102' and rev['posted_ok']==1 and
                                     rev['actions']==1 and not rev['failed'] and not rev['expired']),
                  same_member=bool(attributable and fg and rev and cmd and fg['member']==paths.get('handle') and
                      fg['conn']==cmd['conn']==rev['conn']==rev['request_conn']==paths.get('connection')==
                      opening.get('connection')==ap.get('conn') and
                      fg['generation']==cmd['generation']==rev['generation']==rev['request_generation']==paths.get('generation')==
                      opening.get('generation')==ap.get('generation') and fg['generation']>0 and
                      (ap.get('set'),ap.get('slot'),ap.get('member'),ap.get('method'))==
                      (paths.get('set'),paths.get('label'),fg['member'],rev['method']) and
                      ap.get('associated')==3 and not ap.get('failed') and rev['token'] and
                      rev['last_id']==rev['request_id']),
                  source=bool(cmd and cmd['ran'] and fg and fg['streaming']==3 and fg['generated']==fg['accepted']==300
                              and fg['balanced'] and fg['source_elapsed_us'] and fg['source_elapsed_us']>=3000000
                              and not (fg['no_credit'] or fg['sdk_reject'] or fg['expired'])),
                  callbacks=bool(fg and fg['balanced'] and fg['icb']['delivered']==fg['valid']==300 and
                                 not any(fg[k] for k in ('invalid','repeat','full','late','cancelled'))),
                  consumption=complete_sink(fg),
                  stop=bool(cmd and cmd['stopped'] and cmd['remote_stop'] and cmd['closed'] and
                            cmd['stop']==dict(rc=0,responses=1,value='040201000200')),
                  retired=bool(fg and fg['retired'] and ap.get('retired') and paths.get('confirmed')
                               and paths.get('retired') and opening.get('released') and
                               opening.get('member_retired') and not fg['fault']),
                  credit_snapshot=bool(fg and all(fg['available'][k] for k in
                                       ('initial_credit','stop_credit','final_credit')) and
                                       fg['initial_credit']==fg['stop_credit']==fg['final_credit']>0))
    requires_completions = signed in HOST_FLOW_IMAGES
    peer = follower_checks(ws,require_rxpd=requires_completions)
    extra = {}
    if requires_completions or signed in (HOST_ICB_SIGNED,HOST_DOWN_SIGNED):
        trace = boundary(read('media-boundary'),ap,fg) if fg and any(read('media-boundary')) else None
        tx = first_tx_icb(read('first-tx-icb'),paths)
        checks['exit_samples'] = bool(trace and trace['complete'])
        checks['first_tx_handoff'] = bool(trace and tx_handoff(tx,trace['identity'],fg))
        peer['rx_boundary'] = ws.get('boundary_accounted') is True
        peer['rx_length'] = ws.get('length_accounted') is True
        ledger = icb_accounting(trace,fg,icb(read('first-icb')))
        checks['icb_evidence'] = ledger['consistent']
        extra = dict(boundary=trace,first_tx_icb=tx,icb_accounting=ledger,
                     ws63_first_unproven=next((k for k,v in peer.items() if not v),None))
    if requires_completions:
        credits = media_completions(read('media-completions'),paths,fg)
        checks['member_credit'] = bool(credits and credits['balanced'])
        extra['media_completions'] = credits
        if 'tx-handoff' in layout:
            handoff = decode_handoff(read('tx-handoff'), paths, fg, credits)
            extra['tx_handoff'] = handoff
            checks['tx_handoff'] = bool(handoff and handoff['complete'])
        if signed in HOST_TAIL_IMAGES:
            # Supplemental evidence only. The original live credit verdict stands.
            extra['credit_tail'] = member_tail(read('media-credit-tail'), credits,
                                               native_member_record(read('native-member')))
        if 'tx-dispatch' in layout:
            dispatch = decode_dispatch(read('tx-dispatch'), handoff)
            extra['tx_dispatch'] = dispatch
            checks['dispatch_observed'] = bool(dispatch and dispatch['comparable'] and not any(
                dispatch[key] for key in ('sdk_before_host', 'host_before_hci', 'hci_without_return',
                                           'returned_without_a4')))
        if 'rx-lead' in layout:
            extra['rx_lead'] = rx_lead(read('rx-lead'), fg)
            checks['source_order'] = bool(checks['same_member'] and checks['start_reply'] and
                                          checks['reverse_start'] and extra['rx_lead']['complete'])
            extra['loss_tail'] = loss_tail(read('media-loss-tail'), credits, extra['credit_tail'], fg)
    if signed == HOST_CANCEL_SIGNED or 'install-check' in layout:
        extra.update(cancel_inputs(root,g,t,uart,read))
        if 'install-check' in layout:
            checks['installation_observed'] = extra['group_install']['complete']
            if 'link_setup' in extra:
                checks['paired_observation'] = extra['link_setup']['t_matches_at_samples']
    if signed in HOST_OWNER_IMAGES:
        extra['fault_owners'] = fault_owners(read, paths, native_member_record(read('native-member')))
    if plan.get('query_start_version')==1:
        timing=start_decisions(uart[t['reset_boundary']['offset']:],cmd,paths)
        extra['start_decisions']=timing
        peer['start_decisions']=timing['complete']
    if signed in HOST_FIXED_IMAGES:
        clock = media_clock(read('media-clock'),rev,trace)
        checks['media_clock'] = bool(clock and clock['consistent'])
        extra['media_clock'] = clock
        if 'member-rate' in layout:
            rate=member_rate(read('member-rate'),extra['binding'],clock)
            counters=member_counter_samples(read('member-samples'),extra['group_install'],
                                            extra['binding'],rate['selected_hz'])
            extra.update(member_rate=rate,member_counters=counters)
            checks['member_rate_observed']=rate['complete']
            checks['member_counters_observed']=counters['complete']
        if 'member-history' in layout:
            import auth_choice
            cm = member_remote_features(read('member-remote-features'),extra['binding'])
            prefix, suffix = auth_choice.split_history(read('member-history'), plan.get('member_auth_version', 0))
            history, queue = member_queue(prefix, extra['binding'], extra['group_install'],
                                          extra['rx_lead'], fg, extra['first_tx_icb'], extra['tx_handoff'],
                                          extra['tx_dispatch'], version=plan.get('member_queue_version', 0))
            if queue is not None:
                extra['member_queue'] = queue
            if suffix is not None:
                auth = auth_choice.member_auth(suffix, decode_services(read('services')), extra['binding'],
                        extra['group_install'], extra['member_counters'], queue, extra['first_tx_icb'])
                extra['member_auth'] = auth
                if root.name == PARENT_IV_TRIAL:
                    checks['same_parent_input_at_samples'] = extra['link_setup']['observed_same_relation']
                if root.name in (AC1_TRIAL, PARENT_IV_TRIAL, CCM_DUAL_TRIAL):
                    offset = t['reset_boundary']['offset']
                    if b'QUERY_SUITE_' in uart[:offset]:
                        raise ValueError('suite record before reset boundary')
                    selected = auth_choice.require_ac1_selected(uart[offset:])
                    extra['suite_t'] = selected
                    checks['suite_both_ac1'] = auth['indication'] == auth_choice.choice(1, 0)
                    checks['suite_binding'] = (
                        selected['generation'] == extra['link_setup']['record']['generation'] and
                        selected['acb'] == extra['link_setup']['record']['acb'] == extra['binding']['t_acb'])
                checks['parent_indication_observed'] = auth['indication'] is not None
                checks['first_queue_observed'] = auth['first_accepted_queue'] is not None
            extra.update(member_remote_features=cm, member_history=history)
            checks['cm_observed'] = cm['complete']
            checks['member_intervals_observed'] = history['interval_coverage']
    if root.name == CCM_DUAL_TRIAL:
        # This verdict consumes no IQ. Keep RF success and selector
        # interpretation separate even when they share the same run.
        extra.update(diagnostic_only=True, performance_eligible=False, rf_assessed=False)
    if source_tail_elf is not None:
        extra['source_tail'] = source_tail(fg, extra['tx_handoff'], extra['boundary'], extra['media_clock'])
    if source_slots_elf is not None:
        extra['source_slots'] = source_slots(fg, extra['tx_handoff'], extra['boundary'], extra['media_clock'], checks,
                                             image=plan['elf'], dispatch=extra.get('tx_dispatch'))
    if explain_tx_selection:
        if plan.get('vendor_tx_pd_version') != 1:
            raise ValueError('no bound TX_PD experiment')
        extra['tx_selection'] = tx_pd_startup(uart[t['reset_boundary']['offset']:])
        peer['tx_selection'] = extra['tx_selection']['selected']
    if 'vendor_rxpd_window_version' in plan or b'RX_EDGE' in uart:
        from rx_edge import replay_window
        offset = t['reset_boundary']['offset']
        if b'RX_EDGE' in uart[:offset]:
            raise ValueError('RX edge outside selected boot')
        mapped = replay_window(uart[offset:], plan)
        ident, tx = mapped['identity'], extra.get('tx_selection')
        if not tx or (ident['parent'], ident['child'], ident['handle']) != (
                tx['scope']['parent'], tx['epoch'], tx['handle']):
            raise ValueError('RX edge and TX binding differ')
        extra['rx_edge'] = mapped['rx_edge']
    if plan.get('live_map_version') == 1:
        extra.update(diagnostic_only=True, performance_eligible=False)
    if signed == HOST_DOWN_SIGNED or plan.get('sed_map_trace_version') == 3:
        descriptor = read_trace(d, g)
        observations = relate(descriptor, tx, read('first-tx-icb')[77:85],
                              uart[t['reset_boundary']['offset']:])
        extra.update(diagnostic_only=True, performance_eligible=False, txpd=descriptor,
                     txpd_comparison=observations)
        if plan.get('sed_map_trace_version') == 3:
            from compare_native_parent import review as control_review
            extra['map_binding'] = bind_map(control_review(root), checks, descriptor, observations)
    return dict(**extra,**supplemental,scope='independent local clocks and endpoint checks, also require separate control and retirement replay',
                fangge_checks=checks, ws63_checks=peer,
                first_unproven=next((k for k,v in checks.items() if not v),None),
                local_ap=ap,methods=cmd,reverse=rev,icb=icb(read('first-icb')),fangge=fg,ws63=ws,
                observation_seconds=t['elapsed_seconds'],rf_samples=0)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('trial',type=Path)
    p.add_argument('--boundary-only',action='store_true',help='decode local records without a trial verdict')
    p.add_argument('--first-tx',action='store_true',help='require first matching Host handoff in the local snapshot')
    p.add_argument('--explain-dispatch',action='store_true',
                   help='read the local two-FSM TX receipt with --boundary-only, no paired verdict')
    p.add_argument('--explain-source-tail', type=Path, metavar='ELF',
                   help='audit the frozen HANDOFF local ramp exit without changing the media verdict')
    p.add_argument('--explain-source-slots', type=Path, metavar='ELF',
                   help='infer local skips and late generation on the pinned HANDOFF or TX_DISPATCH image')
    p.add_argument('--explain-tx-selection', action='store_true', help='replay the four bound 309 TX_PD samples')
    args=p.parse_args()
    if args.explain_dispatch and not args.boundary_only:
        p.error('TX dispatch is a local diagnostic. Supply --boundary-only and the local records')
    if args.explain_tx_selection and (args.boundary_only or args.first_tx):
        p.error('TX selection requires the complete paired trial')
    if args.boundary_only or args.first_tx:
        if args.explain_source_slots is not None:
            p.error('source slots require a complete paired trial')
        if args.explain_source_tail is not None:
            p.error('source tail requires a complete paired trial')
        d=args.trial
        fg=media((d/'media.bin').read_bytes())
        result=boundary((d/'media-boundary.bin').read_bytes(),local_audio((d/'local-audio.bin').read_bytes()),fg)
        result['first_tx_icb']=None
        if (d/'first-tx-icb.bin').exists():
            paths=host_path_record((d/'host-paths.bin').read_bytes(),guarded=True)
            tx=first_tx_icb((d/'first-tx-icb.bin').read_bytes(),paths)
            result['first_tx_icb']=tx
        result['local_handoff']=tx_handoff(result['first_tx_icb'],result['identity'],fg)
        if args.explain_dispatch:
            def read(name):
                return (d/(name+'.bin')).read_bytes()
            paths=host_path_record(read('host-paths'),guarded=True)
            credits=media_completions(read('media-completions'),paths,fg)
            handoff=decode_handoff(read('tx-handoff'),paths,fg,credits)
            record=d/'tx-dispatch.bin'
            dispatch,availability=None,'missing'
            if record.is_file():
                dispatch=decode_dispatch(record.read_bytes(),handoff)
                availability='uninitialized'
                if dispatch is not None:
                    availability='comparable' if dispatch['comparable'] else 'inconclusive'
            result.update(diagnostic_only=True,tx_handoff=handoff,tx_dispatch=dispatch,
                          dispatch_observation=availability)
            result['local_dispatch_complete']=bool(dispatch and dispatch['comparable'] and
                handoff['complete'] and dispatch['returned']==handoff['entered'])
        print(json.dumps(result,indent=2))
        raise SystemExit(int(not result['complete'] or (args.first_tx and not result['local_handoff'])
                             or (args.explain_dispatch and not result['local_dispatch_complete'])))
    result=review(args.trial, source_tail_elf=args.explain_source_tail, source_slots_elf=args.explain_source_slots,
                  explain_tx_selection=args.explain_tx_selection)
    print(json.dumps(result,indent=2))
    # Independent control and peer callback/retirement evidence still required.
    raise SystemExit(int(result.get('diagnostic_only', False) or
                         result['first_unproven'] is not None or not all(result['ws63_checks'].values())))
