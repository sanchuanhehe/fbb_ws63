import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from tx_prefix_evidence import observation
from pcm_session_evidence import native_tx_envelope_observation
from test_pcm_envelope_evidence import fixture as envelope_fixture
from pcm_profile import campaign_profile


def fixture():
    data=envelope_fixture().replace(b'stride=330',b'stride=332').replace(b'capacity=326',b'capacity=328')
    data=data.replace(b'hex=4800a5a5',b'hex=d36ca55a')
    out=b'[AUDIOPCM] TX_PREFIX_SCOPE version=1 slots=2 bytes=4 per_boot=1 used=1 irq=0\n'
    out+=b'[AUDIOPCM] TX_PREFIX_OWNER generation=1 handle=3 em_size=4096 stride=332 seeded=3 restored=3 faults=0 irq=0\n'
    for n,marker in enumerate(('d36ca55a','2c935aa5')):
        block=512+n*332
        out+=f'[AUDIOPCM] TX_PREFIX_ROW slot={n} block={block} offset={block+4} irq=0\n'.encode()
        for k,value in enumerate(('48000a00',marker,marker,'48000a00')):
            out+=f'[AUDIOPCM] TX_PREFIX_BYTES slot={n} phase={k} hex={value} irq=0\n'.encode()
    return data+out


class PrefixEvidence(unittest.TestCase):
    def check(self,raw):return observation(raw,1,native_tx_envelope_observation(raw,1,1))
    def test_preserved_canary_and_restoration_are_not_protocol_claims(self):
        q=self.check(fixture());self.assertTrue(q['observation_pass'],q)
        for k in ('constructor_preserved_marker','start_preserved_marker','retirement_preserved_markers'):self.assertTrue(q[k])
        for k in ('header_owner_proven','standard_framing_proven','full_acceptance'):self.assertFalse(q[k])
        self.assertTrue(observation(b'',0,{})['observation_pass'])
        self.assertFalse(observation(fixture(),0,{})['observation_pass'])
        for v in (True,None,2):
            with self.assertRaises(ValueError):observation(b'',v,{})

    def test_changed_retired_bytes_are_evidence_not_success_or_restoration_failure(self):
        raw=fixture().replace(b'slot=0 phase=2 hex=d36ca55a',b'slot=0 phase=2 hex=7e6ca55a')
        q=self.check(raw);self.assertTrue(q['observation_pass']);self.assertFalse(q['retirement_preserved_markers'])
        raw=fixture().replace(b'kind=4 offset=0 hex=d36ca55a',b'kind=4 offset=0 hex=7e6ca55a')
        q=self.check(raw);self.assertFalse(q['observation_pass']);self.assertFalse(q['start_preserved_marker'])
        # Preserve original envelope FAIL; this reader never relaxes that gate.
        self.assertFalse(native_tx_envelope_observation(raw,1,1)['observation_pass'])

    def test_missing_duplicate_wrong_geometry_owner_or_restore_is_fail_closed(self):
        raw=fixture();line=next(x+b'\n' for x in raw.splitlines() if b'TX_PREFIX_ROW slot=0 ' in x)
        for bad in (b'',raw+raw,raw+line,raw.replace(line,b''),line+raw.replace(line,b''),
            raw.replace(b'used=1 irq',b'used=0 irq'),raw.replace(b'slots=2 bytes=4',b'slots=3 bytes=4'),
            raw.replace(b'seeded=3 restored=3',b'seeded=3 restored=1'),raw.replace(b'faults=0',b'faults=1'),
            raw.replace(b'slot=1 block=844 offset=848',b'slot=1 block=512 offset=516'),
            raw.replace(b'slot=0 phase=3 hex=48000a00',b'slot=0 phase=3 hex=48000a01'),
            raw.replace(b'slot=0 phase=1 hex=d36ca55a',b'slot=0 phase=1 hex=d36ca55b'),
            raw.replace(b'OWNER generation=1 handle=3 em_size',b'OWNER generation=2 handle=3 em_size'),
            raw.replace(b'TX_PREFIX_ROW slot=0',b'TX_PREFIX_ROW slot=3'),
            raw.replace(b'bytes=4 per_boot=1',b'bytes=4 per_boot=0'),
            raw.replace(b'TX_PREFIX_SCOPE version=1',b'TX_PREFIX_SCOPE version=2'),
            b'[AUDIOPCM] TX_PREFIX_UNKNOWN value=1 irq=0\n'+raw):
            self.assertFalse(self.check(bad)['observation_pass'],bad[-200:])

    def test_paired_typed_profile_and_cli_reject_before_mutation(self):
        b=dict(pcm_session_audit=True,pcm_secure_experiment=True,pcm_layout_capture_experiment=True,
            parent_fresh_pair_experiment=True,pcm_tx_envelope_version=1,pcm_tx_prefix_marker_version=1)
        self.assertEqual(campaign_profile(dict(a=b,b=b)),(10000,320,False))
        for value in (0,True,2,None):
            with self.assertRaises(ValueError):campaign_profile(dict(a=b,b=dict(b,pcm_tx_prefix_marker_version=value)))
        for k,v in (('parent_fresh_pair_experiment',False),('pcm_tx_envelope_version',0),('pcm_tx_unaligned_probe',True)):
            bad=dict(b,**{k:v})
            with self.assertRaises(ValueError):campaign_profile(dict(a=bad,b=bad))
        import build_audio
        for flags in (['--pcm-tx-prefix-marker'],['--pcm-tx-prefix-marker','--pcm-tx-unaligned-probe']):
            with tempfile.TemporaryDirectory() as tmp,patch.object(build_audio,'ROOT',Path(tmp)), \
                 patch('sys.argv',['build_audio','unused']+flags),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_actual_owner_and_cold_c_report_roundtrip(self):
        import subprocess
        root=Path(__file__).resolve().parents[2];source=root/'src/application/ws63/ws63_audio'
        # Execute actual owner and cold logger. Native constructor, allocator,
        # clock and retirement are this host model's explicit fixtures.
        driver='''#define main unused_model
#include "test_native_tx.c"
#undef main
#include "native_prefix_marker_cases.h"
#include "ws63_pcm_layout.h"
#include <stdarg.h>
uint16_t g_em_comm_sed_offset=3420;
audio_result ws63_native_iob_secure(uint16_t h,uint32_t g) {
    assert(depth && h==1 && g==11);return AUDIO_OK;
}
int osal_printk(const char *format,...) {
    assert(!irq && !depth);va_list args;va_start(args,format);
    int n=vprintf(format,args);va_end(args);return n;
}
int main(void) { mic=1;prefix_case(0);ws63_pcm_layout_report();return 0; }
'''
        with tempfile.TemporaryDirectory(prefix='ws63-prefix-report-') as tmp:
            p=Path(tmp);(p/'driver.c').write_text(driver)
            subprocess.run(['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-Wconversion','-Wshadow',
                '-DWS63_AUDIO_NATIVE_TEST=1','-DWS63_AUDIO_PCM_SECURE=1','-DWS63_AUDIO_PCM_LAYOUT_CAPTURE=1',
                '-DWS63_AUDIO_PCM_TX_ENVELOPE=1','-DWS63_AUDIO_PCM_TX_PREFIX_MARKER=1',
                *('-I'+str(source/d) for d in ('include','core','platform','tests','tests/native_stubs')),
                str(p/'driver.c'),str(source/'platform/ws63_native_tx.c'),str(source/'platform/ws63_pcm_layout.c'),
                '-o',str(p/'run')],check=True,capture_output=True)
            raw=subprocess.check_output([p/'run','0'])
        # The model omits original START. Bind the reporter to a separate typed
        # envelope fixture, so this test does NOT claim native START execution.
        envelope=native_tx_envelope_observation(fixture(),1,1)
        envelope['owner'].update(generation=11,handle=1)
        envelope['memory'].update(stride=1532)
        q=observation(raw,1,envelope);self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['phases']['0:0'],'10111213');self.assertEqual(q['phases']['1:3'],'14151617')
