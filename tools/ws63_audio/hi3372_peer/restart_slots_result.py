"""Offline PSN projection after the caller verifies the independent 64-byte slot witness.

fetch and raw are the very same verified G object getter and bounded T slice.
No inferred base from bit counts, times, queues or receiver contents is accepted.
"""
import rq01_result as prior
import tx_handoff_restart as tx


def _window(joint, i, base):
    edge = joint['windows'][i]['g_to_t']
    src, cmp = edge['source'], edge['comparison']
    owner = joint['g']['windows'][i]['g_to_t']
    indices = src and src['sdk_indices']
    sdk = [base+k for k in indices] if indices is not None else None
    tr = joint['g']['transport']
    h, d = tr.get('tx_handoff'), tr.get('tx_dispatch')
    match = None
    if src and h and d and d['comparable']:
        a4, host = h['windows'][i], d['windows'][i]
        if any(row['psn_base'] != base for row in (src,owner,a4,host)):
            raise ValueError('crossed SDK PSN windows')
        # Source and received PCM bitmaps are local content indices. The
        # top-level transport bitmaps use SDK PSNs, never padded bit numbers.
        match = bool(sdk and src['host_hci_a4_match'] and indices == a4['sdk_indices'] and
                     not a4['returned_error_indices'] and not a4['late_indices'] and
                     all([n for n in values if base <= n < base+tx.FRAMES] == sdk
                         for values in (h['entered'],h['returned_ok'],d['host'],d['hci'],d['returned'])))
    # The same installation's first A4 and first two call receipts also
    # carry raw PSNs. A crossed order must not pass on bitmaps alone.
    witnessed = all(joint['g']['checks'][k] for k in ('first_tx_handoff','order_observed'))
    return dict(psn_base=base, sdk_psns=sdk, transport_match=match, installation_psns=witnessed,
                receiver_subset=cmp and cmp['receiver_subset'],
                full_content_and_transport=bool(match and witnessed and cmp and cmp['full_content_coverage']))


def compare(fetch, raw, *, second_psn):
    """Caller verified the second base, board identity and exact same two STARTs."""
    tx.check_second_psn(second_psn)
    queue = fetch(prior.rq.RECORD)
    joint = prior.v.combined(fetch, raw, second_psn=second_psn)
    joint['restart_queue'] = prior.rq.queue.decode_restart_queue(queue, joint, second_psn=second_psn)
    joint['slot_mapping'] = dict(
        windows=[_window(joint, i, base) for i, base in enumerate((0, second_psn))],
        scope='SDK PSNs projected from caller-verified base and local indices. No radio, ACK or release verdict.')
    return prior.enrich(joint, raw, fetch)
