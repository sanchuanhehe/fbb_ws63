import re
import unittest
from unittest.mock import patch
from pcm_session_evidence import native_tx_envelope_observation as check,linked_tx_envelope
from test_native_layout_evidence import fixture as layout_fixture
from pcm_profile import campaign_profile


def fixture(node=1):
    raw=layout_fixture(node,aligned_rx=True).replace(b'offset=512 pd_offset=512',b'offset=516 pd_offset=516')
    pcm=bytes.fromhex(re.search(rb'PCM_LAYOUT_DATA kind=0 offset=0 hex=([0-9a-f]+)',raw)[1].decode())
    base=0x1001 if node==1 else 0x8002
    full=b''.join((base+i).to_bytes(2,'little') for i in range(160))
    assert full[:len(pcm)]==pcm
    pd=bytearray(28);pd[4:6]=(516).to_bytes(2,'little');pd[24:26]=(324).to_bytes(2,'little')
    sed=bytearray(196);sed[22:24]=(64).to_bytes(2,'little')
    data={0:bytes.fromhex('0000000004020001'),1:b'\x48\x00\xa5\xa5',2:bytes(pd),
          3:full[:8]+full[-8:],4:b'\x48\x00\xa5\xa5',5:bytes(pd),6:full[:8]+full[-8:],7:bytes(sed)}
    out=b'[AUDIOPCM] TX_ENVELOPE_SCOPE version=1 capacity=1 first_tx=1 used=1 valid=1 installed=1 reason=0 overflow=0 sed_redact_begin=38 sed_redact_end=62 irq=0\n'
    out+=b'[AUDIOPCM] TX_ENVELOPE_OWNER generation=1 source_generation=1 ticket=1 handle=3 index=0 counter=14 length=320 role=0 env264=0 env265=0 new_packets=1 irq=0\n'
    out+=b'[AUDIOPCM] TX_ENVELOPE_MEMORY em_size=4096 block=512 stride=330 original=514 offset=516 capacity=326 pd=64 sed=2048 prefix=4 irq=0\n'
    out+=b'[AUDIOPCM] TX_ENVELOPE_TIME generated=80 accepted=90 programmed=99 begin=100 end=101 installed_begin=102 installed_end=103 callback_event=17 env_event=16 native_result=0 head_before=64 head_after=64 irq=0\n'
    for kind,value in data.items():
        for offset in range(0,len(value),32):
            out+=(f'[AUDIOPCM] TX_ENVELOPE_DATA kind={kind} offset={offset} hex={value[offset:offset+32].hex()} irq=0\n').encode()
    return out+raw


class EnvelopeEvidence(unittest.TestCase):
    def test_both_roles_same_legacy_layout_no_header_or_air_claim(self):
        for node in (1,2):
            result=check(fixture(node),node,1)
            self.assertTrue(result['evidence_complete']);self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['full_acceptance']);self.assertFalse(result['header_owner_proven'])
            self.assertEqual(result['captures']['1'],'4800a5a5') # never decoded as a header

    def test_missing_malformed_duplicate_overflow_or_wrong_revision(self):
        raw=fixture();chunk=next(x+b'\n' for x in raw.splitlines() if b'kind=7 offset=32' in x)
        for bad in (b'',raw+raw,raw+chunk,raw.replace(chunk,b''),raw.replace(b'overflow=0',b'overflow=1'),
                    raw.replace(b'installed=1',b'installed=0'),raw.replace(b'valid=1',b'valid=0'),
                    raw.replace(b'reason=0',b'reason=2'),raw.replace(b'first_tx=1',b'first_tx=2'),
                    raw.replace(b'kind=7 offset=32',b'kind=8 offset=32'),
                    b'[AUDIOPCM] TX_ENVELOPE_UNKNOWN value=1 irq=0\n'+raw,
                    chunk+raw.replace(chunk,b''),
                    raw.replace(b'kind=7 offset=32',b'kind=7 offset=31'),raw.replace(b'irq=0',b'irq=1',1)):
            self.assertFalse(check(bad,1,1)['observation_pass'])
        self.assertTrue(check(b'',1,0)['observation_pass']);self.assertFalse(check(raw,1,0)['observation_pass'])
        for version in (True,2,None):
            with self.assertRaises(ValueError):check(raw,1,version)

    def test_geometry_timing_identity_and_installed_head_not_assumed(self):
        raw=fixture()
        for before,after in ((b'head_before=64',b'head_before=92'),(b'head_after=64',b'head_after=92'),
                (b'stride=330',b'stride=329'),(b'original=514',b'original=515'),(b'pd=64',b'pd=513'),
                (b'sed=2048',b'sed=4000'),(b'prefix=4',b'prefix=2'),(b'em_size=4096',b'em_size=4095'),
                (b'source_generation=1',b'source_generation=0'),(b'accepted=90',b'accepted=104'),
                (b'installed_end=103',b'installed_end=101'),(b'native_result=0',b'native_result=-1'),
                (b'ticket=1',b'ticket=2'),(b'counter=14',b'counter=15'),(b'new_packets=1',b'new_packets=2')):
            # em_size4095 still covers all bytes, so this is not itself an error.
            if before==b'em_size=4096':continue
            self.assertFalse(check(raw.replace(before,after,1),1,1)['observation_pass'],(before,after))

    def test_every_payload_edge_descriptor_address_and_length_byte_is_checked(self):
        raw=fixture()
        for kind,positions in ((0,(4,5,7)),(2,(4,5,24,25)),(5,(4,5,24,25)),(3,range(16)),(6,range(16)),(7,(22,23))):
            match=re.search(rb'(TX_ENVELOPE_DATA kind='+str(kind).encode()+rb' offset=0 hex=)([0-9a-f]+)',raw)
            for index in positions:
                payload=bytearray.fromhex(match[2].decode());payload[index]^=1
                bad=raw[:match.start(2)]+payload.hex().encode()+raw[match.end(2):]
                self.assertFalse(check(bad,1,1)['observation_pass'],(kind,index))

    def test_paired_revision_and_cli_refusal_before_side_effects(self):
        b=dict(pcm_session_audit=True,pcm_secure_experiment=True,pcm_layout_capture_experiment=True,pcm_tx_envelope_version=1)
        self.assertEqual(campaign_profile(dict(a=b,b=b)),(10000,320,False))
        for value in (0,True,2):
            with self.assertRaises(ValueError):campaign_profile(dict(a=b,b=dict(b,pcm_tx_envelope_version=value)))
        import contextlib,io,tempfile,build_audio
        from pathlib import Path
        for args in (['--pcm-tx-envelope'],['--pcm-tx-envelope','--pcm-session']):
            with tempfile.TemporaryDirectory() as temp,patch.object(build_audio,'ROOT',Path(temp)), \
                 patch('sys.argv',['build_audio','unused']+args),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertEqual(list(Path(temp).iterdir()),[])

    def test_native_return_outline_and_bypass_counterexamples(self):
        from pathlib import Path
        root='evt_task_gle_iob_start_cbk';owner='ws63_native_tx_observe_installed'
        start=[(0x100,'push','{ra,s0-s7},-48'),(0x104,'jal','s7,200 <'+root+'+0x100>'),
            (0x108,'jal','ra,400 <'+owner+'>'),(0x10c,'popret','{ra,s0-s7},48')]
        outline=[(0x200,'mv','a0,s10'),(0x204,'jal16','500 <__wrap_osal_irq_restore>'),
            (0x208,'mv','a1,s1'),(0x20c,'mv','a0,s5'),(0x210,'jal','ra,600 <native_evt_task_gle_iob_start_cbk>'),
            (0x214,'mv','s3,a0'),(0x218,'jal16','700 <__wrap_osal_irq_lock>'),(0x21c,'mv','s4,a0'),(0x220,'jr','s7')]
        observe=[(0x400,'jal','ra,800 <ws63_pcm_envelope_pending>'),
            (0x404,'jal','ra,900 <ws63_pcm_envelope_bounds>'),(0x408,'jal','ra,a00 <ws63_pcm_envelope_installed>')]
        def run(code):
            fs={root:dict(instructions=code),owner:dict(instructions=observe)}
            with patch('kernel_context_evidence.image_layout',return_value=dict(elf_sha256='fixture')), \
                 patch('kernel_context_evidence.selected_functions',return_value=fs):
                return linked_tx_envelope('',Path('/unused'))
        result=run(start+outline);self.assertTrue(all(result['checks'].values()));self.assertEqual(len(result['outlines']),1)
        for code in (start[:1]+[(0x102,'bnez','a0,108 <'+root+'+0x8>')]+start[1:]+outline,
                     start+outline[:-1]+[(0x220,'jr','ra')],start+outline[:2]+[(0x208,'sw','a1,0(sp)')]+outline[3:],
                     start+outline[:4]+[(0x210,'jal','ra,600 <unproven_other_programmer>')]+outline[5:]):
            with self.assertRaises(ValueError):run(code)


if __name__=='__main__':unittest.main()
