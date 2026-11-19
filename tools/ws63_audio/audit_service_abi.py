#!/usr/bin/env python3
"""Preserve pinned SSAP and native receive/lifecycle ABI evidence; no device access."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
from bisect import bisect_right
from pathlib import Path
from audit_timer import ROM_PIN
from compiled_evidence import Functions,edge
from firmware_equivalence import allocated_bytes
from stack_audit import instructions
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
    'gle_aa_encrypt_change_cbk','gle_dm_secu_link_find_by_handle','gle_dm_secu_link_find_by_rmt_addr','gle_fsm_free_arg',
    'gle_disconnect_create_cfm',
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
    'smp_ecdh_public_key_generate','smp_ecdh_get_dh_key','btos_new','btos_free',
)
SECURITY_COMMON = LIFECYCLE_COMMON + (
    'bt_sync_smp_keys_from_global_to_file',
    'fsm_q_buf_read','fsm_inst_free','timer_add_lite','timer_restart_lite',
    'timer_del_lite','timer_del_free_lite','timer_expire_lite','timer_expire_in_sch_lite',
    'mem_news','mem_frees','mp_seckey_patch',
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
    'gle_aa_encrypt_change_cbk', 'gle_sm_encrypt_change_cbk', 'gle_hci_cbk', 'gle_hci_cbk_traverse',
    'gle_sm_reg_cbk', 'gle_sm_reg_cfm_cbk',
    'btsrv_sle_encrypt_complete_cbk', 'btsrv_handle_sle_connection_msg',
    'gle_dm_secu_link_find_by_handle', 'gle_sm_link_release',
)
SECURITY_HCI_COMMON = LIFECYCLE_COMMON + (
    'bth_recv_data', 'pack_msg_ptr',
    '_list_s_node_new','list_s_add_tail','list_s_remove_head',
    'fsm_free','fsm_q_buf_cleanup','fsm_q_buf_done','fsm_inst_free',
    'fsm_event_func_internal', 'fsm_q_buf_read',
    'timer_add_lite', 'timer_del_lite', 'timer_expire_lite', 'timer_expire_in_sch_lite',
)
SECURITY_HCI_CONTROLLER = (
    'hci_gle_send_evt_msg','hci_gle_send_evt_msg_without_log','api_c2h_write','hci_init',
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


HOST_MP_ROM_RANGES={'init':(0x14a158,0x14a188),'free':(0x14a188,0x14a19c),
    'public_rom':(0x14a20c,0x14a248)}
HOST_MP_LINKED=('smp_ecdh_public_key_reserv','smp_ecdh_dh_key_reserv',
    'smp_ecdh_global_public_key_calc','smp_ecdh_ecc_calc_check','gle_sm_dhkey_check',
    'mem_news','mem_frees','btos_new','btos_free','__wrap_btos_free',
    'osal_vmalloc','osal_vfree','osal_kfree','__wrap_LOS_MemFree','ws63_native_task_heap_free','mp_seckey_patch')

HOST_MP_CUSTODY_CHECKS=('strong_entries known_host_init_free_wrapped original_ROM_preserved '
    'exact_native_metadata real_kernel_route parent_gate epoch_gate lifecycle_gate retired_report no_new_payload_pool_task_or_output').split()


def host_mp_linked(assembly,symbols):
    """Selected compiled boundary witnesses; ROM-internal calls are not wrapped."""
    f=Functions(assembly,symbols);code=f.code
    def sym(name,address=None,size=None):
        found=re.findall(r'^([0-9a-f]+)(?: ([0-9a-f]+))? ([A-Za-z]) '+re.escape(name)+r'$',symbols,re.M)
        return len(found)==1 and (address is None or int(found[0][0],16)==address) and (size is None or bool(found[0][1]) and int(found[0][1],16)==size)
    init=code('__wrap_mp_var_init');free=code('__wrap_mp_var_free');kernel=code('ws63_native_host_mp_kernel_free')
    def lifecycle(n):
        b=code(n,part=True)
        return edge(b,'ws63_native_host_mp_quiescent') or (edge(b,'aes_other_owned_idle') and
            edge(code('aes_other_owned_idle'),'ws63_native_host_mp_quiescent'))
    entries=('__wrap_mp_var_init','__wrap_mp_var_free','ws63_native_host_mp_kernel_free','ws63_native_host_mp_quiescent','ws63_native_host_mp_get_stats')
    checks=dict(
        strong_entries=all(bool(re.search(r'^[0-9a-f]+ [0-9a-f]+ T '+n+r'$',symbols,re.M)) for n in entries),
        known_host_init_free_wrapped=all(all(edge(code(n),v) for v in ('__wrap_mp_var_init','__wrap_mp_var_free')) and
            not any(edge(code(n),v) for v in ('mp_var_init','mp_var_free')) for n in ('smp_ecdh_public_key_reserv','smp_ecdh_dh_key_reserv')),
        original_ROM_preserved=edge(init,'mp_var_init') and edge(free,'mp_var_free') and sym('mp_var_init',0x14a158) and sym('mp_var_free',0x14a188),
        exact_native_metadata=all(sym(n,a) for n,a in (('s_pubkey_mpint_par',0x182880),('s_pubkey_proj_par',0x182884),('s_pubkey_affine_par',0x18287c))) and
            sym('g_ecdh_ecc_calc_state',size=1) and sym('g_bth_global_heap_statistic_enable',size=4),
        real_kernel_route=edge(code('__wrap_LOS_MemFree'),'ws63_native_host_mp_kernel_free') and edge(kernel,'LOS_MemFree') and not edge(kernel,'__wrap_LOS_MemFree'),
        parent_gate=edge(code('parent_auth_queues'),'ws63_native_host_mp_quiescent'),
        epoch_gate=edge(code('ws63_crypto_epoch_retire'),'ws63_native_host_mp_quiescent'),
        lifecycle_gate=all(lifecycle(n) for n in ('__wrap_encrypt_init','aes_lifecycle')),
        retired_report=edge(code('parent_auth_retired'),'ws63_native_host_mp_get_stats'),
        no_new_payload_pool_task_or_output=not any(edge(b,n) for b in (init,free,kernel,code('ws63_native_host_mp_quiescent')) for n in
            ('LOS_MemAlloc','dts_malloc','fsm_msg_alloc','osal_kthread_create','osal_printk','audio_pcm_submit')))
    if set(checks)!=set(HOST_MP_CUSTODY_CHECKS) or not all(checks.values()):raise ValueError('compiled Host MP custody changed: '+repr(checks))
    return dict(version=1,checks=checks,scope='selected ELF init/free loans and exact kernel route; not all ROM/indirect/future callers, algorithm or generation fence',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


PAIR_CONTEXT_CHECKS=('post_captures','consumer_checks','release_entry','native_release_preserved',
    'release_return','disconnect_wrap','native_lookup','fixed_metadata','no_new_runtime_work')


SM_CONTEXT_CHECKS=PAIR_CONTEXT_CHECKS+('handle_lookup','post_erase_edge','cancel_erase_edge','erase_byte_store')


def pair_context_linked(assembly,symbols,version=1):
    """Sized selected native/adapter call sites, not whole producer closure."""
    if type(version) is not int or version not in (1,2):raise ValueError("known typed SM context version required")
    f=Functions(assembly,symbols);code=f.code
    capture=code('security_pair_capture',part=True);current=code('security_pair_current',part=True)
    release=code('__wrap_gle_sm_link_release')
    begin=code('ws63_native_security_link_release_begin');end=code('ws63_native_security_link_release_end')
    def sized(name,size):
        return len(re.findall(r'^[0-9a-f]+ '+f'{size:08x}'+r' [bBdD] '+re.escape(name)+r'$',symbols,re.M))==1
    def call(body,name):
        return any(op in ('jal','jal16','call','tail','j','j16') and
            re.search(r'<'+re.escape(name)+r'(?:\.(?:constprop|isra|part)\.\d+)*>$',arg) for _,op,arg in body)
    checks=dict(post_captures=call(code('ws63_native_security_queue_post'),'security_pair_capture'),
        consumer_checks=call(code('security_finish',part=True),'security_pair_current'),
        release_entry=edge(release,'ws63_native_security_link_release_begin'),
        native_release_preserved=edge(release,'gle_sm_link_release'),
        release_return=edge(release,'ws63_native_security_link_release_end'),
        disconnect_wrap=edge(code('gle_disconnect_create_cfm'),'__wrap_gle_sm_link_release'),
        native_lookup=all(edge(b,'gle_dm_secu_link_find_by_rmt_addr') for b in (capture,current)),
        fixed_metadata=sized('tickets',960) and sized('pair_epochs',128) and sized('pair_releasing',32),
        no_new_runtime_work=not any(edge(b,n) for b in (capture,current,begin,end) for n in
            ('btos_new','LOS_MemAlloc','dts_malloc','osal_printk','osal_kthread_create','audio_submit')))
    if version==2:
        erase=code('security_secret_clear',part=True)
        checks.update(handle_lookup=all(edge(b,'gle_dm_secu_link_find_by_handle') for b in (capture,current)),
            post_erase_edge=call(code('ws63_native_security_queue_post'),'security_secret_clear'),
            cancel_erase_edge=call(code('security_finish',part=True),'security_secret_clear'),
            erase_byte_store=any(op in ('sb','sb16') and re.match(r'(?:zero|x0),',arg) for _,op,arg in erase))
        checks['no_new_runtime_work'] &= not any(edge(erase,n) for n in
            ('btos_new','LOS_MemAlloc','dts_malloc','osal_printk','osal_kthread_create','audio_submit'))
    if set(checks)!=set(SM_CONTEXT_CHECKS if version==2 else PAIR_CONTEXT_CHECKS) or not all(checks.values()):raise ValueError('compiled SM context boundary changed: '+repr(checks))
    return dict(version=version,checks=checks,scope='selected SM native context and release-call interval; erase edges/store only, not complete CFG/producer closure',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def bounded_rom_slice(data,lo,hi):
    if type(lo) is not int or type(hi) is not int or not 0x100000<=lo<hi<=0x100000+len(data):
        raise ValueError('saved ROM range outside the actual dump; ELF veneers are not ROM bytes')
    return data[lo-0x100000:hi-0x100000]


def host_mp_rom_contract(parts):
    code={name:{a:(op,arg) for a,op,arg in instructions(parts[name])} for name in HOST_MP_ROM_RANGES}
    for name,(lo,hi) in HOST_MP_ROM_RANGES.items():
        if not code[name] or min(code[name])!=lo or max(code[name])>=hi:raise ValueError('wrong ROM function range')
    def i(name,a,op,arg):return code[name].get(a)==(op,arg)
    checks=dict(
        allocates2368=i('init',0x14a15a,'lui','s0,0x1') and i('init',0x14a15c,'addi','a0,s0,-1728'),
        uses_installed_alloc_veneer=i('init',0x14a160,'jal','ra,0x14ce58'),
        publishes_base=i('init',0x14a164,'l.li','a5,0x182880') and i('init',0x14a16a,'sw','a0,0(a5)'),
        projection_offset1472=i('init',0x14a170,'addi','a5,a0,1472') and i('init',0x14a174,'l.li','a4,0x182884') and i('init',0x14a17a,'sw','a5,0(a4)'),
        affine_offset2240=i('init',0x14a16c,'addi','s0,s0,-1856') and i('init',0x14a17c,'add','a0,a0,s0') and i('init',0x14a17e,'l.li','a5,0x18287c') and i('init',0x14a184,'sw','a0,0(a5)'),
        free_uses_base_and_installed_veneer=i('free',0x14a18a,'l.li','s0,0x182880') and i('free',0x14a190,'lw','a0,0(s0)') and i('free',0x14a192,'jal','ra,0x14ce50'),
        clears_base_after_void_free=i('free',0x14a196,'sw','zero,0(s0)') and i('free',0x14a19a,'popret','{ra,s0},16'),
        rom_public_helper_calls_rom_init=i('public_rom',0x14a218,'jal','ra,0x14a158') and i('public_rom',0x14a22a,'j','0x14a188'))
    if not all(checks.values()):raise ValueError('Host MP ROM witnesses changed: '+repr(checks))
    return checks


def indexed_callers(f,targets):
    """One instruction pass; only sized T/t ranges, never data/zero-size aliases.

    Direct ELF calls are references, not a proof of absence of ROM or indirect
    callers. Avoid scanning the entire instruction list for every function.
    """
    groups={}
    for start,size,name in f.symbols:
        if size:groups.setdefault(start,[]).append((size,name))
    starts=sorted(groups);out=[]
    pattern=re.compile(r'<('+ '|'.join(map(re.escape,sorted(targets))) +r')>$')
    for at,op,arg in f.insns:
        if op not in ('jal','jal16','j','j16','call','tail'):continue
        match=pattern.search(arg)
        if not match:continue
        ix=bisect_right(starts,at)-1
        owners=[name for size,name in groups[starts[ix]] if at<starts[ix]+size] if ix>=0 else []
        if not owners:continue # executable padding/data is not a proved caller
        out.append(dict(address=at,target=match[1],caller_candidates=owners,boundary='sized ELF FUNC'))
    return out


def decode_patch_jump(original,words):
    """SDK Version1 AUIPC x6 / JALR x0,x6 sequence, at the original PC."""
    if type(original) is not int or not 0<=original<2**32 or original&1 or len(words)!=2:
        raise ValueError('aligned original PC and two patch words required')
    a,b=words
    if any(type(v) is not int or not 0<=v<2**32 for v in words) or a&0xfff!=0x317 or b&0xfffff!=0x30067:
        raise ValueError('unsupported patch jump encoding')
    upper=a&0xfffff000;upper=upper if upper<2**31 else upper-2**32
    lower=b>>20;lower=lower if lower<0x800 else lower-0x1000
    return (original+upper+lower)&0xfffffffe


def host_mp_image_patch(data,cfg,symbols):
    """Postprocessed BIN patch tables; an ELF zero template is not live state."""
    values={}
    for line in cfg.splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k,v=line.split('=',1);values[k.strip()]=v.strip()
    required={'Device_Code_Version':'Version1','Patch_Cpu_Core':'APPLICATION','Table_Max_Size':'8','Table_Reg_Size':'8','TABLE_REG_CONUT':'194'}
    if any(values.get(k)!=v for k,v in required.items()):raise ValueError('current WS63 Version1 long-patch table required')
    base=int(values['Patch_TBL_Run_Address'],16);offset=int(values['Patch_TBL_Address'],16)-int(values['Patch_File_Address'],16)
    if (base!=symbols['patch_remap']['address'] or symbols['patch_remap']['size']!=194*8 or
        symbols['patch_cmp']['address']!=base+194*8 or symbols['patch_cmp']['size']!=197*4):
        raise ValueError('ELF patch table identities/layout changed')
    def read(off,n):
        if off<0 or n<=0 or off+n>len(data):raise ValueError('patch bytes outside application BIN')
        return data[off:off+n]
    table=struct.unpack('<197I',read(offset+194*8,197*4))
    if table[0]!=0 or table[1]!=base or not 0<table[2]<=192 or any(table[3+table[2]:]):
        raise ValueError('malformed comparator header/count/padding')
    active=table[3:3+table[2]]
    if any(not v&1 for v in active) or len({v&~1 for v in active})!=len(active):raise ValueError('disabled/duplicate patch comparison')
    for name in ('mp_var_init','mp_var_free'):
        if any(v&~1==symbols[name]['address'] for v in active):raise ValueError('Host MP allocator functions patched: re-audit ROM path')
    matches=[i for i,v in enumerate(active) if v&~1==symbols['mp_seckey']['address']]
    if len(matches)!=1:raise ValueError('configured secret-key patch missing/ambiguous in application BIN')
    slot=matches[0];encoded=read(offset+16+slot*8,8);words=struct.unpack('<2I',encoded)
    target=decode_patch_jump(active[slot]&~1,words)
    if target!=symbols['mp_seckey_patch']['address']:raise ValueError('BIN secret-key patch target differs from exact ELF symbol')
    return dict(scope='configured postprocessed application BIN mapping, not execution or live FPB proof',
        slot=slot,comparator_word=active[slot],original_address=active[slot]&~1,target_address=target,
        comparator_register_address=0xe0000010+4*slot,remap_address=base+16+slot*8,encoded_words=list(words),
        remap_base=base,expected_comparator_words=list(table[3:195]),expected_control_low5=7,
        allocator_init_free_patched=False,live_readback_proved=False,algorithm_proved=False)


def host_mp_reference(out,rom,elf,run,image=None):
    data=rom.read_bytes()
    if hashlib.sha256(data).hexdigest()!=ROM_PIN:raise ValueError('pinned saved ROM required')
    elf_data=elf.read_bytes();nm=run('nm','-n','-S',elf).decode();asm=run('objdump','-d',elf).decode()
    (out/'host-mp.symbols.txt').write_text(nm);f=Functions(asm,nm);parts={}
    for name,(lo,hi) in HOST_MP_ROM_RANGES.items():
        bounded_rom_slice(data,lo,hi)
        text=run('objdump','-D','-b','binary','-m','riscv:rv32','--adjust-vma=0x100000',
            f'--start-address={lo}',f'--stop-address={hi}',rom).decode();parts[name]=text
        p=out/('host-mp-'+name+'.rom.asm');p.write_text(text)
    checks=host_mp_rom_contract(parts)
    symbols={}
    for line in nm.splitlines():
        q=line.split()
        if len(q) in (3,4):symbols[q[-1]]=dict(address=int(q[0],16),size=int(q[1],16) if len(q)==4 else None,kind=q[-2])
    for name,address in (('s_pubkey_mpint_par',0x182880),('s_pubkey_proj_par',0x182884),('s_pubkey_affine_par',0x18287c)):
        if symbols.get(name,{}).get('address')!=address:raise ValueError('MP metadata symbol changed')
    veneer_checks={}
    for name,address,target in (('free',0x14ce50,'mem_frees'),('new',0x14ce58,'mem_news')):
        if symbols.get('__wrap_mem_'+('frees' if name=='free' else 'news'),{}).get('address')!=address:
            raise ValueError('installed allocator veneer identity changed')
        raw=allocated_bytes(elf_data,address,4);p=out/('host-mp-'+name+'.veneer.bin');p.write_bytes(raw)
        text=run('objdump','-D','-b','binary','-m','riscv:rv32',f'--adjust-vma={address}',p).decode()
        p=out/('host-mp-'+name+'.veneer.asm');p.write_text(text)
        body=instructions(text);target_address=symbols[target]['address']
        ok=len(body)==1 and body[0][0]==address and body[0][1] in ('j','j16') and int(body[0][2],16)==target_address
        if not ok:raise ValueError('installed MP allocator veneer no longer jumps to exact linked target')
        veneer_checks[name]=True
    linked={}
    for name in HOST_MP_LINKED:
        body=f.code(name);(out/('host-mp-'+name+'.linked.json')).write_text(json.dumps(body,indent=2)+'\n');linked[name]=body
    custody=host_mp_linked(asm,nm) if '__wrap_mp_var_init' in symbols else None
    wrapped=lambda n:'__wrap_'+n if custody and n in ('mp_var_init','mp_var_free') else n
    route_checks=dict(
        public_reserve_calls_mp=all(edge(linked['smp_ecdh_public_key_reserv'],wrapped(n)) for n in ('mp_var_init','mp_seckey','mp_pubkey','mp_var_free')),
        dh_reserve_calls_mp=all(edge(linked['smp_ecdh_dh_key_reserv'],wrapped(n)) for n in ('mp_var_init','mp_dhkey','mp_var_free')),
        sle_dh_uses_shared_host=edge(linked['gle_sm_dhkey_check'],'smp_ecdh_dh_key_reserv'),
        alloc_uses_btos=edge(linked['mem_news'],'btos_new') and edge(linked['btos_new'],'osal_vmalloc') and edge(linked['osal_vmalloc'],'LOS_MemAlloc'),
        free_uses_owned_btos=edge(linked['mem_frees'],'__wrap_btos_free') and edge(linked['__wrap_btos_free'],'btos_free'),
        btos_reaches_kernel=edge(linked['btos_free'],'osal_vfree') and edge(linked['osal_vfree'],'osal_kfree') and
            edge(linked['osal_kfree'],'__wrap_LOS_MemFree'),
        unclaimed_free_preserves_kernel_route=edge(linked['__wrap_LOS_MemFree'],'ws63_native_task_heap_free') and edge(linked['ws63_native_task_heap_free'],'LOS_MemFree'))
    if not all(route_checks.values()):raise ValueError('linked Host MP memory route changed: '+repr(route_checks))
    callers=indexed_callers(f,{'mp_var_init','mp_var_free','smp_ecdh_public_key_reserv','smp_ecdh_dh_key_reserv',
        'smp_ecdh_global_public_key_calc','smp_ecdh_ecc_calc_check','mp_seckey_patch','__wrap_mp_var_init','__wrap_mp_var_free'})
    metadata={k:symbols[k] for k in ('s_pubkey_mpint_par','s_pubkey_proj_par','s_pubkey_affine_par',
        'g_ecdh_ecc_calc_state','g_bth_global_heap_statistic_enable')}
    image_patch=None
    if image:
        cfg=ROOT/'src/build/config/target_config/ws63/patch_config/ws63-liteos-app.cfg'
        image_patch=host_mp_image_patch(image.read_bytes(),cfg.read_text(),symbols)
        image_patch.update(image_path=str(image),image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
            config_path=str(cfg),config_sha256=hashlib.sha256(cfg.read_bytes()).hexdigest(),
            generator_sha256=hashlib.sha256((ROOT/'src/build/script/patch/patch_riscv.py').read_bytes()).hexdigest(),
            runtime_init_source_sha256=hashlib.sha256((ROOT/'src/application/ws63/ws63_liteos_application/main.c').read_bytes()).hexdigest(),
            patch_driver_source_sha256=hashlib.sha256((ROOT/'src/drivers/chips/ws63/arch/riscv/riscv31/flash_patch.c').read_bytes()).hexdigest(),
            elf_cmp_template_zero=not any(allocated_bytes(elf_data,symbols['patch_cmp']['address'],symbols['patch_cmp']['size'])))
        (out/'host-mp-patch.cfg').write_bytes(cfg.read_bytes())
    result=dict(scope='pinned ROM scratch layout, exact installed ELF veneers and selected memory routes; no keys/device access, kernel-free receipt or full caller/future-generation proof',
        rom=dict(path=str(rom),sha256=ROM_PIN,ranges=HOST_MP_ROM_RANGES),elf=dict(path=str(elf),sha256=hashlib.sha256(elf_data).hexdigest()),
        scratch_request_bytes=2368,view_offsets=dict(proj=1472,affine=2240),rom_checks=checks,veneer_checks=veneer_checks,
        linked_checks=route_checks,symbol_metadata=metadata,elf_direct_callers=callers,image_patch_reference=image_patch,custody_reference=custody,
        indirect_and_rom_callers_exhaustive=False,rom_public_helper_bypasses_elf_mp_wrapping=True,
        outputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.name.startswith('host-mp')},
        actual_kernel_free_proved=False,private_or_live_scratch_read=False,secure_recovery_proved=False,hardware_execution=False,full_acceptance=False)
    (out/'host-mp-reference.json').write_text(json.dumps(result,indent=2)+'\n');return result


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
    parser.add_argument('--rom',type=Path,help='security only: pinned saved ROM for Host MP scratch functions; requires --layout-elf')
    parser.add_argument('--layout-elf',type=Path,help='security only: exact candidate allocator veneers and memory routes; requires --rom')
    parser.add_argument('--image-bin',type=Path,help='optional postprocessed application BIN: identify Host MP hardware-patch configuration, not runtime execution')
    args = parser.parse_args()
    if bool(args.rom)!=bool(args.layout_elf) or (args.rom and not args.security) or (args.image_bin and not args.rom):
        parser.error('Host MP reference requires --security, --rom and --layout-elf together')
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
            section='.patch.text.on.flash' if function=='mp_seckey_patch' else '.text.'+function
            definitions=[line.split() for line in table.splitlines() if line.endswith(' '+function) and ' F ' in line]
            if (len(definitions)!=1 or definitions[0][0]!='00000000' or definitions[0][-3]!=section or
                int(definitions[0][-2],16)<=0):
                raise RuntimeError('Function section/offset changed: '+function)
            size=int(definitions[0][-2],16)
            evidence = out/(function+'.asm')
            evidence.write_bytes(run('objdump', '-dr', '-j', section,'--start-address=0',f'--stop-address={size}', obj))
            if function=='gle_sm_reg_cbk':
                # Exact native event-code table, together with its relocation
                # targets; disassembly alone cannot identify callback entries.
                (out/'gle-sm-hci-event-table.txt').write_bytes(run('objdump','-s','-j','.rodata.g_gle_sm_cbk',obj))
            records[function] = {'library':str(library), 'object':obj.name,'section':section,'size':size,
                'sha256':hashlib.sha256(evidence.read_bytes()).hexdigest()}
    mp_reference=host_mp_reference(out,args.rom,args.layout_elf,run,args.image_bin) if args.rom else None
    (out/'manifest.json').write_text(json.dumps({
        'repository':repository_state(), 'host_sha256':HOST_PIN, 'functions':records,
        'driver_sha256':hashlib.sha256((out/'driver.py').read_bytes()).hexdigest(),
        'selection':'parameters' if args.parameters else 'security-hci' if args.security_hci else 'security' if args.security else 'reconnect' if args.reconnect else 'lifecycle' if args.lifecycle else 'events' if args.events else 'properties',
        'host_path':str(HOST_LIB), 'commands':commands,
        'common_library':{'path':str(COMMON_LIB),'sha256':COMMON_PIN} if need_common else None,
        'controller_library':{'path':str(LIB),'sha256':PIN} if need_controller else None,
        'bt_host_library':{'path':str(BT_HOST_LIB),'sha256':BT_HOST_PIN} if args.security else None,
        'host_mp_reference':mp_reference,
        'objects':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.glob('*.obj')},
        'relocations':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.glob('*.relocations.txt')},
        'data_tables':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.glob('*-table.txt')},
        'scope':'static original native ABI evidence only; no service discovery or method/event RF pass',
    }, indent=2)+'\n')
    print(out)


if __name__ == '__main__':
    main()
