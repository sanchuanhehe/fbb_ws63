#!/usr/bin/env python3
"""Preserve pinned SSAP and native receive/lifecycle ABI evidence; no device access."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from prepare_overlay import COMMON_LIB, COMMON_PIN, HOST_LIB, HOST_PIN, LIB, PIN, ROOT, TOOL
from provenance import repository_state

FUNCTIONS = (
    'check_property_info', 'ssaps_add_property_sync', 'sapi_ssaps_add_service',
    'ssapc_find_structure', 'ssapc_discovery_services_req', 'ssapc_discovery_services_decode',
    'sapi_ssaps_add_property', 'cs_add_property', 'cs_reg_service',
    'cs_server_reg_tree', 'cs_reg_character', 'cs_item_reg', 'cs_item_new',
    'cs_find_item_by_handle', 'cs_free_service_var', 'cs_free_properties',
    'uuid_check_std_base', 'ssapc_split_service_by_type.constprop.16', 'ssapc_discovery_service_rsp',
    'uuid_setu2', 'uuid_getu2', 'uuid_get', 'ssapc_create_service',
    'ssapc_internal_discovery_service_cbk', 'ssapc_encode_discovery_service.isra.12',
    'ssaps_read_req_handle', 'ssaps_read_req_cbk_handle', 'ssaps_read_by_uuid_req_handle',
    'ssaps_send_response', 'gle_ssaps_send_response', 'ssapc_read_req', 'ssapc_read_req_by_uuid',
    'uapi_ssaps_send_response', 'ssaps_send_user_response',
)
EVENT_FUNCTIONS = (
    'ssaps_notify_indicate', 'ssaps_update_item_value', 'ssaps_update_item_value_by_type',
    'ssaps_item_value_send', 'ssaps_item_value_rsp', 'cs_get_item_value_by_type',
    'ssapc_value_handle', 'ssapc_value_cbk_handle', 'ssapc_indication_ack',
    'ssaps_indicate_cfm_handle',
)
LIFECYCLE_FUNCTIONS = (
    'ssap_recv_tm_data_cbk', 'ssap_recv_data_ind_cbk',
    'gle_ssap_delete_tl_link_by_addr', 'gle_fsm_free_arg',
    'ssapc_read_rsp_handle', 'ssapc_task_event_callback', 'cs_task_free', 'cs_tl_done',
)
RECONNECT_FUNCTIONS = (
    'gle_cm_connection_cbk', 'gle_cm_disconnection_cbk', 'gle_disconnect_create_cfm',
    'gle_connection_create', 'gle_connection_release',
    'gle_tm_controller_data_cbk', 'gle_tm_data_recv', 'gle_tm_data_recv_core',
    'gle_tm_default_tcid_release', 'gle_tm_lcid_done',
    'gle_cm_exter_cbk', 'gle_access_link_release_response',
    'gle_dm_trans_find_lcid_node_by_lcid', 'gle_aa_get_cfm_cbk_proc',
    'gle_tm_init', 'gle_access_trans_acb_data_handler_reg',
    'gle_hci_reg_acb_data_handler', 'gle_hci_reg_acb_data_handler_core',
    'gle_hci_acb_data_recv', 'gle_hci_recv_acb_data_header_proc',
    'gle_hci_recv_acb_data_recombination', 'gle_hci_clear_recv_buffer',
    'hci_tl_gle_recv_acb_data_proc', 'gle_hci_recv_data_pre_proc',
    'gle_hci_tl_recv_data_buff', 'gle_hci_tl_recv_data_proc.isra.0',
    'gle_init', 'gle_hci_init', 'gle_device_link_get_by_handle',
    'gle_device_link_remove', 'gle_device_link_remove_all',
    'gle_aa_remove_cache_data_packets_by_handle',
    'gle_qos_list_remove_by_hdl',
    'sle_connection_register_callbacks', 'btsrv_sle_connection_init',
    'btsrv_sle_conn_state_cbk', 'btsrv_handle_sle_connection_msg',
    'uapi_gle_cm_register_cbks',
    'ssapc_register_callbacks', 'ssaps_register_callbacks',
    'ssapc_internal_exchange_complete_cbk', 'ssapc_internal_discovery_service_cbk',
    'ssapc_internal_discovery_services_complete_cbk', 'btsrv_handle_sle_ssap_client_msg',
    'btsrv_sle_ssaps_mtu_change_cbk', 'btsrv_sle_ssap_server_callback_register',
    'btsrv_handle_ssaps_msg', 'btsrv_sle_ssapc_init', 'btsrv_sle_ssaps_init',
    'sle_disconnect_remote_device', 'sapi_gle_connection_release',
    'gle_connection_release_request',
    'sle_connect_remote_device',
)
LIFECYCLE_COMMON = ('fsm_event_func_external', 'fsm_q_buf_write', 'fsm_q_buf_done', 'schedule_loop')
RECONNECT_COMMON = LIFECYCLE_COMMON + (
    'sle_init_transport_layer', 'bth_recv_data',
    'hci_set_sle_data_recv_cbk', 'hci_get_sle_data_recv_cbk',
    'bt_acore_ipc_receive_data',
    'bth_reg_cbk_btc', 'pack_msg_ptr',
    'fsm_free',
    'btsrv_send_simple_msg', 'btsrv_register_msg_handle_func',
    'btsrv_task_init', 'btsrv_task_body', 'btsrv_handle_task_msg',
)
RECONNECT_CONTROLLER = (
    'hci_if_bth_init', 'hci_gle_send_acb_msg', 'hci_gle_rx_acb_data',
    'hci_if_handle_return_msg',
    'evt_task_comm_env_get',
    'evt_task_gle_acb_recv_acb_data', 'evt_task_gle_acb_create',
    'evt_task_gle_acb_destory', 'evt_task_gle_acb_env_deinit',
)

SECURITY_FUNCTIONS = (
    'sle_pair_remote_device','sle_get_pair_state','uapi_gle_start_pairing','sapi_gle_start_pairing',
    'sle_remove_paired_remote_device','uapi_gle_remove_pairing','sapi_gle_remove_pairing',
    'gle_sm_pairing_remove','gle_sm_pairing_remove_core','btsrv_sle_remove_pair_cbk',
    'gle_acore_remove_sm_key',
    'gle_sm_pairing_start','gle_sm_pairing_start_core','gle_sm_pairing_param_check',
    'gle_sm_negotiate_encrypt_algorithm','gle_sm_pairing_negotiate',
    'gle_sm_authentication_succeed_cbk','gle_sm_enable_encryption',
    'gle_sm_encrypt_change_cbk','gle_sm_cmd_enable_encryption','gle_sm_exter_cbk',
    'gle_sm_link_is_authenticated','gle_sm_link_is_encrypted','gle_sm_link_init','gle_sm_link_release',
    'btsrv_sle_authentication_complete_cbk','btsrv_sle_encrypt_complete_cbk',
    'btsrv_handle_sle_connection_msg','gle_aa_enable_encryption',
    'gle_aa_encrypt_change_cbk','gle_dm_secu_link_find_by_handle','gle_fsm_free_arg',
    'gle_sm_timer_link_restart','gle_sm_timer_repeated_attempts','gle_sm_timer_rtx',
    'gle_dm_secu_link_remove_node','gle_dm_secu_link_add_tail','gle_dm_secu_link_remove_all',
    'gle_sm_done','gle_sm_cleanup',
    'gle_sm_link_key_generate','gle_sm_generate_pub_pri_keys','gle_sm_dhkey_check','gle_sm_dhkey_confirm_code_key_generate',
)
BT_HOST_LIB = ROOT/'src/protocol/bt/host/bt/ws63-liteos-app/libbt_host.a'
BT_HOST_PIN = 'a3d5ae2b862c35a86c9e66d61ee1637fa2be816688ac0b6a4d9e11946e52ec30'
SECURITY_BT_FUNCTIONS = (
    'smp_ecdh_public_key_reserv','smp_ecdh_dh_key_reserv',
    'smp_ecdh_global_public_key_calc','smp_ecdh_ecc_calc_check',
    'smp_ecdh_get_global_private_key','smp_ecdh_get_global_public_key',
)
SECURITY_COMMON = LIFECYCLE_COMMON + (
    'bt_sync_smp_keys_from_global_to_file',
    'fsm_q_buf_read','fsm_inst_free','timer_add_lite','timer_restart_lite',
    'timer_del_lite','timer_del_free_lite','timer_expire_lite','timer_expire_in_sch_lite',
)
# Downstream of the already-owned external SM queue: an encryption request
# hands an HCI command node to a different FSM. Static evidence only; this
# selection does not add a runtime owner or certify secure incarnation reuse.
SECURITY_HCI_FUNCTIONS = (
    'gle_sm_enable_encryption', 'gle_sm_cmd_enable_encryption',
    'gle_sm_encryption_param_req_reply','gle_sm_encryption_param_req_negative_reply',
    'gle_sm_read_support_crypto_algo','gle_manager_enable','gle_sm_encrypt_param_req_cbk',
    'gle_sm_cmd_encrypt_param_req_reply','gle_sm_cmd_encrypt_param_req_negative_reply','gle_sm_cmd_read_support_crypto_algo',
    'gle_aa_encrypt_param_req_reply','gle_aa_encrypt_param_req_negative_reply','gle_aa_read_support_crypto_algo',
    'gle_aa_enable_encryption', 'pack_hci_gle_par', 'gle_hci_cmd_send_proc',
    'gle_hci_internal_command_send','gle_hci_command_check_send',
    'gle_hci_command_send', 'gle_hci_command_remove', 'gle_hci_command_clear',
    'gle_hci_command_rtx', 'gle_hci_cmd_send_proc_cbk',
    'gle_hci_tl_recv_data_buff', 'hci_tl_gle_recv_event_proc',
    'gle_aa_encrypt_change_cbk', 'gle_sm_encrypt_change_cbk',
    'btsrv_sle_encrypt_complete_cbk', 'btsrv_handle_sle_connection_msg',
    'gle_dm_secu_link_find_by_handle', 'gle_sm_link_release',
)
SECURITY_HCI_COMMON = LIFECYCLE_COMMON + (
    '_list_s_node_new','list_s_add_tail','list_s_remove_head',
    'fsm_free','fsm_q_buf_cleanup','fsm_q_buf_done','fsm_inst_free',
    'fsm_event_func_internal', 'fsm_q_buf_read',
    'timer_add_lite', 'timer_del_lite', 'timer_expire_lite', 'timer_expire_in_sch_lite',
)
SECURITY_HCI_CONTROLLER = (
    'lm_gle_acb_encryption_cleanup', 'lm_gle_acb_send_encryption_change_evt',
    'lm_gle_acb_fsm_find_srv', 'lm_gle_acb_fsm_delete_srv',
)
SECURITY_CONTROLLER = (
    'encrypt_init_ext','encrypt_init_sm3',
    'encrypt_set_hash_task','encrypt_set_sm3_task','encrypt_start_sm3','encrypt_execute_sm3',
    'encrypt_clear_sm3_tasks','encrypt_done_sm3','encrypt_aes_cmac_execute','encrypt_hmac_sm3_execute',
    'lm_gle_acb_fsm_find_srv','lm_gle_acb_fsm_delete_srv',
    'lm_gle_acb_retrieve_sk','lm_gle_acb_set_sk_hash_task','lm_gle_acb_set_iv',
    'lm_gle_acb_g_respond_start_enc','lm_gle_acb_t_start_enc',
    'lm_gle_acb_g_calculate_sk','lm_gle_acb_t_calculate_sk',
    'lm_gle_acb_encryption_create_srv_act','lm_gle_acb_encryption_cleanup',
    'lm_gle_acb_send_encryption_change_evt','lm_gle_acb_request_encryption_param',
    'evt_task_gle_iob_config_enc','evt_task_gle_iob_init','evt_task_gle_iob_fill_txpd',
    'evt_task_gle_iob_init_sed','evt_task_gle_iob_init_link_param',
    'evt_task_gle_iob_cal_basecnt','evt_task_gle_iob_set_basecnt',
    'evt_task_gle_acb_init_sed','evt_task_gle_get_rx_length',
    'hci_gle_rx_acb_data','hci_gle_rx_icb_data',
    'evt_task_gle_acb_process_rx_content_isr','evt_task_gle_acb_process_rx_desc_isr',
    'evt_task_gle_iob_process_rx_content_isr','evt_task_gle_iob_process_rx_desc_isr',
    'evt_task_gle_acb_set_mic_trx_filter',
)
PARAMETER_FUNCTIONS = (
    'sle_default_connection_param_set','uapi_gle_private_connection_param_set',
    'sapi_gle_private_connection_param_set_request','gle_private_connection_param_set_request',
    'gle_private_connection_param_set','gle_set_hci_default_connect_param',
    'gle_get_hci_connect_param','gle_hci_connect_param_init',
    'gle_access_link_establish_request','gle_access_link_release_request',
    'sle_update_connect_param','uapi_gle_connection_param_update',
    'sapi_gle_connection_param_update_request','gle_connection_param_update_request',
    'gle_connection_param_update','gle_access_link_connect_param_update',
    'gle_connect_update_cfm','gle_connect_update_req_cfm',
    'gle_cm_connection_update_cbk','gle_cm_connection_update_replay_cbk',
    'btsrv_sle_conn_update_cbk','btsrv_sle_conn_update_req_cbk',
    'btsrv_handle_sle_connection_msg',
    'gle_hci_cmd_send_proc','gle_hci_cmd_send_proc_cbk',
    'gle_hci_command_send','gle_hci_internal_command_send',
    'gle_hci_command_remove','gle_hci_command_clear','gle_hci_command_rtx',
    'gle_hci_get_command_list','gle_hci_get_pend_command',
    'gle_hci_ev_command_status','gle_hci_cmd_find_by_cmd_status_evt',
    'gle_hci_reg_cmd_rmv_cbk','gle_hci_get_cmd_rmv_cbk',
    'gle_access_link_update_response',
)
PARAMETER_CONTROLLER = (
    'lm_gle_acb_conn_upd_get_fsm_id','lm_gle_conn_upd_end_process',
    'lm_gle_conn_upd_del_srv_fsm_act','lm_gle_conn_upd_instant_cbk',
    'lm_gle_acb_fsm_find_srv','lm_gle_acb_fsm_delete_srv',
    'lm_gle_hci_conn_update_act','lm_gle_llcp_conn_param_req_act',
    'evt_task_gle_acb_get_timeout','evt_task_gle_acb_set_timeout','evt_task_gle_acb_check_timeout',
    'lm_gle_hci_disc_act','lm_gle_send_terminate_process','lm_gle_acb_disc_with_terminate_act',
    'lm_gle_acb_terminate_to_act','lm_gle_acb_terminate_ack_act','lm_gle_acb_send_disc_cmp',
    'em_dynamic_config','em_dynamic_config_max_em_size_16k',
    'em_dynamic_config_max_em_size_32k','em_offset_calc',
    'evt_task_gle_acb_get_interval','evt_task_gle_acb_set_interval',
    'lm_gle_acb_conn_update_auto_req_act','lm_gle_acb_conn_update_auto_req_srv_act',
    'lm_gle_acb_conn_update_cmp_act','lm_gle_acb_conn_update_to_act',
    'lm_gle_llcp_conn_update_ind_act','lm_gle_llcp_conn_update_ind_srv_act',
    'lm_gle_send_hci_gle_conn_update_cmp',
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='fresh artifacts/ws63-audio directory')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--events', action='store_true', help='audit native notification/indication paths instead of property builders')
    selection.add_argument('--lifecycle', action='store_true', help='audit queued receive ownership, dispatch and link destruction before reconnect')
    selection.add_argument('--reconnect', action='store_true', help='audit connection reports, disconnect ordering, HCI/TM queues and receive ownership')
    selection.add_argument('--security', action='store_true', help='audit pairing/authentication/encryption notifications and IOB crypto consumers; no key or device access')
    selection.add_argument('--security-hci', action='store_true', help='audit downstream encryption HCI command/event lifetimes; static only, no key/device access or secure recovery claim')
    selection.add_argument('--parameters', action='store_true', help='audit parent interval request/completion ownership and EM capacity selection; no device access')
    args = parser.parse_args()
    need_common = args.lifecycle or args.reconnect or args.security or args.security_hci or args.parameters
    need_controller = args.reconnect or args.security or args.security_hci or args.parameters
    if Path(args.name).name != args.name or args.name in ('.', '..'):
        parser.error('fresh single directory name required')
    if hashlib.sha256(HOST_LIB.read_bytes()).hexdigest() != HOST_PIN:
        raise RuntimeError('Host ABI changed; do not reuse offsets')
    if need_common and hashlib.sha256(COMMON_LIB.read_bytes()).hexdigest() != COMMON_PIN:
        raise RuntimeError('Common FSM ABI changed; re-audit queue ownership')
    if need_controller and hashlib.sha256(LIB.read_bytes()).hexdigest() != PIN:
        raise RuntimeError('Controller transport ABI changed; re-audit receive provenance')
    if args.security and hashlib.sha256(BT_HOST_LIB.read_bytes()).hexdigest() != BT_HOST_PIN:
        raise RuntimeError('Shared Host SMP ABI changed; do not substitute Controller ECC evidence')
    out = ROOT/'artifacts/ws63-audio'/args.name
    out.mkdir(parents=True, exist_ok=False)
    (out/'driver.py').write_bytes(Path(__file__).read_bytes())
    commands = []

    def run(tool, *args):
        command = [str(TOOL/('riscv32-linux-musl-'+tool)), *map(str,args)]
        commands.append(command)
        return subprocess.check_output(command)

    symbols = run('nm', '-A', HOST_LIB).decode()
    (out/'host-symbols.txt').write_text(symbols)
    records = {}
    functions = PARAMETER_FUNCTIONS if args.parameters else SECURITY_HCI_FUNCTIONS if args.security_hci else SECURITY_FUNCTIONS if args.security else RECONNECT_FUNCTIONS if args.reconnect else LIFECYCLE_FUNCTIONS if args.lifecycle else EVENT_FUNCTIONS if args.events else FUNCTIONS
    libraries = [(HOST_LIB, symbols, functions)]
    if need_common:
        common_symbols = run('nm', '-A', COMMON_LIB).decode()
        (out/'common-symbols.txt').write_text(common_symbols)
        libraries.append((COMMON_LIB, common_symbols, SECURITY_HCI_COMMON if args.security_hci else SECURITY_COMMON if args.security else RECONNECT_COMMON if args.reconnect else LIFECYCLE_COMMON))
    if need_controller:
        controller_symbols = run('nm', '-A', LIB).decode()
        (out/'controller-symbols.txt').write_text(controller_symbols)
        libraries.append((LIB, controller_symbols, PARAMETER_CONTROLLER if args.parameters else SECURITY_HCI_CONTROLLER if args.security_hci else SECURITY_CONTROLLER if args.security else RECONNECT_CONTROLLER))
    if args.security:
        bt_symbols=run('nm','-A',BT_HOST_LIB).decode()
        (out/'bt-host-symbols.txt').write_text(bt_symbols)
        libraries.append((BT_HOST_LIB,bt_symbols,SECURITY_BT_FUNCTIONS))
    for library, listing, names in libraries:
        for function in names:
            owners = re.findall(r'^[^\n]*\.a:([^:]+):[0-9a-f]+ [Tt] '+re.escape(function)+r'$', listing, re.M)
            if len(owners) != 1:
                raise RuntimeError('Unexpected definition count: '+function)
            obj = out/owners[0]
            if not obj.exists():
                obj.write_bytes(run('ar', 'p', library, owners[0]))
                (out/(obj.name+'.asm')).write_bytes(run('objdump', '-dr', obj))
                if args.security or args.security_hci or args.parameters:
                    # Dispatch tables live in data sections: -dr alone does not
                    # identify which case a message number actually selects.
                    (out/(obj.name+'.relocations.txt')).write_bytes(run('objdump', '-r', obj))
            table = run('objdump', '-t', obj).decode()
            if not any(line.startswith('00000000') and '.text.'+function in line and line.endswith(' '+function) for line in table.splitlines()):
                raise RuntimeError('Function section/offset changed: '+function)
            evidence = out/(function+'.asm')
            evidence.write_bytes(run('objdump', '-dr', '-j', '.text.'+function, obj))
            records[function] = {'library':str(library), 'object':obj.name, 'sha256':hashlib.sha256(evidence.read_bytes()).hexdigest()}
    (out/'manifest.json').write_text(json.dumps({
        'repository':repository_state(), 'host_sha256':HOST_PIN, 'functions':records,
        'driver_sha256':hashlib.sha256((out/'driver.py').read_bytes()).hexdigest(),
        'selection':'parameters' if args.parameters else 'security-hci' if args.security_hci else 'security' if args.security else 'reconnect' if args.reconnect else 'lifecycle' if args.lifecycle else 'events' if args.events else 'properties',
        'host_path':str(HOST_LIB), 'commands':commands,
        'common_library':{'path':str(COMMON_LIB),'sha256':COMMON_PIN} if need_common else None,
        'controller_library':{'path':str(LIB),'sha256':PIN} if need_controller else None,
        'bt_host_library':{'path':str(BT_HOST_LIB),'sha256':BT_HOST_PIN} if args.security else None,
        'objects':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.glob('*.obj')},
        'relocations':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.glob('*.relocations.txt')},
        'scope':'static original native ABI evidence only; no service discovery or method/event RF pass',
    }, indent=2)+'\n')
    print(out)


if __name__ == '__main__':
    main()
