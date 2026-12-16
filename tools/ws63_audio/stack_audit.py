#!/usr/bin/env python3
"""Bounded static evidence, NOT a whole-program stack/heap safety proof."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2]
READELF = ROOT / 'src/tools/bin/compiler/riscv/cc_riscv32_musl_105/cc_riscv32_musl/bin/riscv32-linux-musl-readelf'
OPEN = ['ws63_audio_control_poll', 'audio_service_session_channel_poll',
        'ws63_service_channel_poll', 'work', 'ws63_native_channel_open',
        'ws63_native_iob_translate', 'audio_iob_plan_build',
        'audio_iob_wire_encode', 'transfer']


def sections(text):
    result = []
    for line in text.splitlines():
        m = re.match(r'\s*\[\s*(\d+)\]\s+(\S+)\s+\S+\s+([0-9a-f]+)\s+[0-9a-f]+\s+([0-9a-f]+)\s+\S+\s+(\S+)', line)
        if m:
            idx, name, address, size, flags = m.groups()
            result.append(dict(index=idx, name=name, address=int(address, 16), size=int(size, 16), flags=flags))
    return result


def functions(symbols, sect):
    executable = {s['index'] for s in sect if 'AX' in s['flags']}
    result = []
    for line in symbols.splitlines():
        p = line.split()
        if len(p) >= 8 and p[3] == 'FUNC' and p[6] in executable and int(p[2]):
            result.append(dict(address=int(p[1], 16), size=int(p[2]), name=p[7]))
    return sorted(result, key=lambda f: (f['address'], f['name']))


def instructions(assembly):
    result = []
    for line in assembly.splitlines():
        # Require an objdump instruction column, not symbol headings or data.
        m = re.match(r'^\s*([0-9a-f]+):\s+((?:[0-9a-f]{4,8}\s+)+)\s*([a-z][a-z0-9.]*)\s*(.*)$', line)
        if m:
            address, _, op, args = m.groups()
            result.append((int(address, 16), op, args.split(' #')[0].strip()))
    return sorted(result)


def adjustment(op, args):
    if op in ('push', 'pop', 'popret'):
        m = re.search(r',(-?\d+)\s*$', args)
        if m:
            return -int(m[1])  # Positive = bytes reserved below incoming SP.
    if op in ('addi', 'add'):
        m = re.fullmatch(r'sp,sp,(-?(?:0x[0-9a-f]+|\d+))', args)
        if m:
            return -int(m[1], 0)
    return None


def stack_flow(body, start):
    """Constant-SP intraprocedural flow; unresolved paths remain explicit."""
    by_address = {i[0]: i for i in body}
    following = {a[0]: b[0] for a, b in zip(body, body[1:])}
    pending = [(start, 0)]
    depths, problems = {}, []
    while pending:
        address, depth = pending.pop()
        if address not in by_address:
            problems.append(f'no instruction at {address:x}')
            continue
        seen = depths.setdefault(address, set())
        if depth in seen:
            continue
        if len(seen) >= 16 or not 0 <= depth <= 65536:
            problems.append(f'nonconstant/unbalanced SP at {address:x}')
            continue
        seen.add(depth)
        _, op, args = by_address[address]
        change = adjustment(op, args)
        if change is not None:
            depth += change
        elif args.startswith('sp,') and op not in ('sw', 'sd', 'sb', 'sh'):
            problems.append(f'unmodeled SP write at {address:x}')
            continue
        if op in ('ret', 'popret', 'jr'):
            continue
        target = re.search(r'(?:^|,)([0-9a-f]+)\s+<', args)
        if op in ('j', 'j16', 'tail'):
            if target and int(target[1], 16) in by_address:
                pending.append((int(target[1], 16), depth))
            continue
        if op.startswith('b') and target:
            if int(target[1], 16) in by_address:
                pending.append((int(target[1], 16), depth))
        # Calls resume at the following instruction. Internal outlined calls
        # are separately listed, not assumed to contribute a new entry frame.
        if address in following:
            pending.append((following[address], depth))
    return depths, sorted(set(problems))


def analyze_function(f, insns, known):
    body = [i for i in insns if f['address'] <= i[0] < f['address'] + f['size']]
    reserve = 0
    entry_depth = 0
    entry = True
    adjustments, calls, unknown = [], [], []
    for address, op, args in body:
        delta = adjustment(op, args)
        if delta is not None:
            adjustments.append(dict(address=address, instruction=f'{op} {args}', delta=delta, entry=entry))
            if entry:
                # A straight-line leaf may restore SP before its first branch
                # or return. That release cannot erase the actual entry-frame
                # reservation. Call-edge depths below remain path-specific.
                entry_depth += delta
                reserve = max(reserve,entry_depth)
        elif re.match(r'(?:sp,)', args) and op not in ('sw', 'sd', 'sb', 'sh'):
            unknown.append(dict(address=address, reason='unmodeled SP write', instruction=f'{op} {args}'))
        direct = op in ('jal', 'jal16', 'j', 'j16', 'call', 'tail')
        target = re.search(r'(?:^|,)([0-9a-f]+)\s+<([^>]+)>', args) if direct else None
        if target:
            dest = int(target[1], 16)
            # Compiler local outlined thunks are NOT a new independent frame.
            kind = ('local_thunk' if f['address'] <= dest < f['address'] + f['size'] else
                    'direct_call' if op in ('jal', 'jal16', 'call') else 'tail_or_outlined_jump')
            calls.append(dict(address=address, target=dest, symbol=target[2], kind=kind,
                              boundary='ELF function' if dest in known else 'ROM/absolute/unresolved'))
        elif op in ('jalr', 'jr') and args not in ('ra', 'zero,0(ra)'):
            unknown.append(dict(address=address, reason='indirect call/jump', instruction=f'{op} {args}'))
        if direct or op.startswith('b') or op in ('jalr', 'jr', 'ret', 'popret'):
            entry = False
    depths, problems = stack_flow(body, f['address'])
    for edge in calls:
        edge['caller_reserved_at_edge'] = sorted(depths.get(edge['address'], []))
    return dict(**f, entry_reserved=reserve, adjustments=adjustments, edges=calls, flow_problems=problems,
                unknown=unknown, later_reservations=[a for a in adjustments if not a['entry'] and a['delta'] > 0])


def path_evidence(rows, names):
    selected = []
    for name in names:
        matches = [r for r in rows if r['name'] == name]
        if len(matches) != 1:
            return dict(names=names, error=f'ambiguous/missing ELF FUNC: {name}', matches=len(matches))
        selected.append(matches[0])
    edges = []
    retained = []
    for a, b in zip(selected, selected[1:]):
        actual = [e for e in a['edges'] if e['target'] == b['address']]
        edges.append(dict(caller=a['name'], callee=b['name'], evidence=actual))
        values = [n for e in actual for n in e.get('caller_reserved_at_edge', [])]
        retained.append(max(values) if actual and all(e.get('caller_reserved_at_edge') for e in actual) else None)
    return dict(functions=[{k: r[k] for k in ('name', 'address', 'entry_reserved')} for r in selected],
                edges=edges, all_edges_present=all(e['evidence'] for e in edges),
                entry_sum=sum(r['entry_reserved'] for r in selected),
                retained_at_next_edge=retained,
                selected_path_reservation=(sum(retained)+selected[-1]['entry_reserved'] if all(n is not None for n in retained) else None),
                note='Selected entry reservation sum only; tail calls, thunks, indirect dispatch, ROM and context need separate review. Not a peak bound.')


def memory_rows(map_text, source, sect):
    names = {p.name + '.obj' for p in source.rglob('*.c') if 'tests' not in p.relative_to(source).parts}
    rows = []
    pending = None
    for line in map_text.splitlines():
        m = re.match(r'^ (\.[^\s]+)\s*(.*)$', line)
        if m:
            pending = m[1]
            rest = m[2]
        else:
            rest = line.strip()
        m = re.fullmatch(r'0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+(.+\.a\(([^)]+)\))', rest)
        if not m or not pending:
            continue
        address, size = int(m[1], 16), int(m[2], 16)
        if m[4] not in names or not size:
            continue
        container = [s for s in sect if 'A' in s['flags'] and s['address'] <= address and address + size <= s['address'] + s['size']]
        if len(container) != 1:
            continue  # Discarded/nonallocated sections are not SRAM.
        s = container[0]
        rows.append(dict(section=pending, address=address, size=size, object=m[4], archive=m[3],
                         output_section=s['name'], flags=s['flags'], sram=0xa00000 <= address < 0xb00000))
    return rows


def compiler_comparison(reports, rows):
    result = []
    for path, content in reports.items():
        for line in content.splitlines():
            fields = line.split('\t')
            if len(fields) != 3 or not fields[1].isdigit():
                result.append(dict(report=path, line=line, status='unparsed'))
                continue
            name = fields[0].rsplit(':', 1)[-1]
            candidates = [r for r in rows if r['name'] == name]
            status = ('not linked/renamed' if not candidates else 'ambiguous symbol' if len(candidates) != 1 else
                      'dynamic/unknown' if fields[2] != 'static' else
                      'entry matches' if int(fields[1]) == candidates[0]['entry_reserved'] else
                      'entry differs; inspect later adjustments/shrink wrapping')
            result.append(dict(report=path, location=fields[0], name=name, compiler_bytes=int(fields[1]),
                               qualifier=fields[2], status=status,
                               elf_entries=[dict(address=r['address'], entry=r['entry_reserved']) for r in candidates]))
    return result


def due_service_paths(rows):
    """Follow the actual common worker clone; keep sequential phases apart."""
    available={r['name'] for r in rows};result={}
    for label,root in (('held_rx','audio_pcm_endpoint_service_due'),
        ('after_source','audio_pcm_endpoint_service_after_source'),
        ('control_phase','audio_pcm_endpoint_service_control')):
        entry=[r for r in rows if r['name']==root]
        if not entry:continue
        targets={e['target'] for e in entry[0]['edges']}
        helpers=[r for r in rows if r['name'].startswith('endpoint_due_pass') and r['address'] in targets]
        if len(entry)!=1 or len(helpers)>1:
            result[label+'_common_worker']=dict(error='ambiguous actual due worker');continue
        prefix=(['ws63_audio_control_poll'] if label=='control_phase' else [])+[root]+([helpers[0]['name']] if helpers else [])
        urgent=prefix+['audio_service_session_channel_poll_due','ws63_service_channel_poll_due','due_owned']
        candidates={label+'_due_delivery':urgent+['audio_periodic_poll_timed'],
            label+'_parent_guard':urgent+['ws63_native_llcp_parent_alive'],
            label+'_security_guard':urgent+['ws63_native_iob_secure'],
            label+'_terminal_guard':urgent+['ws63_native_iob_terminal'],
            label+'_native_control_frontier':urgent+['ws63_native_channel_poll_control'],
            label+'_public_poll_frontier':prefix+['audio_ws63_host_poll','audio_poll']}
        for observer in ('due_guard_begin','due_guard_stamp'):
            if observer in available:candidates[label+'_'+observer]=urgent+[observer]
        if label=='after_source':candidates.update(
            after_source_rearm=[root,'arm_stream_deadline','ws63_native_deadline_at'],
            after_source_cancel=[root,'ws63_native_deadline_cancel'])
        for name,path in candidates.items():
            if all(n in available for n in path):result[name]=path_evidence(rows,path)
    if 'channel_due_checkpoint' in available:
        for observer in ('due_guard_begin','due_guard_stamp'):
            if observer in available:
                result['channel_checkpoint_'+observer]=path_evidence(rows,
                    ['ws63_service_channel_poll','work','channel_due_checkpoint','due_owned',observer])
        prefix=['ws63_service_channel_poll','work','channel_due_checkpoint']
        for name,tail in {
            'delivery':['due_owned','audio_periodic_poll_timed'],
            'control':['due_owned','ws63_native_channel_poll_control'],
            'terminal':['due_owned','ws63_native_iob_terminal'],
            'security':['due_owned','ws63_native_iob_secure'],
            'callback_stop_fence':['receive_admission'],
        }.items():result['channel_checkpoint_'+name]=path_evidence(rows,prefix+tail)
    return result


def resource_paths(rows):
    """TX, RX calculation and RX report are separate sequential frontiers.

    Three RX pool calls reuse the same frame; never add three invocations to
    one stack peak. Retained depth at compiler outlines may still be unknown.
    """
    available={r['name'] for r in rows}
    candidates={
        'business_credit_lease_frontier':['ws63_radio_candidate_query','audio_iob_tx_lease_measure','audio_iob_resource_measure'],
        'business_rx_lease_frontier':['ws63_radio_candidate_query','audio_iob_rx_lease_measure','audio_iob_resource_measure'],
        'business_rx_lease_report':['radio_review_report','radio_rx_lease_report','radio_rx_pool_report']}
    return {n:path_evidence(rows,path) for n,path in candidates.items() if all(v in available for v in path)}


def acceptance_paths(rows):
    """Follow actual ELF call addresses, including compiler-qualified clones."""
    roots=[r for r in rows if r['name'] in ('ws63_native_tx_submit_origin','ws63_native_tx_submit_window')]
    def targets(caller,prefix):
        addresses={e['target'] for e in caller['edges']}
        return [r for r in rows if r['name'].startswith(prefix) and r['address'] in addresses]
    native=targets(roots[0],'ws63_tx_submit_owned') if len(roots)==1 else []
    publication=targets(native[0],'ws63_tx_publish_queued') if len(native)==1 else []
    if len(roots)!=1 or len(native)!=1 or len(publication)!=1:
        return dict(error='missing/ambiguous actual native acceptance call chain',
            roots=[r['name'] for r in roots],native=[r['name'] for r in native],publication=[r['name'] for r in publication])
    chain=[roots[0]['name'],native[0]['name'],publication[0]['name']]
    channel=['ws63_service_channel_submit_origin']
    if roots[0]['name']=='ws63_native_tx_submit_window':channel+=['ws63_service_timing_submit']
    paths={'native_publication':chain,'channel_submission':channel+chain}
    copy=targets(native[0],'ws63_tx_copy_payload')
    if len(copy)==1:
        paths['native_copy']=chain[:-1]+[copy[0]['name']]
        paths['channel_copy']=channel+paths['native_copy']
    result={name:path_evidence(rows,path) for name,path in paths.items()}
    if len(copy)>1:result['copy_error']='ambiguous actual owned-copy call target'
    return result


def clock_path(rows,path):
    """Follow the optional actual wrappers; absent edges stay unknown."""
    names={r['name'] for r in rows}
    if not names.intersection(('ws63_native_llcp_task_clock_observed','ws63_native_clock_latch_observed')):return path
    if 'resolve_receive' in path and 'ws63_service_timing_project_rx' in names:
        # The RX-only owner adds no retry or provider. Follow its real helper,
        # not the legacy wrapper (still present for ordinary callers).
        expanded=[]
        for name in path:
            if name=='ws63_service_timing_project':expanded+=['ws63_service_timing_project_rx','project_rx_owned']
            elif name=='ws63_native_llcp_task_clock':
                expanded+=['ws63_native_llcp_task_clock_rx_budgeted','task_clock_owned'] if 'ws63_native_llcp_task_clock_rx_budgeted' in names else ['ws63_native_llcp_task_clock_observed']
            elif name=='ws63_native_clock_latch':expanded.append('ws63_native_clock_latch_observed')
            else:expanded.append(name)
        path=expanded
    result=[]
    for i,name in enumerate(path):
        previous=path[i-1] if i else None
        if name=='ws63_native_llcp_task_clock':
            if previous=='ws63_service_timing_submit' and 'ws63_native_llcp_task_clock_budgeted' in names:
                result.append('ws63_native_llcp_task_clock_budgeted')
            else:
                if previous!='ws63_service_timing_submit':result.append(name)
                result.append('ws63_native_llcp_task_clock_observed')
            if 'task_clock_owned' in names:result.append('task_clock_owned')
        elif name=='ws63_native_clock_latch':
            if previous!='ws63_native_llcp_task_clock':result.append(name)
            result.append('ws63_native_clock_latch_observed')
        else:result.append(name)
    return result


def radio_anchor_path(rows,path):
    """Follow actual direct calls to the explicit anchor API; retain wrappers.

    New function presence alone cannot replace a historical call edge. If an
    old zero-origin wrapper actually calls the new body, include both frames.
    Missing/indirect edges remain unknown in path_evidence.
    """
    lookup={r['name']:r for r in rows};result=[]
    aliases={n:n+suffix for n,suffix in (
        ('audio_iob_collect_at','_origin'),('audio_iob_collect_select','_origin'),
        ('audio_iob_collect_next_receive','_origin'),('audio_iob_periodic_identify','_at'))}
    update_owner={'ws63_service_timing_submit':'ws63_service_update_submit',
                  'ws63_service_timing_submit_periodic':'ws63_service_update_submit_periodic'}
    def calls(c,t):return any(e['symbol']==t for e in lookup.get(c,{}).get('edges',[]))
    for name in path:
        owner=update_owner.get(name)
        if owner and result and not calls(result[-1],name) and \
           calls(result[-1],owner) and calls(owner,name):
            result.append(owner)
        if name=='audio_radio_task_project':
            target='audio_radio_task_project3' if result and calls(result[-1],'audio_radio_task_project3') else name
            result.append(target)
            if calls(target,'task_project'):result.append('task_project')
            continue
        if name=='audio_radio_unproject' and result and calls(result[-1],'event_time_locked') and \
           calls('event_time_locked',name):
            result.append('event_time_locked')
        if name=='audio_iob_collect_at_origin':
            worker='audio_iob_collect_project_origin'
            if result and calls(result[-1],worker):
                result.append(worker)
                continue
            if calls(name,worker):
                result.extend((name,worker))
                continue
        if name=='audio_iob_periodic_measure' and result and \
           result[-1]=='audio_iob_collect_project_origin' and \
           calls(result[-1],'audio_iob_periodic_admit_single_wire'):
            result.append('audio_iob_periodic_admit_single_wire')
            continue
        new=aliases.get(name)
        if new and result and calls(result[-1],new):result.append(new)
        elif new and calls(name,new):result.extend((name,new))
        else:result.append(name)
    return result


def service_timing_paths(rows,source_budget=False,clock_provider=False,*,body_periodic=False,ready_project=False,rx_only=False):
    """Each sequential clock/collection/publication frontier stays separate."""
    paths={
        'tx_collection_arithmetic':['ws63_service_channel_submit_origin','ws63_service_timing_submit',
            'audio_iob_collect_select','audio_iob_collect_at','audio_iob_periodic_measure'],
        'tx_collection_projection':['ws63_service_channel_submit_origin','ws63_service_timing_submit',
            'audio_iob_collect_select','audio_iob_collect_at','audio_radio_task_project','audio_radio_unproject'],
        'tx_collection_capture':['ws63_service_channel_submit_origin','ws63_service_timing_submit',
            'ws63_native_llcp_task_clock','ws63_native_clock_latch'],
        'source_origin_projection':['ws63_service_timing_origin','audio_iob_collect_at',
            'audio_radio_task_project','audio_radio_unproject'],
        'rx_timed_capture':['rx','receive_identity','ws63_service_timing_project',
            'ws63_native_llcp_task_clock','ws63_native_clock_latch'],
        'rx_timed_projection':['rx','receive_identity','ws63_service_timing_project',
            'audio_radio_task_project','audio_radio_unproject']}
    if any(r['name']=='ws63_native_llcp_task_clock_budgeted' for r in rows):
        paths['tx_clock_continuation']=['ws63_service_channel_submit_origin','ws63_service_timing_submit',
            'ws63_native_llcp_task_clock_budgeted','task_clock_owned','ws63_native_clock_continue']
    if source_budget:paths.update(
        source_phase_cost=['ws63_service_timing_origin','plan_source_phase','audio_iob_source_phase_measure'],
        source_phase_projection=['ws63_service_timing_origin','plan_source_phase','audio_iob_collect_next_receive',
            'audio_radio_task_project','audio_radio_unproject'],
        source_phase_periodic=['ws63_service_timing_origin','plan_source_phase','audio_iob_collect_next_receive',
            'audio_iob_periodic_measure'])
    if any(r['name']=='ws63_service_update_submit' for r in rows):
        # Distinct simultaneous frames for the accepted OLD/NEW cutover path;
        # do not add it to the ordinary selection path as sequential work.
        paths['tx_cutover_projection']=['ws63_service_channel_submit_origin','ws63_service_update_submit',
            'ws63_service_timing_submit_cutover','ws63_service_timing_submit','audio_iob_collect_select_cutover',
            'audio_iob_collect_at_cutover','audio_iob_collect_at','audio_radio_task_project','audio_radio_unproject']
    if clock_provider:
        paths['tx_collection_capture']=['ws63_service_channel_submit_origin','ws63_service_timing_submit',
            'controller_observe','ws63_native_llcp_controller_clock']
        paths['rx_timed_capture']=['rx','receive_identity','ws63_service_timing_project',
            'controller_observe','ws63_native_llcp_controller_clock']
    if body_periodic:
        # Follow the actual complete-SDU receipt/borrow owner, not the retained
        # legacy submit_window branch. Publication is an indirect callback;
        # report its two sides separately, never invent a connecting edge.
        prefix=['ws63_service_channel_submit_origin','body_submit','ws63_service_timing_submit_periodic','ws63_service_timing_submit']
        paths['tx_collection_arithmetic']=prefix+['audio_iob_collect_assign_received_origin','audio_iob_collect_at_origin','audio_iob_periodic_measure']
        paths['tx_collection_projection']=prefix+['audio_iob_collect_assign_received_origin','audio_iob_collect_at_origin','audio_radio_task_project','audio_radio_unproject']
        if any(r['name']=='collect_at_cutover' for r in rows):
            paths['tx_body_cutover_projection']=[prefix[0],prefix[1],'ws63_service_update_submit_periodic',
                'ws63_service_timing_submit_periodic_cutover',*prefix[2:],
                'audio_iob_collect_assign_received_cutover','collect_at_cutover',
                'audio_iob_collect_project_origin','audio_radio_task_project','audio_radio_unproject']
        paths['tx_collection_capture']=prefix+['ws63_native_llcp_task_clock','ws63_native_clock_latch']
        paths['source_origin_projection']=['ws63_service_timing_origin','audio_iob_collect_at_origin','audio_radio_task_project','audio_radio_unproject']
        paths['tx_borrow_dispatch']=prefix+['publish_periodic']
        prepared=any(r['name']=='ws63_service_tx_submit_periodic_view' for r in rows)
        publisher='ws63_service_tx_submit_periodic_view' if prepared else 'ws63_service_tx_submit_periodic'
        paths['tx_borrow_publisher']=['publish_body_sdu',publisher,'submit_periodic','ws63_native_tx_submit_input_window']
        if any(r['name']=='ws63_service_tx_submit_periodic_prepared' for r in rows):
            paths['tx_borrow_prepare']=['ws63_service_timing_submit_periodic','ws63_service_tx_prepare_periodic_view']
            paths['tx_borrow_publisher']=['publish_body_sdu','ws63_service_tx_submit_periodic_prepared',
                'submit_plan','ws63_native_tx_submit_input_window']
        if source_budget:
            paths['source_phase_projection']=['ws63_service_timing_origin','plan_source_phase','audio_iob_collect_next_receive_origin','audio_radio_task_project','audio_radio_unproject']
            paths['source_phase_periodic']=['ws63_service_timing_origin','plan_source_phase','audio_iob_collect_next_receive_origin','audio_iob_periodic_measure']
    if ready_project:
        # The resolver is an indirect synchronous callback with the prepare
        # frames still held. Keep its two sides separate, exactly as TX above;
        # do not silently replace them with a fictitious direct call edge.
        prefix=['rx','audio_periodic_push_identified_resolved','push_identified','push_framed']
        paths['rx_ready_copy']=prefix+['append']
        paths['rx_ready_clock']=prefix+['observe']
        paths['rx_timed_capture']=['resolve_receive','ws63_service_timing_project',
            'ws63_native_llcp_task_clock','ws63_native_clock_latch']
        paths['rx_timed_projection']=['resolve_receive','ws63_service_timing_project',
            'audio_radio_task_project','audio_radio_unproject']
    if ready_project and any(r['name']=='ws63_native_llcp_task_clock_rx_budgeted' for r in rows):
        paths['rx_timed_continuation']=['resolve_receive','ws63_service_timing_project_rx','project_rx_owned',
            'ws63_native_llcp_task_clock_rx_budgeted','task_clock_owned','ws63_native_clock_continue']
    if rx_only:
        retained=any(r['name']=='ws63_native_llcp_rx_controller_clock' for r in rows)
        capture=['ws63_native_llcp_rx_controller_clock','controller_clock_read'] if retained else ['ws63_native_llcp_controller_clock']
        paths['rx_timed_capture']=['resolve_receive','ws63_service_timing_project_rx','project_rx_owned',*capture,'audio_radio_unproject']
        if retained:
            paths['rx_retained_continuity']=paths['rx_timed_capture'][:-1]+['retained_pair_consistent']
    return {name:path_evidence(rows,clock_path(rows,radio_anchor_path(rows,path))) for name,path in paths.items()}


def relay_source_paths(rows):
    producer=[r for r in rows if r['name']=='audio_pcm_endpoint_produce']
    owned=len(producer)==1 and any(e['symbol']=='audio_pcm_source_poll_observed' for e in producer[0]['edges'])
    owned_entry=next((r for r in rows if r['name']=='audio_pcm_source_poll_observed'),None) if owned else None
    split=owned_entry and any(e['symbol']=='source_poll_owned' for e in owned_entry['edges'])
    owner_chain=['audio_pcm_source_poll_observed']+(['source_poll_owned'] if split else []) if owned else []
    owner=next((r for r in rows if owner_chain and r['name']==owner_chain[-1]),None)
    entry='audio_submit_source_before' if owned and owner and any(e['symbol']=='audio_submit_source_before' for e in owner['edges']) else 'audio_submit_before'
    copy_tail=[entry]
    constructor=next((r for r in rows if r['name']==entry),None)
    if constructor:
        common={e['symbol'] for e in constructor['edges'] if re.fullmatch(r'submit(?:\.(?:isra|constprop|part)\.\d+)*',e['symbol'])}
        if len(common)==1:copy_tail.extend(common)
    relay_chain=['audio_pcm_endpoint_produce']+owner_chain
    paths={'public_copy':relay_chain+copy_tail,
        'borrow_query':['audio_pcm_endpoint_produce','ws63_native_work_producer_owned'],
        'wake_query':['audio_pcm_endpoint_produce','ws63_native_work_producer_reasons'],
        'register':['audio_task','ws63_native_work_set_producer']}
    if owned:
        generator=(['source_generate'] if owner and any(e['symbol']=='source_generate' for e in owner['edges']) else [])
        paths.update(generate=relay_chain+generator+['audio_pcm_generate_frame'],
            publish_config=['source_alignment_poll','audio_pcm_source_start'],
            close=['source_run_closed','audio_pcm_source_stop'],
            private_guard=['source_owner_admit','ws63_native_work_producer_owned'])
        if any(r['name']=='audio_pcm_source_read_window' for r in rows):
            paths['source_window']=['audio_pcm_endpoint_produce','audio_pcm_source_read_window']
        if any(r['name']=='source_owner_account' for r in rows):
            paths.update(Host_accounting=['owner_context','source_owner_account'],
                close_accounting=['source_run_closed','source_owner_account'])
    if any(r['name']=='audio_pcm_endpoint_claim_prepared' for r in rows):
        shared=['claim_prepared'] if any(r['name']=='claim_prepared' for r in rows) else []
        claim=['ws63_audio_control_poll','audio_pcm_endpoint_claim_prepared']+shared+['audio_pcm_source_claim_prepared']
        claim_copy=claim+['source_poll_owned','audio_submit_source_before']+copy_tail[1:]
        paths['Host_claim_copy']=claim_copy
        paths['Host_claim_admission']=['source_owner_admit','ws63_native_work_host_source_allowed']
        early='pcm_prepared_source_entry'
        if any(r['name']==early for r in rows):
            paths['Host_entry_claim_copy']=claim_copy[:1]+[early]+claim_copy[1:]
            paths['Host_entry_flush']=[claim[0],early,'pcm_priority_pass','audio_ws63_host_flush_submissions']
        if any(r['name']=='pcm_source_after_auth' for r in rows):
            auth=[claim[0],'pcm_source_after_auth','audio_pcm_endpoint_claim_after_auth']
            paths['Host_auth_claim_copy']=auth+['claim_prepared']+claim_copy[len(claim)-1:]
            paths['Host_auth_note']=auth+['ws63_native_work_auth_note']
            paths['Host_auth_flush']=auth[:2]+['pcm_priority_pass','audio_ws63_host_flush_submissions']
    return {name:path_evidence(rows,path) for name,path in paths.items()}


def audit(build, out):
    out.mkdir(parents=True, exist_ok=False)
    elf = build / 'ws63-audio.elf'
    sym = subprocess.check_output([str(READELF), '-sW', str(elf)], text=True)
    sec = subprocess.check_output([str(READELF), '-SW', str(elf)], text=True)
    (out / 'elf-symbols.txt').write_text(sym)
    (out / 'elf-sections.txt').write_text(sec)
    sect = sections(sec)
    funcs = functions(sym, sect)
    insns = instructions((build / 'linked.asm').read_text())
    # Index once; avoid quadratic whole-image scans for every function.
    import bisect
    addresses = [i[0] for i in insns]
    known = {f['address'] for f in funcs}
    rows = [analyze_function(f, insns[bisect.bisect_left(addresses, f['address']):
                                     bisect.bisect_left(addresses, f['address'] + f['size'])], known) for f in funcs]
    mem = memory_rows((build / 'ws63-audio.map').read_text(), build / 'source', sect)
    sram = [r for r in mem if r['sram']]
    by_object = {}
    for r in sram:
        by_object[r['object']] = by_object.get(r['object'], 0) + r['size']
    split = any(r['name']=='work_open' for r in rows)
    prefix = OPEN[:4] + (['work_open'] if split else [])
    secure = json.loads((build/'manifest.json').read_text()).get('pcm_secure_experiment',False)
    owned = any(r['name']=='ws63_native_iob_translate_owned' for r in rows)
    # Follow the selected entry and explicit ownership wrappers. path_evidence
    # still requires every real call edge; presence alone cannot prove a path.
    translate = ([] if secure else ['ws63_native_iob_translate']) + (['ws63_native_iob_translate_owned'] if owned else [])
    tail = translate + OPEN[6:]
    open_names = prefix + ['ws63_native_channel_open_secure' if secure else 'ws63_native_channel_open']
    if any(r['name']=='open_owned' for r in rows):open_names+=['open_owned']
    open_names += tail
    construction = prefix+['ws63_native_channel_poll']
    # Follow the actual shared lifecycle body when the compiler retains it.
    # Otherwise it is inlined into poll; do not add a fictitious stack frame.
    native_poll=next((r for r in rows if r['name']=='ws63_native_channel_poll'),None)
    shared=[r['name'] for r in rows if r['name'].startswith('ws63_native_channel_work') and native_poll and
        any(e['target']==r['address'] for e in native_poll['edges'])]
    if len(shared)==1:construction+=shared
    if any(r['name']=='ws63_native_iob_start_into' for r in rows):
        construction+=['ws63_native_iob_start_into','ws63_native_iob_translate_owned']+OPEN[6:]
    else:
        if not secure:construction+=['ws63_native_iob_start_negotiated']
        construction += (['ws63_native_iob_start_owned','ws63_native_iob_translate_owned']+OPEN[6:] if owned else
                         ['ws63_native_iob_translate']+OPEN[6:])
    reports = {str(p.relative_to(build)):p.read_text() for p in sorted(build.rglob('*.su'))}
    # Budget arithmetic and the complete PHY oracle are separate branches
    # from wire encoding. Do not add all sequential callees to one peak, or
    # assume an outlined/indirect oracle edge has a known retained frame.
    budget_paths = {}
    available = {r['name'] for r in rows}
    if 'ws63_service_channel_poll_due' in available:
        budget_paths.update(due_service_paths(rows))
    if 'audio_iob_slots_measure' in available:
        plan_prefix = open_names[:open_names.index('audio_iob_plan_build')+1]
        radio_oracle=['audio_ws63_radio_airtime'] if 'audio_ws63_radio_airtime' in available else []
        candidates = {'negotiated_slots':plan_prefix+['audio_iob_slots_measure'],
            'parent_window':open_names[:open_names.index('ws63_native_iob_translate_owned' if owned else 'ws63_native_iob_translate')+1]+['audio_iob_parent_measure'],
            'profile_slots':prefix+['send_proposal','audio_ws63_pcm_proposal','profile_budget','audio_iob_slots_measure'],
            'profile_configuration_slots':prefix+['send_proposal','audio_ws63_pcm_proposal',
                'audio_ws63_pcm_pair','audio_ws63_pcm_configuration','profile_budget','audio_iob_slots_measure'],
            'profile_phy_frontier':prefix+['send_proposal','audio_ws63_pcm_proposal',
                'audio_ws63_pcm_pair','audio_ws63_pcm_configuration','profile_budget']+
                radio_oracle+['audio_iob_psk2_airtime','audio_iob_psk2_measure']}
        if radio_oracle:
            candidates['profile_gfsk_frontier']=prefix+['send_proposal','audio_ws63_pcm_proposal',
                'audio_ws63_pcm_pair','audio_ws63_pcm_configuration','profile_budget']+radio_oracle+['audio_iob_gfsk_airtime']
            candidates['native_radio_resolution']=open_names[:open_names.index(
                'ws63_native_iob_translate_owned' if owned else 'ws63_native_iob_translate')+1]+['audio_ws63_radio_resolve']
        for name, path in candidates.items():
            if all(n in available for n in path):budget_paths[name]=path_evidence(rows,path)
    if 'review_business' in available:
        review_prefix=prefix+['review_business']
        candidates={
            'business_live_capacity':review_prefix+['ws63_native_tx_capacity_get'],
            'business_review':review_prefix+['ws63_radio_planner_review','audio_radio_review','evaluate'],
            'business_query_frontier':['ws63_radio_candidate_query','audio_iob_business_measure'],
            'business_service_frontier':['ws63_radio_candidate_query','audio_iob_business_measure','audio_iob_service_measure'],
            'business_lease_report':['radio_review_report','radio_lease_report'],
            'business_report':['radio_review_report','radio_review_wire','audio_iob_wire_encode','transfer']}
        for name,path in candidates.items():
            if all(n in available for n in path):budget_paths[name]=path_evidence(rows,path)
        budget_paths.update(resource_paths(rows))
        # evaluate's function pointer dispatch is intentionally a separate
        # frontier. Do not invent a direct edge or a complete peak proof.
    if 'ws63_kernel_context_read' in available:
        budget_paths['isolated_kernel_irq_capture']=path_evidence(rows,['expired','ws63_kernel_context_read'])
    if 'ws63_schedule_switched' in available:
        for name,path in {
            'schedule_kernel_indirect_frontier':['OsSchedResched','OsTaskSwitchCheck'],
            'schedule_hook_identity_frontier':['ws63_schedule_switched','ws63_kernel_task_read'],
            'schedule_r1_freeze':['receive_failures','ws63_schedule_trace_freeze'],
            'schedule_registration':['ws63_native_work_configure','ws63_schedule_trace_begin','LOS_TaskSwitchHookReg'],
            'schedule_quiet_report':['r1_failure_report','schedule_report','ws63_schedule_trace_frozen']}.items():
            budget_paths[name]=path_evidence(rows,path)
    report = dict(scope='Static artifact audit; no device access, no hardware pass and no complete stack/RAM bound',
                  build=str(build), hashes={name: hashlib.sha256((build / name).read_bytes()).hexdigest()
                       for name in ('ws63-audio.elf', 'ws63-audio.map', 'linked.asm', 'manifest.json')},
                  open_path=path_evidence(rows, open_names),
                  construction_path=path_evidence(rows, construction),
                  proposal_path=path_evidence(rows, prefix+(['send_proposal'] if split else [])+tail),
                  budget_paths=budget_paths,
                  dispatcher_frames=[r for r in rows if r['name'] in ('schedule_loop', 'execute')],
                  functions=rows, memory=dict(sram_input_bytes=sum(r['size'] for r in sram),
                      writable_sram_input_bytes=sum(r['size'] for r in sram if 'W' in r['flags']),
                      code_or_readonly_non_sram_bytes=sum(r['size'] for r in mem if not r['sram']),
                      by_object=by_object, input_sections=mem),
                  compiler_stack_reports=reports, compiler_comparison=compiler_comparison(reports, rows),
                  exclusions=['entry frames are not complete peak; later stack writes/reservations are explicitly listed',
                              'unknown function pointers, ROM/absolute calls, native dispatch and interrupt/context saves',
                              'SRAM inputs exclude padding, vendor objects, heap/task stacks and Controller EM',
                              'source basename ownership is restricted to retained component source; inspect object rows for collisions',
                              'ELF FUNC boundaries exclude OBJECT symbols/data headings; intra-function compiler thunks stay local'])
    if 'audio_ws63_host_collect_retired' in available:
        claim='audio_backend_poll_tx_completions' in available and 'audio_pcm_endpoint_claim_prepared' in available
        base=['audio_pcm_endpoint_claim_prepared' if claim else 'pcm_endpoint_poll_owned']
        if claim and 'claim_prepared' in available:base+=['claim_prepared']
        base+=['audio_ws63_host_collect_retired']
        native=['audio_service_session_pcm_collect_tx','ws63_service_channel_collect_tx',
                'tx_completions','ws63_native_tx_take']
        # Native collection and public callback dispatch happen sequentially.
        # Keep each frontier separate; an outlined endpoint jump may leave its
        # retained SP unknown, and callbacks/ROM are not a bounded whole path.
        frontiers={
            'source_native_collection':base+native,
            'owner_native_collection':base[-1:]+native,
        }
        if claim:
            frontiers['source_session_refresh']=base+['audio_session_backend_poll']
            frontiers['source_public_retirement']=base+['audio_backend_poll_tx_completions']
            if 'pcm_source_after_auth' in available:
                path=['ws63_audio_control_poll','pcm_source_after_auth','audio_pcm_endpoint_claim_after_auth',
                      'claim_prepared','audio_ws63_host_collect_retired']
                frontiers['auth_native_collection']=path+native
                frontiers['auth_session_refresh']=path+['audio_session_backend_poll']
                frontiers['auth_public_retirement']=path+['audio_backend_poll_tx_completions']
        else:
            frontiers['source_public_poll']=base+['audio_ws63_host_poll','audio_poll']
        report['source_credit_paths']={name:path_evidence(rows,path) for name,path in frontiers.items()}
    if 'ws63_native_llcp_task_clock' in available:
        base=['ws63_audio_control_poll','sample_clock_reference','ws63_native_llcp_task_clock']
        report['radio_task_clock_paths']={name:path_evidence(rows,clock_path(rows,path)) for name,path in {
            'coarse_capture':base+['ws63_native_clock_latch'],
            'reference_projection':base+['audio_radio_unproject'],
            'publication_latch_frontier':['native_start_admit','ws63_native_clock_latch'],
        }.items()}
    provider_rows=[r for r in rows if r['name'] in ('ws63_service_timing_submit','ws63_service_timing_project')]
    clock_provider=len(provider_rows)==2 and all(
        any(e['symbol']=='controller_observe' for e in r['edges']) and
        not any(e['symbol'].startswith('ws63_native_llcp_task_clock') for e in r['edges']) for r in provider_rows)
    if 'receive_identity' in available:
        # Both arithmetic and clock conversion execute below the same RX
        # callback, but sequentially. Unknown native/indirect dispatch remains
        # excluded; do not add these branches to form a fictitious peak.
        timing=['ws63_service_timing_project'] if 'ws63_service_timing_project' in available else []
        report['rx_identity_paths']={name:path_evidence(rows,clock_path(rows,radio_anchor_path(rows,path))) for name,path in {
            'periodic_identity':['rx','receive_identity','audio_iob_periodic_identify','audio_iob_periodic_measure'],
            'radio_projection':['rx','receive_identity','ws63_native_llcp_event_time','audio_radio_unproject'],
            'deferred_report':['radio_report_if_quiet','rx_identity_report'],
            'rx_task_capture':['rx','receive_identity']+timing+(['controller_observe','ws63_native_llcp_controller_clock'] if clock_provider else ['ws63_native_llcp_task_clock','ws63_native_clock_latch']),
            'rx_target_conversion':['rx','receive_identity']+timing+['audio_radio_task_project','audio_radio_unproject'],
        }.items()}
    if available.intersection(('ws63_service_timing_project','ws63_service_timing_project_rx')):
        ready=json.loads((build/'manifest.json').read_text()).get('pcm_ready_project_version',0)==1
        report['service_timing_paths']=service_timing_paths(rows,'plan_source_phase' in available,clock_provider,
            body_periodic=json.loads((build/'manifest.json').read_text()).get('pcm_body_periodic_version',0)==1,ready_project=ready,rx_only=json.loads((build/'manifest.json').read_text()).get('pcm_rx_controller_clock_version',0)==1)
        if ready:report['rx_ready_projection_boundary']=dict(
            indirect_callback='push_framed -> resolve_receive; prepare frames remain held',
            whole_peak_bound_proven=False,
            note='Report actual prepare and resolver chains separately; do not sum unrelated sequential branches or omit held prepare/Host/kernel/context/ROM frames.')
    if 'ws63_native_llcp_controller_clock' in available:
        report['controller_clock_paths']={name:path_evidence(rows,path) for name,path in {
            'tx_observation':['ws63_service_channel_submit_origin','ws63_service_timing_submit',
                'controller_observe','ws63_native_llcp_controller_clock'],
            'rx_observation':['rx','receive_identity','ws63_service_timing_project',
                'controller_observe','ws63_native_llcp_controller_clock'],
            'native_isr_copy':['gle_isr','__wrap_dts_gle_read_cur_clock','ws63_native_llcp_clock_observed'],
            'native_isr_original_rom':['gle_isr','__wrap_dts_gle_read_cur_clock','dts_gle_read_cur_clock'],
        }.items()}
        report['controller_clock_scope']=('TX/RX native clock provider; ' if clock_provider else 'diagnostic copies only; ')+ 'Host and ISR are separate stacks; ROM/IRQ/context and all other callees remain outside selected frontiers'
    if 'audio_backend_poll_rx' in available:
        report['rx_task_dispatch_paths']={name:path_evidence(rows,path) for name,path in {
            'session_gate':['session_rx_task_dispatch','audio_session_backend_poll'],
            'formal_rx':['session_rx_task_dispatch','audio_backend_poll_rx','rx_poll'],
        }.items()}
        report['rx_task_dispatch_scope']='Sequential session gate and RX worker frontiers, not their sum. Duplicate received symbols/outer native callback, indirect app, ROM/IRQ/context and whole stack remain outside these frontiers.'
    if 'source_host_enter' in available:
        # The callback, entry clock, return clock and quiet report are
        # sequential; never add their stacks into a fictitious peak. Native
        # dispatch/ROM/context-save costs remain outside these frontiers.
        report['source_job_paths']={name:path_evidence(rows,path) for name,path in {
            'host_entry_clock':['execute','source_host_enter','trace_clock'],
            'host_return_clock':['execute','source_host_leave','trace_clock'],
            'endpoint_attempt':['pcm_endpoint_poll_owned','ws63_native_work_source_mark'],
            'endpoint_scope':['event','ws63_native_work_source_scope'],
            'quiet_owner_read':['source_job_report','ws63_native_work_source_read'],
        }.items()}
    if 'audio_pcm_endpoint_produce' in available:
        report['source_job_paths']['endpoint_attempt']=path_evidence(rows,
            ['audio_pcm_endpoint_poll_priority','ws63_native_work_source_external'])
        report['relay_producer_paths']=relay_source_paths(rows)
        report['relay_task_frames']=[r for r in rows if r['name'] in ('audio_task','audio_pcm_endpoint_produce','ws63_native_work_kick')]
        report['relay_stack_scope']='Relay creation stack4096B; Host stack8192B. Relay producer and Host claim run on separate stacks. The producer callback and the source copy admission guard use indirect calls. Guard, sequential enqueue and later Host flush are separate frontiers; ISR/ROM/context and runtime watermarks remain outside this static bound.'
    if 'receive_failures' in available:
        report['r1_failure_paths']={name:path_evidence(rows,path) for name,path in {
            'dispatch_core':['work','audio_periodic_poll_timed'],
            'late_push_core':(['rx','audio_periodic_push_projected','push_timed'] if
                'audio_periodic_push_projected' in available else ['rx','audio_periodic_push_timed']),
            'task_capture_clock':['work','receive_failures','ws63_native_work_snapshot','trace_clock'],
            'task_capture_timer':['work','receive_failures','ws63_native_deadline_snapshot'],
            'rx_capture_clock':['rx','receive_failures','ws63_native_work_snapshot','trace_clock'],
            'cold_report':['service_timing_report','r1_failure_report'],
        }.items()}
    if 'ws63_native_work_relay_read' in available:
        # IRQ sampling, EventRead sampling, task snapshots and cold logging
        # are separate frontiers, never simultaneously resident branches.
        report['relay_budget_paths']={name:path_evidence(rows,path) for name,path in {
            'irq_priority':['expired','LOS_TaskPriGet'],
            'relay_wait_clock':['ws63_native_work_wait','relay_clock'],
            'task_priority':['work','receive_failures','ws63_native_work_snapshot','LOS_TaskPriGet'],
            'rx_priority':['rx','receive_failures','ws63_native_work_snapshot','LOS_TaskPriGet'],
            'cold_priority':['r1_failure_report','ws63_native_work_relay_read','LOS_TaskPriGet'],
        }.items()}
    if 'audio_pcm_endpoint_service_due' in available:
        due_paths={
            'normal_channel':['ws63_audio_control_poll','audio_pcm_endpoint_service_due','audio_service_session_channel_poll','ws63_service_channel_poll','work','audio_periodic_poll_timed'],
            'normal_public':['ws63_audio_control_poll','audio_pcm_endpoint_service_due','audio_ws63_host_poll','audio_poll'],
        }
        service=[r for r in rows if r['name']=='audio_pcm_endpoint_service_due']
        if len(service)==1 and any(e['symbol']=='arm_stream_deadline' for e in service[0]['edges']):
            due_paths['absolute_rearm']=['ws63_audio_control_poll','audio_pcm_endpoint_service_due','arm_stream_deadline','ws63_native_deadline_at']
        else:
            due_paths['regular_endpoint_rearm']=['ws63_audio_control_poll','audio_pcm_endpoint_poll','pcm_endpoint_poll_owned','arm_stream_deadline','ws63_native_deadline_at']
        report['due_service_paths']={name:path_evidence(rows,path) for name,path in due_paths.items()}
    if 'audio_pcm_endpoint_rearm_after_flush' in available:
        report['post_flush_wake_paths']={name:path_evidence(rows,path) for name,path in {
            'priority_absolute_arm':['ws63_audio_control_poll']+(['pcm_prepared_source_entry'] if 'pcm_prepared_source_entry' in available else [])+['pcm_priority_pass',
                'audio_pcm_endpoint_rearm_after_flush','arm_stream_deadline','ws63_native_deadline_at'],
            'tail_absolute_arm':['ws63_audio_control_poll','audio_pcm_endpoint_rearm_after_flush',
                'arm_stream_deadline','ws63_native_deadline_at'],
            'metadata_before_or_after':['audio_pcm_endpoint_rearm_after_flush','ws63_native_deadline_snapshot'],
        }.items()}
    if 'ws63_native_work_notify_receive' in available:
        names=['receive_descriptor','ws63_native_work_notify_receive','notify','signal_locked','LOS_EventWrite']
        chosen=[r for r in rows if r['name']==names[0]];problem=None
        if len(chosen)!=1:problem='ambiguous/missing notification root'
        else:
            for name in names[1:]:
                targets={e['target'] for e in chosen[-1]['edges'] if e['symbol']==name}
                matches=[r for r in rows if r['name']==name and r['address'] in targets]
                if len(matches)!=1:problem='ambiguous/missing actual notification callee: '+name;break
                chosen.append(matches[0])
        report['rx_notification_path']=dict(error=problem) if problem else path_evidence(chosen,names)
    if any(r['name'].startswith('ws63_tx_submit_owned') for r in rows):
        report['native_acceptance_paths']=acceptance_paths(rows)
    (out / 'audit.json').write_text(json.dumps(report, indent=2) + '\n')
    shutil.copy2(__file__, out / 'stack_audit.py')
    print(json.dumps(dict(open_path=report['open_path'], sram_input_bytes=report['memory']['sram_input_bytes']), indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('build', type=Path)
    p.add_argument('output', type=Path, help='new directory under artifacts/')
    a = p.parse_args()
    if not a.output.resolve().is_relative_to(ROOT / 'artifacts'):
        p.error('output must be under artifacts/')
    audit(a.build, a.output)


if __name__ == '__main__':
    main()
