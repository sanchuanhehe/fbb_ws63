import re
import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from media_update_evidence import board,PREFIX,selected_uart
from secure_pcm_evidence import campaign_boot_epoch
from empty_update_evidence import pair
from test_empty_update_evidence import retry_fixture
from test_service_timing_evidence import selected_build
from pcm_profile import campaign_profile,service_timing_policy


def fixture(role):
    data,identity,wire=retry_fixture(role,False,processed=True)
    data=data.replace(b'IOB_UPDATE_EMPTY ',b'IOB_UPDATE_MEDIA ').replace(b'empty-ISO-phase-only',b'running-PCM-phase-only')
    data=data.replace(b'rx_epoch=2 ',b'rx_epoch=1 ')
    for i,last in enumerate((20,45)):
        p={k:0 for k in PREFIX};p.update(version=1,index=i,generation=21,rx_epoch=1,cookie=25,
            through=last,wire=last+1,native_next=last+2,native_tx=last+2,old_collected=1,later_inflight=1,rx_later=2,
            tx_before=5+i*20,tx_after=20+i*20,rx_before=5+i*20,rx_after=20+i*20,formal_group=last+1,formal_us=1050+1000*i)
        data+=('[AUDIOCTRL] IOB_UPDATE_MEDIA_PREFIX '+' '.join(f'{k}={p[k]}' for k in PREFIX)+'\r\n').encode()
    return data,identity,wire


def observe(value):
    data,identity,wire=value;return board(data,identity,wire,sdu=320,reservation_us=5750 if identity['role']==0 else 6250)


class MediaUpdate(unittest.TestCase):
    def test_same_pcm_epoch_and_failure_prefix_as_existing_readers(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp);serial='23121301';expected={'node':1,'pcm_session_audit':True}
            (path/'campaign.json').write_text(json.dumps({'expected_boards':{serial:expected},'reset_offsets':{serial:3}}))
            boot=(b'[AUDIOPCM] STORAGE pcm_pool_max_sdu=1440 tx_slots=8 rx_slots=12 capability=unchanged irq=0\n'
                  b'[AUDIOPCM] BOOT test\n[AUDIOCTRL] BOOT ws63-audio-control-node-1 test\n')
            for prefix in (b'',b'SP error!\n'):
                (path/(serial+'.uart.bin')).write_bytes(b'old'+prefix+boot)
                data,proof=selected_uart(path,serial,expected)
                self.assertEqual((data,proof),campaign_boot_epoch(path/(serial+'.uart.bin'),path/'campaign.json',0))
                self.assertTrue(data.startswith(b'[AUDIOPCM] BOOT'))
                self.assertEqual(proof['has_failure_or_exception'],bool(prefix))
            with self.assertRaises(ValueError):selected_uart(path,serial,dict(expected,node=True))

    def test_explicit_real_prefix_semantics(self):
        a,b=observe(fixture(0)),observe(fixture(1));self.assertTrue(pair({'a':a,'b':b}))
        self.assertFalse(a['pcm_acceptance']);self.assertFalse(a['auto_acceptance'])
        self.assertTrue(a['progress']['complete']);self.assertEqual(a['prefix'][1]['rx_epoch'],1)

    def test_post_retirement_witness_is_versioned_and_not_backdated(self):
        data,identity,wire=fixture(0)
        data=re.sub(rb'(IOB_UPDATE_MEDIA_PREFIX )version=1',rb'\g<1>version=2',data)
        data=data.replace(b'formal_us=1050 irq=',b'formal_us=1050 barrier_us=1000 irq=')
        data=data.replace(b'formal_us=2050 irq=',b'formal_us=2050 barrier_us=2000 irq=')
        def read(raw):return board(raw,identity,wire,sdu=320,reservation_us=5750,retirement_version=1)
        self.assertTrue(read(data)['observation_pass'])
        strong=board(data.replace(b'IOB_UPDATE_MEDIA_PREFIX version=2',b'IOB_UPDATE_MEDIA_PREFIX version=3'),identity,wire,sdu=320,reservation_us=5750,retirement_version=2)
        self.assertTrue(strong['observation_pass'] and strong['application_return_witness'])
        self.assertFalse(read(data)['application_return_witness'])
        self.assertFalse(observe((data,identity,wire))['observation_pass'])
        self.assertFalse(read(fixture(0)[0])['observation_pass'])
        for old,new in [(b'barrier_us=1000',b'barrier_us=999'),
                        (b'barrier_us=1000',b'barrier_us=1051'),
                        (b'formal_us=1050',b'formal_us=999'),
                        (b'formal_us=1050',b'formal_us=1101')]:
            with self.subTest(old=old,new=new):self.assertFalse(read(data.replace(old,new,1))['observation_pass'])
        self.assertTrue(read(data.replace(b'formal_us=1050',b'formal_us=1000',1))['observation_pass'])
        with self.assertRaises(ValueError):board(data,identity,wire,sdu=320,reservation_us=5750,retirement_version=True)

    def test_no_empty_header_reinterpretation(self):
        data,identity,wire=retry_fixture(0,False,processed=True)
        self.assertFalse(observe((data,identity,wire))['observation_pass'])

    def test_deferred_BODY_exact_return_query_keeps_original_contract(self):
        data,identity,wire=fixture(0)
        data=data.replace(b'IOB_UPDATE_MEDIA_PREFIX version=1',b'IOB_UPDATE_MEDIA_PREFIX version=3')
        for i,group in enumerate((21,46)):
            checked=1050+1000*i;barrier=1000+1000*i
            data=data.replace(f'formal_us={checked} irq='.encode(),f'formal_us={checked} barrier_us={barrier} irq='.encode())
            data+=(f'[AUDIOCTRL] IOB_UPDATE_BODY_RETURN version=1 index={i} generation=21 rx_epoch=1 group={group} queued_us={barrier} checked_us={checked} scope=exact-core-return-query-not-callback-timestamp irq=0\n').encode()
        def read(d):return board(d,identity,wire,sdu=320,reservation_us=5750,retirement_version=2,body_return_version=1)
        self.assertTrue(read(data)['observation_pass'])
        for a,b in ((b'queued_us=1000',b'queued_us=999'),(b'checked_us=1050',b'checked_us=1049'),
            (b'group=21 queued_us',b'group=20 queued_us'),(b'index=0 generation=21',b'index=0 generation=22')):
            self.assertFalse(read(data.replace(a,b,1))['observation_pass'])
        self.assertFalse(read(data[:data.find(b'[AUDIOCTRL] IOB_UPDATE_BODY_RETURN')])['observation_pass'])

    def test_old_reference_and_counter_failures(self):
        data,identity,wire=fixture(0)
        for old,new in [(b'old_done=0',b'old_done=1'),(b'rx_old=0',b'rx_old=1'),
                        (b'old_collected=1',b'old_collected=0'),(b'native_tx=22',b'native_tx=23'),
                        (b'formal_group=21',b'formal_group=20'),(b'formal_us=1050',b'formal_us=850'),
                        (b'tx_after=20',b'tx_after=5'),(b'rx_after=20',b'rx_after=5')]:
            with self.subTest(old=old):self.assertFalse(observe((data.replace(old,new,1),identity,wire))['observation_pass'])

    def test_generation_epoch_cookie_and_overflow_are_not_optional(self):
        data,identity,wire=fixture(1)
        for old,new in [(b'cookie=25 through=45',b'cookie=26 through=45'),
                        (b'generation=21 rx_epoch=1 cookie=25 through=45',b'generation=22 rx_epoch=1 cookie=25 through=45'),
                        (b'rx_epoch=1 cookie=25 through=45',b'rx_epoch=2 cookie=25 through=45'),
                        (b'rx_later=2',b'rx_later=13'),(b'later_inflight=1',b'later_inflight=3')]:
            with self.subTest(old=old):self.assertFalse(observe((data.replace(old,new,1),identity,wire))['observation_pass'])
        self.assertFalse(observe((data+re.search(rb'^\[AUDIOCTRL\] IOB_UPDATE_MEDIA_PREFIX .*\r\n',data,re.M)[0],identity,wire))['observation_pass'])

    def test_size_and_reservation_are_actual_inputs(self):
        data,identity,wire=fixture(0)
        self.assertFalse(board(data,identity,wire,sdu=1440,reservation_us=5750)['observation_pass'])
        self.assertFalse(board(data,identity,wire,sdu=320,reservation_us=6000)['observation_pass'])
        with self.assertRaises(ValueError):board(data,identity,wire,sdu=320,reservation_us=None)

    def test_capture_profile_is_paired_typed_and_media_only(self):
        p=dict(selected_build(),service_channel_audit=True,pcm_source_budget_experiment=True,pcm_source_jobs_audit=True,
            pcm_wake_budget_audit=True,pcm_service_timing_policy=service_timing_policy(True),
            iob_media_update_phase_version=1,iob_parameter_exchange_version=1,iob_parameter_runtime_owner_version=1,
            iob_parameter_trace_version=1)
        self.assertEqual(campaign_profile({'a':p,'b':dict(p)}),(10000,1440,False))
        retirement=dict(p,iob_media_retirement_version=1)
        self.assertEqual(campaign_profile({'a':retirement,'b':dict(retirement)}),(10000,1440,False))
        for value in (True,0,3):
            with self.assertRaises(ValueError):campaign_profile({'a':retirement,'b':dict(retirement,iob_media_retirement_version=value)})
        witness=dict(p,service_channel_selected_parent_version=1,service_channel_first_parent_version=1,
            service_channel_map_binding_version=1,service_channel_live_map_version=1)
        self.assertEqual(campaign_profile({'a':witness,'b':dict(witness)}),(10000,1440,False))
        for key,value in (('service_channel_selected_parent_version',True),('service_channel_selected_parent_version',0),
                          ('service_channel_first_parent_version',0)):
            with self.assertRaises(ValueError):campaign_profile({'a':witness,'b':dict(witness,**{key:value})})
        for key,value in [('iob_media_update_phase_version',True),('iob_media_update_phase_version',0),
                          ('pcm_session_audit',False),('pcm_source_jobs_audit',False),('iob_update_empty_phase_version',1)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):campaign_profile({'a':p,'b':dict(p,**{key:value})})


if __name__=='__main__':unittest.main()
