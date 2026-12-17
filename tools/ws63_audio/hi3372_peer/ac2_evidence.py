"""Offline AC2/HA2 media evidence. No fallback to AC1 or device access."""
import auth_choice
import ccm_selector
from map_replay import require


READY = (b'[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=1 query=1c07 status=0 '
         b'masks=03030302 readback=1 irq=0')
_ARMED = (b'[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=0 '
          b'auth=%d enc=0 protection=0 initiator=0 irq=0')
_SELECTED = (b'[AUDIOCTRL] QUERY_SUITE_SELECTED version=1 generation=1 conn=0 acb=0 '
             b'cipher=2 kdf=2 integrity=0 protection=3840 irq=0')
_CONFIRMED = (b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=1 conn=0 acb=0 '
              b'auth_seen=1 pair_seen=1 protection=3840 sealed=1 irq=0')


def _selection():
    return dict(generation=1, conn=0, acb=0, protection=0xf00, key_deriv_algo=2,
                **auth_choice.choice(2, 0))


def require_ac2_selected(raw):
    """Require four distinct, ordered T receipts within the verified post-reset window."""
    tags = (b'QUERY_SUITE_', b'QUERY_NATIVE_AUTH_ARMED', b'QUERY_NATIVE_AUTH_READY')
    rows = [line for line in raw.splitlines() if any(tag in line for tag in tags)]
    # Arm may follow the first authentication. Fresh callbacks and both protections
    # remain mandatory. The READY bitmap alone allows more than one selection.
    require(any(rows == [READY, _ARMED % initial, _SELECTED, _CONFIRMED] for initial in (0, 1)),
            'missing, crossed or stale AC2/HA2 negotiation')
    return _selection()


def _observed(track, point):
    """Only valid reads identify AES. Absent, unowned and unstable zeroes are inconclusive."""
    valid = [r for r in track['points' if point else 'rows'] if r['valid']]
    different = []
    for r in valid:
        if point:
            agrees = all(r[side][field+'_enable'] == 0xf00 and
                         ccm_selector.selected(r[side][field+'_masked']) == r[side][field] == 'AES'
                         for side in ('first', 'last') for field in ('parent', 'child'))
        else:
            agrees = ccm_selector.selected(r['child_masked']) == r['child'] == 'AES'
        if not agrees:
            different.append(r['slot' if point else 'ordinal'])
    result = dict(observed=len(valid), complete=track['complete'],
                  all_expected=False if different else True if valid and track['complete'] else None)
    result['mismatched_slots' if point else 'mismatched_ordinals'] = different
    return result


def compare_suite(pair, g, t, packets):
    """Consume original member_points and T v2 reports already tied to the same B0/B2 owner."""
    selection, proof = pair['suite_t'], pair['member_auth']
    checks, owner = pair['fangge_checks'], pair['owner']
    require(selection == _selection() and proof['state'] == 0x11 and
            proof['indication'] == auth_choice.choice(2, 0) and
            checks['suite_binding'] is True and checks['suite_both_ac1'] is False and
            checks['suite_both_ac2'] is True, 'unbound AC2 selection')
    require(owner == tuple(packets[k] for k in ('generation', 'epoch', 'acb', 'iob'))
            and (owner[0], owner[2]) == (selection['generation'], selection['acb'])
            and packets['tx'] is not None and packets['rx'] is not None, 'different T owner')
    require(g.get('expected') == 'AES' or not g['points'], 'different G selection')
    return dict(algorithm='AES', key_deriv_algo=dict(T=selection['key_deriv_algo'], G=None),
                checks=dict(G=_observed(g, True), T=_observed(t, True)),
                t_packets={k: _observed(packets[k], False) for k in ('tx', 'rx')},
                engine_execution=None, continuous_coverage=False, sender_mic=None,
                receiver_mic=None, status_8010_is_mic=None)
