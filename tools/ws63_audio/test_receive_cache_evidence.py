import copy
import unittest
from receive_cache_evidence import observation,pair,configuration
from pcm_profile import receive_cache_policy
from service_config_evidence import codec,qos,metadata
from test_pcm_profile import high_pcm_build


def build(ms=40,version=1):
    return dict(high_pcm_build(),pcm_receive_cache_profile_version=version,pcm_receive_cache_ms=ms,
        pcm_receive_budget_version=1,pcm_retired_render_version=1,pcm_timed_restart_version=1,
        pcm_cold_control_version=2,iob_parameter_trace_version=1)


def payload(ms):
    fmt=high_pcm_build()['pcm_format'];body=b'\1'+codec(10000,fmt)+b'\2'+qos(10000,ms,1440)+b'\3'+metadata(1)
    return b'\1\2'+b''.join(bytes((ap,))+len(body).to_bytes(2,'little')+body for ap in (1,2))


def trace(node,ms=40,version=1):
    raw=payload(ms).hex();lines=[f'[AUDIOPCM] BOOT test node={node} bytes=1440 period_us=10000 buffer_us={ms*1000} duration_us=3000000 security=encrypted time=LOCAL',
        '[AUDIOCTRL] PCM_CONFIG_BIND generation=9 irq=0']
    if version:lines.append(f'[AUDIOPCM] RECEIVE_CACHE_PROFILE version=1 buffer_ms={ms} source=build-profile irq=0')
    if node==1:
        lines.extend([f'[AUDIOCTRL] SERVICE_LOCAL opcode=1 error=0 request={raw} response=010201000200 irq=0',
            f'[AUDIOCTRL] SERVICE_REMOTE_CALL opcode=1 handle=17 value={raw} irq=0'])
    else:lines.append(f'[AUDIOCTRL] PCM_CONFIG_SERVE handle=17 error=0 ap1=7 ap2=7 request={raw} response=010201000200 irq=0')
    lines.append('[AUDIOCTRL] SERVICE_CHANNEL_READY generation=9 irq=0')
    for gen in (1,2):
        lines.append(f'[AUDIOPCM] RECEIVE_TIME version=1 slot={gen-1} parent=9 generation={gen} frame=0 seq={gen} metadata=2 buffer_us={ms*1000} complete_valid=1 complete_before_us=1000000 complete_after_us=1000010 target_us=1008000 dispatch_us=1008500 callback_us=1009000 consumed=1 due_us={1000000+ms*1000} consume_enter_us={1000000+ms*1000+100} validated_us={1000000+ms*1000+200} projection=1 schedule_epoch=1 mapping=8 irq=0')
    return ('\n'.join(lines)+'\n').encode()


class CacheEvidence(unittest.TestCase):
    def test_cache_observation_never_promotes_unsupported_aggregate(self):
        import tempfile,json
        from pathlib import Path
        from unittest.mock import patch
        from analyze_control import analyze
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);expected={str(n):dict(build(),node=n) for n in (1,2)}
            (root/'campaign.json').write_text(json.dumps(dict(expected_boards=expected)))
            for n in (1,2):
                data=trace(n).replace(b'[AUDIOCTRL] PCM_CONFIG_BIND ',b'[AUDIOCTRL] BOOT control\n[AUDIOCTRL] PCM_CONFIG_BIND ')
                (root/f'{n}.uart.bin').write_bytes(data)
            with patch('analyze_control.campaign_profile',return_value=(10000,1440,False)):
                result=analyze(root)
            self.assertFalse(result['pass']);self.assertFalse(result['analysis_supported'])
            self.assertTrue(result['receive_cache_pair_observation']['observation_pass'])
            self.assertTrue(all(x['checks']['aggregate_format_coverage'] is False and
                x['checks']['pcm_receive_cache_consistency'] is True for x in result['boards'].values()))
            (root/'2.uart.bin').unlink()
            with patch('analyze_control.campaign_profile',return_value=(10000,1440,False)):
                missing=analyze(root)
            self.assertFalse(missing['receive_cache_pair_observation']['observation_pass'])
            self.assertFalse(missing['boards']['2']['checks']['pcm_receive_cache_consistency'])

    def test_actual_configuration_boot_and_each_generation_agree(self):
        for ms in (60,40,30,20):
            result=pair(trace(1,ms),trace(2,ms),build(ms),build(ms))
            self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['full_acceptance'])
            self.assertEqual(result['boards']['g']['samples'][0]['anchor_delta_us'],0)
        self.assertTrue(pair(trace(1,60,0),trace(2,60,0),build(60,0),build(60,0))['observation_pass'])

    def test_no_pass_from_a_changed_boot_label_alone(self):
        data=trace(1)
        changed=data.replace(b'buffer_us=40000',b'buffer_us=30000').replace(b'buffer_ms=40',b'buffer_ms=30')
        self.assertFalse(observation(changed,build(30))['observation_pass'])
        for bad in (data.replace(b'buffer_us=40000',b'buffer_us=60000',1),
                    data.replace(b'buffer_ms=40',b'buffer_ms=60'),data.replace(b'generation=2 frame=',b'generation=1 frame='),
                    data.replace(b'parent=9 generation=',b'parent=8 generation='),data.replace(b'response=010201000200',b'response=01020187030200'),
                    b'\n'.join(l for l in data.splitlines() if b'RECEIVE_TIME' not in l)+b'\n'):
            self.assertFalse(observation(bad,build())['observation_pass'])

    def test_mixed_policies_or_missing_peer_method_are_not_support(self):
        self.assertFalse(pair(trace(1),trace(2,30),build(),build(30))['observation_pass'])
        data=trace(2);data=b'\n'.join(l for l in data.splitlines() if b'PCM_CONFIG_SERVE ' not in l)+b'\n'
        self.assertFalse(pair(trace(1),data,build(),build())['observation_pass'])
        for key,value in (('pcm_receive_cache_ms',True),('pcm_receive_cache_ms',10),('pcm_receive_cache_profile_version',True),
                ('pcm_receive_cache_profile_version',0),('pcm_receive_budget_version',0)):
            with self.assertRaises(ValueError):receive_cache_policy(dict(build(),**{key:value}))

    def test_decoder_rejects_truncated_duplicate_or_different_standard_fields(self):
        raw=payload(40);fmt=build()['pcm_format']
        self.assertEqual(configuration(raw,fmt,40),[1,2])
        for bad in (raw[:-1],raw+b'\0',raw[:2]+bytes((2,))+raw[3:],raw[:10]+bytes((9,))+raw[11:]):
            with self.assertRaises(ValueError):configuration(bad,fmt,40)
        with self.assertRaises(ValueError):configuration(raw,fmt,60)
        bad=copy.deepcopy(fmt);bad['bits']=16
        with self.assertRaises(ValueError):configuration(raw,bad,40)
