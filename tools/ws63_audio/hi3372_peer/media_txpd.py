"""Read one bmic constructor return. No queue, air or peer-delivery verdict."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from sed_channels import as_hex, projections, snapshot as channel_snapshot


TRACE = 'media-txpd-boot-trace'
SED_TRACE = 'sed-txpd-boot-trace'
EM = 0x59810000
# Fixed signed image only, verified by inspect_bmic_tx_pool. The low table
# boundary is retained for SED / TXPD; it does not bound the data pool.
POOL, COUNT, STRIDE, NODE = 0x19a68, 8, 1492, 0x11120
V2 = dict(item_psn=2, item_sdu=2, pool=5, dli=4)
V3 = dict(parent_words=10, child_words=10)
REGISTERS = 'ra child sed pd reg_len node aux item gle'.split()
WIDTHS = dict(ids=6, count=2, phase=4, event=4, sed_base=4, sed_crc=3, pd_base=4,
              pd_raw=28, node_idx=2, aux_len=2, aux_offset=2, item_len=2, item_offset=1,
              gle_data=4, h=1, pcm_prefix=8)


def read_trace(directory, snapshot):
    stage = SED_TRACE if snapshot.get('sed_map_trace_version') == 3 else TRACE
    data = (directory / (stage + '.log')).read_bytes()
    if (snapshot.get('diagnostic_only') is not True or snapshot.get('media_txpd_trace') is not True
            or 'vendor_install_boot_sha256' in snapshot or
            snapshot.get('media_txpd_trace_sha256') != hashlib.sha256(data).hexdigest()):
        raise ValueError('unbound or mixed TXPD trace')
    stamp = stage == SED_TRACE and snapshot.get('rx_stamp_version') == 1
    return decode(data, snapshot['boot_exit'], stage=stage, stamp=stamp)


def _phy_selection(line, entry):
    """Pinned bmic 0x3c494..0x3c4e8. No MCS, modulation or RF verdict."""
    if line is None:
        return dict(observed=False, confirmed=False, reason='missing_selector_inputs')
    fields = line.split()[1:]
    raw = dict(piece.split('=', 1) for piece in fields)
    identity = dict(version='1', **{k:entry[k] for k in ('pc','child','sed','pd','event')})
    sizes = dict(sed192=2, sed92=2, sed114=1, child320=1)
    if (len(fields) != len(raw) or set(raw) != identity.keys() | sizes.keys() or
            any(raw[k] != value for k,value in identity.items()) or
            any(not re.fullmatch('[0-9a-f]{%d}' % (n*2), raw[k]) for k,n in sizes.items())):
        raise ValueError('invalid or unbound bmic PHY selector')
    v = {k:int.from_bytes(bytes.fromhex(raw[k]),'little') for k in sizes}
    selector = (v['sed192'] >> 10) & 3
    copy = selector == 2 or v['child320'] != 0
    expected = ((v['sed92'] >> 13) & 3) | (v['sed114'] & 0x7c) if copy else 0
    actual = bytes.fromhex(entry['pd_raw'])[18]
    return dict(observed=True, raw=raw, selector=selector, branch='copy' if copy else 'clear',
                expected_low7=expected, pd18=actual, confirmed=(actual & 0x7f) == expected)


def decode(data, boot_exit, *, stage=TRACE, stamp=False):
    lines = data.decode(errors='replace').splitlines()
    tags = ('B2_SCHEDULE reset=', 'IOB_TXPD_ENTRY ', 'OFFSET_TRACE cleanup=',
            'B2_SCHEDULE mcpu_after=', 'PEER_STAGE_OK=')
    selected = [x for x in lines if x.startswith(tags+('IOB_TXPD_PHY ',))]
    phy = None
    if stamp and stage != SED_TRACE:
        raise ValueError('wrong stage for PHY selector')
    if stamp and len(selected) > 2 and selected[2].startswith('IOB_TXPD_PHY '):
        phy = selected.pop(2)
    if (boot_exit != 0 or len(selected) != 5 or
            selected[0] != tags[0]+'confirmed' or not selected[1].startswith(tags[1]) or
            selected[2] != tags[2]+'running' or not selected[3].startswith(tags[3]) or
            not re.search(r'\bauthenticated 1 allrunning 1(?: |$)', selected[3]) or
            stage not in (TRACE, SED_TRACE) or selected[4] != tags[4]+stage):
        raise ValueError('missing, repeated or unrestored TXPD stop')
    fields = selected[1].split()[1:]
    row = dict(piece.split('=', 1) for piece in fields)
    v3 = row.get('version') == '3'
    v2 = v3 or row.get('version') == '2'
    widths = {**WIDTHS, **V2} if v2 else WIDTHS
    if v3:
        widths.update(V3)
    if ((stage == SED_TRACE and not v3) or len(fields) != len(row) or set(row) != set(REGISTERS) | set(widths) |
            {'version', 'pc', 'state', 'halt_read_ms'} or row['state'] not in ('partial','complete')
            or row['version'] not in ('1','2','3') or (row['pc'],row['ra']) != ('0x3c4fa','0x0003c4f2')
            or not re.fullmatch('[0-9]+', row['halt_read_ms'])):
        raise ValueError('unexpected bmic TXPD context')
    v = {}
    for key in REGISTERS:
        if key == 'gle' and row[key] == 'na':
            continue
        if not re.fullmatch('0x[0-9a-f]{8}',row[key]):
            raise ValueError('invalid TXPD register '+key)
        v[key] = int(row[key],16)
    for key,size in widths.items():
        if row[key] == 'na':
            continue
        if not re.fullmatch('[0-9a-f]{%d}' % (size*2),row[key]):
            raise ValueError('invalid TXPD field '+key)
        v[key] = int.from_bytes(bytes.fromhex(row[key]),'little')
    result = dict(diagnostic_only=True, performance_eligible=False, state=row['state'],
                  raw=row, halt_read_ms=int(row['halt_read_ms']), header_bytes=v.get('h'),
                  constructed_pcm=False, on_air_confirmed=False, unique_packet_match=False)
    if v3:
        result['sed_maps'] = None
    if stamp:
        if phy and (row['state'] != 'complete' or 'dli' not in v):
            raise ValueError('PHY selector without descriptor chain')
        result['phy_selection'] = _phy_selection(phy, row)
    if row['state']=='partial':
        if V3.keys() & v.keys():
            raise ValueError('map words without descriptor chain')
        if 'pcm_prefix' in v or 'dli' in v:
            raise ValueError('payload without descriptor chain')
        return result
    required = set(REGISTERS) | (set(WIDTHS) - {'pcm_prefix'})
    if v2:
        required.update(('item_psn', 'item_sdu'))
    if not required.issubset(v):
        raise ValueError('incomplete TXPD chain')
    ids = bytes.fromhex(row['ids'])
    pd = bytes.fromhex(row['pd_raw'])
    parent, child = (int.from_bytes(ids[k:k+2],'little') for k in (2,4))
    parent_sed, sed = (EM+v['sed_base']+228*i for i in (parent,child))
    addr = EM + v['pd_base'] + 28*v['node_idx']
    f = int.from_bytes(pd[4:6],'little')*4
    expected = v['gle_data']+v['aux_offset']-v['h']
    length = int.from_bytes(pd[24:26],'little') & 0x1fff
    extra = length-v['aux_len']
    regions = ((parent_sed,228),(sed,228),(addr,28))
    slot, remainder = divmod(v['gle']-NODE,16)
    block = POOL + STRIDE*slot
    pool_live = (row['pool']=='689a010008') if v2 else None
    psizes = dict(child=480, node=16, aux=28, item=64, gle=8)
    checks = dict(
        sram=all(v[k]%4==0 and 0x10000<=v[k]<=0x20000-size for k,size in psizes.items()),
        sed=v['sed']==sed and parent!=child and sed%4==0,
        pd=v['pd']==addr and addr%4==0,
        em=all(a+n<=EM+65536 and all(not n or not m or a+n<=b or b+m<=a
               for b,m in regions[i+1:]) for i,(a,n) in enumerate(regions)),
        pool_node=0<=slot<COUNT and remainder==0 and v['gle_data']==block+v['h'],
        block_bounds=block<=f and max(f+length, v['gle_data']+v['item_len'])<=block+STRIDE,
        offset=v['item_offset']==v['aux_offset']<=v['item_len']<=32767,
        body=v['item_len']-v['aux_offset']+v['h']==v['aux_len'],
        address=f==expected,
        length=v['reg_len']==length and (extra in (0,4) if v['aux_len'] else length==0),
        flags=pd[:2]==bytes(2) and not pd[10]&128 and not int.from_bytes(pd[26:],'little')&32767)
    # The queue extent is DLI, before removal of the local PSN/length.
    # MIC accounting occurs later. Never infer a peer ACK from either length.
    shape = (v['item_len'],v['aux_offset'],v['aux_len'],v['h']) == (324,4,320,0)
    if v2:
        checks['live_pool'] = pool_live
        if ('dli' in v) != ('pcm_prefix' in v) or ('dli' in v and not (shape and all(checks.values()))):
            raise ValueError('unattributed TXPD bytes')
    if v3:
        eligible = ((v['sed_base'],parent,child) == (0x3778,1,2) and
                    all(checks[k] for k in ('sram','sed','pd','em')))
        if V3.keys() & v.keys() != (V3.keys() if eligible else set()):
            raise ValueError('missing or unbound bmic SED words')
        if phy and not eligible:
            raise ValueError('PHY selector outside pinned SED banks')
        if eligible:
            result['sed_maps'] = channel_snapshot(v['parent_words'], v['child_words'])
    result.update(checks=checks, local_group=ids[0], label=ids[1], parent=parent,
                  member_index=child, handle=child+0xa0, sed_crc=v['sed_crc'], event_raw=v['event'],
                  count_raw=v['count'], item_bytes=v['item_len'], offset=v['aux_offset'],
                  aux_bytes=v['aux_len'], txpd_bytes=length, descriptor_extra=extra,
                  data_offset=v['gle_data'], descriptor_offset=f, requested_offset=expected,
                  constructed_pcm=all(checks.values()) and shape,
                  business_bytes=v['item_len']-v['item_offset'] if checks['offset'] else None,
                  pool_live=pool_live, pool_slot=slot if checks['pool_node'] else None,
                  item_psn=v.get('item_psn'), item_sdu_raw=v.get('item_sdu'),
                  dli_matches_item=(v['dli'] & 65535 == v['item_psn'] and
                                    v['dli'] >> 16 == 320 and v['item_sdu'] & 4095 == 320
                                    if 'dli' in v else None),
                  prefix=row['pcm_prefix'] if 'pcm_prefix' in v else None)
    return result


def relate(descriptor, tx, pcm, uart):
    """Compare independent observations without equating an event counter to DLI PSN."""
    crc = re.findall(rb'^\[AUDIOCTRL\] QUERY_VENDOR_CHILD [^\r\n]*? phy_result=0 pid=[0-9a-f]+ '
                     rb'expected_crc=([0-9a-f]{6}) sed_crc=([0-9a-f]{6}) installed=1 scheduled=1 irq=0\r?$',
                     uart, re.M)
    identity = bool(tx and tx.get('complete_vector') and
                    (tx['conn'],tx['slot'],tx['member']) ==
                    (descriptor.get('parent'),descriptor.get('label'),descriptor.get('handle')))
    return dict(member_matches_host=identity,
                first_host_psn_equal=(descriptor['item_psn']==tx['psn']
                    if identity and descriptor.get('item_psn') is not None else None),
                first_host_prefix_equal=(descriptor['prefix']==pcm[:8].hex()
                    if identity and descriptor.get('prefix') and descriptor['constructed_pcm'] else None),
                follower_crc_equal=(int(crc[0][0],16)==int(crc[0][1],16)==descriptor['sed_crc']
                    if len(crc)==1 and 'sed_crc' in descriptor else None))


def bind_map(control, media_checks, descriptor, comparison):
    """Join a single constructor to the Host and B2 without identifying an RF packet."""
    opened = control.get('open', {})
    context = opened.get('vendor_context', {})
    paths = opened.get('host_paths', {})
    maps = descriptor.get('sed_maps')
    matching = control.get('txpd') == descriptor
    checks = dict(
        diagnostic=bool(matching and control.get('diagnostic_only') and
                        control.get('performance_eligible') is False and not control['confirmed']),
        constructor=bool(maps and descriptor.get('constructed_pcm') and descriptor.get('dli_matches_item')),
        first_host_item=all(comparison.get(k) is True for k in
                            ('member_matches_host','first_host_psn_equal','first_host_prefix_equal')),
        host_path=all(media_checks.get(k) is True for k in
                      ('open_member','dual_path','same_member','first_tx_handoff')),
        member=bool(paths.get('same_member') and paths.get('ready') and not paths.get('conflicts') and
                    paths['group_handle'] == descriptor.get('local_group') and
                    opened.get('member_hci',{}).get('complete') and opened.get('label_before_create')),
        protected_b2=bool(control.get('protected') and context.get('confirmed') and
                          control.get('b2_queue',{}).get('confirmed')),
        follower_install=bool(opened.get('vendor_install',{}).get('confirmed') and
                              opened.get('vendor_radio',{}).get('confirmed')))
    if 'phy_selection' in descriptor:
        checks['phy_selection'] = descriptor['phy_selection']['confirmed']
    result = dict(checks=checks, bound=False, rf_confirmed=False,
                  scope='Single G constructor and protected T proposal. No live transition or delivery verdict.')
    if not all(checks.values()):
        return result
    ctx, = context['records']
    radio, = opened['vendor_radio']['maps']
    # Controller-local group (e.g. 0) and external set (e.g. 8) have different scopes.
    checks['external_group'] = (str(paths['set']),str(paths['label'])) == (ctx['group'],ctx['label'])
    checks['parent_identity'] = (ctx['generation'],ctx['acb']) == (radio['generation'],radio['acb'])
    if not all(checks.values()):
        return result
    first = radio['parent_sed']
    candidates = projections(int.from_bytes(bytes.fromhex(first),'little'))
    result.update(bound=True, g_generation=paths['generation'], g_parent=paths['connection'],
                  g_local_group=paths['group_handle'], g_handle=paths['handle'],
                  g_constructor_event=descriptor['event_raw'], t_generation=int(ctx['generation']),
                  t_acb=int(ctx['acb']), group=paths['set'], label=paths['label'], instant=int(ctx['instant']),
                  t_proposal_parent=first, g_parent_matches_t_proposal=maps['parent']==first,
                  g_child_matches_t_projection=[k for k,v in candidates.items() if v and as_hex(v)==maps['child']])
    return result


def bmic_item38(dli):
    """Final R+14 (queue+38) store for the fixed TS=0 bmic, not an SDU decoder."""
    if len(dli) != 4:
        raise ValueError('expected PSN and the two original DLI length/status octets')
    # 0x4e62a..634: lbu.u advances the source to dli[3]. 0x4e6a2..6ac
    # leaves a0 masked to 12 bits. 0x4e676..686 overwrites the intermediate
    # store using a0 (not a1) and the low two bits of that same last byte.
    pair = (dli[2] << 8) | dli[3]
    return ((pair >> 2) & 0xfff) | ((dli[3] & 3) << 14)


def check_stamp_queue(descriptor, wire):
    """Compare the first raw G Host frame to the guarded bytes at the constructor."""
    if len(wire) != 329:
        raise ValueError('expected a complete 329-byte Host record')
    dli = wire[5:9]
    extent = int.from_bytes(wire[3:5], 'little')
    psn = int.from_bytes(dli[:2], 'little')
    sdu = int.from_bytes(dli[2:], 'little')
    expected = bmic_item38(dli)
    checks = dict(
        host_frame=wire[0] == 0xa4 and int.from_bytes(wire[1:3], 'little') == descriptor.get('handle'),
        host_extent=extent == len(wire)-5 == 324 and sdu == len(wire)-9 == 320,
        first_psn=psn == descriptor.get('item_psn') == 0,
        dli_prefix=descriptor['raw']['dli'] == dli.hex(),
        item26_34=(descriptor.get('item_bytes'), descriptor.get('offset')) == (extent, len(dli)),
        item38_repacked=descriptor.get('item_sdu_raw') == expected,
        aux4=descriptor.get('header_bytes') == 0 and descriptor.get('aux_bytes') == extent-len(dli) == sdu,
        descriptor=descriptor['constructed_pcm'] and descriptor.get('txpd_bytes') == sdu+4 and
                   descriptor.get('descriptor_extra') == 4,
        pcm_prefix=descriptor['prefix'] == wire[9:17].hex())
    return dict(checks=checks, dli_hex=dli.hex(), psn=psn, extent=extent, sdu_bytes=sdu & 0x3fff,
                status=sdu >> 14, expected_item38=expected, observed_item38=descriptor.get('item_sdu_raw'),
                item26=descriptor.get('item_bytes'), item34=descriptor.get('offset'),
                aux4=descriptor.get('aux_bytes'), txpd_bytes=descriptor.get('txpd_bytes'),
                pcm_prefix=descriptor.get('prefix'))


def stamp_join(control, media, wire):
    """Independent constructor interpretation. Leave the original map verdict untouched."""
    pd = media['txpd']
    opened = control['open']
    paths = opened['host_paths']
    tx = media['first_tx_icb']
    ctx, = opened['vendor_context']['records']
    radio, = opened['vendor_radio']['maps']
    plan, = opened['vendor_install']['rows']['QUERY_VENDOR_PLAN']
    child, = opened['vendor_install']['rows']['QUERY_VENDOR_CHILD']
    maps = pd['sed_maps']
    if not maps or not tx or 'phy_selection' not in pd or not pd.get('prefix'):
        raise ValueError('missing SED_STAMP constructor evidence')
    projections_t = projections(int.from_bytes(bytes.fromhex(radio['parent_sed']), 'little'))
    matches = [k for k,v in projections_t.items() if v and as_hex(v) == maps['child']]
    queue = check_stamp_queue(pd, wire)
    old = media['map_binding']
    checks = dict(
        single_stop=control['txpd'] == pd and pd['diagnostic_only'] and not pd['performance_eligible'],
        host_vector=tx['complete_vector'] and tx['psn_matches_ramp'] and tx['ramp_index'] == 0 and
                    tx['captured_sha256'] == hashlib.sha256(wire).hexdigest(),
        host_identity=(tx['generation'],tx['conn'],tx['member'],tx['set'],tx['slot']) ==
                      (paths['generation'],paths['connection'],paths['handle'],paths['set'],paths['label']),
        local_member=(paths['connection'],paths['group_handle'],paths['handle'],paths['label']) ==
                     (pd['parent'],pd['local_group'],pd['handle'],pd['label']),
        protected_open=all(old['checks'].get(k) is True for k in
                           ('diagnostic','first_host_item','host_path','member','protected_b2','follower_install')),
        external_member=(str(paths['set']),str(paths['label'])) == (ctx['group'],ctx['label']),
        t_parent=ctx['generation'] == radio['generation'] == plan['generation'] == child['generation'] and
                 ctx['acb'] == radio['acb'] == plan['acb'] and ctx['instant'] == plan['instant'] and
                 plan['epoch'] == child['epoch'] and plan['pid'] == child['pid'],
        parent_sed=maps['parent'] == radio['parent_sed'],
        child_projection=bool(matches) and matches == [k for k in maps['equal_nonempty'] if k != 'full'],
        crc_seed=media['txpd_comparison']['follower_crc_equal'] is True and
                 plan['parent_crc'] == child['expected_crc'] == child['sed_crc'] == f"{pd['sed_crc']:06x}",
        selector=pd['phy_selection']['confirmed'] is True)
    return dict(version=1, diagnostic_only=True, performance_eligible=False,
                scope='Pinned bmic TX queue and G construction vs T proposal. Not a common on-air event or delivery.',
                legacy=dict(dli_matches_item=pd['dli_matches_item'], map_binding=old,
                            control_confirmed=control['confirmed'], media_delivery_confirmed=control['media_delivery_confirmed']),
                queue=queue, checks=checks, constructor_consistent=all(checks.values()) and all(queue['checks'].values()),
                identity=dict(g_generation=paths['generation'], g_connection=paths['connection'],
                              g_local_group=paths['group_handle'], g_handle=paths['handle'], g_event=pd['event_raw'],
                              group=paths['set'], label=paths['label'], t_generation=int(ctx['generation']),
                              t_acb=int(ctx['acb']), t_epoch=int(plan['epoch']), t_handle=int(child['handle']),
                              b2_instant=int(ctx['instant'])),
                sed=dict(g_parent=maps['parent'], g_child=maps['child'], t_parent=radio['parent_sed'],
                         t_projection_matches=matches, crc_seed=pd['sed_crc'], selector=pd['phy_selection']),
                rf_confirmed=False, unique_packet_match=False)


def replay_stamp(trial):
    # Both readers import this module. Keep their normal replay independent of this diagnostic.
    from audit_controller_open import MappedImage, inspect_bmic_tx_pool
    from compare_native_parent import review as control_review
    from media_evidence import review as media_review
    from observe_3372 import ARTIFACTS, BMIC_CONTROLLER, HI3372_CONTROLLER_PIN, SED_STAMP_TRIAL

    trial = trial.resolve()
    if trial != ARTIFACTS / SED_STAMP_TRIAL:
        raise ValueError('queue diagnostics require the original SED_STAMP window')
    image = BMIC_CONTROLLER.read_bytes()
    if hashlib.sha256(image).hexdigest() != HI3372_CONTROLLER_PIN:
        raise ValueError('different bmic Controller')
    inspect_bmic_tx_pool(MappedImage(image))
    control, media = control_review(trial), media_review(trial)
    directory = trial / 'observed-3372'
    receipt = json.loads((directory/'result.json').read_bytes())
    raw = (directory/'first-tx-icb.bin').read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt['first-tx-icb_sha256']:
        raise ValueError('changed Host record')
    result = stamp_join(control, media, raw[68:397])
    result.update(trial=trial.name, controller_sha256=HI3372_CONTROLLER_PIN,
                  first_tx_sha256=receipt['first-tx-icb_sha256'], trace_sha256=receipt['media_txpd_trace_sha256'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Offline SED_STAMP queue diagnostic only')
    parser.add_argument('--sed-stamp', type=Path, required=True)
    trial = parser.parse_args().sed_stamp
    try:
        result = replay_stamp(trial)
    except (KeyError, TypeError, ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['constructor_consistent'] else 1)
