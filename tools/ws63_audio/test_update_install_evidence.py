import unittest
import subprocess
import sys
from pathlib import Path
from update_install_evidence import linked
from pcm_profile import campaign_profile


def fixture(media=False,selected_parent=False):
    edges={
        'ws63_service_channel_poll':['ws63_service_update_poll'],
        'ws63_service_channel_event':['ws63_service_update_event'],
        'ws63_service_update_poll':['ws63_native_iob_update_install_bind','audio_iob_update_poll','audio_iob_update_request',
            'ws63_native_iob_update_commit','audio_iob_update_take','ws63_native_iob_rx_phase_read'],
        'ws63_service_update_event':['ws63_native_llcp_delivery','ws63_native_iob_update_control_event'],
        'install_arm':['ws63_native_tx_drain_begin','ws63_native_iob_rx_drain_begin'],
        'install_readback':['install_progress'],
        'install_progress':['ws63_native_iob_schedule_claim','ws63_native_iob_schedule_refresh',
            'ws63_native_iob_period_arm_observe','ws63_native_iob_period_read','ws63_native_iob_update_checkpoint'],
        'ws63_native_llcp_update_guard_observe':{'lm_gle_acb_fsm_find_srv','ws63_native_llcp_event_map','ws63_native_llcp_first_map_check'},
        'install_publication_guard':['ws63_native_llcp_update_guard_observe','audio_radio_unproject','audio_iob_parent_measure'],
        'ws63_native_iob_period_arm_observe':['period_arm_owned'],
        'period_arm_owned':['schedule_publish_owned'],
        'schedule_publish_owned':['ws63_native_schedule_future_observe'],
        'ws63_native_schedule_future_observe':['future_owned'],
        'future_owned':['__wrap_evt_sched_update_acl_param_with_instant'],
        '__wrap_evt_sched_update_acl_param_with_instant':['evt_sched_update_acl_param_with_instant'],
        'ws63_native_iob_update_map_retire':['ws63_native_llcp_update_map_release'],
        'ws63_native_llcp_send_update_owned':['first_map_ready','fsm_send_msg'],
        'install_retired':['ws63_native_iob_update_map_retire','ws63_native_llcp_update_map_read','ws63_native_iob_schedule_release','ws63_native_iob_rx_drain_quiescent',
            'ws63_native_iob_rx_epoch','ws63_native_iob_rx_drain_end','ws63_native_tx_drain_end'],
        'ws63_native_iob_event_leave':['ws63_native_event_complete','end_receipt_capture'],
        'end_receipt_capture':['ws63_native_event_check'],
        'evt_task_gle_iob_process_rx_desc_isr':['ws63_native_iob_sync_track'],
        'evt_task_gle_iob_start_cbk':['audio_sync_watch_event'],
        'audio_service_session_media_quiescent':['ws63_service_update_report','ws63_service_channel_parameter_trace_report']}
    if media:
        edges['ws63_service_update_poll']=[x if x!='ws63_native_iob_update_install_bind' else 'ws63_native_iob_update_install_bind_media' for x in edges['ws63_service_update_poll']]
        edges.update({
            'install_arm':['ws63_native_iob_schedule_claim','install_media_prefix'],
            'install_media_prefix':['ws63_iob_update_position','ws63_native_tx_prefix_read','ws63_native_iob_rx_prefix_read'],
            'ws63_native_tx_prefix_read':['ws63_native_tx_current_group','list_head','list_size','security_ok'],
            'ws63_native_iob_rx_prefix_read':['osal_in_interrupt','rx_owner','rx_healthy'],
            'install_retired':['install_media_prefix','ws63_native_iob_schedule_release','ws63_native_iob_update_map_retire'],
            'receive_identity':['ws63_native_iob_update_rx_axis','audio_iob_periodic_identify_at'],
            'ws63_native_iob_update_rx_axis':['ws63_native_iob_update_timeline','ws63_native_iob_period_read'],
            'ws63_service_channel_submit_origin':['ws63_service_update_submit'],
            'ws63_service_update_submit':['ws63_service_timing_submit_cutover'],
            'ws63_service_timing_submit_cutover':['ws63_service_timing_submit'],
            'ws63_service_timing_submit':['audio_iob_collect_select_cutover','ws63_native_tx_submit_window'],
            'audio_iob_collect_select_cutover':['audio_iob_collect_at_cutover'],
            'update_receive':['ws63_service_update_delivered'],
            'update_empty_guard':['audio_get_state','audio_backend_generation'],
        })
    if selected_parent:
        edges['evt_task_gle_iob_start_cbk'].append('ws63_native_llcp_map_witness')
        edges.update({'map_report':['selected_parent_report'],
            'selected_parent_report':['ws63_native_iob_selected_parent_read'],
            'ws63_native_iob_selected_parent_read':['osal_in_interrupt','__wrap_osal_irq_lock','__wrap_osal_irq_restore']})
    result=''
    for i,(name,targets) in enumerate(edges.items()):
        address=0x1000+i*0x100;result+=f'{address:08x} <{name}>:\n'
        for j,t in enumerate(targets):result+=f' {address+4*j:x}: 123456ef jal ra,9999 <{t}>\n'
        result+='\n'
    return result


class UpdateLink(unittest.TestCase):
    def test_application_return_is_a_real_compiled_edge_and_version(self):
        legacy=fixture(True)
        with self.assertRaises(ValueError):linked(legacy,media=True,application_return=True)
        actual=legacy+'00009000 <ws63_service_update_delivered>:\n 9000: 123456ef jal ra,9999 <audio_backend_rx_returned>\n\n'
        self.assertEqual(linked(actual,media=True,application_return=True)['application_return_version'],1)
        for text in (actual.replace(' <audio_backend_rx_returned>',' <wrong_getter>'),
                     actual+actual[actual.index('00009000'):]):
            with self.assertRaises(ValueError):linked(text,media=True,application_return=True)
        with self.assertRaises(ValueError):linked(actual,application_return=True)
        with self.assertRaises(ValueError):linked(actual,media=True,application_return=1)

    def test_selected_parent_real_outlet_and_task_getter_are_not_legacy_inference(self):
        self.assertTrue(all(linked(fixture(True,True),media=True,selected_parent=True)['checks'].values()))
        with self.assertRaises(ValueError):linked(fixture(True),media=True,selected_parent=True)
        with self.assertRaises(ValueError):linked(fixture(True,True),selected_parent=True)
        for name in ('ws63_native_llcp_map_witness','selected_parent_report','ws63_native_iob_selected_parent_read','__wrap_osal_irq_lock'):
            with self.assertRaises(ValueError):linked(fixture(True,True).replace(' <'+name+'>',' <inactive_decoy>'),media=True,selected_parent=True)

    def test_running_media_routes_and_no_decoy_submit(self):
        x=linked(fixture(True),media=True);self.assertEqual(x['profile'],'media')
        self.assertTrue(all(x['checks'].values()));self.assertFalse(x['full_acceptance'])
        for target in ('ws63_native_tx_prefix_read','ws63_native_iob_rx_prefix_read','ws63_native_iob_period_read',
                       'ws63_service_update_delivered','ws63_service_update_submit','audio_get_state'):
            with self.subTest(target=target),self.assertRaises(ValueError):
                linked(fixture(True).replace(' <'+target+'>',' <shadow_only>'),media=True)

    def test_media_build_requires_its_actual_profile(self):
        for args in ([],['--service-channel','--pcm-session'],['--iob-update-empty']):
            p=subprocess.run([sys.executable,str(Path(__file__).with_name('build_audio.py')),
                'media-update-rejected-fixture','--iob-media-update',*args],capture_output=True,text=True)
            self.assertEqual(p.returncode,2);self.assertIn('--iob-media-update requires',p.stderr)

    def test_actual_instruction_edges_only(self):
        x=linked(fixture());self.assertTrue(all(x['checks'].values()))
        self.assertFalse(x['hardware_execution']);self.assertFalse(x['full_acceptance'])

    def test_missing_or_wrong_function_edge_fails(self):
        for old,new in [(' <ws63_native_iob_period_arm_observe>',' <not_armed>'),
            (' <ws63_native_llcp_delivery>',' <cached_delivery>'),
            (' <audio_sync_watch_event>',' <inactive_watch>'),
            (' <ws63_native_iob_sync_track>',' <unobserved_watch>'),
            (' <ws63_native_iob_rx_epoch>',' <reset_without_epoch>'),
            (' <ws63_native_schedule_future_observe>',' <unobserved_future>'),
            (' <evt_sched_update_acl_param_with_instant>',' <shadow_only>')]:
            with self.subTest(old=old),self.assertRaises(ValueError):linked(fixture().replace(old,new))

    def test_data_and_decoy_do_not_count(self):
        x=fixture().replace('jal ra,9999 <ws63_native_iob_period_arm_observe>', '.word 9999 <ws63_native_iob_period_arm_observe>')
        x+='0000ffff <decoy>:\n ffff: 123456ef jal ra,9999 <ws63_native_iob_period_arm_observe>\n'
        with self.assertRaises(ValueError):linked(x)

    def test_duplicate_function_is_ambiguous(self):
        with self.assertRaises(ValueError):linked(fixture()+'0000ffff <install_arm>:\n ffff: 00008067 ret\n')

    def test_build_rejects_media_or_missing_owner_before_sdk(self):
        driver=Path(__file__).with_name('build_audio.py')
        for args in ([],['--service-channel','--pcm-session'],['--service-channel','--iob-establish'],
                     ['--service-channel','--device-discovery'],['--service-channel','--map-update']):
            with self.subTest(args=args):
                p=subprocess.run([sys.executable,str(driver),'update-empty-rejected-fixture',
                    '--iob-update-empty',*args],capture_output=True,text=True)
                self.assertEqual(p.returncode,2);self.assertIn('--iob-update-empty requires',p.stderr)

    def test_capture_profile_is_explicit_and_not_pcm(self):
        a=dict(service_channel_audit=True,pcm_session_audit=False,iob_parameter_exchange_version=1,
            iob_parameter_runtime_owner_version=1,iob_parameter_trace_version=1,iob_update_empty_phase_version=1)
        self.assertEqual(campaign_profile({'a':a,'b':dict(a)}),(10000,320,False))
        for key,value in [('iob_update_empty_phase_version',True),('iob_update_empty_phase_version',0),
            ('pcm_session_audit',True),('iob_parameter_trace_version',0),('iob_parameter_exchange_version',0)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                campaign_profile({'a':a,'b':dict(a,**{key:value})})
        with self.assertRaises(ValueError):campaign_profile({'a':a,'b':a},peer_reset=True)


if __name__=='__main__':unittest.main()
