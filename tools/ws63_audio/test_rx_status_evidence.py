"""Offline raw signature accounting; never gives error-bit names or RF proof."""
import unittest
from pathlib import Path
from unittest.mock import patch
from pcm_session_evidence import rx_status_observation,linked_rx_status
from pcm_profile import campaign_profile
from test_late_complete_evidence import profile

def fixture():
    return (b'[AUDIOPCM] BOOT node=1 rx_status=1 other=0\n'
        b'[AUDIOPCM] RX_PHASE result=0 generation=9 descriptors=100 errors=6 missing_done=2 saturated=0 irq=0\n'
        b'[AUDIOPCM] RX_STATUS version=1 result=0 handle=3 generation=9 descriptors=100 errors=6 missing_done=2 bins=3 overflow=0 saturated=0 mask=15167 done=32768 irq=0\n'
        b'[AUDIOPCM] RX_STATUS_BIN i=0 signature=32769 count=3 irq=0\n'
        b'[AUDIOPCM] RX_STATUS_BIN i=1 signature=32776 count=1 irq=0\n'
        b'[AUDIOPCM] RX_STATUS_BIN i=2 signature=0 count=2 irq=0\n')

class RxStatus(unittest.TestCase):
    def test_known_counts_are_nonexclusive_not_hardware_names(self):
        r=rx_status_observation(fixture(),1,9,3)
        self.assertTrue(r['observation_consistent']);self.assertTrue(r['distribution_complete']);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['error_bits_lower_bound']['0'],3);self.assertEqual(r['error_bits_lower_bound']['3'],1)
        self.assertIn('not named CRC/MIC',r['scope'])
    def test_unclaimed_or_unowned_data_never_grants_evidence(self):
        self.assertTrue(rx_status_observation(b'',0)['observation_consistent'])
        self.assertFalse(rx_status_observation(fixture(),0)['observation_consistent'])
        for v in (True,'1',None,2):
            with self.assertRaises(ValueError):rx_status_observation(fixture(),v,9,3)
        for generation,handle in ((None,3),(True,3),(9,None),(10,3),(9,4)):
            self.assertFalse(rx_status_observation(fixture(),1,generation,handle)['observation_consistent'])
    def test_corruption_missing_duplicates_and_illegal_acceptance_signature(self):
        data=fixture()
        mutations=[(b'rx_status=1',b'rx_status=0'),(b'version=1 result=0',b'version=2 result=0'),
            (b'rx_status=1',b'rx_status=1 rx_status=1'),
            (b'handle=3',b'handle=4'),(b'bins=3',b'bins=2'),(b'count=3',b'count=4'),
            (b'mask=15167',b'mask=15166'),(b'done=32768',b'done=0'),
            (b'signature=32769',b'signature=32768'),(b'signature=32769',b'signature=32832'),
            (b'i=2 signature=0',b'i=1 signature=0'),(b'count=3',b'count=-3'),
            (b'irq=0',b'irq=1'),(b'RX_PHASE result=0',b'RX_PHASE result=-7'),
            (b'RX_PHASE result=0 generation=9',b'RX_PHASE result=0 generation=10')]
        for old,new in mutations:
            with self.subTest(new=new):self.assertFalse(rx_status_observation(data.replace(old,new,1),1,9,3)['observation_consistent'])
        for raw in (data+data,data[:data.rfind(b'[AUDIOPCM] RX_STATUS_BIN')],data.replace(b'signature=0',b'signature=32769')):
            self.assertFalse(rx_status_observation(raw,1,9,3)['observation_consistent'])
    def test_overflow_and_saturation_are_visible_incomplete_distributions(self):
        header=(b'[AUDIOPCM] BOOT rx_status=1 x=0\n'
            b'[AUDIOPCM] RX_PHASE result=0 generation=9 descriptors=12 errors=12 missing_done=0 saturated=0 irq=0\n'
            b'[AUDIOPCM] RX_STATUS version=1 result=0 handle=3 generation=9 descriptors=12 errors=12 missing_done=0 bins=8 overflow=4 saturated=0 mask=15167 done=32768 irq=0\n')
        rows=b''.join(f'[AUDIOPCM] RX_STATUS_BIN i={i} signature={32768+(i+1)} count=1 irq=0\n'.encode() for i in range(8))
        r=rx_status_observation(header+rows,1,9,3);self.assertTrue(r['observation_consistent']);self.assertFalse(r['distribution_complete'])
        self.assertFalse(rx_status_observation((header+rows).replace(b'bins=8',b'bins=7'),1,9,3)['observation_consistent'])
        r=rx_status_observation(fixture().replace(b'saturated=0',b'saturated=1'),1,9,3)
        self.assertTrue(r['observation_consistent']);self.assertFalse(r['distribution_complete'])
    def test_zero_error_and_paired_version(self):
        data=(b'[AUDIOPCM] BOOT rx_status=1 x=0\n'
              b'[AUDIOPCM] RX_PHASE result=0 generation=9 descriptors=5 errors=0 missing_done=0 saturated=0 irq=0\n'
              b'[AUDIOPCM] RX_STATUS version=1 result=0 handle=3 generation=9 descriptors=5 errors=0 missing_done=0 bins=0 overflow=0 saturated=0 mask=15167 done=32768 irq=0\n')
        self.assertTrue(rx_status_observation(data,1,9,3)['distribution_complete'])
        p=dict(profile(),pcm_rx_status_version=1);self.assertEqual(campaign_profile({'g':p,'t':dict(p)}),(10000,1440,False))
        for v in (0,True,'1',None,2):
            with self.assertRaises(ValueError):campaign_profile({'g':p,'t':dict(p,pcm_rx_status_version=v)})
    def test_selected_link_edges_require_real_record_getter_and_retired_report(self):
        def fn(n,c):return dict(name=n,instructions=[(10+i*4,'jal','ra,200 <'+x+'>') for i,x in enumerate(c)])
        fs={n:fn(n,c) for n,c in [('ws63_native_iob_rx_phase_record',['ws63_rx_status_record']),('ws63_rx_status_record',[]),('tx_ledger_report',['rx_status_report']),('rx_status_report',['ws63_native_iob_rx_status_read']),('ws63_native_iob_rx_status_read',[])]}
        with patch('kernel_context_evidence.image_layout',return_value={'elf_sha256':'fixture'}),patch('kernel_context_evidence.selected_functions',return_value=fs):
            self.assertTrue(all(linked_rx_status('',Path('/no-device'))['checks'].values()))
            for name in ('ws63_native_iob_rx_phase_record','tx_ledger_report','rx_status_report'):
                old=fs[name]['instructions'];fs[name]['instructions']=[]
                with self.assertRaises(ValueError):linked_rx_status('',Path('/no-device'))
                fs[name]['instructions']=old

class RxStatusImage(unittest.TestCase):
    def test_empty_iso_shared_code_does_not_authorize_pcm_observation(self):
        from build_audio import rx_status_image_contract
        image=b'ordinary ISO owner\0RX_STATUS version=1 result=%d\0'
        r=rx_status_image_contract(image,pcm_session=False,service_channel=True)
        self.assertTrue(r['report_linked']);self.assertEqual(r['pcm_observation_version'],0)
        # The existing offline evidence gate still rejects unsolicited runtime
        # PCM diagnostics when the manifest declares no PCM observation.
        self.assertFalse(rx_status_observation(fixture(),r['pcm_observation_version'])['observation_consistent'])

    def test_selected_pcm_still_requires_real_report_and_service_owner(self):
        from build_audio import rx_status_image_contract
        image=b'RX_STATUS version=1 result=%d'
        for raw,pcm,service in ((b'',True,True),(image,True,False),(image,False,False)):
            with self.assertRaises(ValueError):rx_status_image_contract(raw,pcm_session=pcm,service_channel=service)
        self.assertEqual(rx_status_image_contract(image,pcm_session=True,service_channel=True)['pcm_observation_version'],1)

    def test_unselected_gc_and_nonboolean_contracts(self):
        from build_audio import rx_status_image_contract
        for owner in (False,True):
            self.assertEqual(rx_status_image_contract(b'',pcm_session=False,service_channel=owner),
                dict(report_linked=False,pcm_observation_version=0))
        for pcm,owner in ((0,True),(False,1),(None,False)):
            with self.assertRaises(ValueError):rx_status_image_contract(b'',pcm_session=pcm,service_channel=owner)

if __name__=='__main__':unittest.main()
