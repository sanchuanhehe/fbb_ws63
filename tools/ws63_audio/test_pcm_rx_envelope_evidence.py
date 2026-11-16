import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pcm_session_evidence import native_rx_envelope_observation as check, native_rx_identity_observation as identity_check
from test_native_layout_evidence import fixture as layout_fixture
from pcm_profile import campaign_profile


def fixture(node=1):
    raw=layout_fixture(node,aligned_rx=True).replace(
        b'kind=1 generation=1 ticket=1 epoch=1 handle=3 index=0 offset=512 pd_offset=512',
        b'kind=1 generation=1 ticket=1 epoch=1 handle=3 index=0 offset=512 pd_offset=2')
    pd=bytearray(72);pd[2:4]=(32768).to_bytes(2,'little');pd[26:28]=(324<<5).to_bytes(2,'little');pd[34]=2
    sed=bytearray(b'\x63'*196);sed[38:62]=bytes(24)
    out=(b'[AUDIOPCM] RX_ENVELOPE_SCOPE version=1 capacity=1 first_rx=1 used=1 valid=1 reason=0 overflow=0 prefix=0 sed_redact_begin=38 sed_redact_end=62 irq=0\n'+
        f'[AUDIOPCM] RX_ENVELOPE_OWNER generation=1 epoch=1 handle=3 index=0 buffer=2 counter=14 length=320 raw=324 status=32768 control=0 event=14 sed_group=14 role={node-1} metadata_valid=1 env264=0 env265=0 irq=0\n'.encode()+
        b'[AUDIOPCM] RX_ENVELOPE_MEMORY em_size=4096 pd=64 sed=2048 offset=512 buffer_size=400 irq=0\n'+
        b'[AUDIOPCM] RX_ENVELOPE_TIME begin=100 end=101 status_before=32768 status_after=32768 irq=0\n')
    for kind,blob in ((0,pd),(1,sed)):
        for i in range(0,len(blob),32):out+=f'[AUDIOPCM] RX_ENVELOPE_DATA kind={kind} offset={i} hex={blob[i:i+32].hex()} irq=0\n'.encode()
    return out+raw


def identity_fixture(node=1,low8=False):
    raw=fixture(node);found=re.search(rb'(RX_ENVELOPE_DATA kind=0 offset=0 hex=)([0-9a-f]+)',raw)
    pd=bytearray.fromhex(found[2].decode());pd[14:16]=(14).to_bytes(2,'little')
    raw=raw[:found.start(2)]+pd.hex().encode()+raw[found.end(2):]
    rows=b'[AUDIOPCM] RXPD_IDENTITY_SCOPE version=1 capacity=8 used=7 seen=7 filtered=0 duplicate=0 foreign=0 invalid=0 overflow=0 saturated=0 first_checked=1 range_begin=253 range_end=258 raw_only=1 irq=0\n'
    for slot,event in enumerate([14]+list(range(253,259))):
        word=event&255 if low8 else event;begin=90 if slot==0 else 200+slot*10
        rows+=(f'[AUDIOPCM] RXPD_IDENTITY_ROW slot={slot} generation=1 epoch=1 handle=3 index=0 counter={event} event={event} sed_group={event} control=0 length=320 raw=324 status=32768 word14={word} role={node-1} valid=1 irq=0\n'
            f'[AUDIOPCM] RXPD_IDENTITY_STAMP slot={slot} begin={begin} end={begin+1} irq=0\n').encode()
    return rows+raw


class RxEnvelope(unittest.TestCase):
    def test_raw_identity_wrap_covariance_has_no_standard_semantics(self):
        for node in (1,2):
            for low8 in (False,True):
                q=identity_check(identity_fixture(node,low8),node,1)
                self.assertTrue(q['observation_pass'],q);self.assertTrue(q['window_complete'])
                self.assertEqual(q['raw_covariance']['word14_equals_event16'],not low8)
                self.assertTrue(q['raw_covariance']['word14_equals_event8'] if low8 else q['raw_covariance']['word14_equals_event16'])
                for key in ('header_owner_proven','standard_sdu_identity_proven','full_acceptance'):self.assertFalse(q[key])
        self.assertTrue(identity_check(b'',1,0)['observation_pass'])
        legacy=b'[AUDIOPCM] RX_IDENTITY_TIME slot=0 epoch=1 irq=0\n[AUDIOPCM] RX_IDENTITY_PROFILE slot=0 epoch=1 irq=0\n'
        self.assertTrue(identity_check(identity_fixture()+legacy,1,1)['observation_pass'])
        self.assertFalse(identity_check(identity_fixture(),1,0)['observation_pass'])
        for v in (None,True,2):
            with self.assertRaises(ValueError):identity_check(b'',1,v)

    def test_raw_identity_missing_overflow_wrong_epoch_first_packet_and_order_fail(self):
        raw=identity_fixture();first=next(s+b'\n' for s in raw.splitlines() if b'RXPD_IDENTITY_ROW slot=0 ' in s)
        stamp=next(s+b'\n' for s in raw.splitlines() if b'RXPD_IDENTITY_STAMP slot=1 ' in s)
        for bad in (b'',raw+raw,raw.replace(first,b''),raw+first,raw.replace(stamp,b''),
            raw.replace(b'overflow=0',b'overflow=1',1),raw.replace(b'saturated=0',b'saturated=1',1),
            raw.replace(b'used=7 seen=7',b'used=7 seen=8'),raw.replace(b'raw_only=1',b'raw_only=0'),
            raw.replace(b'word14=14',b'word14=15',1),raw.replace(b'epoch=1',b'epoch=2',1),
            raw.replace(b'slot=1 generation=1',b'slot=1 generation=2'),
            raw.replace(b'slot=1 begin=210 end=211',b'slot=1 begin=210 end=209'),
            raw.replace(b'slot=0 begin=90 end=91',b'slot=0 begin=90 end=102'),
            raw.replace(b'event=258',b'event=259',1),raw.replace(b'valid=1',b'valid=0',1),
            raw.replace(b'raw=324',b'raw=323',1),raw.replace(b'word14=253',b'word14=65536',1),
            raw.replace(b'counter=253',b'counter=549755813888',1),raw.replace(b'irq=0',b'irq=1',1),
            b'[AUDIOPCM] RXPD_IDENTITY_UNKNOWN value=1 irq=0\n'+raw):
            self.assertFalse(identity_check(bad,1,1)['observation_pass'],bad[:180])
        # The unknown word is allowed to differ; interpretation remains raw.
        q=identity_check(raw.replace(b'word14=253',b'word14=123',1),1,1)
        self.assertTrue(q['observation_pass']);self.assertFalse(any(q['raw_covariance'].values()))

    def test_actual_c_raw_identity_output_roundtrips_independent_parser(self):
        import subprocess
        root=Path(__file__).resolve().parents[2];source=root/'src/application/ws63/ws63_audio'
        with tempfile.TemporaryDirectory(prefix='ws63-rx-identity-c-') as temp:
            binary=Path(temp)/'capture'
            subprocess.run(['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-Wconversion','-Wshadow',
                '-DWS63_AUDIO_PCM_LAYOUT_CAPTURE=1','-DWS63_AUDIO_PCM_TX_ENVELOPE=1','-DWS63_AUDIO_PCM_RX_ENVELOPE=1',
                *('-I'+str(source/d) for d in ('include','platform','tests/native_stubs')),
                str(source/'tests/test_pcm_rx_envelope.c'),str(source/'platform/ws63_pcm_layout.c'),'-o',str(binary)],
                check=True,capture_output=True)
            for mode in range(30,38):
                raw=subprocess.check_output([binary,str(mode)]);q=identity_check(raw,1,1)
                self.assertEqual(q['observation_pass'],mode in (30,37),(mode,q))
                self.assertFalse(q['header_owner_proven'])
    def test_actual_boundary_not_decoded_standard_sdu(self):
        for node in (1,2):
            d=check(fixture(node),node,1)
            self.assertTrue(d['observation_pass'],d);self.assertTrue(d['evidence_complete'])
            self.assertFalse(d['header_owner_proven']);self.assertFalse(d['standard_sdu_identity_proven']);self.assertFalse(d['full_acceptance'])
        self.assertTrue(check(b'',1,0)['observation_pass']);self.assertFalse(check(fixture(),1,0)['observation_pass'])
        for version in (True,2,None):
            with self.assertRaises(ValueError):check(b'',1,version)

    def test_missing_truncated_wrong_geometry_old_identity_and_bad_clock(self):
        raw=fixture();chunk=next(x+b'\n' for x in raw.splitlines() if b'RX_ENVELOPE_DATA kind=0 offset=64' in x)
        for bad in (b'',raw+raw,raw+chunk,raw.replace(chunk,b''),raw.replace(b'valid=1 reason=0',b'valid=0 reason=3'),
            raw.replace(b'overflow=0',b'overflow=1'),raw.replace(b'prefix=0',b'prefix=2'),
            raw.replace(b'kind=0 offset=64',b'kind=0 offset=63'),raw.replace(b'kind=1 offset=192',b'kind=2 offset=192'),
            b'[AUDIOPCM] RX_ENVELOPE_UNKNOWN value=1 irq=0\n'+raw,raw.replace(b'pd=64',b'pd=600'),
            raw.replace(b'sed=2048',b'sed=4294967295'),raw.replace(b'end=101',b'end=99'),
            raw.replace(b'buffer=2',b'buffer=3'),raw.replace(b'counter=14',b'counter=15',1),
            raw.replace(b'metadata_valid=1',b'metadata_valid=0'),raw.replace(b'raw=324',b'raw=323',1),
            raw.replace(b'role=0',b'role=2'),raw.replace(b'irq=0',b'irq=1',1)):
            self.assertFalse(check(bad,1,1)['observation_pass'],bad[:200])

    def test_known_descriptor_fields_and_redaction_are_checked_unknown_fields_stay_raw(self):
        raw=fixture()
        for kind,offset,indices in [(0,0,(2,3,4,5,26,27)),(0,32,(2,)),(1,32,(6,29))]:
            match=re.search(rb'(RX_ENVELOPE_DATA kind='+str(kind).encode()+rb' offset='+str(offset).encode()+rb' hex=)([0-9a-f]+)',raw)
            for i in indices:
                blob=bytearray.fromhex(match[2].decode());blob[i]^=0x20 if kind==0 and offset==0 and i==26 else 1
                bad=raw[:match.start(2)]+blob.hex().encode()+raw[match.end(2):]
                self.assertFalse(check(bad,1,1)['observation_pass'],(kind,offset,i))
        match=re.search(rb'(RX_ENVELOPE_DATA kind=0 offset=64 hex=)([0-9a-f]+)',raw)
        blob=bytearray.fromhex(match[2].decode());blob[6]=0x5a
        d=check(raw[:match.start(2)]+blob.hex().encode()+raw[match.end(2):],1,1)
        self.assertTrue(d['observation_pass']);self.assertFalse(d['standard_sdu_identity_proven'])

    def test_matching_typed_revisions_and_cli_reject_without_side_effects(self):
        b=dict(pcm_session_audit=True,pcm_secure_experiment=True,pcm_layout_capture_experiment=True,
            pcm_tx_envelope_version=1,pcm_rx_envelope_version=1)
        self.assertEqual(campaign_profile(dict(a=b,b=b)),(10000,320,False))
        for value in (0,True,2):
            with self.assertRaises(ValueError):campaign_profile(dict(a=b,b=dict(b,pcm_rx_envelope_version=value)))
        with self.assertRaises(ValueError):campaign_profile(dict(a=dict(b,pcm_tx_envelope_version=0),b=dict(b,pcm_tx_envelope_version=0)))
        b['pcm_rx_identity_version']=1
        self.assertEqual(campaign_profile(dict(a=b,b=b)),(10000,320,False))
        for value in (0,True,2):
            with self.assertRaises(ValueError):campaign_profile(dict(a=b,b=dict(b,pcm_rx_identity_version=value)))
        with self.assertRaises(ValueError):campaign_profile(dict(a=dict(b,pcm_rx_envelope_version=0),b=dict(b,pcm_rx_envelope_version=0)))
        import build_audio
        with tempfile.TemporaryDirectory() as temp,patch.object(build_audio,'ROOT',Path(temp)), \
            patch('sys.argv',['build_audio','unused','--pcm-rx-envelope']),contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:build_audio.main()
            self.assertEqual(error.exception.code,2);self.assertEqual(list(Path(temp).iterdir()),[])

    def test_link_requires_same_payload_then_capture_then_free_and_quiet_report(self):
        from pcm_session_evidence import linked_rx_envelope
        names=('receive_descriptor','release_rx_descriptor','ws63_pcm_rx_envelope_capture','ws63_pcm_layout_report','rx_envelope_report',
            'ws63_pcm_rx_identity_capture','rx_pd_identity_report')
        code={names[0]:[(0x100,'push','{ra},-16'),(0x104,'jal','ra,900 <ws63_pcm_layout_capture>'),
            (0x106,'jal','ra,520 <ws63_pcm_rx_identity_capture>'),
            (0x108,'jal','ra,500 <ws63_pcm_rx_envelope_capture>'),(0x10c,'jal','ra,400 <release_rx_descriptor>'),(0x110,'popret','{ra},16')],
            names[1]:[(0x400,'jal','ra,1000 <em_free_gle_rx_desc>'),(0x404,'ret','')],
            names[2]:[(0x500,'jal','ra,1100 <uapi_tcxo_get_us>'),(0x504,'ret','')],
            names[3]:[(0x600,'jal','ra,700 <rx_envelope_report>'),(0x602,'jal','ra,720 <rx_pd_identity_report>'),(0x604,'ret','')],names[4]:[(0x700,'ret','')],
            names[5]:[(0x520,'jal','ra,1100 <uapi_tcxo_get_us>'),(0x524,'ret','')],names[6]:[(0x720,'ret','')]}
        def run(value):
            with patch('kernel_context_evidence.image_layout',return_value=dict(elf_sha256='fixture')), \
                 patch('kernel_context_evidence.selected_functions',return_value={k:dict(instructions=v) for k,v in value.items()}):
                return linked_rx_envelope('',Path('/unused'))
        self.assertTrue(all(run(code)['checks'].values()))
        for name,at,new in [(names[0],0x104,(0x104,'jalr','ra,900 <ws63_pcm_layout_capture>')),
            (names[0],0x10c,(0x10c,'ret','')),(names[1],0x400,(0x400,'jalr','ra,1000 <em_free_gle_rx_desc>')),
            (names[2],0x500,(0x500,'jal','ra,1200 <osal_printk>')),(names[3],0x600,(0x600,'ret','')),
            (names[0],0x106,(0x106,'ret','')),(names[5],0x520,(0x520,'jal','ra,1200 <osal_printk>')),
            (names[3],0x602,(0x602,'ret',''))]:
            bad={k:[new if k==name and c[0]==at else c for c in v] for k,v in code.items()}
            with self.assertRaises(ValueError):run(bad)
        bad={k:list(v) for k,v in code.items()};bad[names[0]][0]=(0x100,'j','108 <receive_descriptor+0x8>')
        with self.assertRaises(ValueError):run(bad)
        outlined={k:list(v) for k,v in code.items()}
        outlined[names[0]][4]=(0x10c,'jal','ra,180 <receive_descriptor+0x80>')
        outlined[names[0]] += [(0x180,'mv','a0,s5'),(0x184,'j','400 <release_rx_descriptor>')]
        self.assertTrue(run(outlined)['checks']['capture_can_reach_free'])
        self.assertEqual(len(run(outlined)['release_thunks']),1)
        for at,op,arg in [(0x180,'li','a0,0'),(0x184,'jalr','ra,400 <release_rx_descriptor>')]:
            bad={k:[(a,op,arg) if k==names[0] and a==at else (a,p,x) for a,p,x in v] for k,v in outlined.items()}
            with self.assertRaises(ValueError):run(bad)
