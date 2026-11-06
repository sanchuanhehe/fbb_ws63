"""Identity memoization ledgers cannot substitute for security or PCM tests."""
import unittest
from secure_pcm_evidence import identity_cache_observation,child_install_observation
from test_secure_pcm_evidence import child_trace
from pcm_profile import campaign_profile
from test_service_timing_evidence import selected_build


def cache_trace():
    return child_trace(0)+b'[AUDIOCTRL] CRYPTO_IDENTITY_CACHE version=1 result=0 generation=7 epoch=2 installed=1 hits=42 misses=0 rejected=0 clears=1 scope=owner-lifetime-identity-not-security-or-air-result irq=0\n'


class IdentityCache(unittest.TestCase):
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
