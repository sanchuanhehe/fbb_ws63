"""In-memory RQ01 replay and interruption tests. Do not execute an operator."""
import signal
import subprocess
import unittest
from unittest.mock import patch
import rq01_quiet as q


class Isolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = q.w.r.layout(q.W)
        cls.receipt = q.o.get(q.BASE/'result.json')
        cls.original = lambda _, name: q.archive._file(q.BASE/name)
        cls.idle = q.archive._file(q.W/'hi3372-boot-records/records.log')
        cls.nonce = 'ab' * 16
        sizes = [72,72]+[n for _,_,n in cls.rows.values()]
        status = 'DMSTATUS 0x000c0c82 authenticated 1 allrunning 1 allhalted 0'
        rows = ['serial='+q.o.g.PROBE, 'adapter speed: 100 kHz', 'BEFORE='+status,
                'STAGES_EXIT='+cls.nonce, 'adapter speed: 4000 kHz']
        for n in sizes:
            rows += [f'dumped {n} bytes in 0.123456s (synthetic)', 'Dump image success!']
        rows += ['adapter speed: 100 kHz', 'AFTER='+status, 'PEER_STAGE_OK=isolation']
        cls.mock_log = ('\n'.join(rows)+'\n').encode()

    def compare(self, change=None, log=None):
        def memory(name):
            if name=='records.log':
                return log if log is not None else self.mock_log
            v=self.original(name)
            return bytes([v[0]^1])+v[1:] if name==change else v
        return q.compare(self.rows,memory,self.original,self.receipt,self.nonce,self.idle)

    def test_exact_prior(self):
        prior=q.inputs()
        self.assertEqual((prior['g_group_phase'],prior['objects'],prior['object_bytes'],prior['code_witnesses']),
                         (8,49,13539,2))
        self.assertFalse(prior['normal_release'] or prior['media_pass'] or prior['same_boot_reuse'])
        self.assertEqual(prior['t_quiet'],'fault_parked_not_reusable')

    def test_no_writes_or_boot(self):
        program=q.program()
        self.assertEqual(q.archive._declarations(program),
                         q.archive._declarations(q.archive._file(q.W/'operator.tcl')))
        self.assertEqual(program.count(b'\n        halt\n'),1)
        self.assertEqual(program.count(b'hi3372_debug_release'),1)
        self.assertLess(program.index(b'} detail]'),program.index(b'hi3372_debug_release'))
        self.assertLess(program.index(b'hi3372_debug_release'),program.index(b'if {$rd}'))
        self.assertTrue(all(k not in program for k in (b'chip_reset',b'write_memory',b'mww ',b'mwb ',b'PMU=')))

    def test_matches_and_every_mutation(self):
        hashes,_=self.compare()
        self.assertEqual(len(hashes),51)
        objects=[k+'.bin' for k in self.rows]
        objects.extend(a+'-'+b+'-code-info.bin' for a in ('bt','acpu')for b in ('expected','live'))
        for k in objects:
            with self.subTest(k=k),self.assertRaises(ValueError):
                self.compare(change=k)

    def test_trace(self):
        for before,after in ((b'648 bytes',b'646 bytes'),(b'PEER_STAGE_OK',b'VOID'),
                             (self.nonce.encode(),b'e'*32),(b'AFTER=',b'OFF='),
                             (b'authenticated 1',b'authenticated 0'),
                             (b'PEER_STAGE_OK',b'PMU=1\nPEER_STAGE_OK'),
                             (b'Dump image success!',b'Dump missing'),
                             (b'4000 kHz',b'400 kHz')):
            with self.subTest(k=before),self.assertRaises(ValueError):
                self.compare(log=self.mock_log.replace(before,after))
        for raw in (self.mock_log+self.mock_log,self.mock_log[:-120],self.original('records.log')):
            with self.assertRaises(ValueError):
                self.compare(log=raw)

    def test_error_never_retries(self):
        for exc in (ValueError('read'),subprocess.TimeoutExpired('mock',45),KeyboardInterrupt()):
            with patch.object(q.archive,'_run_once',side_effect=exc) as run, \
                    patch.object(q.archive,'_owners') as owners:
                with self.assertRaises(type(exc)):
                    q._observe(None,None,None)
                run.assert_called_once();owners.assert_called_once()

    def test_interrupt_does_not_preempt_release(self):
        for s in (signal.SIGINT,signal.SIGHUP,signal.SIGTERM):
            initial=signal.getsignal(s)
            calls=[]
            def once(*args):
                signal.getsignal(s)(s,None)
                calls.append('release')
            with patch.object(q.archive,'_run_once',side_effect=once) as run, \
                    patch.object(q.archive,'_owners',side_effect=lambda:calls.append('owners')):
                with self.assertRaisesRegex(ValueError,'interrupted'):
                    q._observe(None,None,None)
                self.assertEqual(calls,['release','owners'])
                run.assert_called_once()
            self.assertIs(signal.getsignal(s),initial)


if __name__=='__main__':
    unittest.main()
