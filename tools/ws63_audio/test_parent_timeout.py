"""Offline counterexamples for initial parent profiles; no hardware access."""
import unittest
from parent_timeout import paired_timeout, verify_linked_timeout, timeout_observation


def epoch(ms, generation=1):
    raw = b'[AUDIOCTRL] BOOT ws63-audio-control-node-1\n'
    raw += f'[AUDIOCTRL] PARENT_TIMEOUT parent_timeout_ms={ms} native={ms//10} scope=requested-not-active irq=0\n'.encode()
    for sample in (1,2):
        raw += (f'[AUDIOCTRL] PARENT sample={sample} acb=0 generation={generation} role=0 seq=1 interval=80 '
                f'duration88=8 duration92=8 timeout_native={ms//10} addr_type=0 peer=026300000002 '
                'wire_map=ffffffffffffffffffff sed_map=ffffffffffffffffff0f revalidated=1 prior_result=0 irq=0\n').encode()
    return raw


class ParentTimeout(unittest.TestCase):
    def test_pair_rejects_mixed_profiles_and_unversioned_peer(self):
        self.assertIsNone(paired_timeout({'a':{},'b':{}}))
        for ms in (2000,5000):
            self.assertEqual(paired_timeout({'a':{'parent_timeout_ms':ms},'b':{'parent_timeout_ms':ms}}),ms)
            for other in (None,True,'2000',3000,7000-ms):
                with self.assertRaises(ValueError):
                    paired_timeout({'a':{'parent_timeout_ms':ms},'b':{'parent_timeout_ms':other}})
        with self.assertRaises(ValueError):paired_timeout({'a':{}})

    def test_link_marker_must_be_unique_and_exact(self):
        for ms in (2000,5000):
            raw=f'prefix\0parent_timeout_ms={ms}\0suffix'.encode()
            verify_linked_timeout(raw,ms)
            for bad in (b'',raw+raw,raw.replace(b'\0suffix',b'1\0suffix')):
                with self.assertRaises(ValueError):verify_linked_timeout(bad,ms)
            with self.assertRaises(ValueError):verify_linked_timeout(raw,7000-ms)

    def test_request_acceptance_cannot_replace_native_readback(self):
        raw=epoch(2000)
        self.assertTrue(timeout_observation(raw,2000)['pass'])
        for bad in (b'',raw.split(b'[AUDIOCTRL] PARENT sample=')[0],
                    raw.replace(b'timeout_native=200',b'timeout_native=500'),
                    raw.replace(b'irq=0',b'irq=1',1),raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'sample=2',b'sample=1'),raw.replace(b'revalidated=1',b'revalidated=0'),
                    raw.replace(b'generation=1',b'generation=0')):
            self.assertFalse(timeout_observation(bad,2000)['pass'])

    def test_analyzer_requires_native_readback_for_versioned_manifest(self):
        import json
        import tempfile
        from pathlib import Path
        from analyze_control import analyze
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            (p/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{'node':1,'parent_timeout_ms':2000}}}))
            for raw,ok in ((epoch(2000),True),(epoch(5000),False),(b'',False)):
                (p/'301.uart.bin').write_bytes(raw)
                checks=analyze(p)['boards']['301']['checks']
                self.assertEqual(checks['initial_parent_timeout_observed'],ok)

    def test_each_boot_and_sampled_generation_must_match(self):
        good=epoch(2000)+epoch(2000)
        self.assertTrue(timeout_observation(good,2000)['pass'])
        # A bad old boot must not disappear behind a clean last boot.
        self.assertFalse(timeout_observation(epoch(5000)+epoch(2000),2000)['pass'])
        # Restore only parent records: no second requested marker in same boot.
        more=epoch(2000)+b'[AUDIOCTRL] PARENT sample='+epoch(2000,2).split(b'[AUDIOCTRL] PARENT sample=',1)[1]
        self.assertTrue(timeout_observation(more,2000)['pass'])
        self.assertFalse(timeout_observation(more.replace(b'generation=2',b'generation=1'),2000)['pass'])

    def test_current_parent_security_fields_are_paired_not_arbitrary_suffixes(self):
        for protection in (0,3840,65535):
            current=epoch(5000).replace(b'revalidated=1',f'protection={protection} map_pending=0 revalidated=1'.encode())
            self.assertTrue(timeout_observation(current,5000)['pass'])
        for suffix in (b'protection=0 ',b'map_pending=0 ',b'protection=65536 map_pending=0 ',
                       b'protection=0 map_pending=2 ',b'protection=0 map_pending=0 extra=1 '):
            self.assertFalse(timeout_observation(epoch(5000).replace(b'revalidated=1',suffix+b'revalidated=1'),5000)['pass'])
        current=epoch(5000).replace(b'revalidated=1',b'protection=0 map_pending=0 revalidated=1')
        self.assertFalse(timeout_observation(current.replace(b'timeout_native=500',b'timeout_native=200'),5000)['pass'])
        self.assertFalse(timeout_observation(current+current[:current.find(b'[AUDIOCTRL] PARENT sample=')],5000)['pass'])


if __name__=='__main__':unittest.main()
