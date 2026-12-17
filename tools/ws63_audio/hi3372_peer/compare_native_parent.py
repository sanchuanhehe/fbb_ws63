"""Check the live Controller parent sampled after both PCM APs configured."""
import argparse
import json
from pathlib import Path
import re

from compare_duplex_configuration import review as review_configuration, vendor_b0_control_tail
from compare_services import sha, ws63_events
from observe_309 import label_status_boundaries
from coupler_rf import (FANGGE_NATIVE_OPEN_FEATURE_PAIR, FANGGE_NATIVE_OPEN_FRESH_PAIR, FANGGE_NATIVE_OPEN_INGRESS_PAIR, FANGGE_NATIVE_OPEN_PAIR_OWNER_PAIR,
                        FANGGE_NATIVE_OPEN_PRE_BIND_PAIR, FANGGE_NATIVE_OPEN_REVERSE_PAIR, FANGGE_VENDOR_OPEN_CAPTURE_PAIR,
                        FANGGE_VENDOR_PRECURSOR_CAPTURE_PAIR, FANGGE_VENDOR_CONTEXT_PAIR, FANGGE_VENDOR_RADIO_PAIR,
                        FANGGE_VENDOR_RADIO_2M_PAIR, FANGGE_VENDOR_CRC_PAIR, FANGGE_VENDOR_B2_ISOLATED_PAIR)
from media_txpd import read_trace
from observe_3372 import (CONTROLLER_CROSS_IMAGES, CONTROLLER_IMAGES, DUPLEX_SIGNED, NATIVE_CONTROLLER_FIXED_SIGNED,
                         NATIVE_GROUP_SIGNED,
                         NATIVE_MEMBER_LABEL_IMAGES, NATIVE_MEMBER_TRACE_IMAGES, NATIVE_OPEN_IMAGES,
                         NATIVE_MEMBER_STANDARD_SIGNED, NATIVE_INCOMING_IMAGES, NATIVE_INCOMING_LABEL_SIGNED,
                         NATIVE_INCOMING_B2_IMAGES, NATIVE_INCOMING_RESPONSE_SIGNED, VENDOR_B0_TRACE_PAIRS,
                         NATIVE_PARENT_SIGNED, STANDARD_ADDRESS_ISOLATED_SIGNED, STANDARD_CONTROLLER_FIXED_SIGNED,
                         STOCK_ACB_OFFSET_SIGNED, STOCK_ACB_PHASE_IMAGES, STOCK_PEER_GFSK_2M_SIGNED,
                         STOCK_PEER_SCHEDULE_IMAGES, LOCAL_UPDATE_SIGNED, HOST_GUARD_SIGNED, HOST_MEDIA_IMAGES, HOST_PATH_IMAGES,
                         HOST_ICB_SIGNED, HOST_MEDIA_SIGNED, HOST_DOWN_SIGNED, HOST_FLOW_SIGNED, HOST_CLOCK_SIGNED, HOST_TAIL_SIGNED, HOST_FAULT_SIGNED, HOST_START_SIGNED,
                         HOST_HANDOFF_SIGNED, HOST_LEAD_SIGNED, HOST_DISPATCH_SIGNED, INSTALL_PAIRS, B2_QUEUE_PAIRS, check_install_pair, host_path_record,
                         stock_offset_timeout_retired, native_peer_schedule_record,
                         VENDOR_ADDRESS_ISOLATED_SIGNED, VENDOR_OPEN_CAPTURE_SIGNED,
                         native_acb_offset_record, native_controller_record, native_group_record, native_incoming_record,
                         native_incoming_label_record, native_label_response_record,
                         native_member_hci_record, native_member_record, native_open_record, native_parent_record)
from service_channel_evidence import native_channel_rows, release_response_contract
from service_config_evidence import codec, metadata, qos
from stock_b2_schedule_evidence import decode as decode_vendor_schedule, decode_peer_phase, join_radio, join_registered_peer
from trace_stock_acb_offset import summarize as summarize_offset_trace


FIXED_GROUP_OPCODES = {
    STANDARD_ADDRESS_ISOLATED_SIGNED: 0x2802,
    STANDARD_CONTROLLER_FIXED_SIGNED: 0x2802,
    VENDOR_ADDRESS_ISOLATED_SIGNED: 0x2811,
    VENDOR_OPEN_CAPTURE_SIGNED: 0x2811,
    NATIVE_CONTROLLER_FIXED_SIGNED: 0x2811,
    STOCK_ACB_OFFSET_SIGNED: 0x2811,
    **dict.fromkeys(STOCK_ACB_PHASE_IMAGES, 0x2811),
}


def inspect_parent(uart, station, *, open_trial=False, b0_probe=False):
    generation, conn = str(station['generation']), str(station['local_conn'])
    prefix = f'[AUDIOCTRL] CONNECTION id={conn} state='.encode()
    lines = uart.splitlines()
    bounds = [(i, line[len(prefix):].split()[:1]) for i, line in enumerate(lines) if line.startswith(prefix)]
    if [state for _, state in bounds] != [[b'1'], [b'2']]:
        return dict(confirmed=False, outcome='parent_lifetime_unverified')
    events = []
    tags = ('LLCP_BOUND', 'PCM_CONFIG_SERVE', 'QUERY_NATIVE_PARENT', 'QUERY_NATIVE_PARENT_UNAVAILABLE')
    for line in lines[bounds[0][0]:bounds[1][0]]:
        for tag in tags:
            for row in ws63_events(line, tag):
                if tag == 'PCM_CONFIG_SERVE' and (
                        (b0_probe and vendor_b0_control_tail(row)) or
                        (not b0_probe and open_trial and row.get('request', '').startswith('02'))):
                    continue
                events.append((tag, row))
    expected = ['LLCP_BOUND', 'PCM_CONFIG_SERVE', 'PCM_CONFIG_SERVE']
    if [tag for tag, _ in events[:3]] != expected or len(events) > 4:
        return dict(confirmed=False, outcome='ambiguous_parent_observation')
    if len(events) == 3:
        return dict(confirmed=False, outcome='native_snapshot_unobserved')
    tag, row = events[3]
    binding = events[0][1]
    if (row.get('generation'), row.get('conn'), row.get('acb'), row.get('irq')) != (
            generation, conn, binding.get('acb'), '0') or binding.get('generation') != generation:
        return dict(confirmed=False, outcome='native_parent_identity_mismatch')
    if tag != 'QUERY_NATIVE_PARENT':
        return dict(confirmed=False, outcome='native_snapshot_rejected', native_error=int(row['result']))
    if (row.get('version'), row.get('role'), row.get('pcm_us'), row.get('pcm_bytes')) != (
            '1', binding.get('role'), '10000', '320'):
        return dict(confirmed=False, outcome='native_snapshot_layout_mismatch')
    fields = ('generation', 'conn', 'acb', 'role', 'interval', 'sequence', 'duration88', 'duration92',
              'timeout', 'protection', 'map_pending', 'pcm_us', 'pcm_bytes')
    parent = {name: int(row[name]) for name in fields}
    if (parent['role'] not in (0, 1) or not 0 < parent['interval'] <= 65535 or parent['sequence'] <= 0 or
        not 0 < parent['duration88'] <= parent['interval'] or not 0 < parent['duration92'] <= parent['interval'] or
        not 0 < parent['timeout'] <= 65535 or parent['protection'] & ~0xf00 or parent['map_pending'] not in (0,1)):
        return dict(confirmed=False, outcome='invalid_native_snapshot', parent=parent)
    parent_us = parent['interval'] * 125
    return dict(confirmed=True, outcome='live_controller_parent_observed', parent=parent,
                interval_us=parent_us, protected=bool(parent['protection']),
                ten_ms_parent_match=parent_us == parent['pcm_us'])


def inspect_auth(uart, parent):
    identity = (str(parent['generation']), str(parent['conn']), str(parent['acb']), '0')
    tags = ('QUERY_NATIVE_AUTH_ARMED','QUERY_NATIVE_AUTH_READY','QUERY_NATIVE_PARENT',
            'PARENT_MATERIAL_RETIRED','PARENT_AUTH_RETIRED')
    events = []
    for line in uart.splitlines():
        for tag in tags:
            events.extend((tag, row) for row in ws63_events(line, tag))
    reports = dict(events)
    if [tag for tag, _ in events] != list(tags):
        return dict(confirmed=False, outcome='native_auth_lifetime_unverified', reports=reports)
    armed, ready, _, material, retired = (row for _, row in events)
    for row in (armed, ready):
        if tuple(row.get(key) for key in ('generation','conn','acb','irq')) != identity:
            return dict(confirmed=False, outcome='native_auth_identity_mismatch', reports=reports)
    for row in (material, retired):
        if (row.get('generation'), row.get('fault'), row.get('irq')) != (identity[0], '0', '0'):
            return dict(confirmed=False, outcome='native_auth_retirement_unverified', reports=reports)
    if ((armed.get('enc'), armed.get('protection'), ready.get('sealed'), ready.get('pair_seen'),
         ready.get('protection'), material.get('cleared'), retired.get('notification_error')) !=
        ('0','0','1','1',str(0xf00),'1','0')):
        return dict(confirmed=False, outcome='native_auth_confirmation_unverified', reports=reports)
    if armed.get('auth') != '1' and ready.get('auth_seen') != '1':
        return dict(confirmed=False, outcome='native_authentication_unverified', reports=reports)
    return dict(confirmed=True, outcome='sealed_protected_parent_and_clean_retirement', reports=reports)


def inspect_group(uart, link, group, controller=False, *, open_trial=False):
    summary = dict(confirmed=False, host_record=group)
    if not group['initialized']:
        return dict(summary, outcome='native_group_not_started')
    if (group['generation'], group['connection']) != (link['generation'], link['local_conn']):
        return dict(summary, outcome='native_group_connection_mismatch')
    if ((group['init_rc'], group['creates'], group['host_new'], group['wrong']) != (0, 1, 1, 0)
            or group['set'] not in (8, 9, 10) or group['host_set'] != group['set']
            or group['group'] != 0 or group['host_member'] != group['group']):
        return dict(summary, outcome='native_group_reservation_unverified')

    remaining = inspect_configured_group(uart, group['set'], group['group'], open_trial=open_trial)
    if remaining is not None:
        return dict(summary, outcome=remaining)
    summary['both_configurations_match'] = True
    deinit_rc = 0xffffffff if controller else 0
    if (group['phase'], group['deinit_rc'], group['removes'], group['host_gone']) != (4, deinit_rc, 1, 1):
        return dict(summary, outcome='native_host_group_retirement_unverified')
    return dict(summary, confirmed=True, outcome='native_host_group_configured_and_retired')


def inspect_configured_group(uart, set_id, label, *, open_trial):
    q = qos()
    expected_qos = q[:2] + bytes((set_id, label)) + q[4:]
    rows = ws63_events(uart, 'PCM_CONFIG_SERVE')
    if open_trial:
        rows = [row for row in rows if not row.get('request', '').startswith('02')]
    if len(rows) != 2:
        return 'both_group_configurations_missing'
    for ap, row in enumerate(rows, 1):
        wire = bytes.fromhex(row['request'])
        if not wire or not wire[-1]:
            return 'group_configuration_truncated'
        items = b'\x01' + codec() + b'\x02' + expected_qos + b'\x03' + metadata(wire[-1])
        expected = bytes((1, 1, ap)) + len(items).to_bytes(2, 'little') + items
        if wire != expected or row.get('response') != bytes((1, 1, ap, 0)).hex():
            return 'configured_group_does_not_match_native_allocation'
    return None


def native_command_result(record, opcode):
    """Decode the pinned Host's command retirement arguments."""
    if not record['events']:
        return dict(outcome='unobserved')
    if record['events'] != 1:
        return dict(outcome='ambiguous', events=record['events'])
    prefix = bytes.fromhex(record['prefix'] or '')
    reason = record['reason']
    if not reason and len(prefix) >= 4 and int.from_bytes(prefix[:2], 'little') == opcode:
        result = dict(outcome='command_complete', status=prefix[3], controller_credit=prefix[2])
        if len(prefix) >= 5:
            result['returned_set'] = prefix[4]
        if opcode in (0x2801, 0x2802, 0x2811) and len(prefix) >= 6:
            result['returned_member_count'] = prefix[5]
            if prefix[3] == 0 and prefix[5] == 1 and record['length'] == len(prefix) == 8:
                result['returned_member_handle'] = int.from_bytes(prefix[6:8], 'little')
        return result
    # The Command Status path forwards the on-wire status as argument 4.
    # Its host-made buffer stores that status followed by the 0x00ee marker.
    if (0 < reason <= 0xff and record['length'] == 6 and len(prefix) == 6 and
            prefix[:4] == reason.to_bytes(2, 'little') + b'\xee\0'):
        return dict(outcome='command_status_error', status=reason)
    # gle_hci_command_rtx synthesizes a Host record with local error 13 and
    # the original opcode, then removes the node with reason 0x0102.
    if (reason == 0x102 and record['length'] == len(prefix) == 6 and
            prefix[:4] == b'\x0d\x00' + opcode.to_bytes(2, 'little')):
        return dict(outcome='host_command_timeout', reason=reason, local_error=13)
    return dict(outcome='unclassified_retirement', reason=reason)


def controller_ingress(ingress, retirement, opcode):
    """Separate the original DLI event from Host command retirement."""
    if not ingress['events']:
        return dict(outcome='unobserved')
    if ingress['events'] != 1:
        return dict(outcome='ambiguous', events=ingress['events'])
    event_type = ingress['reason']
    if event_type != 2:
        return dict(outcome='not_command_complete', event_type=event_type)
    result = native_command_result(dict(ingress, reason=0), opcode)
    if result['outcome'] != 'command_complete':
        return dict(outcome='invalid_command_complete')
    result['matches_host_retirement'] = (
        retirement['events'] == 1 and retirement['reason'] == 0 and
        (ingress['length'], ingress['prefix']) == (retirement['length'], retirement['prefix'])
    )
    return result


def controller_receipt(group, controller):
    summary = dict(confirmed=False, record=controller, configured=False, retired=False,
                   host_node_removed=(group.get('removes'), group.get('host_gone')) == (1, 1))
    if controller.get('version', 1) >= 3:
        opcode = {5: 0x2811, 6: 0x2802}.get(controller['version'], 0x2801)
        summary['set_opcode'] = opcode
        summary['raw_set'] = native_command_result(controller['set_result'], opcode)
        summary['raw_remove'] = native_command_result(controller['remove_result'], 0x2804)
        if controller['version'] >= 4:
            summary['set_dli_ingress'] = controller_ingress(controller['set_ingress'], controller['set_result'], opcode)
            summary['remove_dli_ingress'] = controller_ingress(controller['remove_ingress'], controller['remove_result'], 0x2804)
    return summary


def fixed_group_opcode(plan, controller):
    """Bind a fixed-group receipt to the opcode of its pinned application."""
    opcode = FIXED_GROUP_OPCODES.get(plan['signed'])
    if opcode is None:
        return None
    expected_version = 6 if opcode == 0x2802 else 5
    if (plan.get('opcode', hex(opcode)) != hex(opcode) or
            (controller['initialized'] and controller['version'] != expected_version)):
        raise ValueError('fixed-group plan or snapshot does not match the pinned opcode')
    return opcode


def inspect_controller(link, group, controller, allocation=0, bandwidth=0):
    summary = controller_receipt(group, controller)
    summary['transport_verified'] = False
    if not controller['initialized']:
        return dict(summary, outcome='controller_group_not_started')
    if (controller['generation'], controller['connection']) != (link['generation'], link['local_conn']):
        return dict(summary, outcome='controller_group_connection_mismatch')
    if (controller['role_rc'], controller['role'], controller['register_rc']) != (0, 0, 0):
        return dict(summary, outcome='controller_group_role_or_callback_setup_failed')
    fixed = controller.get('version', 1) in (5, 6)
    if fixed:
        wire = bytearray.fromhex('08 00 102700 102700 01 01 2800 00 01 00 01 00 01 '
                                 '4001 4001 4701 4701 00 00 00 00 00 00 03 03 01 01')
        wire[0], wire[16] = group['set'], group['group']
        wire[28] = wire[29] = bandwidth
        if controller['version'] == 6:
            del wire[1]
    else:
        wire = bytearray.fromhex('08 102700 102700 00 00 00 1400 1400 01 01 00 4001 4001 00 00')
        wire[0], wire[8], wire[16] = group['set'], allocation, group['group']
    if (controller['set_len'], controller['set_wire'], controller['conflict']) != (len(wire), wire.hex(), 0):
        return dict(summary, outcome='controller_group_native_command_unverified')
    if controller.get('version', 1) >= 2:
        if not fixed:
            del wire[14]
        if (controller['sent_len'], controller['sent_wire']) != (len(wire), wire.hex()):
            return dict(summary, outcome='controller_group_forwarded_command_unverified')
        if controller.get('version', 1) >= 4:
            tx = controller['set_transport']
            framed = b'\xa1' + summary['set_opcode'].to_bytes(2, 'little') + bytes((len(wire), 0)) + wire
            if (tx['calls'], tx['length'], tx['returns'], tx['status'], tx['wire']) != (
                    1, len(framed), 1, 0, framed.hex()):
                return dict(summary, outcome='controller_group_transport_send_unverified')
            summary['transport_verified'] = True
    if ((controller['set_rc'], controller['set_done'], controller['set_status'], controller['count'],
         controller['member']) != (0, 1, 0, 1, group['group']) or controller['group_handle'] >= 0xffff
            or controller['member_handle'] > 0xfff):
        return dict(summary, outcome='controller_group_completion_unverified')
    if 'raw_set' in summary:
        raw = summary['raw_set']
        if (raw.get('outcome'), raw.get('status'), raw.get('returned_set'), raw.get('returned_member_handle')) != (
                'command_complete', 0, group['set'], controller['member_handle']):
            return dict(summary, outcome='controller_group_raw_completion_unverified')
    if controller.get('version', 1) >= 4 and not summary['set_dli_ingress'].get('matches_host_retirement'):
        return dict(summary, outcome='controller_group_dli_completion_unverified')
    summary['configured'] = True
    # Phase 8 is terminal quarantine. Check the same raw command at all
    # boundaries but never promote it to normal RELEASE or member retirement.
    loss = group['phase'] == 8
    if loss and (controller.get('version') != 5 or group.get('generation') != link['generation']
                 or group.get('connection') != link['local_conn'] or group.get('wrong') != 0
                 or group.get('host_new') != 1 or group.get('creates') != 1
                 or group.get('host_set') != group['set'] or group.get('host_member') != group['group']
                 or controller['remove_result'].get('prefix') != f"04280100{group['set']:02x}"):
        return dict(summary, outcome='fault_group_removal_unverified')
    if ((controller['remove_rc'], controller['remove_done'], controller['remove_status'], controller['remove_len'],
         controller['remove_set']) != (0, 1, 0, 1, group['set']) or
            group['phase'] not in (4, 8) or
            (group['deinit_rc'], group['removes'], group['host_gone']) != (0xffffffff, 1, 1)):
        return dict(summary, outcome='controller_group_removal_unverified')
    if 'raw_remove' in summary:
        raw = summary['raw_remove']
        if (raw.get('outcome'), raw.get('status'), raw.get('returned_set'), controller['remove_result']['length']) != (
                'command_complete', 0, group['set'], 5):
            return dict(summary, outcome='controller_group_raw_removal_unverified')
    if controller.get('version', 1) >= 4:
        if not summary['remove_dli_ingress'].get('matches_host_retirement'):
            return dict(summary, outcome='controller_group_dli_removal_unverified')
        tx = controller['remove_transport']
        framed = bytes((0xa1, 0x04, 0x28, 1, 0, group['set']))
        if (tx['calls'], tx['length'], tx['returns'], tx['status'], tx['wire']) != (1, 6, 1, 0, framed.hex()):
            return dict(summary, outcome='controller_group_removal_transport_send_unverified')
    if loss:
        return dict(summary, fault_remove_receipts=True, outcome='fault_group_command_and_host_removal_only')
    return dict(summary, confirmed=True, retired=True, outcome='native_controller_group_programmed_and_retired')


def verified_snapshot(directory, name, decode):
    raw = (directory/(name + '.bin')).read_bytes()
    receipt = json.loads((directory/'result.json').read_text())
    if sha(raw) != receipt[name + '_sha256']:
        raise ValueError(f'Hi3372 {name} snapshot hash mismatch')
    return decode(raw)


def inspect_open(uart, link, channel, member, allocation, *, ws63_role=1, query_media=False):
    """Report method acceptance, native link and physical retirement separately."""
    result = dict(confirmed=False, record=channel, member=member)
    if not channel['initialized'] or not link:
        return dict(result, outcome='native_open_not_started_or_parent_unverified')
    identity = (link['generation'], link['local_conn'])
    if ((channel['generation'], channel['connection']) != identity or channel['client'] != link['client_id'] or
            (channel['source'], channel['sink']) != (1, 2)):
        return dict(result, outcome='native_open_connection_or_endpoint_mismatch')
    bind, ready, retired, closed = native_channel_rows(uart)
    deferred, contract_ok, contract_at = release_response_contract(uart)
    result['ws63_rows'] = {tag: ws63_events(uart, tag) for tag in
        ('QUERY_NATIVE_OPEN_ARMED','SERVICE_CHANNEL_READY','SERVICE_CHANNEL_RETIRED','SERVICE_CHANNEL_FAULT_RETIRED',
         'CHANNEL_BUILD_RETIRED','SERVICE_MEDIA_REQUEST','SERVICE_MEDIA_REPLY','FAIL')}
    requests = [row for row in ws63_events(uart, 'PCM_CONFIG_SERVE') if row.get('request', '').startswith('02')]
    result['ssap_open'] = (channel['opened'] == 1 and channel['open'] ==
        dict(call_rc=0, responses=1, value='020201000200') and len(requests) == 1 and
        (requests[0].get('handle'), requests[0].get('error'), requests[0].get('request'), requests[0].get('response'),
         requests[0].get('irq')) == (str(channel['method']), '0', '02020102', '020201000200', '0'))
    owned_member = (member['initialized'] and (member['generation'], member['connection']) == identity and
        (member['set'], member['label'], member['handle']) == allocation and member['foreign'] == 0)
    result['hi3372_member_up'] = bool(owned_member and channel['member_up'] == 1 and
        (member['create_rc'], member['up'], member['failed'], member['host_linked']) == (0, 1, 0, 1))
    result['ws63_ready'] = (len(bind) == len(ready) == len(result['ws63_rows']['SERVICE_CHANNEL_READY']) == 1 and
        int(bind[0][1]) == int(ready[0][1]) == ws63_role and
        bind[0].start() < ready[0].start() and 0 <= int(ready[0][2]) < 256 and
        int(ready[0][3]) < 65536 and int(ready[0][3]) & 0xbb3f == 0x8000)
    transmit, reply = result['ws63_rows']['SERVICE_MEDIA_REQUEST'], result['ws63_rows']['SERVICE_MEDIA_REPLY']
    if query_media:
        # The additional deferred CONFIGURE/START/STOP transactions cannot
        # substitute for RELEASE. Preserve all rows for separate media review.
        transmit = [row for row in transmit if not row.get('value','').startswith(('03','04'))]
        reply = [row for row in reply if not row.get('value','').startswith(('01','03','04'))]
    result['ssap_release'] = (channel['released'] == 1 and channel['release'] ==
        dict(call_rc=0, responses=1, value='050201000200') and deferred and contract_ok and len(transmit) == len(reply) == 1 and
        (transmit[0].get('value'), transmit[0].get('handle'), transmit[0].get('irq'), transmit[0].get('error')) ==
        ('050201010201', str(channel['method']), '0', '0') and
        (reply[0].get('value'), reply[0].get('irq'), reply[0].get('error')) == ('050201000200', '0', '0') and
        transmit[0].get('epoch') == reply[0].get('epoch'))
    result['hi3372_member_retired'] = bool(owned_member and channel['member_retired'] == 1 and
        (member['down'], member['last_state'], member['host_clear']) == (1, 2, 1))
    result['ws63_retired'] = (len(ready) == len(retired) == len(closed) == 1 and
        0 <= contract_at < ready[0].start() < retired[0].start() < closed[0].start() and
        all(int(retired[0][part]) == expected for part, expected in ((1, 1), (2, 1), (3, 0))))
    complete = (not channel['pending'] and not channel['invalid'] and
                all(result[key] for key in ('ssap_open','hi3372_member_up','ws63_ready','ssap_release',
                                            'hi3372_member_retired','ws63_retired')))
    return dict(result, confirmed=complete, outcome='native_open_and_release_verified' if complete else 'native_open_or_release_incomplete')


def inspect_incoming_open(uart, link, channel, member, incoming):
    result = dict(confirmed=False, incoming=incoming)
    tags = ('APPLICATION_RADIO_ROLE', 'OPEN_ADMISSION_SAMPLE', 'LLCP_EVENT', 'FAIL',
            'SERVICE_CHANNEL_FAULT_RETIRED', 'PARENT_AUTH_RETIRED')
    result['ws63'] = {tag: ws63_events(uart, tag) for tag in tags}
    if not incoming['initialized'] or not link:
        return dict(result, outcome='incoming_member_not_armed_or_parent_unverified')
    generation = str(link['generation'])
    acknowledgments = [row for row in result['ws63']['LLCP_EVENT'] if row.get('opcode') == '34' and
                       row.get('event') == '1' and row.get('generation') == generation]
    result['ws63_establish_ack'] = (len(acknowledgments) == 1 and
                                    acknowledgments[0].get('result') == acknowledgments[0].get('irq') == '0')
    arm = (incoming['generation'], incoming['conn'], incoming['role_rc'], incoming['role'], incoming['register_rc'])
    result['fangge_armed'] = arm == (link['generation'], link['local_conn'], 0, 1, 0)
    group_error = inspect_configured_group(uart, 1, 1, open_trial=True)
    result['group_identity_confirmed'] = (incoming['set'], incoming['label']) == (1, 1) and group_error is None
    result['group_configuration_error'] = group_error
    handle = incoming['native_handle']
    native_request = ((incoming['native'], incoming['requests'], incoming['foreign'], incoming['early_state']) == (1, 1, 0, 0)
                      and 0 < handle <= 0xfff)
    standard = incoming['standard']
    result['incoming_identity_confirmed'] = (native_request and
        (not standard or (standard == 1 and incoming['standard_handle'] == handle)))
    allocation = (1, 1, handle) if result['incoming_identity_confirmed'] else None
    result['channel'] = inspect_open(uart, link, channel, member, allocation, ws63_role=0)
    accepted = (incoming['response_issued'], incoming['response_rc'], incoming['linked'], incoming['cleared']) == (1, 0, 1, 1)
    complete = (result['ws63_establish_ack'] and result['fangge_armed'] and result['group_identity_confirmed'] and
                result['incoming_identity_confirmed'] and accepted and result['channel']['confirmed'])
    return dict(result, confirmed=bool(complete), outcome='native_reverse_open_and_release_verified' if complete else
                'no_matching_controller_member_request' if not native_request else 'native_reverse_open_or_release_incomplete')


def inspect_fresh_pair(uart):
    tags = ('PAIR_REMOVE_REQUEST', 'PAIR_REMOVE_CONFIRMED', 'APPLICATION_RADIO_ROLE', 'QUERY_NATIVE_AUTH_ARMED')
    events = [(tag, row) for line in uart.splitlines() for tag in tags for row in ws63_events(line, tag)]
    observations = dict(events)
    complete = False
    if tuple(tag for tag, _ in events) == tags:
        request, removal, role, pairing = (row for _, row in events)
        complete = (request.get('initial_record') in ('0', '1') and request.get('accepted') == '1' and
                    (request.get('scope'), request.get('irq')) == ('only-test-peer', '0') and
                    tuple(removal.get(k) for k in ('api','callback','seen','native_absent','queues_quiet','foreign','irq')) ==
                    ('0','0','1','1','1','0','0') and role.get('actual') == role.get('expected') == '0' and
                    role.get('generation') == pairing.get('generation') and role.get('acb') == pairing.get('acb') and
                    tuple(pairing.get(k) for k in ('auth','enc','protection','initiator','irq')) == ('0','0','0','1','0'))
    return dict(confirmed=complete, observations=observations)


def configuration_receipt(audio):
    return dict(duplex_configuration=audio['confirmed'],
                duplex_configure_replies_verified=audio['outcome'] == 'duplex_configuration_confirmed',
                duplex_control_retired=audio.get('retirement', {}).get('confirmed', False),
                duplex_lifetime_outcome=audio['outcome'])


def inspect_reverse_vendor_b0(uart, parent, peer, configuration):
    """Report native TX acknowledgement, peer B1 ingress, and their distinct gates."""
    tx_rows = ws63_events(uart, 'QUERY_VENDOR_B0_TX')
    scopes = ws63_events(uart, 'QUERY_VENDOR_OPEN_RX_SCOPE')
    rows = ws63_events(uart, 'QUERY_VENDOR_OPEN_RX')
    result = dict(confirmed=False, outcome='b0_publication_unobserved', publication=tx_rows,
                  native_ack=False, lease_released=False, b1=[], receive_records=rows,
                  scope=scopes, rf_proven=False, iso_ready_proven=False)
    if len(tx_rows) != 1 or not parent:
        return result
    tx = tx_rows[0]
    identity = dict(generation=str(parent['generation']), acb=str(parent['acb']), irq='0')
    if (not all(tx.get(k) == v for k, v in identity.items()) or tx.get('version') != '1' or
            not re.fullmatch('[1-9][0-9]*', tx.get('serial', '')) or
            not re.fullmatch('[0-9a-f]{6}', tx.get('pid', '')) or tx['pid'] == '000000' or
            not re.fullmatch('[0-9a-f]{8}', tx.get('crc_seed', ''))):
        return dict(result, outcome='b0_publication_identity_unverified')
    ack = [r for r in ws63_events(uart, 'LLCP_EVENT') if r.get('opcode') == '176' and r.get('event') == '1']
    result['native_ack'] = (tx.get('native_ack') == '1' and ack == [dict(
        generation=identity['generation'], event='1', opcode='176', result='0', irq='0')])
    result['lease_released'] = tx.get('lease_released') == '1' and result['native_ack']
    if (len(scopes) != 1 or not all(scopes[0].get(k) == v for k, v in identity.items()) or
            scopes[0].get('count') != str(len(rows)) or scopes[0].get('overflow') != '0' or
            scopes[0].get('ignored') != '0'):
        return dict(result, outcome='b1_ingress_scope_unverified')
    if (not configuration or not peer or not re.fullmatch(r'\d{1,2}', tx.get('group', '')) or
            not re.fullmatch(r'\d{1,3}', tx.get('label', '')) or int(tx['group']) >= 32 or int(tx['label']) >= 240):
        return dict(result, outcome='b0_configuration_identity_unverified')
    for row in rows:
        expected = dict(identity, opcode='00b1', related='00b1', length='74', version='2',
                        role='0', protection=str(0xf00), peer=peer)
        if any(row.get(k) != v for k, v in expected.items()) or not re.fullmatch('[0-9a-f]{148}', row.get('pdu', '')):
            continue
        pdu = bytes.fromhex(row['pdu'])
        if pdu[:4] == bytes((0xb1, 0, 70, 0)) and pdu[4:6] == bytes((int(tx['group']), int(tx['label']))):
            result['b1'].append(row)
    result['confirmed'] = result['lease_released'] and len(result['b1']) == 1
    result['outcome'] = ('b0_ack_and_b1_ingress_confirmed' if result['confirmed'] else
                         'b1_unobserved_or_unmatched' if result['native_ack'] else 'b0_native_ack_unverified')
    return result


def inspect_incoming_label(label, fangge_parent, b0, authenticated):
    same_parent = bool(authenticated and label['armed'] and
                       fangge_parent['generation'] == label['generation'] and
                       fangge_parent['connection'] == label['conn'])
    ingress_matches = callback_matches = False
    if same_parent and b0['lease_released'] and len(b0['publication']) == 1:
        sent = b0['publication'][0]
        group, member = sent.get('group'), sent.get('label')
        body = bytes.fromhex(label['ingress_prefix'])
        # The pinned stock parser reads status/connection/group/label at
        # 0/1/5/6 before repacking them into the application callback.
        ingress_matches = (label['ingress'] == 1 and len(body) >= 7 and
                           (body[0], int.from_bytes(body[1:3], 'little'), str(body[5]), str(body[6])) ==
                           (0, label['conn'], group, member))
        callback_matches = (label['reports'] == 1 and
                (label['type'], label['info_present'], label['report_conn'], str(label['set']), str(label['label']),
                 label['parameters_present'], label['status']) == (0, 1, label['conn'], group, member, 1, 0))
    return dict(label, same_authenticated_parent=same_parent, matching_ingress=ingress_matches,
                matching_callback=callback_matches, host_delivery=ingress_matches and callback_matches)


def inspect_reverse_vendor_b2(uart, b0, incoming):
    publications = ws63_events(uart, 'QUERY_VENDOR_B2_TX')
    result = dict(confirmed=False, outcome='b2_publication_unobserved', publication=publications,
                  native_ack=False, lease_released=False, map_released=False, map_cancelled_by_parent=False,
                  peer_member_request=False)
    if len(publications) != 1 or publications[0].get('serial') == '0':
        return result
    p, = publications
    if not b0['lease_released'] or len(b0['publication']) != 1 or not b0['host_label']['host_delivery']:
        return dict(result, outcome='b2_authenticated_precursor_unverified')
    sent, = b0['publication']
    if (any(p.get(k) != sent.get(k) for k in ('generation','acb','irq')) or p.get('version') != '1' or
            p.get('precursor') != sent['serial'] or
            not all(re.fullmatch(r'[1-9]\d*', p.get(k,'')) for k in ('serial','reference','map_revision')) or
            int(p['serial']) != int(sent['serial'])+1 or
            not re.fullmatch(r'[0-9a-f]{72}', p.get('pdu','')) or
            not re.fullmatch(r'\d+', p.get('end_tick',''))):
        return dict(result, outcome='b2_publication_identity_unverified')
    wire = bytes.fromhex(p['pdu'])
    instant = int.from_bytes(wire[6:10], 'little')
    mask = 0x3fffffff
    channel = wire[11:21]
    if (wire[:6] != bytes((0xb2,0,33,int(sent['group']),int(sent['label']),0)) or
            instant > mask or int(p['end_tick']) != ((instant+28)&mask) or wire[10] or any(wire[21:]) or
            channel[0]&1 or channel[2]&0x40 or channel[9]&0xc0 or sum(n.bit_count() for n in channel)<2):
        return dict(result, outcome='b2_packet_unverified')
    result.update(instant=instant, channel_map=channel.hex())
    ack = [row for row in ws63_events(uart, 'LLCP_EVENT') if row.get('opcode') == '178' and row.get('event') == '1']
    result['native_ack'] = (p.get('native_ack') == '1' and ack == [dict(generation=p['generation'], event='1',
                                                                       opcode='178', result='0', irq='0')])
    result['lease_released'] = result['native_ack'] and p.get('lease_released') == '1'
    result['map_released'] = result['lease_released'] and p.get('map_released') == '1' and p.get('result') == '0'
    # R3's linked destructor clears the same binding's MAP hold before
    # native free. Successful close cannot clear a still-held map. The
    # one-binding bench can therefore distinguish cancellation on actual
    # parent destruction from successful in-window MAP release.
    if result['lease_released'] and p.get('map_released') == '0' and p.get('result') == '-4':
        terminal = ws63_events(uart, 'LLCP_END')
        down = ws63_events(uart, 'QUERY_RESPONDER_END')
        end = ws63_events(uart, 'END')
        result['map_cancelled_by_parent'] = (terminal == [
            dict(close='0',destroyed='1',queued='0',submitted='2',received='0')] and len(down)==len(end)==1 and
            down[0].get('generation')==p['generation'] and down[0].get('down')=='1' and
            down[0].get('state')=='98' and end[0].get('bound')=='1' and
            end[0].get('native_disconnect')=='1' and end[0].get('detach_failed')=='0')
    label = b0['host_label']
    # The pinned Host table dispatches 0x0038 to the IOB request callback.
    # The immutable receipt calls its 0x0038 counter "standard" and 0x003a
    # "native". Those field names are historical, not dispatch evidence.
    result['peer_member_request'] = (incoming['initialized'] and all((
        incoming['generation'] == label['generation'], incoming['conn'] == label['conn'],
        str(incoming['set']) == sent['group'], str(incoming['label']) == sent['label'],
        incoming['role_rc'] == 0, incoming['role'] == 1, incoming['register_rc'] == 0,
        incoming['standard'] == incoming['requests'] == 1, 0 < incoming['standard_handle'] <= 0xfff,
        incoming['foreign'] == 0, incoming['native'] == 0)))
    if result['peer_member_request']:
        result['peer_member_handle']=incoming['standard_handle']
    result['confirmed'] = result['peer_member_request'] and (result['map_released'] or result['map_cancelled_by_parent'])
    if result['confirmed']:
        result['outcome'] = ('protected_b2_ack_and_fangge_member_request_confirmed' if result['map_released'] else
                             'protected_b2_ack_and_member_request_with_parent_teardown')
    elif not result['native_ack']:
        result['outcome'] = 'b2_native_ack_unverified'
    elif not result['peer_member_request']:
        result['outcome'] = 'fangge_native_member_request_unobserved_or_unmatched'
    else:
        result['outcome'] = 'b2_ownership_retirement_unverified'
    return result


def inspect_fangge_b0_trace(trace, b0):
    """Attribute debug witnesses without treating a stop window as RF evidence."""
    lines = trace.decode(errors='replace').splitlines()
    stages = ('entry', 'cache', 'followup')
    armed = [line.removeprefix('B0_T_TRACE armed=') for line in lines if line.startswith('B0_T_TRACE armed=')]
    timed_out = [line.removeprefix('B0_T_TRACE timed_out=') for line in lines
                 if line.startswith('B0_T_TRACE timed_out=')]
    result = dict(outcome='b0_trace_unverified', dispatch=False, cache=False, followup=False,
                  armed=armed, timed_out=timed_out, rf_proven=False)
    if (lines.count('PEER_STAGE_OK=vendor-b0-t-boot-trace') != 1 or
            lines.count('OFFSET_TRACE cleanup=running') != 1 or armed != list(stages[:len(armed)]) or
            not armed or timed_out not in ([], armed[-1:])):
        return result
    if len(b0['publication']) != 1 or not b0['native_ack']:
        return dict(result, outcome='b0_trace_not_exercised_no_native_ack')
    report = b0['publication'][0]

    def rows(pattern):
        return [m for line in lines if (m := re.fullmatch(pattern, line))]

    entries = rows(r'B0_T_ENTRY pc=0x58f68 object=0x[0-9a-f]{8} parent_le=([0-9a-f]{4}) pdu=([0-9a-f]{120}) halt_ms=(\d+)')
    caches = rows(r'B0_T_CACHE pc=0x58ff6 env=0x[0-9a-f]{8} buffer=0x[0-9a-f]{8} pdu=([0-9a-f]{120}) halt_ms=(\d+)')
    followups = rows(r'B0_T_FOLLOWUP pc=0x58d54 destination=(0x[0-9a-f]{8}) event=0x00030061 body_length=(\d+) body_prefix=([0-9a-f]{20}) halt_ms=(\d+)')
    expected = len(armed) - len(timed_out)
    if [len(found) for found in (entries, caches, followups)] != [int(i < expected) for i in range(3)]:
        return result
    if not entries:
        return dict(result, outcome='b0_dispatch_unobserved_after_native_ack')
    parent, packet, halt = entries[0].groups()
    pdu = bytes.fromhex(packet)
    group = bytes((int(report['group']), int(report['label'])))
    pid = int(report['pid'], 16).to_bytes(3, 'little')
    crc = int(report['crc_seed'], 16).to_bytes(4, 'little')
    if (pdu[:6] != b'\xb0\0\x38\0'+group or pdu[9:15] != pid*2 or
            pdu[23:31] != crc*2 or pdu[33] != 1):
        return dict(result, outcome='b0_dispatch_identity_mismatch')
    result.update(dispatch=True, parent_le=parent, pdu=packet, halt_ms=dict(entry=int(halt)),
                  outcome='b0_cache_unobserved')
    if not caches:
        return result
    if caches[0][1] != packet:
        return dict(result, outcome='b0_cache_bytes_mismatch')
    result['halt_ms']['cache'] = int(caches[0][2])
    result.update(cache=True, outcome='b0_followup_unobserved')
    if not followups:
        return result
    destination, length, body, elapsed = followups[0].groups()
    prefix = bytes.fromhex(body)
    if (int(destination,16) != (0x7e0000 | int.from_bytes(bytes.fromhex(parent),'little')) or
            not 10 <= int(length) <= 52 or prefix[0] or prefix[2:4].hex() != parent or prefix[6:8] != group):
        return dict(result, outcome='b0_followup_identity_mismatch')
    result['halt_ms']['followup'] = int(elapsed)
    return dict(result, followup=True, outcome='b0_cache_and_followup_confirmed')


def inspect_member_readiness(b2, incoming, member):
    handle = b2.get('peer_member_handle')
    same_request = (handle is not None and incoming.get('standard_handle') == handle)
    response_issued = same_request and incoming.get('response_issued') == 1
    response_accepted = response_issued and incoming.get('response_rc') == 0
    member_matches = (same_request and member.get('initialized') and (member['handle'], member['generation'],
                      member['connection'], member['set'], member['label']) ==
                      (handle, incoming['generation'], incoming['conn'], incoming['set'], incoming['label']))
    return dict(handle=handle, response_issued=response_issued, response_accepted=response_accepted,
                matching_host_member=bool(member_matches),
                host_linked=bool(member_matches and incoming.get('linked') == member.get('up') == 1),
                controller_state_0x152_observed=False, update_label_issued=False)


def inspect_member_ready_trace(trace, b2, incoming, readiness):
    lines = trace.decode(errors='replace').splitlines()
    end = [line for line in lines if line.startswith('MEMBER_READY_TRACE mcpu_after=')]
    if (lines.count('B0_T_TRACE armed=member_ready') != 1 or
            lines.count('PEER_STAGE_OK=member-ready-boot-trace') != 1 or
            lines.count('OFFSET_TRACE cleanup=running') != 1 or len(end) != 1 or
            'authenticated 1' not in end[0] or 'allrunning 1' not in end[0]):
        raise ValueError('unverified member-state stop or debugger release')
    raw = [line for line in lines if line.startswith('MEMBER_READY ')]
    if not raw and lines.count('B0_T_TRACE timed_out=member_ready') == 1:
        return dict(outcome='post_state_set_stop_unobserved', matched=False)
    if len(raw) != 1 or any(line.startswith('B0_T_TRACE timed_out=') for line in lines):
        raise ValueError('ambiguous member-state trace')
    frame = re.fullmatch(r'MEMBER_READY pc=0x54d68 state=([a-f0-9]{4}) identity=([a-f0-9]{32}) '
                         r'group=([a-f0-9]{10}) slot_label=([a-f0-9]{2}) slot_flags=([a-f0-9]{2}) '
                         r'halt_ms=(\d+)', raw[0])
    if not frame:
        raise ValueError('invalid member-state trace record')
    state, identity, group, label, flags = (bytes.fromhex(field) for field in frame.groups()[:5])
    parent = int.from_bytes(identity[8:10], 'little')
    handle = int.from_bytes(identity[10:12], 'little') + 0xa0
    actual_state = int.from_bytes(state, 'little')
    b2_slot = bytes.fromhex(b2['publication'][0]['pdu'])[5] if b2['confirmed'] else None
    # The signed Controller reports the member ID from +1271 in the host
    # 0x0038 event. The separate +52 slot record has the selected short ID.
    matched = (b2['confirmed'] and readiness['response_accepted'] and readiness['matching_host_member'] and
               (parent, handle, group[0], identity[3], identity[12], label[0]) ==
               (incoming['conn'], readiness['handle'], incoming['set'], incoming['label'], 0xb2, b2_slot))
    ready = matched and actual_state == 0x152 and group[2] in (1,3) and group[4] == identity[1] == 1 and (
        flags[0]&1 and identity[14] == 0)
    return dict(outcome='stock_member_0x152_confirmed' if ready else 'stock_member_0x152_unverified',
                matched=matched, ready=bool(ready), parent=parent, handle=handle, state=actual_state,
                group=group.hex(), identity=identity.hex(), slot_id=label[0], slot_flags=flags.hex(),
                halt_ms=int(frame[6]))


def inspect_label_response(uart, station, b2, incoming, command, journal):
    result = dict(outcome='responder_label_work_unverified', command=command, journal=journal,
                  command_submitted=False, controller_accepted=False, matching_b4=False,
                  controller_report='not_observed', fangge_b4_tx='not_sampled',
                  controller_and_ingress_confirmed=False, confirmed=False)
    expected_identity = (incoming.get('generation'), incoming.get('conn'), b2.get('peer_member_handle'))
    if (not b2['confirmed'] or not command.get('initialized') or
            (command['generation'],command['conn'],command['handle']) != expected_identity or
            (command['submitted'],command['worker'],command['resolved'],command['queue_rc']) != (1,1,1,0) or
            not journal.get('complete') or
            (journal['generation'],journal['conn'],journal['handle'],journal['set']) != (*expected_identity,incoming['set'])):
        return result
    update = [row for row in journal['entries'] if row['opcode'] in (0xa810,0x2810)]
    outgoing = [row for row in update if row['stage'] in ('queue','send','send_return')]
    whole_b2 = bytes.fromhex(b2['publication'][0]['pdu'])
    group, label, slot = whole_b2[3:6]
    body = (bytes((group,slot,1)) + command['handle'].to_bytes(2,'little')).hex()
    if ([(row['stage'],row['opcode']) for row in outgoing] !=
            [('queue',0xa810),('send',0x2810),('send_return',0x2810)] or
            outgoing[0]['prefix'] != body or outgoing[1]['prefix'] != body or outgoing[2]['detail'] != 0):
        return dict(result,outcome='responder_0x2810_transport_unverified')
    result['command_submitted'] = True
    controller = [row for row in update if row['stage']=='ingress']
    result['controller_events'] = controller
    if controller and all(row['event_type'] in (1,2) and row['length']>=4 for row in controller):
        statuses = {row['status'] for row in controller}
        if len(statuses) == 1:
            status, = statuses
            result.update(controller_status=status, controller_accepted=status==0,
                          controller_report='accepted' if status==0 else 'rejected')
        else:
            result['controller_report'] = 'conflicting'
    elif controller:
        result['controller_report'] = 'invalid'
    ingress = result['receiver'] = inspect_vendor_open_ingress(
        uart,station,b2,expected_version='2',receiver_role=0,reverse_b2=True)
    replies = ingress.get('b4_entry_fields',[])
    result['matching_b4'] = (ingress['complete'] and len(replies)==1 and
                             (replies[0]['group'],replies[0]['label'],replies[0]['slot'])==(group,label,slot))
    if result['controller_report'] == 'rejected':
        result['outcome'] = 'responder_controller_rejected'
    elif not result['controller_accepted']:
        result['outcome'] = 'responder_controller_status_unverified'
    elif not result['matching_b4']:
        result['outcome'] = 'matching_b4_unobserved_at_309'
    else:
        # This capture mode has no FangGe TX trace. Report its positive
        # Controller and 309 ingress evidence without completing the B4 gate.
        result.update(outcome='fangge_b4_transmit_unverified', controller_and_ingress_confirmed=True)
    return result


def inspect_label_status_trace(trace,response,boundaries=None,*,primary='51f86',stage=None,alternate_pc='52066'):
    lines = trace.decode(errors='replace').splitlines()
    matches = [line for line in lines if line.startswith('LABEL_STATUS pc=')]
    armed = [line for line in lines if line.startswith('OFFSET_TRACE alternate=')]
    stage = stage or ('label-status-window' if boundaries is not None else 'label-status')
    arm = [line for line in lines if re.fullmatch(rf'LABEL_STATUS armed=0x{primary}(?: host_unix_ms=\d+)?',line)]
    if (lines.count(f'PEER_STAGE_OK={stage}-boot-trace') != 1 or
            lines.count('OFFSET_TRACE cleanup=running') != 1 or
            len(arm) != 1 or len(armed) != 1):
        return dict(confirmed=False,outcome='debug_observation_unverified')
    alternate = re.fullmatch(rf'OFFSET_TRACE alternate=0x{alternate_pc} index=\d+',armed[0]) is not None
    result = dict(alternate_armed=alternate)
    if boundaries is not None:
        result['parent_uart_boundaries'] = boundaries
        end = [item for line in lines if (item := re.fullmatch(r'LABEL_STATUS ended host_unix_ms=(\d+) retire=([01])',line))]
        start = re.fullmatch(rf'LABEL_STATUS armed=0x{primary} host_unix_ms=(\d+)',arm[0])
        result['covered_configure_to_retired_host_markers'] = bool(
            start and len(end)==1 and end[0][2]=='1' and 'configured' in boundaries and 'disconnected' in boundaries and
            int(start[1])*10**6<=boundaries['configured']['host_unix_ns']<=boundaries['disconnected']['host_unix_ns']<
            (int(end[0][1])+1)*10**6)
    if not matches:
        return dict(result,confirmed=False,outcome='status_call_unobserved')
    if len(matches) != 1:
        raise ValueError('multiple stock label status witnesses')
    witness = re.fullmatch(r'LABEL_STATUS pc=0x(51f86|52066) status=(\d+) '
                           r'raw_request=([0-9a-f]{12}) read_ms=(\d+)',matches[0])
    if not witness or (witness[1]!=primary and not (witness[1]==alternate_pc and alternate)):
        raise ValueError('invalid stock label status witness')
    raw = bytes.fromhex(witness[3])
    dli = (raw[:3]+raw[4:]).hex()
    journal = response.get('journal',{}).get('entries',[])
    sends = [row for row in journal if row['stage']=='send' and row['opcode']==0x2810]
    confirmed = (response['command_submitted'] and len(sends)==1 and sends[0]['prefix']==dli and
                 any(row['event_type']==1 and row['status']==int(witness[2])
                     for row in response.get('controller_events',[])))
    source = 'validator' if witness[1]=='51f86' else 'fallback'
    return dict(result,confirmed=confirmed,outcome=source if confirmed else 'status_identity_mismatch',
                pc='0x'+witness[1],status=int(witness[2]),raw_request=raw.hex(),
                read_ms=int(witness[4]))


def inspect_label_validator_trace(trace, response, incoming):
    lines = trace.decode(errors='replace').splitlines()
    if (lines.count('PEER_STAGE_OK=label-validator-window-boot-trace') != 1 or
            lines.count('OFFSET_TRACE cleanup=running') != 1):
        return dict(confirmed=False,outcome='validator_probe_incomplete')
    result = dict(confirmed=False,outcome='selected_member_unobserved')
    rows = [row for row in lines if row.startswith('LABEL_VALIDATOR pc=0x51cac ')]
    if len(rows)!=1:
        if not rows:
            returned = inspect_label_status_trace(trace,response,primary='51cac',
                                                  stage='label-validator-window',alternate_pc='51f86')
            if returned['confirmed'] and returned['status']==11:
                return dict(returned,outcome='rejected_before_selected_member')
        return result
    row = re.fullmatch(r'LABEL_VALIDATOR pc=0x51cac raw_request=([0-9a-f]{12}) state=([0-9a-f]{4}) '
                       r'parent_member=([0-9a-f]{8}) updated=([0-9a-f]{2}) read_ms=(\d+)',rows[0])
    if not row:
        raise ValueError('invalid selected member record')
    raw, state, ids, updated = map(bytes.fromhex,row.groups()[:4])
    parent = int.from_bytes(ids[:2],'little')
    handle = int.from_bytes(ids[2:],'little')+0xa0
    state = int.from_bytes(state,'little')
    sent = [item['prefix'] for item in response['journal'].get('entries',[])
            if item['stage']=='send' and item['opcode']==0x2810]
    matched = (response['command_submitted'] and (parent,handle)==(incoming['conn'],incoming['standard_handle']) and
               int.from_bytes(raw[4:],'little')==handle and sent==[(raw[:3]+raw[4:]).hex()])
    rejected = any(item['event_type']==1 and item['status']==11 for item in response.get('controller_events',[]))
    result.update(raw_request=raw.hex(),state=state,parent=parent,handle=handle,updated=updated[0],
                  matched=matched,read_ms=int(row[5]),validator_rejected=rejected)
    if not matched or not rejected:
        return dict(result,outcome='validator_identity_or_status_unverified')
    if updated[0] or state!=0x152:
        return dict(result,confirmed=True,outcome='member_already_updated' if updated[0] else 'member_state_not_ready')
    values = [entry[1] for item in lines if (entry := re.fullmatch(r'LABEL_VALIDATOR pc=0x51cc2 second_lookup=([01])',item))]
    result['second_lookup'] = int(values[0]) if len(values)==1 else None
    if values==['0']:
        return dict(result,confirmed=True,outcome='second_identity_lookup_rejected')
    return dict(result,outcome='later_validator_condition_unverified')


def inspect_label_origin_trace(trace,response):
    lines = trace.decode(errors='replace').splitlines()
    if (lines.count('PEER_STAGE_OK=label-origin-window-boot-trace')!=1 or
            lines.count('OFFSET_TRACE cleanup=running')!=1):
        return dict(confirmed=False,outcome='origin_probe_incomplete')
    rows = [line for line in lines if line.startswith('LABEL_ORIGIN pc=')]
    if len(rows)!=1:
        return dict(confirmed=False,outcome='origin_operand_unobserved')
    witness = re.fullmatch(r'LABEL_ORIGIN pc=0x51c86 raw_request=([0-9a-f]{12}) '
                           r'entry=([0-9a-f]{10}) compare=(\d+) read_ms=(\d+)',rows[0])
    if not witness:
        raise ValueError('invalid group origin witness')
    raw, group = map(bytes.fromhex,witness.groups()[:2])
    compare = int(witness[3])
    sent = [entry['prefix'] for entry in response['journal'].get('entries',[])
            if entry['stage']=='send' and entry['opcode']==0x2810]
    status_11 = any(item['event_type']==1 and item['status']==11 for item in response.get('controller_events',[]))
    matches = (response['command_submitted'] and sent==[(raw[:3]+raw[4:]).hex()] and
               (raw[0],raw[2])==(group[0],group[4]) and compare==(group[2]|2))
    rejected = matches and status_11 and compare==3
    return dict(confirmed=rejected,outcome='remote_group_origin_rejected' if rejected else 'origin_rejection_unverified',
                raw_request=raw.hex(),group_entry=group.hex(),origin=group[2],member_count=group[4],
                compare=compare,read_ms=int(witness[4]))


def review_incoming(trial, plan):
    fangge = trial/'observed-3372'
    ws63 = trial/'observe'
    receipt = json.loads((ws63/'result.json').read_text())
    raw = (ws63/'23121309.uart.bin').read_bytes()
    readiness = plan['signed'] in NATIVE_INCOMING_B2_IMAGES
    responder = plan['signed'] == NATIVE_INCOMING_RESPONSE_SIGNED
    initiator = readiness or plan['signed'] in VENDOR_B0_TRACE_PAIRS
    ws63_pair = (plan['ws63_signed'], plan['ws63_package'])
    b2_probe = ws63_pair == FANGGE_VENDOR_B2_ISOLATED_PAIR
    if (readiness != (plan.get('incoming_member_readiness') is True) or (readiness and not b2_probe) or
            responder != (plan.get('incoming_label_response') is True)):
        raise ValueError('member readiness requires both frozen applications')
    if b2_probe and (plan['signed'] not in (NATIVE_INCOMING_LABEL_SIGNED, *NATIVE_INCOMING_B2_IMAGES) or
            plan.get('vendor_b2_probe') is not True or
            (plan.get('rounds'),plan.get('retry'),plan.get('source_seconds'),plan.get('rf_samples')) != (1,0,0,0)):
        raise ValueError('long B2 requires its pinned one-round zero-media reverse pair')
    fresh_pairs = (FANGGE_NATIVE_OPEN_FRESH_PAIR, FANGGE_NATIVE_OPEN_FEATURE_PAIR,
                   *VENDOR_B0_TRACE_PAIRS.values(), FANGGE_VENDOR_B2_ISOLATED_PAIR)
    pairs = ((FANGGE_NATIVE_OPEN_PAIR_OWNER_PAIR, FANGGE_NATIVE_OPEN_PRE_BIND_PAIR, *fresh_pairs)
             if initiator else (FANGGE_NATIVE_OPEN_REVERSE_PAIR,))
    if ws63_pair not in pairs or sha(raw) != receipt['uart_sha256']:
        raise ValueError('reverse OPEN trial or UART hash mismatch')
    uart = raw[receipt['reset_boundary']['offset']:]
    b0_probe = b2_probe or ws63_pair in VENDOR_B0_TRACE_PAIRS.values()
    if b0_probe and not b2_probe and ws63_pair != VENDOR_B0_TRACE_PAIRS.get(plan['signed']):
        raise ValueError('B0 probe pair does not use the same address fixture')
    audio = (review_configuration(trial, plan['signed'], b0_probe=True, release_only=readiness) if b0_probe else
             review_configuration(trial, plan['signed']))
    evidence = audio['source']['services']
    link = evidence.get('hi3372_to_ws63')
    station = evidence.get('ws63_to_hi3372')
    security = {tag: ws63_events(uart, tag) for tag in ('QUERY_NATIVE_AUTH_ARMED', 'QUERY_NATIVE_AUTH_READY',
                                                       'FAIL', 'PARENT_MATERIAL_RETIRED', 'PARENT_AUTH_RETIRED')}
    security['fangge'] = {key: link[key] for key in ('pairing', 'authentication', 'verdict')} if link else {}
    armed = security['QUERY_NATIVE_AUTH_ARMED']
    security['pair_owner_verified'] = (not initiator or (len(armed) == 1 and armed[0].get('initiator') == '1' and
        bool(link) and link['pairing']['request'] == 'not_issued'))
    if ws63_pair in (FANGGE_NATIVE_OPEN_PRE_BIND_PAIR, *fresh_pairs):
        gate = [tag for line in uart.splitlines() for tag in ('QUERY_NATIVE_AUTH_ARMED', 'QUERY_SOURCE_BOUND')
                if ws63_events(line, tag)]
        security['pre_bind_order_verified'] = gate == ['QUERY_NATIVE_AUTH_ARMED', 'QUERY_SOURCE_BOUND']
        security['pair_owner_verified'] &= security['pre_bind_order_verified']
    if ws63_pair in fresh_pairs:
        security['fresh_pair'] = inspect_fresh_pair(uart)
        security['pair_owner_verified'] &= security['fresh_pair']['confirmed']
    parent = (inspect_parent(uart, station, open_trial=True, b0_probe=b0_probe)
              if station and station.get('generation') is not None else {})
    snapshot = parent.get('parent', {})
    auth = inspect_auth(uart, snapshot) if snapshot else {}
    channel = verified_snapshot(fangge, 'native-open', native_open_record)
    member = verified_snapshot(fangge, 'native-member', native_member_record)
    incoming = verified_snapshot(fangge, 'native-incoming', native_incoming_record)
    if b0_probe:
        configuration = configuration_receipt(audio)
        fangge_parent = verified_snapshot(fangge, 'native-parent', native_parent_record)
        b0 = inspect_reverse_vendor_b0(uart, snapshot, station.get('handoff_address') if station else None,
                                       configuration['duplex_configure_replies_verified'])
        authenticated = bool(security['pair_owner_verified'] and parent.get('ten_ms_parent_match') and
                             snapshot.get('role') == 0 and snapshot.get('protection') == 0xf00 and
                             fangge_parent.get('role_rc') == 0 and fangge_parent.get('role') == 1 and
                             auth.get('confirmed') and audio['confirmed'])
        protected = authenticated and b0['confirmed']
        if plan.get('vendor_b0_t') is True:
            observation = json.loads((fangge/'result.json').read_text())
            trace = (fangge/'vendor-b0-t-boot-trace.log').read_bytes()
            if (observation.get('vendor_b0_t_observation') is not True or
                    observation.get('vendor_b0_t_trace_sha256') != sha(trace) or observation.get('boot_exit') != 0 or
                    observation.get('snapshot_exit') != 0 or
                    not all(observation.get(key + '_live_code_info_sha256') for key in ('acpu','bt'))):
                raise ValueError('unverified B0 T trace or live code fingerprint')
            b0['t_trace'] = inspect_fangge_b0_trace(trace,b0)
        if plan['signed'] in (NATIVE_INCOMING_LABEL_SIGNED, *NATIVE_INCOMING_B2_IMAGES):
            observation = json.loads((fangge/'result.json').read_text())
            if not all(observation.get(key + '_live_code_info_sha256') for key in ('acpu','bt')):
                raise ValueError('incoming label observation requires live ACPU and Bluetooth identities')
            label = verified_snapshot(fangge, 'native-incoming-label', native_incoming_label_record)
            b0['host_label'] = inspect_incoming_label(label, fangge_parent, b0, authenticated)
        result = dict(confirmed=protected, outcome=b0['outcome'] if not b0['confirmed'] or protected else
                      'b0_b1_parent_lifetime_unverified', **configuration, parent=parent, auth=auth, security=security,
                    vendor_b0=b0, fangge_parent=fangge_parent, channel=channel, member=member, incoming=incoming,
                    source_seconds=0, rf_samples=0)
        if b2_probe:
            b2 = inspect_reverse_vendor_b2(uart,b0,incoming)
            result.update(vendor_b2=b2,confirmed=b2['confirmed'],outcome=b2['outcome'])
            if readiness:
                result.update(confirmed=False, member_readiness=inspect_member_readiness(b2, incoming, member))
                if b2['confirmed']:
                    result['outcome'] = 'controller_member_0x152_unverified'
                if plan.get('member_ready_trace') is True:
                    trace = (fangge/'member-ready-boot-trace.log').read_bytes()
                    if observation.get('member_ready_trace_sha256') != sha(trace):
                        raise ValueError('member-state trace differs from its capture receipt')
                    live = result['member_state_trace'] = inspect_member_ready_trace(
                        trace, b2, incoming, result['member_readiness'])
                    result['member_readiness']['controller_state_0x152_observed'] = live.get('ready',False)
                    if b2['confirmed']:
                        result['outcome'], result['confirmed'] = live['outcome'], live.get('ready',False)
                if responder:
                    precedent = plan['member_state_trial']
                    if precedent != 'hi3372-vendor-b4-member-state-20261208':
                        raise ValueError('label response requires the observed stock member state precedent')
                    previous = (trial.parent/precedent/'independent-r2.json').read_bytes()
                    if (sha(previous) != plan['member_state_sha256'] or
                            not json.loads(previous)['member_readiness']['controller_state_0x152_observed']):
                        raise ValueError('label response has no verified stock member state precedent')
                    command = verified_snapshot(fangge,'native-label-response',native_label_response_record)
                    journal = verified_snapshot(fangge,'native-member-hci',native_member_hci_record)
                    response = result['label_response'] = inspect_label_response(
                        uart,station,b2,incoming,command,journal)
                    probe = plan.get('label_gate_probe')
                    if probe in ('status','status-window','validator-window','origin-window'):
                        trace = (fangge/f'label-{probe}-boot-trace.log').read_bytes()
                        if observation.get('label_gate_trace_sha256') != sha(trace):
                            raise ValueError('label status trace differs from its capture receipt')
                        boundaries = None
                        if probe != 'status':
                            boundaries = json.loads((ws63/'label-status-boundaries.json').read_text())
                            offsets = label_status_boundaries(raw,receipt['reset_boundary']['offset'])
                            if offsets != {key: value['uart_offset'] for key,value in boundaries.items()}:
                                raise ValueError('label status boundaries do not match original UART bytes')
                        if probe=='validator-window':
                            response['validator_trace'] = inspect_label_validator_trace(trace,response,incoming)
                        elif probe=='origin-window':
                            response['origin_trace'] = inspect_label_origin_trace(trace,response)
                        else:
                            response['controller_status_call'] = inspect_label_status_trace(trace,response,boundaries)
                    result['member_readiness']['update_label_issued'] = response['command_submitted']
                    if b2['confirmed']:
                        result['outcome'],result['confirmed'] = response['outcome'],response['confirmed']
        return result
    opening = inspect_incoming_open(uart, link, channel, member, incoming)
    if ws63_pair == FANGGE_NATIVE_OPEN_FEATURE_PAIR:
        opening['peer_features'] = inspect_peer_features(uart, station)
    configuration = configuration_receipt(audio)
    fangge_parent = verified_snapshot(fangge, 'native-parent', native_parent_record)
    verified = (audio['confirmed'] and parent.get('ten_ms_parent_match') and snapshot.get('role') == 0 and
                snapshot.get('protection') == 0xf00 and not snapshot.get('map_pending') and auth.get('confirmed') and
                security['pair_owner_verified'] and
                opening['confirmed'] and fangge_parent.get('role_rc') == 0 and fangge_parent.get('role') == 1)
    if any(row.get('where') in ('query_native_auth', 'query_native_auth_arm', 'query_native_auth_start',
                                'query_native_auth_disconnected', 'pair_remove_begin', 'pair_remove_poll')
           for row in security['FAIL']):
        outcome = 'parent_security_failed_before_open'
    elif not audio['confirmed']:
        outcome = ('duplex_control_retirement_unverified' if configuration['duplex_configure_replies_verified']
                   else 'duplex_configuration_incomplete')
    elif opening['confirmed'] and not verified:
        outcome = 'protected_parent_unverified'
    else:
        outcome = opening['outcome']
    return dict(confirmed=bool(verified), outcome=outcome, **configuration,
                parent=parent, auth=auth, security=security, open=opening,
                fangge_parent=fangge_parent, source_seconds=0, rf_samples=0)


def labels_before_create(trace, command=0xa812):
    entries = trace.get('entries', ())
    sent = [i for i, row in enumerate(entries) if row['stage']=='send' and row['opcode']==0x280f]
    report = [i for i, row in enumerate(entries) if row['stage']=='label_report' and row['status']==0 and
              row['parameters_present']]
    create = [i for i, row in enumerate(entries) if row['stage']=='queue' and row['opcode']==command]
    return len(sent)==len(report)==len(create)==1 and sent[0]<report[0]<create[0]


def standard_create_status(trace, member):
    entries = trace.get('entries', ())
    queue = [i for i, row in enumerate(entries) if row['stage']=='queue' and row['opcode']==0xa803]
    tx = [i for i, row in enumerate(entries) if row['stage']=='send' and row['opcode']==0x2803]
    tx_done = [i for i, row in enumerate(entries) if row['stage']=='send_return' and row['opcode']==0x2803]
    rx = [row for row in entries if row['stage']=='ingress' and row['opcode']==0x2803]
    retired = [row for row in entries if row['stage']=='retire' and row['opcode']==0xa803]
    expected = None
    if member.get('initialized'):
        expected = (bytes((member['set'], 1)) + member['handle'].to_bytes(2, 'little') +
                    member['connection'].to_bytes(2, 'little')).hex()
    sent = bool(trace.get('complete') and expected and len(queue)==len(tx)==len(tx_done)==1 and
                queue[0]<tx[0]<tx_done[0] and entries[queue[0]]['prefix']==entries[tx[0]]['prefix']==expected and
                entries[tx_done[0]]['detail']==0 and
                not any(row['opcode'] in (0xa812,0x2812) for row in entries))
    result = dict(body=expected, transport_verified=sent, raw_status=None, ingress=rx, host_retired=retired)
    if not sent:
        return dict(result, outcome='standard_create_transport_unverified')
    if not rx:
        timeout = len(retired)==1 and retired[0]['detail']==0x102 and retired[0]['prefix']=='0d0003280000'
        return dict(result, outcome='host_command_timeout' if timeout else 'no_observed_controller_status')
    if (len(rx)!=1 or rx[0]['event_type']!=1 or rx[0]['length']!=4 or
            len(rx[0]['prefix'])!=8 or not rx[0]['prefix'].startswith('0328') or
            not 0<=rx[0]['status']<=255 or int(rx[0]['prefix'][6:],16)!=rx[0]['status']):
        return dict(result, outcome='unexpected_controller_event')
    status = rx[0]['status']
    return dict(result, raw_status=status, outcome='controller_rejected' if status else 'command_status_accepted')


def inspect_open_ingress(uart):
    scopes = ws63_events(uart, 'QUERY_OPEN_RX_SCOPE')
    rows = ws63_events(uart, 'QUERY_OPEN_RX_HEADER')
    if len(scopes) != 1:
        return dict(complete=False, outcome='controller_ingress_scope_unverified', scope=scopes, headers=rows)
    scope = scopes[0]
    valid = (scope.get('version') == '1' and scope.get('scope') == 'controller-llcp-entry' and
             scope.get('irq') == scope.get('overflow') == '0' and scope.get('count') == str(len(rows)) and
             len(rows) <= 8)
    decisions = {'1': 'original_receiver', '2': 'security_rejected', '3': 'invalid_envelope',
                 '4': 'identity_or_role_rejected', '5': 'queue_full', '6': 'queued'}
    result = dict(complete=valid, scope=scope, headers=rows, establish=[], other=[])
    for row in rows:
        decision = decisions.get(row.get('decision'))
        if row.get('version') != '1' or row.get('irq') != '0' or decision is None:
            result['complete'] = False
        owned = row.get('generation') == scope.get('generation') and row.get('acb') == scope.get('acb')
        key = 'establish' if row.get('opcode') == '0022' and owned else 'other'
        result[key].append(dict(row, decision_name=decision, owned=owned))
    result['outcome'] = ('controller_ingress_incomplete' if not result['complete'] else
                         'establish_observed_at_entry' if result['establish'] else
                         'establish_not_observed_at_entry')
    return result


def inspect_vendor_open_ingress(uart, station, open_state, *, expected_version=None, receiver_role=1, reverse_b2=False):
    """One protected parent and its received PDUs, before native validation."""
    scopes = ws63_events(uart, 'QUERY_VENDOR_OPEN_RX_SCOPE')
    rows = ws63_events(uart, 'QUERY_VENDOR_OPEN_RX')
    result = dict(complete=False, outcome='vendor_capture_unverified', scopes=scopes, records=[],
                  native_acceptance_proven=False, rf_proven=False)
    gate = 'confirmed' if reverse_b2 else 'ssap_open'
    if len(scopes) != 1 or not station or not open_state.get(gate) or receiver_role not in (0,1):
        return result
    scope = scopes[0]
    version = scope.get('version')
    related_opcodes = (0xb0, 0xb1, 0xb2, 0xb4) if version == '2' else (0xb2, 0xb4)
    packet_limit = 64 if version == '2' else 59
    parent = dict(generation=str(station['generation']), acb=scope.get('acb'), irq='0')
    protection = str(0x0f00)
    role = str(receiver_role)
    marker = 'QUERY_VENDOR_B2_TX' if reverse_b2 else 'QUERY_NATIVE_OPEN_ARMED'
    order = ('LLCP_BOUND', 'QUERY_NATIVE_AUTH_READY', marker, 'QUERY_VENDOR_OPEN_RX_SCOPE')
    observed = [(tag, row) for line in uart.splitlines() for tag in order for row in ws63_events(line, tag)]
    if (not re.fullmatch(r'[0-9]+', parent['acb'] or '') or
            [tag for tag, _ in observed] != list(order) or
            not all(all(row.get(k) == v for k, v in parent.items() if k != 'irq' or tag != 'LLCP_BOUND')
                    for tag, row in observed) or
            observed[0][1].get('role') != role or
            (not reverse_b2 and observed[2][1].get('role') != role) or
            any(observed[1][1].get(k) != v for k, v in dict(sealed='1', pair_seen='1', protection=protection).items()) or
            version not in ('1', '2') or (expected_version and version != expected_version) or
            scope.get('scope') != 'protected-parent-controller-entry' or
            len(rows) > 4 or scope.get('count') != str(len(rows)) or scope.get('ignored') != '0' or
            scope.get('overflow') != '0'):
        return result
    for index, row in enumerate(rows):
        value = row.get('pdu', '')
        if not re.fullmatch(rf'(?:[0-9a-f]{{2}}){{3,{packet_limit}}}', value):
            return result
        pdu = bytes.fromhex(value)
        opcode = int.from_bytes(pdu[:2], 'little')
        if opcode in related_opcodes:
            related = opcode
        elif (opcode, len(pdu)) in ((3, 6), (0x0c, 5)):
            related = int.from_bytes(pdu[3:5], 'little')
        else:
            return result
        expected = dict(parent, version=version, index=str(index), role=role, protection=protection,
                        peer=station.get('handoff_address'), length=str(len(pdu)), opcode=f'{opcode:04x}',
                        related=f'{related:04x}')
        header_size = 4 if opcode in (0xb0, 0xb1) else 3
        if (not expected['peer'] or any(row.get(k) != v for k, v in expected.items()) or
                row.get('peer_type') not in ('0', '1') or not re.fullmatch(r'[0-9]+', row.get('reference', '')) or
                len(pdu) < header_size or int.from_bytes(pdu[2:header_size], 'little') != len(pdu)-header_size or
                related not in related_opcodes):
            return result
        result['records'].append(row)
    proposals = [r for r in result['records'] if r['opcode'] == '00b2' and r['length'] == '36']
    replies = []
    for row in result['records']:
        if row['opcode'] != '00b4':
            continue
        pdu = bytes.fromhex(row['pdu'])
        if len(pdu) != 10 or int.from_bytes(pdu[6:10], 'little') >= 1 << 30:
            return dict(result, outcome='vendor_b4_envelope_unverified')
        replies.append(dict(index=int(row['index']), group=pdu[3], label=pdu[4], slot=pdu[5],
                            instant=int.from_bytes(pdu[6:10], 'little')))
    if replies:
        result['b4_entry_fields'] = replies
    if version == '2':
        precursors = [r for r in result['records'] if r['opcode'] == '00b0']
        single_member = [r for r in precursors if r['length'] == '60' and r['pdu'][66:68] == '01']
        result['precursors_at_entry'] = len(precursors)
        result['b1_at_entry'] = sum(r['opcode'] == '00b1' for r in result['records'])
        result['preceding_b0_identity_matches'] = [
            dict(b2_index=int(b2['index']), b0_indexes=[int(b0['index']) for b0 in single_member
                 if int(b0['index']) < int(b2['index']) and b0['pdu'][8:12] == b2['pdu'][6:10]])
            for b2 in proposals]
    return dict(result, complete=True, long_proposals=len(proposals), b4_received_at_309=len(replies),
                outcome='vendor_long_proposal_at_entry' if proposals else 'vendor_long_proposal_unobserved')


def inspect_local_label_update(trace, opening, controller):
    """Join a local-group Host command, stock pre-ROM handoff and protected peer ingress.

    Neither a controller status nor the pre-ROM call alone proves delivery.
    The two devices have separate parent handle and generation namespaces.
    """
    log = trace.decode(errors='replace').splitlines()
    armed = 'B4_TX_TRACE armed=0x6aa92'
    resumed = ('OFFSET_TRACE cleanup=running' in log and
               any(line.startswith('B2_SCHEDULE mcpu_after=') and 'allrunning 1' in line for line in log) and
               'PEER_STAGE_OK=b4-tx-boot-trace' in log)
    hits = [line for line in log if line.startswith('B4_TX_HANDOFF')]
    report = dict(confirmed=False, command_submitted=False, controller_status=None, host_retired=False,
                  trace_armed=log.count(armed)==1, trace_restored=resumed, handoff_hits=len(hits),
                  tx_handoff=False, peer_entry=False, matching_b4=False, rf_proven=False, ack_proven=False)
    member = opening['member']
    journal = opening['member_hci']
    returned = controller.get('set_dli_ingress', {})
    if not (opening.get('ssap_open') and opening.get('hi3372_member_up') and opening.get('label_before_create')
            and controller.get('configured') and controller['set_opcode']==0x2811
            and returned.get('matches_host_retirement') and journal.get('complete')
            and (returned.get('returned_set'),returned.get('returned_member_handle'))==(8,member['handle'])
            and (journal['generation'],journal['conn'],journal['set'],journal['handle'])==
                (member['generation'],member['connection'],8,member['handle'])
            and (member['set'],member['label'],member['foreign'])==(8,0,0)):
        return dict(report,outcome='local_member_identity_unverified')
    rows = journal['entries']
    parent, handle = member['connection'], member['handle']
    identity = bytes((8,0,0))
    update = bytes((8,0,1)) + handle.to_bytes(2,'little')
    commands = ((0x280f, bytes((8,1))+handle.to_bytes(2,'little')+parent.to_bytes(2,'little')),
                (0x2812, update+parent.to_bytes(2,'little')), (0x2810, update))
    up = [i for i,r in enumerate(rows) if r['stage']=='member_callback' and r['detail']==1]
    api = [r['detail'] for r in rows if r['stage']=='update_return']
    report.update(api_returns=api, expected_request=update.hex())
    positions = []
    for opcode, body in commands:
        indexes = [i for i,r in enumerate(rows) if r['opcode'] in (opcode,opcode|0x8000)
                   and r['stage'] in ('queue','send','send_return')]
        if len(indexes)!=3:
            return dict(report,outcome=f'local_{opcode:#x}_transport_unverified')
        q,s,done = (rows[i] for i in indexes)
        if ([(r['stage'],r['opcode']) for r in (q,s,done)]!=
                [('queue',opcode|0x8000),('send',opcode),('send_return',opcode)] or
                any((r['length'],r['prefix'])!=(len(body),body.hex()) for r in (q,s)) or done['detail']):
            return dict(report,outcome=f'local_{opcode:#x}_transport_mismatch')
        positions.append(indexes)
    if (api!=[0] or len(up)!=1 or not positions[0][1]<positions[1][0]<positions[1][1]<up[0]<positions[2][0]
            or any(r['stage']=='member_callback' for r in rows[up[0]+1:positions[2][0]])):
        return dict(report,outcome='local_update_after_link_unverified')
    report['command_submitted'] = True
    events = [(i,r) for i,r in enumerate(rows) if r['opcode']==0x2810 and r['stage']=='ingress']
    retired = [(i,r) for i,r in enumerate(rows) if r['opcode']==0xa810 and r['stage']=='retire']
    report.update(controller_events=[r for _,r in events],host_events=[r for _,r in retired])
    if len(events)==1:
        index,event = events[0]
        raw = bytes.fromhex(event['prefix'])
        if (positions[2][1]<index and event['event_type']==1 and event['length']==len(raw)==4 and
                raw[:2]==b'\x10\x28' and raw[3]==event['status']):
            report['controller_status'] = raw[3]
            report['host_retired'] = len(retired)==1 and index<retired[0][0] and retired[0][1]['detail']==raw[3]

    handoff = None
    if len(hits)==1 and report['trace_armed'] and resumed and log.index(armed)<log.index(hits[0])<log.index('OFFSET_TRACE cleanup=running'):
        match = re.fullmatch(r'B4_TX_HANDOFF version=1 pc=0x6aa92 parent=(\d+) member=(\d+) '
                             r'sender=0x([0-9a-f]{8}) receiver=0x([0-9a-f]{8}) packet=0x([0-9a-f]{8}) '
                             r'pdu=([0-9a-f]{20}) halt_read_ms=(\d+)',hits[0])
        if match:
            wire = bytes.fromhex(match[6])
            report.update(pre_rom=wire.hex(),halt_read_ms=int(match[7]),packet_address=match[5])
            if ((int(match[1]),int(match[2])+0xa0,int(match[3],16),int(match[4],16))==
                    (parent,handle,0x7f0000|parent,0x450000|parent) and 0x10000<=int(match[5],16)<=0x20000-10 and
                    wire[:2]==b'\xb4\0' and wire[2] in (0,7) and wire[3:6]==identity and
                    int.from_bytes(wire[6:],'little')<1<<30):
                handoff = wire
                report['tx_handoff'] = True

    ingress = opening['vendor_ingress']
    proposals = [r for r in ingress['records'] if r['opcode']=='00b2']
    replies = [r for r in ingress['records'] if r['opcode']=='00b4']
    links = ingress.get('preceding_b0_identity_matches',[])
    if (ingress['complete'] and len(proposals)==len(replies)==len(links)==1 and len(links[0]['b0_indexes'])==1
            and int(proposals[0]['index'])<int(replies[0]['index'])):
        b2, b4 = (bytes.fromhex(r['pdu']) for r in (proposals[0],replies[0]))
        report.update(peer_pdu=b4.hex(), b2_instant=int.from_bytes(b2[6:10],'little'),
                      b4_instant=int.from_bytes(b4[6:],'little'))
        report['peer_entry'] = (len(b2)==36 and b2[3:6]==b4[3:6]==identity and
                                len(b4)==10 and b4[:3]==b'\xb4\0\x07' and report['b4_instant']<1<<30)
        # The LLCP length is finalized downstream of the captured call site.
        report['matching_b4'] = bool(report['peer_entry'] and handoff and handoff[3:]==b4[3:])
    checks = ((report['controller_status'] is not None,'controller_status_unverified'),
              (report['controller_status']==0,'controller_rejected'),
              (report['tx_handoff'],'stock_handoff_unverified'),
              (report['peer_entry'],'peer_b4_unverified'),
              (report['matching_b4'],'b4_handoff_entry_mismatch'),
              (report['host_retired'],'host_retirement_unverified'))
    for passed, reason in checks:
        if not passed:
            return dict(report,outcome=reason)
    return dict(report,confirmed=True,outcome='local_label_b4_handoff_and_peer_entry_verified')


def inspect_vendor_context(uart, ingress):
    """Check task admission and retirement against the independent ingress bytes."""
    rows = ws63_events(uart, 'QUERY_VENDOR_CONTEXT')
    result = dict(confirmed=False, outcome='vendor_context_unverified', records=rows)
    if len(rows) != 1 or not ingress['complete']:
        return result
    links = ingress.get('preceding_b0_identity_matches', [])
    if len(links) != 1 or len(links[0]['b0_indexes']) != 1:
        return result
    b0 = ingress['records'][links[0]['b0_indexes'][0]]
    b2 = ingress['records'][links[0]['b2_index']]
    precursor = bytes.fromhex(b0['pdu'])
    proposal = bytes.fromhex(b2['pdu'])
    if len(precursor) != 60 or len(proposal) != 36:
        return result  # A short little-endian slice would invent zero high bits.
    identity = dict(generation=b2['generation'], acb=b2['acb'], group=str(precursor[4]), label=str(precursor[5]))
    # Complete B0 bits 400..412 and 413..425. PDU starts at 426.
    sdu_pair = int.from_bytes(precursor[50:54], 'little')
    g_sdu, t_sdu = sdu_pair & 0x1fff, (sdu_pair >> 13) & 0x1fff
    ticks = int.from_bytes(precursor[6:8], 'little')
    if (ticks, g_sdu, t_sdu, proposal[5]) != (80, 320, 320, 0):
        return dict(result, outcome='vendor_context_profile_mismatch')
    expected = dict(identity, version='1', precursor='1', proposal='1', member=str(proposal[5]),
        instant=str(int.from_bytes(proposal[6:10], 'little')), ticks=str(ticks),
        sdu_g=str(g_sdu), sdu_t=str(t_sdu), rejected='0', duplicates='0', error='0', retired='1', irq='0')
    if any(rows[0].get(k) != value for k, value in expected.items()):
        return dict(result, expected=expected, outcome='vendor_context_report_mismatch')
    return dict(result, confirmed=True, outcome='matching_vendor_context_retired')


def inspect_vendor_map_coverage(uart, context):
    """Audit the protected T entry only. A delegation is not a native outcome."""
    scope = ('version generation acb group label entries stale short outside unprotected protected '
             'delegated armed after_b2 overflow irq')
    counts = ('version generation acb op13 ref13 bad13 op209 ref209 len209 not35 decl209 not32 '
              'r03_13 r0c_13 r03_209 r0c_209 r03_203 r0c_203 bad_reply irq')
    report = dict(complete=False, scope='T LLCP ingress until retirement only, no TX or acceptance claim')
    if not context.get('confirmed') or len(context['records']) != 1:
        return dict(report, outcome='unbound_context')
    parent = context['records'][0]
    records = []
    for tag, fields in (('QUERY_VENDOR_MAP_SCOPE', scope.split()), ('QUERY_VENDOR_MAP_RX', counts.split())):
        rows = ws63_events(uart, tag)
        if len(rows) != 1:
            return dict(report, outcome='missing_or_repeated_' + tag)
        row, = rows
        prefix = b'[AUDIOCTRL] ' + tag.encode() + b' '
        if (list(row) != fields or any(not re.fullmatch(r'0|[1-9][0-9]{0,9}', v) for v in row.values())
                or prefix+' '.join(f'{k}={v}' for k,v in row.items()).encode() not in uart.splitlines()):
            return dict(report, outcome='invalid_record')
        if (row['version'] != '1' or row['irq'] != '0' or
                any(row[k] != parent[k] for k in ('generation','acb','group','label') if k in row)):
            return dict(report, outcome='identity_mismatch')
        values = {k:int(v) for k,v in row.items()}
        if any(v > (0xffffffff if k in ('generation','ref13','ref209') else
                    255 if k == 'decl209' else 65535) for k,v in values.items()):
            return dict(report, outcome='out_of_range')
        records.append(values)
    s, c = records
    report.update(ledger=s, observations=c)
    if s['overflow']:
        return dict(report, outcome='overflow')
    related = sum(v for k,v in c.items() if k.startswith(('r03_', 'r0c_')))

    def matches_first(bad, mismatch):
        # One of the observations is the retained first record.
        return 0 <= bad-int(mismatch) <= c['op209']-1

    if (s['entries'] != sum(s[k] for k in ('stale','short','outside','unprotected','protected'))
            or not s['after_b2'] <= s['armed'] <= s['protected'] <= s['entries']
            or not c['op13'] + c['op209'] + related + c['bad_reply'] <= s['delegated'] <= s['protected']-2
            or s['armed'] < 2 or c['bad13'] > c['op13'] or max(c['not32'],c['not35']) > c['op209']
            or (not c['op13'] and c['ref13'])
            or (not c['op209'] and any(c[k] for k in ('ref209','len209','decl209')))
            or (c['op209'] and (c['len209'] < 3 or
                not matches_first(c['not35'], c['len209'] != 35) or
                not matches_first(c['not32'], c['decl209'] != 32)))):
        return dict(report, outcome='inconsistent_counters')
    if s['entries'] != s['protected'] or c['bad_reply']:
        return dict(report, outcome='partial_coverage')
    return dict(report, complete=True, outcome='observed_0209' if c['op209'] else 'no_0209_in_covered_entries')


def inspect_b2_queue(uart, ingress, context):
    """Measure only the 309 accepted B2 FIFO interval on its own TCXO."""
    rows = ws63_events(uart, 'QUERY_VENDOR_INGRESS')
    result = dict(confirmed=False, outcome='b2_queue_unverified', records=rows)
    if not context['confirmed'] or len(rows) != 1:
        return result
    # inspect_vendor_context already required a unique authenticated B0/B2
    # pair, the same group/label/slot/instant and no rejected or duplicate PDU.
    ctx, = context['records']
    link, = ingress['preceding_b0_identity_matches']
    b2 = ingress['records'][link['b2_index']]
    row, = rows
    expected = {key:ctx[key] for key in ('generation', 'acb', 'group', 'label', 'instant')}
    expected.update(version='1', slot=ctx['member'], queued_ref=b2.get('reference'), valid='1', irq='0')
    fields = set(expected) | {'queued_us','taken_us','taken_ref'}
    line, = (line for line in uart.splitlines() if line.startswith(b'[AUDIOCTRL] QUERY_VENDOR_INGRESS '))
    if (set(row) != fields or len(line.split()) != len(fields)+2 or
            any(row.get(key) != value for key, value in expected.items())):
        return result
    for name, bits in (('queued_ref',32), ('taken_ref',32), ('queued_us',64), ('taken_us',64)):
        value = row.get(name, '')
        if not re.fullmatch('[0-9]{1,20}', value) or not 0 < int(value) < 1 << bits:
            return result
    wait = int(row['taken_us']) - int(row['queued_us'])
    # This parent sequence faults at UINT32_MAX instead of wrapping.
    if wait < 0 or int(row['taken_ref']) < int(row['queued_ref']):
        return result
    return dict(result, confirmed=True, outcome='b2_fifo_interval_only', queue_us=wait)


def inspect_vendor_radio(uart, ingress, context, *, require_crc=False):
    """Bind the conditional local result to the independently retained B0/B2."""
    rows = ws63_events(uart, 'QUERY_VENDOR_RADIO')
    maps = ws63_events(uart, 'QUERY_VENDOR_RADIO_MAP')
    result = dict(confirmed=False, outcome='vendor_radio_unverified', profile=rows, maps=maps,
                  installed=False)
    if not context['confirmed'] or len(rows) != 1 or len(maps) != 1:
        return result
    if require_crc and rows[0].get('version') != '3':
        return dict(result, outcome='vendor_radio_crc_profile_missing')
    link, = ingress['preceding_b0_identity_matches']
    b0_index, = link['b0_indexes']
    b0 = bytes.fromhex(ingress['records'][b0_index]['pdu'])
    b2 = bytes.fromhex(ingress['records'][link['b2_index']]['pdu'])
    packed = int.from_bytes(b0, 'little')
    row, map_row = rows[0], maps[0]
    identity = {key: context['records'][0][key] for key in ('generation', 'acb')}
    identity.update(version='1', irq='0')
    pid = b0[9:12]
    if not any(pid) or pid != b0[12:15] or b2[10] & 7:
        return dict(result, outcome='vendor_radio_identity_mismatch')
    expected = dict(identity, pid=f"{int.from_bytes(pid, 'little'):06x}")
    bandwidth = 0
    if row.get('version') in ('2', '3'):
        bandwidth = b0[49] & 3
        if b0[48] != 0 or bandwidth not in (0, 1) or b0[49] != (0xf0 | bandwidth | (bandwidth << 2)):
            return dict(result, outcome='vendor_radio_phy_mismatch')
        expected.update(version=row['version'], frame='0', bw=str(bandwidth), pilot='3')
    if row.get('version') == '3':
        crc_rows = ws63_events(uart, 'QUERY_VENDOR_RADIO_CRC')
        g, t = (int.from_bytes(b0[n:n+4], 'little') for n in (23, 27))
        if b0[31] & 3 or g != t:
            return dict(result, outcome='vendor_radio_crc_profile_mismatch')
        crc_expected = dict(identity, type='0', raw_g=f'{g:08x}', raw_t=f'{t:08x}',
                            initial=f'{g & 0xffffff:06x}')
        if len(crc_rows) != 1 or any(crc_rows[0].get(k) != v for k, v in crc_expected.items()):
            return dict(result, outcome='vendor_radio_crc_report_mismatch')
        result['crc'] = dict(type=0, raw=[g,t], initial=g & 0xffffff, installed=False)
    for field, starts, width, required in (
            ('period', (120, 140), 20, 10000), ('pdu', (426, 439), 13, 327),
            ('slot', (452, 464), 9, None if bandwidth else 24)):
        for direction, bit in zip(('g', 't'), starts):
            value = (packed >> bit) & ((1 << width)-1)
            if not value or (required is not None and value != required):
                return dict(result, outcome='vendor_radio_profile_mismatch')
            expected[f'{field}_{direction}'] = str(value)
    if (any(row.get(k) != v for k, v in expected.items()) or
            any(map_row.get(k) != v for k, v in dict(identity, peer=b2[11:21].hex()).items()) or
            not re.fullmatch(r'[1-6]', row.get('stage', '')) or
            not re.fullmatch(r'(?:0|-[0-9]+)', row.get('result', '')) or
            (row['stage'] == '6') != (row['result'] == '0') or
            not all(re.fullmatch(r'[0-9]+', map_row.get(k, ''))
                    for k in ('local_begin', 'phase_us', 'ref', 'reservation', 'revision', 'effective')) or
            not re.fullmatch(r'[0-9a-f]{20}', map_row.get('parent_sed', ''))):
        return dict(result, outcome='vendor_radio_report_mismatch')
    if row['stage'] == '6' and (not all(int(map_row[k]) for k in ('ref', 'reservation', 'revision')) or
                                not any(bytes.fromhex(map_row['parent_sed']))):
        return dict(result, outcome='vendor_radio_missing_map_evidence')
    if bandwidth:
        slots = tuple(int(expected[f'slot_{direction}']) for direction in ('g', 't'))
        if ((min(slots) < 13 or sum(slots) > 80) and row['stage'] != '1' or
                row['stage'] in ('5', '6') and int(map_row['reservation']) != sum(slots) + 4):
            return dict(result, outcome='vendor_radio_peer_slots_not_preserved')
    return dict(result, confirmed=True, outcome='conditional_match' if row['stage'] == '6' else 'conditional_block',
                stage=int(row['stage']), result=int(row['result']))


def inspect_vendor_crc_init(trace, opening):
    """Attribute one child constructor readback to the protected B0 transaction."""
    lines = trace.splitlines()
    samples = [line for line in lines if line.startswith(b'B0_CRC_INIT ')]
    result = dict(confirmed=False, outcome='vendor_crc_init_unobserved', rf_verified=False)
    if not samples:
        return result
    cleanup = b'OFFSET_TRACE cleanup=running'
    completed = b'PEER_STAGE_OK=crc-init-boot-trace'
    if (len(samples) != 1 or lines.count(cleanup) != 1 or lines.count(completed) != 1 or
            not lines.index(samples[0]) < lines.index(cleanup) < lines.index(completed)):
        return dict(result, outcome='vendor_crc_init_capture_incomplete')
    match = re.fullmatch(rb'B0_CRC_INIT version=1 pc=0x3e410 sed=0x([0-9a-f]{8}) child=([0-9a-f]{12}) '
                         rb'group=([0-9a-f]{8}) params=([0-9a-f]{12}) seed=([0-9a-f]{6}) '
                         rb'select=([0-9a-f]{4}) high=([0-9a-f]{2}) halt_read_ms=(\d{1,8})',samples[0])
    if not match:
        return dict(result, outcome='vendor_crc_init_capture_malformed')
    address = int(match[1],16)
    child, group, params, seed, select, high = (bytes.fromhex(item.decode()) for item in match.groups()[1:7])
    parent = int.from_bytes(child[2:4], 'little')
    index = int.from_bytes(child[4:6], 'little')
    raw = int.from_bytes(params[2:], 'little')
    result.update(sed=address, native_member_index=index, native_parent=parent, group=list(group[:2]),
                  selectors=list(params[:2]), seed_raw=raw, seed_install=int.from_bytes(seed,'little'),
                  sed_select=(int.from_bytes(select,'little')>>15)&1, fourth_byte=high[0],
                  halt_read_ms=int(match[8]))
    if (address & 1 or not 0x59810000 <= address <= 0x59820000-226 or
            params[:2] != b'\0\0' or result['sed_select'] or seed != params[2:5]):
        return dict(result, outcome='vendor_crc_init_readback_mismatch')
    stock = opening['member']
    context = opening.get('vendor_context',{})
    ingress = opening.get('vendor_ingress',{})
    if not (opening.get('label_before_create') and context.get('confirmed') and stock.get('initialized') and
            child[0] == group[0] and group[1] == stock['set'] and child[1] == stock['label'] and
            index+0xa0 == stock['handle'] and parent == stock['connection']):
        return dict(result, outcome='vendor_crc_init_identity_unverified')
    link, = ingress['preceding_b0_identity_matches']
    b0_index, = link['b0_indexes']
    b0 = bytes.fromhex(ingress['records'][b0_index]['pdu'])
    if (len(b0) != 60 or b0[31]&3 or b0[23:27] != params[2:] or b0[27:31] != params[2:]):
        return dict(result, outcome='vendor_crc_init_protected_b0_mismatch')
    return dict(result, confirmed=True, outcome='crc24_child_initializer_matches_b0')


def inspect_first_iob_event(trace, opening):
    """Attribute the first stock scheduler callback entry to one protected B0/B2."""
    result = dict(confirmed=False, outcome='first_iob_event_unobserved', rf_verified=False)
    lines = trace.splitlines()
    samples = [line for line in lines if line.startswith(b'IOB_EVENT_ENTRY ')]
    if not samples:
        return result
    cleanup = b'OFFSET_TRACE cleanup=running'
    completed = b'PEER_STAGE_OK=first-iob-event-boot-trace'
    if (len(samples) != 1 or lines.count(cleanup) != 1 or lines.count(completed) != 1 or
            not lines.index(samples[0]) < lines.index(cleanup) < lines.index(completed)):
        return dict(result, outcome='first_iob_event_capture_incomplete')
    if samples[0].startswith(b'IOB_EVENT_ENTRY version=1 '):
        return dict(result, outcome='first_iob_event_wrong_sed_stride')
    match = re.fullmatch(
        rb'IOB_EVENT_ENTRY version=2 pc=0x3cd18 child=([0-9a-f]{12}) callback=([0-9a-f]{4}) '
        rb'count=([0-9a-f]{4}) phase=([0-9a-f]{8}) sed_base=([0-9a-f]{8}) '
        rb'parent_sed=0x([0-9a-f]{8}) child_sed=0x([0-9a-f]{8}) '
        rb'parent_crc=([0-9a-f]{6}) child_crc=([0-9a-f]{6}) child_select=([0-9a-f]{4}) '
        rb'halt_read_ms=(\d{1,8})', samples[0])
    if not match:
        return dict(result, outcome='first_iob_event_capture_malformed')
    child, callback, count, phase, base = (bytes.fromhex(field.decode()) for field in match.groups()[:5])
    parent_sed, child_sed = (int(field, 16) for field in match.groups()[5:7])
    parent_crc, child_crc, select = (bytes.fromhex(field.decode()) for field in match.groups()[7:10])
    parent = int.from_bytes(child[2:4], 'little')
    index = int.from_bytes(child[4:6], 'little')
    base = int.from_bytes(base, 'little')
    phase = int.from_bytes(phase, 'little')
    result.update(native_parent=parent, native_member_index=index, local_group=child[0], label=child[1],
                  phase_raw=phase, sed_base_offset=base, parent_sed=parent_sed, child_sed=child_sed,
                  parent_crc24=int.from_bytes(parent_crc, 'little'),
                  child_crc24=int.from_bytes(child_crc, 'little'), halt_read_ms=int(match[11]))
    if (count != bytes(2) or callback != child[4:6] or phase >= 1 << 30 or base & 3 or parent == index or
            (parent_sed, child_sed) != tuple(0x59810000 + base + 228 * k for k in (parent, index)) or
            max(parent_sed, child_sed) > 0x59820000 - 226 or select[1] & 0x80):
        return dict(result, outcome='first_iob_event_readback_unverified')
    stock = opening['member']
    ingress = opening.get('vendor_ingress', {})
    pairs = ingress.get('preceding_b0_identity_matches', [])
    if not (opening.get('label_before_create') and opening.get('vendor_context', {}).get('confirmed') and
            stock.get('initialized') and len(pairs) == 1 and len(pairs[0]['b0_indexes']) == 1 and
            child[1] == stock['label'] and index + 0xa0 == stock['handle'] and parent == stock['connection']):
        return dict(result, outcome='first_iob_event_identity_unverified')
    pair, = pairs
    b0_index, = pair['b0_indexes']
    b0 = bytes.fromhex(ingress['records'][b0_index]['pdu'])
    b2 = bytes.fromhex(ingress['records'][pair['b2_index']]['pdu'])
    if (len(b0) != 60 or len(b2) != 36 or b0[31] & 3 or b0[23:27] != b0[27:31] or
            b0[4:6] != b2[3:5] or tuple(b0[4:6]) != (stock['set'], stock['label'])):
        return dict(result, outcome='first_iob_event_protected_b0_mismatch')
    result.update(confirmed=True, child_matches_parent=child_crc == parent_crc,
                  child_matches_b0=child_crc == b0[23:26],
                  b0_crc24=int.from_bytes(b0[23:26], 'little'), b0_record=b0_index,
                  b2_record=pair['b2_index'])
    if child_crc != parent_crc:
        return dict(result, outcome='event_entry_crc_differs_from_parent')
    if child_crc == b0[23:26]:
        return dict(result, outcome='event_entry_parent_and_b0_crc_equal')
    return dict(result, outcome='event_entry_crc_matches_parent_not_b0')


def inspect_vendor_instant(log, opening):
    """Join one halted FangGe callback to its real parent and member receipt."""
    lines = log.splitlines()
    observed = [line for line in lines if line.startswith(b'BCPU_VENDOR_INSTANT ')]
    cleanup = [line for line in lines if line.startswith(b'BCPU_TRACE cleanup=')]
    completions = [line for line in lines if line.startswith(b'BCPU_TRACE result=')]
    result = dict(confirmed=False, outcome='vendor_instant_callback_unobserved', scope='halted-initiator-callback')
    if not observed:
        return result
    if (len(observed) != 1 or cleanup != [b'BCPU_TRACE cleanup=running'] or len(completions) != 1 or
            not completions[0].startswith(b'BCPU_TRACE result=0 ') or
            not lines.index(observed[0]) < lines.index(cleanup[0]) < lines.index(completions[0])):
        return dict(result, outcome='vendor_instant_probe_incomplete')
    sample = re.fullmatch(rb'BCPU_VENDOR_INSTANT version=1 pc=0x54dac member=(\d{1,2}) operand=(\d{1,10}) '
                          rb'env=(0x[0-9a-f]+) state_word=([0-9a-f]{8}) group_word=([0-9a-f]{8}) '
                          rb'identity_word=([0-9a-f]{8})', observed[0])
    if not sample:
        return dict(result, outcome='vendor_instant_probe_malformed')
    index, operand, env = int(sample[1]), int(sample[2]), int(sample[3], 16)
    state_word, group_word, identity = (bytes.fromhex(field.decode()) for field in sample.groups()[3:])
    state = int.from_bytes(state_word[2:], 'little')
    parent, member = int.from_bytes(identity[:2], 'little'), int.from_bytes(identity[2:], 'little')
    result.update(operand=operand, member_state=state, parent=parent, member_index=index,
                  selected_slot=group_word[0], selected_label=group_word[3])
    if index > 15 or operand >= (1 << 30) or env & 3 or not 0x10000 <= env <= 0x20000 - 1280:
        return dict(result, outcome='vendor_instant_probe_out_of_range')
    stock = opening['member']
    context = opening.get('vendor_context', {})
    if not (opening.get('label_before_create') and context.get('confirmed') and stock.get('initialized') and
            state == 0x151 and 0xa0 + index == stock['handle'] and member == index and
            parent == stock['connection'] and group_word[3] == stock['label']):
        return dict(result, outcome='vendor_instant_member_identity_unverified')
    row = context['records'][0]
    if (int(row['group']), int(row['label']), int(row['member'])) != (stock['set'], stock['label'], group_word[0]):
        return dict(result, outcome='vendor_instant_proposal_identity_unverified')
    return dict(result, confirmed=True, outcome='nonzero_schedule_operand' if operand else 'zero_operand_to_0x152',
                proposal_instant=int(row['instant']))


def inspect_vendor_phase_writer(log, opening):
    """Join stock writer arithmetic to the protected B2 without equating clock domains."""
    lines = log.splitlines()
    observed = [line for line in lines if line.startswith(b'BCPU_VENDOR_PHASE ')]
    cleanup = [line for line in lines if line.startswith(b'BCPU_TRACE cleanup=')]
    completions = [line for line in lines if line.startswith(b'BCPU_TRACE result=')]
    brackets = [line for line in lines if line.startswith(b'BCPU_TRACE hit_to_running_host_ms=')]
    result = dict(confirmed=False, outcome='vendor_phase_writer_unobserved', scope='halted-initiator-instant-store')
    if not observed:
        return result
    if (len(observed) != 1 or cleanup != [b'BCPU_TRACE cleanup=running'] or len(completions) != 1 or
            len(brackets) != 1 or not completions[0].startswith(b'BCPU_TRACE result=0 ') or
            not lines.index(observed[0]) < lines.index(cleanup[0]) < lines.index(brackets[0]) < lines.index(completions[0])):
        return dict(result, outcome='vendor_phase_probe_incomplete')
    sample = re.fullmatch(rb'BCPU_VENDOR_PHASE version=1 pc=0x54f64 slot=(\d{1,2}) base=(\d{1,10}) '
                          rb'instant=(\d{1,10}) group_base=(\d{1,10}) slot92=([0-9a-f]{8}) '
                          rb'slot100=([0-9a-f]{8}) group_word=([0-9a-f]{8}) identity_word=([0-9a-f]{8})',
                          observed[0])
    bracket = re.fullmatch(rb'BCPU_TRACE hit_to_running_host_ms=(\d{1,8})', brackets[0])
    if not sample or not bracket:
        return dict(result, outcome='vendor_phase_probe_malformed')
    slot, base, instant, group_base = map(int, sample.groups()[:4])
    offset_word, phase_word, group, identity = (bytes.fromhex(field.decode()) for field in sample.groups()[4:])
    offset, phase = int.from_bytes(offset_word[:2], 'little'), int.from_bytes(phase_word[:2], 'little')
    parent, member = int.from_bytes(identity[:2], 'little'), int.from_bytes(identity[2:], 'little')
    result.update(parent=parent, member_index=member, slot=slot, label=group[3], stock_base=base,
                  stock_instant=instant, stock_group_base_raw=group_base, writer_phase_ticks=phase,
                  writer_offset_ticks=offset, hit_to_running_host_ms=int(bracket[1]))
    mask = (1 << 30) - 1
    if max(base, instant) > mask or group_base > 0xffffffff or slot != 0:
        return dict(result, outcome='vendor_phase_probe_out_of_range')
    if ((base + phase) & mask) != instant or ((instant - offset) & mask) != (group_base & mask):
        return dict(result, outcome='vendor_phase_writer_arithmetic_mismatch')
    stock = opening['member']
    context = opening.get('vendor_context', {})
    if not (opening.get('label_before_create') and context.get('confirmed') and stock.get('initialized') and
            0xa0 + member == stock['handle'] and parent == stock['connection'] and
            group[0] == slot and group[3] == stock['label']):
        return dict(result, outcome='vendor_phase_member_identity_unverified')
    row = context['records'][0]
    if (int(row['group']), int(row['label']), int(row['member']), int(row['instant'])) != (
            stock['set'], stock['label'], slot, instant):
        return dict(result, outcome='vendor_phase_proposal_identity_unverified')
    result.update(confirmed=True, outcome='vendor_phase_writer_matched_proposal')
    radio = opening.get('vendor_radio', {})
    if radio.get('confirmed') and radio['stage'] >= 4:
        result['ws63_parent_relative_phase_us'] = int(radio['maps'][0]['phase_us'])
        result['ws63_conditional_stage'] = radio['stage']
        result['ws63_conditional_result'] = radio['result']
    return result


def inspect_vendor_phase_selector(log, opening):
    """Identify the stock scheduler lookup branch before it can be refreshed."""
    lines = log.splitlines()
    observed = [line for line in lines if line.startswith(b'BCPU_VENDOR_SELECTOR ')]
    markers = [[line for line in lines if line.startswith(prefix)] for prefix in (
        b'BCPU_TRACE cleanup=', b'BCPU_TRACE hit_to_running_host_ms=', b'BCPU_TRACE result=')]
    result = dict(confirmed=False, outcome='vendor_phase_selector_unobserved', scope='halted-scheduler-lookup')
    if not observed:
        return result
    if len(observed) != 1 or any(len(rows) != 1 for rows in markers):
        return dict(result, outcome='vendor_phase_selector_incomplete')
    cleanup, elapsed, completion = (rows[0] for rows in markers)
    timing = re.fullmatch(rb'BCPU_TRACE hit_to_running_host_ms=(\d{1,8})', elapsed)
    sample = re.fullmatch(rb'BCPU_VENDOR_SELECTOR version=1 pc=0x5312a entry=0x([0-9a-f]{1,8}) '
                          rb'parent=(\d{1,5}) request=([0-9a-f]{8}) group_phase=([0-9a-f]{8}) '
                          rb'group_period=([0-9a-f]{8}) flags=([0-9a-f]{8}) pre_refresh=([0-9a-f]{8})',
                          observed[0])
    if (not (sample and timing) or cleanup != b'BCPU_TRACE cleanup=running' or
            not completion.startswith(b'BCPU_TRACE result=0 ') or
            not lines.index(observed[0]) < lines.index(cleanup) < lines.index(elapsed) < lines.index(completion)):
        return dict(result, outcome='vendor_phase_selector_incomplete')
    entry, parent = int(sample[1], 16), int(sample[2])
    request, field, period, flags, pre_refresh = (bytes.fromhex(row.decode()) for row in sample.groups()[2:])
    phase = int.from_bytes(field[2:], 'little')
    period = int.from_bytes(period[:2], 'little')
    if (parent > 0xffff or phase != 0xff or not period or
            (entry != 0 and not (0xffac <= entry <= 0x1008c and (entry - 0xffac) % 32 == 0)) or
            (entry == 0 and any(flags + pre_refresh))):
        return dict(result, outcome='vendor_phase_selector_invalid_inputs')
    result.update(group=request[0], label=request[1], parent=parent, group_period_raw=period,
                  existing_schedule=bool(entry), hit_to_running_host_ms=int(timing[1]))
    if entry:
        result.update(pre_refresh_phase_raw=int.from_bytes(pre_refresh, 'little'),
                      selected_increment_raw=40 if flags[2] else 20)
    stock = opening['member']
    context = opening.get('vendor_context', {})
    if not (opening.get('label_before_create') and context.get('confirmed') and stock.get('initialized') and
            (request[0], request[1], parent) == (stock['set'], stock['label'], stock['connection'])):
        return dict(result, outcome='vendor_phase_selector_identity_unverified')
    row = context['records'][0]
    if (int(row['group']), int(row['label']), int(row['member'])) != (stock['set'], stock['label'], 0):
        return dict(result, outcome='vendor_phase_selector_proposal_unverified')
    return dict(result, confirmed=True, outcome='existing_schedule_lookup' if entry else 'new_schedule_lookup',
                proposal_instant=int(row['instant']))


def inspect_vendor_phase_store(log, opening):
    """Verify the completed stock group-phase store and preserve the raw result."""
    lines = log.splitlines()
    observed = [line for line in lines if line.startswith(b'BCPU_VENDOR_PHASE_STORE ')]
    markers = [[line for line in lines if line.startswith(prefix)] for prefix in (
        b'BCPU_TRACE cleanup=', b'BCPU_TRACE hit_to_running_host_ms=', b'BCPU_TRACE result=')]
    result = dict(confirmed=False, outcome='vendor_phase_store_unobserved', scope='halted-scheduler-phase-store')
    if not observed:
        return result
    if len(observed) != 1 or any(len(rows) != 1 for rows in markers):
        return dict(result, outcome='vendor_phase_store_incomplete')
    cleanup, elapsed, completion = (rows[0] for rows in markers)
    timing = re.fullmatch(rb'BCPU_TRACE hit_to_running_host_ms=(\d{1,8})', elapsed)
    sample = re.fullmatch(rb'BCPU_VENDOR_PHASE_STORE version=2 pc=0x53104 link=0x530f6 chosen=(\d{1,10}) '
                          rb'saved_link=([0-9a-f]{8}) group=([0-9a-f]{8}) stored=([0-9a-f]{8}) group_period=([0-9a-f]{8}) '
                          rb'output=([0-9a-f]{8})', observed[0])
    if (not (sample and timing) or cleanup != b'BCPU_TRACE cleanup=running' or
            not completion.startswith(b'BCPU_TRACE result=0 ') or
            not lines.index(observed[0]) < lines.index(cleanup) < lines.index(elapsed) < lines.index(completion)):
        return dict(result, outcome='vendor_phase_store_incomplete')
    chosen = int(sample[1])
    saved_link, group, field, period, output = (bytes.fromhex(row.decode()) for row in sample.groups()[1:])
    stored = int.from_bytes(field[2:], 'little')
    period = int.from_bytes(period[:2], 'little')
    raw = int.from_bytes(output, 'little')
    if (not period or chosen > 0xffffffff or (chosen & 0xffff) != stored or
            chosen not in (raw, raw % period)):
        return dict(result, outcome='vendor_phase_store_value_unverified')
    result.update(group=group[0], group_period_raw=period, scheduler_output_raw=raw, chosen_raw=chosen,
                  caller_resume=int.from_bytes(saved_link, 'little'),
                  stored_group_phase=stored, modulus_changed_result=chosen != raw,
                  hit_to_running_host_ms=int(timing[1]))
    stock = opening['member']
    context = opening.get('vendor_context', {})
    if not (result['caller_resume'] == 0x53452 and opening.get('label_before_create') and
            context.get('confirmed') and stock.get('initialized') and
            group[0] == stock['set']):
        return dict(result, outcome='vendor_phase_store_identity_unverified')
    row = context['records'][0]
    if (int(row['group']), int(row['label']), int(row['member']), int(row['ticks'])) != (
            stock['set'], stock['label'], 0, period):
        return dict(result, outcome='vendor_phase_store_proposal_unverified')
    result.update(confirmed=True, outcome='new_schedule_phase_store_matched_proposal',
                  parent=stock['connection'], label=stock['label'], proposal_instant=int(row['instant']))
    radio = opening.get('vendor_radio', {})
    if radio.get('confirmed') and radio['stage'] >= 4:
        result['ws63_parent_relative_phase_us'] = int(radio['maps'][0]['phase_us'])
        result['ws63_conditional_result'] = radio['result']
    return result


def inspect_vendor_search(log, opening):
    """Join the two stops around the stock phase search to the protected B2."""
    lines = log.splitlines()
    prefixes = (b'BCPU_VENDOR_SEARCH_BEGIN ', b'BCPU_VENDOR_SEARCH_RESULT ',
                b'BCPU_TRACE cleanup=', b'BCPU_TRACE result=')
    markers = [[row for row in lines if row.startswith(prefix)] for prefix in prefixes]
    result = dict(confirmed=False, outcome='vendor_search_unobserved', scope='halted-primary-search')
    if not any(markers[0:2]):
        return result
    if any(len(rows) != 1 for rows in markers):
        return dict(result, outcome='vendor_search_incomplete')
    first, last, cleanup, completion = (rows[0] for rows in markers)
    start = re.fullmatch(rb'BCPU_VENDOR_SEARCH_BEGIN version=1 pc=0x530f2 request=0x([0-9a-f]{1,8}) '
                         rb'group=([0-9a-f]{8}) interval=([0-9a-f]{8}) length=([0-9a-f]{8})', first)
    end = re.fullmatch(rb'BCPU_VENDOR_SEARCH_RESULT version=1 pc=0x46c26 request=0x([0-9a-f]{1,8}) '
                       rb'saved_link=([0-9a-f]{8}) status=(\d{1,3}) primary=(\d{1,10}) '
                       rb'first_stop_ms=(\d{1,8}) second_observe_ms=(\d{1,8})', last)
    if (not (start and end) or cleanup != b'BCPU_TRACE cleanup=running' or
            not completion.startswith(b'BCPU_TRACE result=0 ') or
            not lines.index(first) < lines.index(last) < lines.index(cleanup) < lines.index(completion)):
        return dict(result, outcome='vendor_search_incomplete')
    request = int(start[1], 16)
    group = int(start[2][:2], 16)
    interval, length = (int.from_bytes(bytes.fromhex(field.decode()), 'little') for field in start.groups()[2:])
    status, primary, first_stop, second_observe = map(int, end.groups()[2:])
    if (request != int(end[1], 16) or not 0x10000 <= request <= 0x20000 - 48 or request % 4 or
            end[2] != b'f6300500' or not 0 < length <= interval or status > 0xff or primary > 0xffffffff):
        return dict(result, outcome='vendor_search_context_unverified')
    result.update(group=group, interval_raw=interval, requested_length_raw=length, primary_status=status,
                  primary_output_raw=primary, first_stop_host_ms=first_stop,
                  second_observe_host_ms=second_observe)
    stock = opening['member']
    context = opening.get('vendor_context', {})
    if not (opening.get('label_before_create') and context.get('confirmed') and stock.get('initialized') and
            group == stock['set']):
        return dict(result, outcome='vendor_search_identity_unverified')
    row = context['records'][0]
    if (int(row['group']), int(row['label']), int(row['member'])) != (stock['set'], stock['label'], 0):
        return dict(result, outcome='vendor_search_proposal_unverified')
    return dict(result, confirmed=True, outcome={0: 'primary_search', 5: 'fallback_branch'}.get(
                    status, 'other_primary_status'), label=stock['label'], parent=stock['connection'],
                proposal_instant=int(row['instant']))


def inspect_peer_features(uart, station):
    scopes = ws63_events(uart, 'QUERY_FEATURE_RX_SCOPE')
    rows = ws63_events(uart, 'QUERY_FEATURE_RX')
    result = dict(complete=False, outcome='feature_capture_unverified', scopes=scopes, records=[])
    if not station or len(scopes)!=1:
        return result
    scope = scopes[0]
    bind = [row for row in ws63_events(uart, 'LLCP_BOUND') if row.get('generation') == str(station.get('generation'))]
    if (len(bind)!=1 or (scope.get('generation'), scope.get('acb')) != (bind[0]['generation'], bind[0].get('acb')) or
            scope.get('version') != '1' or scope.get('overflow') != '0' or scope.get('irq') != '0' or
            scope.get('count') != str(len(rows)) or len(rows)>4):
        return result
    result['complete'] = True
    declarations = set()
    for row in rows:
        feature_format = re.fullmatch('[0-9a-f]{20}',row.get('features',''))
        if (not feature_format or row.get('version') != '1' or row.get('irq') != '0' or
                row.get('opcode') not in ('000a','000b')):
            result['complete'] = False
            continue
        bitmap = bytes.fromhex(row['features'])
        g, t = bool(bitmap[8] & 0x40), bool(bitmap[8] & 0x80)
        same_peer = (row.get('peer') == station.get('handoff_address') and row.get('peer_type') == '0' and
                     row.get('acb') == scope['acb'] and row.get('role') == bind[0].get('role'))
        if same_peer and row.get('generation') == scope['generation']:
            identity = 'bound_parent'
            declarations.add((g,t))
        elif same_peer and row.get('generation') == '0':
            identity = 'configured_peer_seen_before_bind'
        else:
            identity = 'foreign_or_stale'
        result['records'].append(dict(row, identity=identity, synchronous_unicast_g=g, synchronous_unicast_t=t))
    if result['complete']:
        if len(declarations)==1:
            g,t = declarations.pop()
            result.update(outcome='bound_peer_feature_seen', synchronous_unicast_g=g, synchronous_unicast_t=t)
        elif declarations:
            result['outcome'] = 'conflicting_bound_peer_features'
        elif any(row['identity']=='configured_peer_seen_before_bind' for row in result['records']):
            result['outcome'] = 'configured_peer_seen_before_bind'
        else:
            result['outcome'] = 'bound_peer_feature_unobserved'
    return result


def install_boot_evidence(trace, boot_exit):
    """No BCPU stop in the initial OPEN window. Offset execution is not sampled."""
    lines = trace.decode(errors='replace').splitlines()
    samples = [line for line in lines if line.startswith('BOOT_SAMPLE_')]
    if (boot_exit != 0 or lines.count('PEER_STAGE_OK=boot') != 1 or len(samples) != 2 or
            not all(re.fullmatch(r'BOOT_SAMPLE_[0-9]=.* authenticated 1 allrunning 1 allhalted 0 .*', line)
                    for line in samples) or samples[0].split('=')[0] >= samples[1].split('=')[0]):
        raise ValueError('normal boot and two distinct running observations required')
    return dict(verified=False, scope='not_sampled_in_normal_install_boot', normal_boot=True)


def _refresh_matches(rows, start, guard, pre):
    """An extra poll is diagnostic only. Require the original rejection and final preflight."""
    if len(rows)!=1 or len(start)!=1 or len(guard)!=1:
        return False
    a,b,r=start[0],guard[0],rows[0]
    fields = ('version generation epoch entered_us expected_coarse expected_fine '
              'projected_coarse projected_fine new_ref poll irq').split()
    if (set(r)!=set(fields) or r['version']!='1' or r['irq']!='0' or
            any(r[k]!=a.get(k) for k in ('generation','epoch')) or
            r['poll'] not in ('0','-4') or
            any(a.get(k)!=v for k,v in dict(attempt='1',result='-7',prechecked='1',pre_reason='0').items()) or
            any(b.get(k)!=v for k,v in dict(checks='1',stage='2',reason='4',published='0',admission='-7',
                installed='1',scheduled='0',retained='0',crypto_consumed='0').items())):
        return False
    def number(row,key,limit=0xffffffff):
        x=row.get(key,'')
        if not re.fullmatch('[0-9]{1,20}',x) or int(x)>limit:
            raise ValueError(key)
        return int(x)
    try:
        tmax=(1<<64)-1
        begin=number(a,'sampled_us',tmax)
        retry=number(r,'entered_us',tmax)
        last=number(pre,'sampled_us',tmax)
        old=number(a,'ref')
        cur=number(b,'current_ref')
        new=number(r,'new_ref')
        final=number(pre,'reference')
        checks=number(pre,'checks')
        def instant(which):
            return number(r,which+'_coarse',0x3fffffff),number(r,which+'_fine',124)
        # new_ref=0 means the immediate parent read was busy. A subsequent
        # poll can succeed without proving that the fast path constructed.
        return (0<begin<=retry<=last and 0<old<cur<=final and checks>=2 and
                instant('expected')!=instant('projected') and
                ((not new and r['poll']=='-4') or
                 (cur<=new<=final and (checks>2 or new==final))))
    except ValueError:
        return False


def inspect_vendor_install(uart, opened, *, guarded=False, require_raw_sed=False):
    """Check first-map revalidation and child SED independently of valid RX and release."""
    rows = {tag:ws63_events(uart,tag) for tag in ('QUERY_VENDOR_PLAN','QUERY_VENDOR_CHILD')}
    pcm = b'\n'.join(b'[AUDIOCTRL] '+line[11:] for line in uart.splitlines()
                     if line.startswith(b'[AUDIOPCM] '))
    for tag in ('OPEN_PREFLIGHT','PUBLICATION_GUARD','PHY_OBSERVE','RADIO_BUDGET'):
        rows[tag] = ws63_events(pcm,tag)
    result = dict(confirmed=False, rows=rows, crc_scope='parent_SED_candidate_only',
                  wire_scope='normalized_local_plan_not_standard_0x22')
    if guarded:
        result['crc_samples'] = ws63_events(uart, 'QUERY_VENDOR_CRC')
        # Optional, emitted together only after a rejected attempt. Retain
        # these even when the final OPEN has no valid child or readback.
        result['first_start'] = ws63_events(uart, 'QUERY_VENDOR_FIRST_START')
        result['first_guard'] = ws63_events(uart, 'QUERY_VENDOR_FIRST_GUARD')
        refresh=ws63_events(uart,'QUERY_VENDOR_REPROJECT')
        if refresh:
            result['reprojection']=refresh
    radio = opened['vendor_radio']
    if not radio.get('confirmed') or radio.get('stage') != 6:
        return dict(result, outcome='conditional_radio_unverified')
    if any(len(v)!=1 or v[0].get('irq')!='0' for v in rows.values()):
        return dict(result, outcome='install_record_missing_duplicate_or_irq')
    plan, child, pre, guard, phy, budget = (v[0] for v in rows.values())
    parent, = opened['vendor_context']['records']
    profile, = radio['profile']
    pid = profile['pid']
    epoch = plan.get('epoch','')
    crc = plan.get('parent_crc','')
    handle = child.get('handle','')
    def count(row,key,minimum=1):
        return bool(re.fullmatch('[0-9]+',row.get(key,'')) and int(row[key]) >= minimum)
    if (plan.get('version')!='1' or any(plan.get(k)!=parent[k] for k in ('generation','acb','instant')) or
            plan.get('pid')!=pid or not count(plan,'epoch') or not re.fullmatch('[0-9a-f]{6}',crc)):
        return dict(result,outcome='no_matching_initial_plan')
    if (not count(plan,'first_checks',2) or plan.get('last_check')!='0' or
            not count(pre,'checks') or pre.get('result')!='0' or not count(guard,'checks') or
            guard.get('result')!='0' or guard.get('published')!='1'):
        return dict(result,outcome='first_map_or_publication_unverified')
    if (any(row.get('epoch')!=epoch for row in (child,pre,guard)) or
            any(row.get('generation')!=parent['generation'] for row in (child,pre,guard,phy,budget)) or
            not re.fullmatch('[0-9]{1,3}',handle) or int(handle)>=256 or
            any(row.get('handle')!=handle or row.get('result')!='0' or not count(row,'checks')
                for row in (phy,budget)) or
            any(child.get(k)!=v for k,v in dict(version='1',pid=pid,expected_crc=crc,sed_crc=crc,
                phy_result='0',installed='1',scheduled='1').items())):
        return dict(result,outcome='child_install_identity_or_crc_unverified')
    if (any(phy.get(k)!=v for k,v in dict(profile='2',mismatches='0',format_tx='0',format_rx='0',
                bw_tx='1',bw_rx='1').items()) or budget.get('valid')!='1' or budget.get('role')!='1' or
            (profile.get('slot_g'),profile.get('slot_t'))!=('13','13')):
        return dict(result,outcome='child_radio_readback_unverified')
    timing = dict(env_group='80',env_event='26',env_first='13',env104='30',env108='30',
                  env_events='1',sed100='26',checks=phy['checks'])
    if (any(budget.get(k)!=v for k,v in timing.items()) or not count(budget,'sed156') or
            int(budget['sed156'])>=65536 or int(budget['sed156']) & 511 != 13):
        return dict(result,outcome='child_timing_readback_unverified')
    # Early empty-ISO captures can lack these columns. A media receipt must
    # include both full rows, even if all the extra fields were stripped.
    if require_raw_sed or 'sed92' in phy or 'sed98' in budget:
        from gfsk2m_evidence import readback_rows, native_gfsk2m, slot_registers
        p, b = readback_rows(uart)
        if not native_gfsk2m(p) or not slot_registers(b):
            return dict(result, outcome='child_raw_sed_unverified')
    ready = ws63_events(uart, 'SERVICE_CHANNEL_READY')
    if ready and (len(ready)!=1 or any(ready[0].get(k)!=v for k,v in
            dict(generation=child['generation'],epoch=epoch,handle=handle,role='1').items())):
        return dict(result,outcome='child_ready_identity_mismatch')
    if guarded:
        start, guard_attempt = result['first_start'], result['first_guard']
        if (start or guard_attempt) and (len(start) != 1 or len(guard_attempt) != 1 or
                any((row.get('version'), row.get('generation'), row.get('epoch'), row.get('irq')) !=
                    ('1', child['generation'], epoch, '0') for row in (start[0], guard_attempt[0])) or
                not count(start[0], 'attempt') or start[0]['attempt'] != guard_attempt[0].get('attempt') or
                start[0].get('instant') != plan['instant']):
            return dict(result, outcome='first_attempt_identity_unverified')
        if refresh and not _refresh_matches(refresh,start,guard_attempt,pre):
            return dict(result,outcome='reprojection_identity_unverified')
        samples = result['crc_samples']
        required = dict(version='1', generation=child['generation'], epoch=epoch, handle=handle,
                        result='0', valid='3', before=crc, after=crc, latest=crc, diff='0', saturated='0', irq='0')
        if (len(samples) != 1 or any(samples[0].get(k) != v for k, v in required.items()) or
                not count(samples[0], 'checks', 2) or not count(samples[0], 'before_event', 0) or
                int(samples[0]['before_event']) > 65535 or samples[0]['before_event'] != samples[0].get('after_event')):
            return dict(result, outcome='first_native_callback_crc_unverified')
    return dict(result, confirmed=True, outcome='local_publication_and_child_readback')


# SHA-256 over signed image [0x100,0x148). Distinct media images share
# the same signed bmic, but have different application code information.
_GUARDED_ACPU = {
    HOST_DISPATCH_SIGNED: '142527193920a1d3452deedf884eb0119b3e2f2a1a050345e7287dca3dd3810c',
    HOST_LEAD_SIGNED: 'ea96d63a6dd0c634a1d5abe74d6e5d441bee65f35e27847ffd9308330bcf0333',
    HOST_HANDOFF_SIGNED: 'a5f5e2c901feb0109f580960f9aa412c39437a4bffec436a76bfd64b9d9bd66d',
    HOST_START_SIGNED: 'fd1359af0e67a9f67c8737ac6055de29d973a5a0a2377408c1608955dcc9ce18',
    HOST_FAULT_SIGNED: '5aecfb8da77f04a2c6c8bba8fdae037ea8b94474e139bb71223c87d765ba6147',
    HOST_TAIL_SIGNED: '37b4eaa65fe5f4dc548f65c0a94740ec5208a2d458e40a0aef578e73aae8b65c',
    HOST_CLOCK_SIGNED: 'cae563cf6e006be7557c353cf5d478871741d498aa63ec4d0dd7a62f41243625',
    HOST_FLOW_SIGNED: '984df839a51b6c756524bc797118d1842ae47e50ac089e45f1e4f37d1cc2fad5',
    HOST_DOWN_SIGNED: '0b9106d099cd969cab53bb671877152870c046bff519b113dc4b3674ec309d3d',
    HOST_GUARD_SIGNED: '56e086a1849e13e066985aa7917ab1ccbfcb9ceb18adf94eca8c2348282748f9',
    HOST_MEDIA_SIGNED: '2f04beb32021a521df3420427326d91a1b1043552a1382d4259cf18a7e794e0f',
    HOST_ICB_SIGNED: '322b7035eefce1c9fae12ca54b911df77702acc2cbf7ab9ad8f64f4a0b3ec7a8',
}


def guarded_code_info_matches(signed, core, digest):
    if signed not in _GUARDED_ACPU:
        return False
    if core == 'bt':
        return digest == '6b4fec7cecd0a5ff132414ea29d521d9792956614b0bd6ef520afd0dce17bc5e'
    return core == 'acpu' and digest == _GUARDED_ACPU[signed]


def review(trial):
    plan = json.loads((trial/'plan.json').read_text())
    signed = plan['signed']
    if signed in NATIVE_INCOMING_IMAGES:
        return review_incoming(trial, plan)
    pair = (plan.get('ws63_signed'),plan.get('ws63_package'))
    check_install_pair(signed, pair, plan)
    txpd_trial = signed == HOST_DOWN_SIGNED or plan.get('sed_map_trace_version') == 3
    with_install = pair in INSTALL_PAIRS
    query_media = signed in HOST_MEDIA_IMAGES
    guarded = signed == HOST_GUARD_SIGNED or query_media
    open_trial = signed in NATIVE_OPEN_IMAGES
    with_controller = signed in CONTROLLER_IMAGES
    with_group = with_controller or signed == NATIVE_GROUP_SIGNED
    with_auth = with_group or signed == NATIVE_PARENT_SIGNED
    fixed_opcode = None
    audio = review_configuration(trial, signed if with_auth else DUPLEX_SIGNED)
    result = dict(confirmed=False, **configuration_receipt(audio), source_seconds=audio['source_seconds'], rf_samples=0)
    if query_media:
        result.update(scope='native control, OPEN, host paths and retirement only',
                      nominal_source_ms=plan['nominal_source_ms'], media_delivery_confirmed=False,
                      full_acceptance=False, media_verdict='not_evaluated_by_control_replay',
                      ap1_outcome=audio['source']['ap1_outcome'],
                      reciprocal_outcome=audio['source']['outcome'],
                      control_identity=audio['source']['control_identity'])
    fangge = trial/'observed-3372'
    vendor_schedule = None
    vendor_peer_phase = None
    vendor_crc_init = None
    vendor_first_event = None
    vendor_b4_trace = None
    bandwidth = int(signed in (STOCK_PEER_GFSK_2M_SIGNED, LOCAL_UPDATE_SIGNED, *HOST_PATH_IMAGES))
    if plan.get('stock_bandwidth', 0) != bandwidth:
        raise ValueError('stock bandwidth does not match the pinned application')
    if signed in STOCK_PEER_SCHEDULE_IMAGES:
        result['peer_registration'] = verified_snapshot(fangge,'peer-schedule',native_peer_schedule_record)
        registration = result['peer_registration']
        if registration.get('initialized') and registration['address'] != plan['ws63_address']:
            raise ValueError('peer schedule target differs from the frozen peer')
    if signed == STOCK_ACB_OFFSET_SIGNED:
        result['acb_offset'] = verified_snapshot(fangge, 'acb-offset', native_acb_offset_record)
        if not result['acb_offset'].get('confirmed'):
            raise ValueError('paired trial lacks a confirmed ACB offset completion')
    if signed in STOCK_ACB_PHASE_IMAGES:
        result['acb_offset'] = verified_snapshot(fangge, 'acb-offset', native_acb_offset_record)
        snapshot = json.loads((fangge/'result.json').read_text())
        with_schedule = plan.get('vendor_schedule') is True
        if with_schedule != (snapshot.get('vendor_schedule_observation') is True):
            raise ValueError('phase-control trace mode differs from frozen plan')
        with_parent = plan.get('vendor_schedule_parent') is True
        if (with_parent and not with_schedule or
                with_parent != (snapshot.get('vendor_schedule_parent_observation') is True)):
            raise ValueError('phase-control parent trace differs from frozen plan')
        with_peer_phase = plan.get('vendor_peer_phase') is True
        if ((with_peer_phase and (not with_schedule or with_parent or signed not in STOCK_PEER_SCHEDULE_IMAGES)) or
                with_peer_phase != (snapshot.get('vendor_peer_phase_observation') is True)):
            raise ValueError('peer-phase trace differs from frozen plan')
        with_crc = plan.get('vendor_crc_init') is True
        if ((with_crc and (not with_schedule or with_parent or with_peer_phase or not bandwidth)) or
                with_crc != (snapshot.get('vendor_crc_init_observation') is True)):
            raise ValueError('CRC initializer trace differs from frozen plan')
        with_first_event = plan.get('vendor_first_iob_event') is True
        if ((with_first_event and (not with_schedule or with_parent or with_peer_phase or with_crc or not bandwidth)) or
                with_first_event != (snapshot.get('vendor_first_iob_event_observation') is True)):
            raise ValueError('first IOB event trace differs from frozen plan')
        with_b4 = signed == LOCAL_UPDATE_SIGNED
        if (with_b4 != (plan.get('vendor_b4_tx') is True) or
                with_b4 != (snapshot.get('vendor_b4_tx_observation') is True) or
                with_b4 and (not with_schedule or with_parent or with_peer_phase or with_crc or with_first_event or
                    not plan.get('stock_local_update') or snapshot.get('boot_exit')!=0 or
                    (plan.get('ws63_signed'),plan.get('ws63_package'))!=FANGGE_VENDOR_RADIO_2M_PAIR or
                    tuple(plan.get(k) for k in ('rounds','retry','source_seconds','rf_samples'))!=(1,0,0,0))):
            raise ValueError('local B4 control trial differs from frozen plan')
        trace_name = 'offset-boot-trace.log'
        trace_hash = 'offset_boot_trace_sha256'
        if with_schedule:
            trace_name = 'schedule-parent-boot-trace.log' if with_parent else 'schedule-boot-trace.log'
            trace_hash = 'schedule_boot_trace_sha256'
        if with_peer_phase:
            trace_name = 'peer-phase-boot-trace.log'
        if with_crc:
            trace_name = 'crc-init-boot-trace.log'
        if with_first_event:
            trace_name = 'first-iob-event-boot-trace.log'
        if with_b4:
            trace_name = 'b4-tx-boot-trace.log'
        if txpd_trial:
            result.update(diagnostic_only=True, performance_eligible=False,
                          txpd=read_trace(fangge, snapshot))
        elif with_install:
            trace_name = 'normal-restart.log'
            trace_hash = 'vendor_install_boot_sha256'
        for name in ('acpu', 'bt'):
            live = (fangge/f'{name}-live-code-info.bin').read_bytes()
            if len(live) != 72 or sha(live) != snapshot[f'{name}_live_code_info_sha256']:
                raise ValueError('phase-control image identity differs')
            if guarded and not guarded_code_info_matches(signed, name, sha(live)):
                raise ValueError('guarded Host path live code-info differs from the pinned image')
        if not txpd_trial:
            trace = (fangge/trace_name).read_bytes()
            if sha(trace) != snapshot[trace_hash]:
                raise ValueError('phase-control trace hash mismatch')
        if with_peer_phase:
            vendor_peer_phase = decode_peer_phase(trace.decode(errors='replace'),snapshot['boot_exit'])
            execution = dict(verified=vendor_peer_phase.get('configured') == 40, scope='live_readback_at_peer_lookup')
        elif with_crc:
            vendor_crc_init = trace
            execution = dict(verified=False, scope='not_sampled_in_crc_init_window')
        elif with_first_event:
            vendor_first_event = trace
            execution = dict(verified=False, scope='not_sampled_in_first_iob_event_window')
        elif with_b4:
            vendor_b4_trace = trace
            execution = dict(verified=False, scope='not_sampled_in_b4_tx_window')
        elif with_schedule:
            vendor_schedule = decode_vendor_schedule(trace.decode(errors='replace'), snapshot['boot_exit'],
                                                     with_parent=with_parent)
            execution = dict(verified=vendor_schedule.get('configured') == 40, scope='live_readback_at_search')
        elif txpd_trial:
            execution = dict(verified=False, scope='halted_txpd_not_normal_install_boot')
        elif with_install:
            execution = install_boot_evidence(trace,snapshot['boot_exit'])
            if plan.get('live_map_version') == 1:
                result.update(diagnostic_only=True, performance_eligible=False)
                execution = dict(verified=False, normal_boot=False, scope='live_map_diagnostic')
        else:
            execution = summarize_offset_trace(trace.decode(errors='replace'), snapshot['boot_exit'], identity=True)
        retired = bool(stock_offset_timeout_retired(result['acb_offset']))
        result['acb_offset_phase_control'] = dict(execution=execution, timeout_retired=retired)
        if not (result['acb_offset'].get('confirmed') or retired) or (not with_schedule and not with_install and not execution['verified']):
            raise ValueError('phase-control trial lacks the required configuration and safe command retirement')
    if with_group:
        group = verified_snapshot(fangge, 'native-group', native_group_record)
        result['group'] = dict(confirmed=False, host_record=group, outcome='duplex_not_confirmed')
    if with_controller:
        controller = verified_snapshot(fangge, 'native-controller', native_controller_record)
        fixed_opcode = fixed_group_opcode(plan, controller)
        if fixed_opcode is not None:
            result.update(fixed_group_opcode=hex(fixed_opcode), standard_fixed_group_confirmed=False)
        result['controller'] = dict(controller_receipt(group, controller), outcome='duplex_not_confirmed')
    if open_trial:
        raw = (trial/'observe/23121309.uart.bin').read_bytes()
        receipt = json.loads((trial/'observe/result.json').read_text())
        if sha(raw) != receipt['uart_sha256']:
            raise ValueError('OPEN UART hash mismatch')
        channel = verified_snapshot(fangge, 'native-open', native_open_record)
        member = verified_snapshot(fangge, 'native-member', native_member_record)
        link = audio['source'].get('services', {}).get('hi3372_to_ws63')
        current_uart = raw[receipt['reset_boundary']['offset']:]
        allocation = (group['set'], group['group'], controller.get('member_handle')) if group['initialized'] else None
        result['open'] = inspect_open(current_uart, link, channel, member, allocation, query_media=query_media)
        if (plan.get('ws63_signed'), plan.get('ws63_package')) == FANGGE_NATIVE_OPEN_INGRESS_PAIR:
            result['open']['controller_ingress'] = inspect_open_ingress(current_uart)
        radio_pairs = (FANGGE_VENDOR_RADIO_PAIR, FANGGE_VENDOR_RADIO_2M_PAIR, FANGGE_VENDOR_CRC_PAIR, *INSTALL_PAIRS)
        capture_version = {FANGGE_VENDOR_OPEN_CAPTURE_PAIR: '1', FANGGE_VENDOR_PRECURSOR_CAPTURE_PAIR: '2',
                           FANGGE_VENDOR_CONTEXT_PAIR: '2', **dict.fromkeys(radio_pairs, '2')}.get(pair)
        if capture_version:
            station = audio['source'].get('services', {}).get('ws63_to_hi3372')
            result['open']['vendor_ingress'] = inspect_vendor_open_ingress(
                current_uart, station, result['open'], expected_version=capture_version)
            if pair in (FANGGE_VENDOR_CONTEXT_PAIR, *radio_pairs):
                result['open']['vendor_context'] = inspect_vendor_context(current_uart, result['open']['vendor_ingress'])
                if b'[AUDIOCTRL] QUERY_VENDOR_MAP_' in current_uart or plan.get('vendor_map_ingress_version'):
                    result['open']['vendor_map_coverage'] = inspect_vendor_map_coverage(
                        current_uart, result['open']['vendor_context'])
            if pair in B2_QUEUE_PAIRS:
                result['b2_queue'] = inspect_b2_queue(
                    current_uart, result['open']['vendor_ingress'], result['open']['vendor_context'])
            if pair in radio_pairs:
                result['open']['vendor_radio'] = inspect_vendor_radio(
                    current_uart, result['open']['vendor_ingress'], result['open']['vendor_context'],
                    require_crc=pair in (FANGGE_VENDOR_CRC_PAIR,*INSTALL_PAIRS))
                if with_install:
                    evidence = inspect_vendor_install(current_uart,result['open'],guarded=guarded)
                    result['open']['vendor_install'] = evidence
                    if result['open']['confirmed'] and not evidence['confirmed']:
                        result['open'].update(confirmed=False,outcome=evidence['outcome'])
        if signed in HOST_PATH_IMAGES:
            paths = verified_snapshot(fangge,'host-paths',lambda raw: host_path_record(raw, guarded=guarded))
            paths['same_member'] = bool(member.get('initialized') and paths.get('initialized') and
                all(paths[k]==member[k] for k in ('generation','connection','set','label','handle')) and
                paths['group_handle']==controller.get('group_handle') and paths['handle']==controller.get('member_handle'))
            result['open']['host_paths'] = paths
            if not (paths['confirmed'] and paths['same_member']):
                result['open'].update(confirmed=False,outcome='host_path_or_member_evidence_missing')
        if signed in NATIVE_MEMBER_TRACE_IMAGES:
            trace = verified_snapshot(fangge, 'native-member-hci', native_member_hci_record)
            result['open']['member_hci'] = trace
            if trace['initialized'] and ((trace['generation'], trace['conn'], trace['set'], trace['handle']) !=
                (member.get('generation'), member.get('connection'), member.get('set'), member.get('handle')) or
                not trace['complete']):
                result['open'].update(confirmed=False, outcome='member_hci_identity_or_capacity_unverified')
            if signed in NATIVE_MEMBER_LABEL_IMAGES:
                standard = signed == NATIVE_MEMBER_STANDARD_SIGNED
                result['open']['label_before_create'] = labels_before_create(trace, 0xa803 if standard else 0xa812)
                if not result['open']['label_before_create']:
                    result['open'].update(confirmed=False, outcome='member_label_before_create_unverified')
                if standard:
                    status = standard_create_status(trace, member)
                    result['open']['standard_create'] = status
                    if status['raw_status'] != 0:
                        result['open'].update(confirmed=False, outcome=status['outcome'])
        if vendor_schedule is not None:
            schedule_report = join_radio(vendor_schedule, result['open'])
            result['open']['vendor_schedule'] = schedule_report
            if result['open']['confirmed'] and (not schedule_report['verified'] or
                    with_parent and not schedule_report.get('parent', {}).get('verified')):
                result['open'].update(confirmed=False, outcome='vendor_schedule_evidence_incomplete')
        if vendor_crc_init is not None:
            result['open']['vendor_crc_init'] = inspect_vendor_crc_init(vendor_crc_init,result['open'])
        if vendor_first_event is not None:
            result['open']['vendor_first_iob_event'] = inspect_first_iob_event(vendor_first_event, result['open'])
        if vendor_b4_trace is not None:
            configured = (inspect_controller(link, group, controller, int(signed in CONTROLLER_CROSS_IMAGES), bandwidth)
                          if link and group['initialized'] and group['set']==8 and group['group']==0 else {})
            label = inspect_local_label_update(vendor_b4_trace, result['open'], configured)
            result['open']['local_label_update'] = label
            if result['open']['confirmed'] and not label['confirmed']:
                result['open'].update(confirmed=False, outcome=label['outcome'])
        if signed in STOCK_PEER_SCHEDULE_IMAGES:
            protected = bool(registration.get('initialized') and registration['set']['confirmed'] and
                             member.get('initialized') and
                             (registration['generation'],registration['group']) == (member['generation'],member['set']))
            registration['member_matched'] = protected
            if vendor_peer_phase is not None:
                phase_evidence = join_registered_peer(vendor_peer_phase,result['open'],registration)
                result['open']['vendor_peer_phase'] = phase_evidence
                if result['open']['confirmed'] and not phase_evidence['verified']:
                    result['open'].update(confirmed=False,outcome='vendor_peer_phase_evidence_incomplete')
            if result['open']['confirmed'] and (not protected or registration['cleanup_blocked'] or
                                                not registration['clear']['confirmed']):
                result['open'].update(confirmed=False, outcome='verified_peer_schedule_lifetime_missing')
        if 'debugger_address' in plan:
            snapshot = json.loads((fangge/'result.json').read_text())
            diagnostics = {'0x54dac': (FANGGE_VENDOR_CONTEXT_PAIR, 'vendor_instant', inspect_vendor_instant),
                           '0x54f64': (FANGGE_VENDOR_RADIO_PAIR, 'vendor_phase_writer', inspect_vendor_phase_writer),
                           '0x5312a': (FANGGE_VENDOR_RADIO_PAIR, 'vendor_phase_selector', inspect_vendor_phase_selector),
                           '0x53104': (FANGGE_VENDOR_RADIO_PAIR, 'vendor_phase_store', inspect_vendor_phase_store),
                           '0x46c26': (FANGGE_VENDOR_RADIO_PAIR, 'vendor_search', inspect_vendor_search)}
            diagnostic = diagnostics.get(plan['debugger_address'])
            if (not diagnostic or signed != VENDOR_OPEN_CAPTURE_SIGNED or pair != diagnostic[0] or
                    snapshot.get('bcpu_status_window') is not True or
                    snapshot.get('hi3372_signed_sha256') != signed or snapshot.get('boot_exit') != 0 or
                    snapshot.get('snapshot_exit') != 0):
                raise ValueError('vendor debugger witness requires the pinned running control pair and capture')
            result['open'][diagnostic[1]] = diagnostic[2](
                (fangge/'normal-restart.log').read_bytes(), result['open'])
    if not audio['confirmed']:
        if with_auth:
            uart = (trial/'observe/23121309.uart.bin').read_bytes()
            result['auth_observations'] = {tag: ws63_events(uart, tag) for tag in
                ('QUERY_NATIVE_AUTH_ARMED','QUERY_NATIVE_AUTH_READY','QUERY_NATIVE_PARENT','PARENT_AUTH_RETIRED','FAIL')}
            if with_group:
                result['group']['configuration_observations'] = ws63_events(uart, 'PCM_CONFIG_SERVE')
            # Verified configuration replies establish the connection used by
            # this control request even if the later connection cleanup fails.
            if (with_controller and result['duplex_configure_replies_verified'] and group['initialized'] and
                    group['set'] in (8, 9, 10) and group['group'] == 0):
                link = audio['source']['services']['hi3372_to_ws63']
                result['controller'] = inspect_controller(link, group, controller,
                                                          int(signed in CONTROLLER_CROSS_IMAGES), bandwidth)
        return dict(result, outcome='duplex_control_retirement_unverified' if result['duplex_configure_replies_verified']
                    else 'duplex_configuration_incomplete')
    uart = (trial/'observe/23121309.uart.bin').read_bytes()
    receipt = json.loads((trial/'observe/result.json').read_text())
    evidence = audio['source']['services']
    if sha(uart) != evidence['sha256']['ws63_uart']:
        raise ValueError('WS63 UART hash mismatch')
    uart = uart[receipt['reset_boundary']['offset']:]
    link = evidence['hi3372_to_ws63']
    if with_group:
        result['group'] = inspect_group(uart, link, group, with_controller, open_trial=open_trial)
    if with_controller and group['initialized'] and group['set'] in (8, 9, 10) and group['group'] == 0:
        result['controller'] = inspect_controller(link, group, controller, int(signed in CONTROLLER_CROSS_IMAGES), bandwidth)
    result.update(inspect_parent(uart, evidence['ws63_to_hi3372'], open_trial=open_trial))
    if not with_auth or not result['confirmed']:
        return result
    request = result['fangge'] = verified_snapshot(fangge, 'native-parent', native_parent_record)
    parent = result['parent']
    result['auth'] = inspect_auth(uart, parent)
    requested = (80,80,0,0,0,link['generation'],link['local_conn'])
    actual = tuple(request.get(key) for key in
                   ('min_interval','max_interval','set_rc','role_rc','role','generation','connection'))
    accepted = (request['initialized'] and actual == requested and parent['role'] == 1 and
                result['ten_ms_parent_match'] and parent['protection'] == 0xf00 and not parent['map_pending'])
    if not accepted:
        return dict(result, confirmed=False, outcome='protected_10ms_parent_unverified')
    result['confirmed'] = result['auth']['confirmed']
    result['outcome'] = result['auth']['outcome']
    if with_group and result['confirmed']:
        result['confirmed'] = result['group']['confirmed']
        result['outcome'] = result['group']['outcome']
    if with_controller and (result['confirmed'] or result['group'].get('both_configurations_match')):
        result['confirmed'] = result['confirmed'] and result['controller']['confirmed']
        if result['auth']['confirmed']:
            result['outcome'] = result['controller']['outcome']
    if open_trial and result['confirmed']:
        result['confirmed'] = result['open']['confirmed']
        result['outcome'] = result['open']['outcome']
    if (pair in B2_QUEUE_PAIRS
            and result['confirmed'] and not result.get('b2_queue', {}).get('confirmed')):
        result.update(confirmed=False, outcome='b2_queue_unverified')
    if plan.get('live_map_version') == 1 and result['confirmed']:
        result.update(confirmed=False, outcome='live_map_diagnostic_only')
    if txpd_trial and result['confirmed']:
        result.update(confirmed=False, outcome='intrusive_txpd_diagnostic_only')
    if fixed_opcode == 0x2802:
        result['standard_fixed_group_confirmed'] = result['confirmed']
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('--require-standard-fixed-group', action='store_true',
                        help='require the real 0x2802 configuration, Host member and group retirement before OPEN')
    args = parser.parse_args(argv)
    try:
        result = review(args.trial)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(json.dumps(dict(outcome='invalid_evidence', error=str(error)), indent=2))
        return 2
    print(json.dumps(result, indent=2))
    confirmed = result['confirmed']
    if args.require_standard_fixed_group:
        confirmed = (confirmed and result.get('fixed_group_opcode') == '0x2802' and
                     result.get('standard_fixed_group_confirmed') is True)
    return 0 if confirmed else 1


if __name__ == '__main__':
    raise SystemExit(main())
