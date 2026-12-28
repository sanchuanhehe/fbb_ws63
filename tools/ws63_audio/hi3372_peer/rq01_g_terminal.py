"""Pure G-side audit of a failed phase-8 restart. Never an operator or a reuse gate."""
from media_observe import fields, need, g
import compare_native_parent as cp
import compare_services as services
import media_evidence as media
from member_exit import _retired_g
import tx_handoff_restart as tx


def _group(a, b, fetch):
    link = services.forward(services.decode_services(fetch('services')), services.decode(fetch('connection')),
                            expected_address=services.FANGGE_ADDRESS_ISOLATED_309)
    group = g.native_group_record(fetch('native-group'))
    ctl = cp.inspect_controller(link, group, g.native_controller_record(fetch('native-controller')), bandwidth=1)
    # g_group_removed is the normal phase-4 check. Keep it false here.
    fields(a, g_group=group, g_controller=ctl, g_group_removed=False, open_and_release=False)
    fields(group, generation=b['g_generation'], connection=b['g_connection'], phase=8, set=b['external_set'],
           group=b['g_local_group'], creates=1, removes=1, host_new=1, host_gone=1, wrong=0)
    fields(ctl, configured=True, confirmed=False, set_opcode=0x2811, transport_verified=True,
           host_node_removed=True, fault_remove_receipts=True, outcome='fault_group_command_and_host_removal_only')
    fields(ctl['record'], group_handle=group['group'], member_handle=b['g_handle'])
    fields(ctl['raw_set'], returned_member_handle=b['g_handle'], returned_set=group['set'])
    fields(ctl['raw_remove'], outcome='command_complete', controller_credit=1, status=0, returned_set=group['set'])
    fields(ctl['remove_dli_ingress'], matches_host_retirement=True)
    return dict(phase=group['phase'], host_gone=True, fault_remove_receipts=True,
                command=ctl['record']['remove_transport']['wire'], ingress=ctl['record']['remove_ingress']['prefix'],
                completed=ctl['record']['remove_result']['prefix'], result=ctl['raw_remove'])


def _owners(fg, b, fetch):
    generation, conn = b['g_generation'], b['g_connection']
    _retired_g(fetch)  # Same peer, member, phase-8 receipts and inactive services.
    member = g.native_member_record(fetch('native-member'))
    opening = g.native_open_record(fetch('native-open'))
    paths = g.host_path_record(fetch('host-paths'),guarded=True)
    ap = media.local_audio(fetch('local-audio'))
    fields(fg, member=member, opening=opening, paths=paths, local_ap=ap)
    fields(member, generation=generation, connection=conn, set=b['external_set'], label=b['label'],
           handle=b['g_handle'], host_clear=0, last_reason=16)
    fields(opening, generation=generation, connection=conn, pending=0, opened=1, member_up=1,
           invalid=0, released=0, member_retired=0)
    fields(opening['release'], call_rc=0xffffffff, responses=0, value='')
    fields(paths, group_handle=b['g_local_group'], ready=True, pending=0, conflicts=0, retired=False)
    fields(fg['resources'], open_member=True, host_paths_removed=False, release_reply=False, retired=False,
           member_credit=False, final_event_before_down=False)
    fields(ap, generation=generation, conn=conn, set=b['external_set'], slot=b['label'], member=b['g_handle'],
           accepted=3, associated=3, published=3, failed=0, retired=0)
    tx_set, rx_set, tx_remove, rx_remove = paths['operations']
    for direction, (opened, removed) in enumerate(((tx_set, tx_remove), (rx_set, rx_remove))):
        fields(opened, opcode=0x280d, direction=direction, confirmed=True)
        fields(removed, opcode=0x280e, direction=direction, outcome='not_observed', submitted=0,
               callbacks=0, matched=0, command_bytes=0, completion_bytes=0)
    owners = media.fault_owners(fetch, paths, member)
    fields(owners, same_member=True, both_cancelled=True, group_counts=(0,0), list_empty=True,
           flags=dict(stop=True, cancel=True, invalid=False))
    return member, paths, owners


def _tail(fg, member, paths, fetch):
    # Use both G source slots only to bind the member total. No T/media verdict.
    a, b = tx._sources([media.media(fetch(k)) for k in ('first-media','media')])
    fields(fg, assigned=True)
    first, second = fg['windows']
    for w, src in ((first,a), (second,b)):
        fields(w, fangge=src)
        fields(w['checks'], same_owner=True)
        fields(src['available'], initial_credit=True, final_credit=False)
        fields(src, initial_credit=16)
    total = tx._cumulative((a,b))
    need(total and total['accepted']>0, 'missing linked G source pair')
    c = media.media_completions(fetch('media-completions'), paths, total)
    tail = media.member_tail(fetch('media-credit-tail'), c, member)
    fields(fg['transport'], media_completions=c, credit_snapshots=None)
    fields(fg, credit_tail=tail)
    fields(c, balanced=False, accepted_minus_applied=1, conflict=1, global_credit_restored=None)
    fields(tail, consistent=True, delta_observed=True, order='down_before_event', last_count=1)
    late = media.loss_tail(fetch('media-loss-tail'), c, tail, total)
    fields(late, reconciled=True, checked=1, returned=1, first_bad=0)
    samples = [tail['samples'][k] for k in ('down','before','after')]
    return dict(accepted=total['accepted'], raw_total=c['raw_total'], member_events=c['member_events'],
                returns=c['returns'], paired=c['paired'], applied=c['applied'], conflicts=c['conflict'],
                balanced=c['balanced'], order=tail['order'], samples=samples, late=late,
                global_credit_restored=None, all_references_released=None)


def review_g(joint, raw, fetch):
    """Call after rq01_fault.check, extract and rq01_result.compare for the same snapshot.

    The caller verifies the image, boot, T and media. raw is the companion T
    slice, intentionally unused. No live reads, ACK, RF or restart permission.
    """
    del raw
    a, fg = joint['association'], joint['g']
    fields(joint, review_errors={})
    fields(a, protected=True, labels=True, b2_queue=True, t_install=True)
    fields(joint['binding'], g_member_linked=True, g_paths_installed=True)
    b = a['binding']
    removal = _group(a, b, fetch)
    member, paths, owners = _owners(fg, b, fetch)
    credit = _tail(fg, member, paths, fetch)
    return dict(failed_window=True, normal_release=False, media_pass=False, reusable=False,
                generation=member['generation'], connection=member['connection'], group=paths['group_handle'],
                external_set=member['set'], label=member['label'], handle=member['handle'],
                parent_down=True, removal=removal, owners=owners, member_host_clear=False,
                paths_retired=False, ap_retired=False, credit=credit)
