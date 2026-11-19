"""Identity memoization ledgers cannot substitute for security or PCM tests."""
import unittest
from secure_pcm_evidence import identity_cache_observation,child_install_observation,child_failure_observation
from test_secure_pcm_evidence import child_trace
from pcm_profile import campaign_profile
from test_service_timing_evidence import selected_build


def cache_trace():
    return child_trace(0)+b'[AUDIOCTRL] CRYPTO_IDENTITY_CACHE version=1 result=0 generation=7 epoch=2 installed=1 hits=42 misses=0 rejected=0 clears=1 scope=owner-lifetime-identity-not-security-or-air-result irq=0\n'


class IdentityCache(unittest.TestCase):
    def test_first_rejection_boundaries_keep_later_origin_separate(self):
        base=child_trace(0).replace(b'live_failures=0 first_live_failure=0',b'live_failures=1 first_live_failure=-10')
        row=b'[AUDIOCTRL] CHILD_CRYPTO_FAILURE version=1 result=0 generation=7 epoch=2 failures=1 first=-10 reason=38 origin_at_first=0 final_origin=1 first_us=5000 first_irq=1 scope=first-local-rejection-not-MIC-or-air irq=0\n'
        r=child_failure_observation(base+row);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['record']['origin_at_first'],0);self.assertEqual(r['record']['final_origin'],1)
        for a,b in ((b'first_us=5000',b'first_us=0'),(b'reason=38',b'reason=99'),(b'failures=1',b'failures=2'),
                    (b'origin_at_first=0',b'origin_at_first=2'),(b'first_irq=1',b'first_irq=2'),(b'epoch=2 failures',b'epoch=3 failures')):
            self.assertFalse(child_failure_observation(base+row.replace(a,b))['observation_pass'])
        self.assertFalse(child_failure_observation(base)['observation_pass'])
        self.assertFalse(child_failure_observation(base+row+row)['observation_pass'])

    def test_no_rejection_does_not_invent_first_time_or_erase_final_origin(self):
        row=b'[AUDIOCTRL] CHILD_CRYPTO_FAILURE version=1 result=0 generation=7 epoch=2 failures=0 first=0 reason=0 origin_at_first=0 final_origin=1 first_us=0 first_irq=0 scope=first-local-rejection-not-MIC-or-air irq=0\n'
        self.assertTrue(child_failure_observation(child_trace(0)+row)['observation_pass'])
        self.assertFalse(child_failure_observation(child_trace(0)+row.replace(b'reason=0',b'reason=20'))['observation_pass'])

    def test_normal_lifetime_balances_without_granting_security_or_pcm(self):
        r=identity_cache_observation(cache_trace());self.assertTrue(r['observation_pass'],r)
        self.assertTrue(r['normal_hit_only']);self.assertFalse(r['full_acceptance']);self.assertFalse(r['physical_bound_verified'])
        self.assertEqual(child_install_observation(cache_trace(),0),child_install_observation(child_trace(0),0))

    def test_misses_rejections_and_partial_install_remain_visible(self):
        raw=cache_trace().replace(b'hits=42 misses=0 rejected=0',b'hits=40 misses=1 rejected=1')
        r=identity_cache_observation(raw);self.assertTrue(r['observation_pass'],r);self.assertFalse(r['normal_hit_only'])
        raw=cache_trace().replace(b'attempted=1 installed=1 retired=1',b'attempted=1 installed=0 retired=1')
        r=identity_cache_observation(raw);self.assertTrue(r['observation_pass'],r)
        self.assertFalse(child_install_observation(raw,0)['observation_pass'])

    def test_wrong_owner_unbalanced_unsafe_erasure_and_bad_metadata_reject(self):
        raw=cache_trace()
        for a,b in ((b'CACHE version=1',b'CACHE version=2'),(b'CACHE version=1 result=0 generation=7',b'CACHE version=1 result=0 generation=8'),
                    (b'CACHE version=1 result=0 generation=7 epoch=2',b'CACHE version=1 result=0 generation=7 epoch=3'),
                    (b'hits=42',b'hits=41'),(b'hits=42',b'hits=4294967296'),(b'clears=1',b'clears=0'),
                    (b'clears=1',b'clears=2'),(b'saturated=0',b'saturated=1'),(b'hits=42 misses=0 rejected=0 clears=1 scope=',b'hits=x misses=0 rejected=0 clears=1 scope=')):
            with self.subTest(a=a,b=b):self.assertFalse(identity_cache_observation(raw.replace(a,b))['observation_pass'])
        row=next(l for l in raw.splitlines(True) if b'CRYPTO_IDENTITY_CACHE ' in l)
        for damaged in (raw.replace(row,b''),raw+row):self.assertFalse(identity_cache_observation(damaged)['observation_pass'])

    def test_typed_pair_requires_secure_both_sides(self):
        b=dict(selected_build(),pcm_secure_experiment=True,pcm_crypto_identity_cache_version=1)
        campaign_profile({'a':b,'b':dict(b)})
        for bad in (dict(b,pcm_crypto_identity_cache_version=True),dict(b,pcm_crypto_identity_cache_version=2),
                    dict(b,pcm_crypto_identity_cache_version=0),dict(b,pcm_secure_experiment=False)):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':bad})

    def test_single_encoding_audit_rejects_bypass_and_duplicate_sites(self):
        from unittest.mock import patch
        from parent_auth_evidence import linked_identity_encoding
        from pathlib import Path
        import copy
        calls={'identity':['audio_iob_syncword_encode_validated'],
            'audio_iob_syncword_encode_validated':['audio_iob_syncword_encode','validate_words'],
            'audio_iob_syncword_validate':['audio_iob_syncword_encode','validate_words'],
            'audio_iob_syncword_encode':[],'validate_words':[],
            'ws63_parent_crypto_iob_live':['live_parent','identity'],'live_parent':[]}
        def run(edges):
            names={n:0x1000+i*0x100 for i,n in enumerate(edges)}
            selected={n:dict(instructions=[(names[n]+i*4,'jal',f'{names[c]:x} <{c}>')
                for i,c in enumerate(targets)]) for n,targets in edges.items()}
            with patch('kernel_context_evidence.image_layout',return_value={}),patch(
                'kernel_context_evidence.selected_functions',return_value=selected):
                return linked_identity_encoding('',Path('/synthetic-not-device'))
        good=run(calls);self.assertTrue(all(good['checks'].values()));self.assertFalse(good['full_acceptance'])
        for caller,target,op in (('identity','audio_iob_syncword_encode_validated','remove'),
            ('identity','audio_iob_syncword_encode_validated','append'),('identity','audio_iob_syncword_encode','append'),
            ('audio_iob_syncword_encode_validated','audio_iob_syncword_encode','append'),
            ('audio_iob_syncword_encode_validated','validate_words','remove'),
            ('audio_iob_syncword_validate','audio_iob_syncword_encode','remove'),
            ('ws63_parent_crypto_iob_live','live_parent','remove'),('ws63_parent_crypto_iob_live','identity','remove')):
            bad=copy.deepcopy(calls)
            if op=='remove':bad[caller].remove(target)
            else:bad[caller].append(target)
            with self.subTest(caller=caller,target=target,op=op),self.assertRaises(ValueError):run(bad)

    def test_real_environment_edge_requires_executable_pinned_four_byte_veneer(self):
        from parent_auth_evidence import crypto_env_edge
        asm='0014cc88 <__wrap_evt_task_comm_env_get>:\n 14cc88: a3adf0fb j16 32bec2 <evt_task_comm_env_get>\n'
        layout={'sections':[dict(index='8',address=0x14c000,size=0x2000,flags='AX')]}
        symbols='20492: 0014cc88 0 FUNC GLOBAL DEFAULT 8 __wrap_evt_task_comm_env_get\n'
        map_text=' .evt_task_comm_env_get.romcall.text\n 0x000000000014cc88 0x4 x/librom_callback.a(rom_callback.S.obj)\n'
        caller=[(0x2000,'jal16','14cc88 <__wrap_evt_task_comm_env_get>')];target={'address':0x32bec2}
        good=crypto_env_edge(asm,layout,symbols,map_text,caller,target);self.assertTrue(good['pass_'],good)
        for args in ((asm.replace('j16','lw'),layout,symbols,map_text,caller,target),
                     (asm.replace('32bec2','32bec4'),layout,symbols,map_text,caller,target),
                     (asm.replace('14cc88:','14cc90:'),layout,symbols,map_text,caller,target),
                     (asm+' 14cc8c: 8082 ret\n',layout,symbols,map_text,caller,target),
                     (asm,{'sections':[dict(index='8',address=0x14c000,size=0x2000,flags='WA')]},symbols,map_text,caller,target),
                     (asm,layout,symbols.replace('0 FUNC','0 OBJECT'),map_text,caller,target),
                     (asm,layout,symbols.replace('0 FUNC','4 FUNC'),map_text,caller,target),
                     (asm,layout,symbols+symbols,map_text,caller,target),
                     (asm,layout,symbols,map_text.replace('0x4','0x8'),caller,target),
                     (asm,layout,symbols,'',caller,target),(asm,layout,symbols,map_text,[],target)):
            with self.subTest(args=args):self.assertFalse(crypto_env_edge(*args)['pass_'])
