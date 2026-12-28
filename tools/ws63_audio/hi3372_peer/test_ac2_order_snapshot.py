"""Offline AC2_ORDER mocks. Synthetic bytes only. Never run an external process."""
from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import tkinter
import unittest
from unittest.mock import patch

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ac2_order_exit as x
from test_member_exit import MOCK,NONCE

ENTRY='b'*64
MARK='c'*64
REF=x.previous


def trace(rows,step,nonce=NONCE):
    state='DMSTATUS 0x000c0c82 authenticated 1 allrunning 1 allhalted 0'
    log=['serial='+x.PROBE,'adapter speed: 100 kHz','BEFORE='+state,'STAGES_EXIT='+nonce,
         'adapter speed: 4000 kHz']
    for i,n in enumerate([72,72]+[n for _,_,n in rows.values()]):
        log.extend([f'dumped {n} bytes in 0.00{step}{i}s (synthetic)','Dump image success!'])
    log.extend(['adapter speed: 100 kHz','AFTER='+state,'PEER_STAGE_OK=isolation'])
    return ('\n'.join(log)+'\n').encode()


def synthetic(rows,program):
    data={n+'.bin':bytes([i])*size for i,(n,(_,_,size)) in enumerate(rows.items())}
    receipt={k[:-4]+'_sha256':x._sha(v) for k,v in data.items()}
    for i,core in enumerate(('acpu','bt')):
        witness=bytes([100+i])*72
        for mode in ('live','expected'):
            data[core+'-'+mode+'-code-info.bin']=witness
        receipt[core+'_live_code_info_sha256']=x._sha(witness)
    encoded=json.dumps(receipt).encode()
    prior=dict(trial=x.TRIAL.name,serial=x.PROBE,plan_sha256=x.PLAN,manifest=x.SEAL,
               setup_manifest=x.SETUP_SEAL,install_manifest=x.INSTALL_SEAL,
               raw_decode_sha256=x.DECODE,t_receipt_sha256=x.T_RECEIPT,objects=48,code_witnesses=2,
               prior_receipt_sha256=x._sha(encoded),snapshot_verified=False,read_authorized=False,
               quarantine=True,normal_release=False,same_boot_reuse=False,media_pass=False,
               archived_retired_snapshot=True,g_parent_down=True,review_sha256=MARK)
    operation=dict(prior,nonce=NONCE,entry_sha256=ENTRY,program_sha256=x.PROGRAM,
                   purpose='pre-cold-start-stability-only')
    parked=data|{'records.log':trace(rows,2),'result.json':encoded}
    fresh=data|{'records.log':trace(rows,3),'records.tcl':program,
                'operation.json':json.dumps(operation).encode()}
    return prior,parked,fresh


class Snapshot(unittest.TestCase):
    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        self.guard=stack.enter_context(patch.object(subprocess,'Popen',side_effect=AssertionError('process')))
        self.owners=stack.enter_context(patch.object(REF,'_owners',side_effect=AssertionError('device')))
        self.runner=stack.enter_context(patch.object(REF,'_run_once',side_effect=AssertionError('process')))
        self.program=x._program()
        self.rows=REF._rows(self.program)
        self.prior,self.parked,self.fresh=synthetic(self.rows,self.program)

    def test_scope(self):
        meta=x.layout()
        self.assertEqual((meta['segments'],meta['objects'],meta['objects_bytes'],meta['code_bytes']),
                         (50,48,20971,144))
        self.assertFalse(meta['read_started'])
        self.assertEqual(self.rows,x.o.layout(REF.TRIAL))
        self.assertEqual(self.rows,x.o.layout(x.TRIAL))
        self.assertEqual(self.program.replace(x.TRIAL.name.encode(),REF.TRIAL.name.encode()).replace(
            x.OUT.name.encode(),REF.OUT.name.encode()),REF._program())
        self.assertEqual(self.program.count(b'hi3372_debug_release'),1)
        for token in (b'PMU',b'chip_reset',b'write_memory',b'mww ',b'mwb ',b'boot'):
            self.assertNotIn(token,self.program)

    def simulate(self,bad='',signed=x.SIGNED):
        interp=tkinter.Tcl()
        interp.call('interp','create','-safe','sim')
        def run(t):
            return interp.call('interp','eval','sim',t)
        run(MOCK)
        run('set env(PEER_STAGE) isolation\nset env(READOUT) {%s}\nset env(STAGES_EXIT) %s\n'
            'set env(MEDIA_SIGNED) %s\nset bad {%s}'%(x.OUT,NONCE,signed,bad))
        error=None
        try:
            run(self.program.decode())
        except tkinter.TclError as exc:
            error=str(exc)
        return error,list(interp.splitlist(run('set trace')))

    def test_only_old_fixed_read_set(self):
        error,actual=self.simulate()
        self.assertIsNone(error)
        expected=['READ:0x7002d100:72','READ:0x7020d100:72']
        expected.extend(f'READ:0x{a:08x}:{n}' for _,a,n in self.rows.values())
        self.assertEqual(actual,['INIT','CONNECT','HALT','SPEED4000']+expected+['SPEED100','RELEASE','SHUTDOWN'])

    def test_stop_at_each_difference_and_release(self):
        names=['acpu-live-code-info.bin','bt-live-code-info.bin']+[n+'.bin' for n in self.rows]
        for i,name in enumerate(names,1):
            with self.subTest(name=name):
                error,seq=self.simulate(name)
                self.assertIsNotNone(error)
                self.assertEqual(sum(v.startswith('READ:') for v in seq),i)
                self.assertEqual(seq[-2:],['SPEED100','RELEASE'])
                self.assertEqual(seq.count('RELEASE'),1)

    def test_failure_and_return(self):
        for name in ('prior','post','speed'):
            error,seq=self.simulate(name)
            self.assertIsNotNone(error)
            if name=='prior':
                self.assertEqual(seq,['INIT'])
            else:
                self.assertEqual(seq[-2:],['SPEED100','RELEASE'])
        self.assertEqual(self.simulate(signed=x.o.SIGNED)[1],[])

    def compare(self,fresh):
        return x._compare_snapshot(self.prior,fresh.__getitem__,self.parked.__getitem__,
                                   trace(self.rows,1),ENTRY)

    def test_complete_compare_and_no_credit_override(self):
        hashes,result=self.compare(self.fresh)
        self.assertEqual(len(hashes),50)
        self.assertTrue(result['snapshot_verified'] and result['quarantine'])
        for k in ('normal_release','same_boot_reuse','read_authorized','media_pass'):
            self.assertFalse(result[k])
        for name,buf in self.fresh.items():
            if name.endswith('.bin'):
                with self.subTest(name=name),self.assertRaises(ValueError):
                    self.compare(self.fresh|{name:bytes([buf[0]^1])+buf[1:]})

    def test_duplicate_operation_wrong_scope_or_transfer(self):
        op=json.loads(self.fresh['operation.json'])
        for change in (dict(nonce='a'*32),dict(entry_sha256='f'*64),dict(purpose='retry'),
                       dict(program_sha256=REF.PROGRAM),dict(objects=46),dict(quarantine=False),
                       dict(manifest=REF.SEAL),dict(extra='alias')):
            with self.subTest(change=change),self.assertRaises(ValueError):
                self.compare(self.fresh|{'operation.json':json.dumps(op|change).encode()})
        log=self.fresh['records.log']
        for bad in (self.parked['records.log'],trace(self.rows,1),log.replace(b'AFTER=',b'BAD='),
                    log.replace(b'authenticated 1',b'authenticated 0'),log.replace(b'1440 bytes',b'1439 bytes'),
                    log.replace(b'4000 kHz',b'100 kHz'),log.replace(x.PROBE.encode(),b'other')):
            with self.assertRaises(ValueError):
                self.compare(self.fresh|{'records.log':bad})
        with self.assertRaises(ValueError):
            self.compare(self.fresh|{'records.tcl':REF._program()})

    def test_no_operation_on_archived_or_implicit_request(self):
        with self.assertRaises(ValueError):
            x.reread(MARK)
        with patch.object(x,'SELF',Path('/tmp/uninstalled.py')),self.assertRaises(ValueError):
            x.reread(MARK,cold_stability_required=True)
        for mark in (None,'','f'*63,x.PLAN,x.SEAL,x.PROGRAM):
            with self.assertRaises(ValueError):
                x._review(mark)
        self.owners.assert_not_called()
        self.runner.assert_not_called()

    def test_review_and_original_snapshot_replay(self):
        with TemporaryDirectory(dir='/tmp') as tmp:
            folder=Path(tmp)
            with patch.object(x,'REVIEW',folder):
                review={'operator.json':json.dumps(x.layout()).encode(),'records.tcl.template':self.program,
                        'ac2_order_exit.py':x.SELF.read_bytes(),'check-first.json':json.dumps(x.check()).encode()}
            for name,raw in review.items():
                (folder/name).write_bytes(raw)
            inventory=''.join(x._sha(raw)+'  '+name+'\n' for name,raw in review.items()).encode()
            (folder/'SHA256SUMS').write_bytes(inventory)
            mark=x._sha(inventory)
            with patch.object(x,'REVIEW',folder):
                self.assertEqual(x._prior(mark)['review_sha256'],mark)
                (folder/'operator.json').write_text('{}')
                with self.assertRaises(ValueError):
                    x._prior(mark)
        self.owners.assert_not_called()
        self.runner.assert_not_called()

    def test_mock_exclusive_owner_and_no_retry(self):
        # Both branches use synthetic files only. They never share the real lock.
        for fail in (False,True):
            with self.subTest(fail=fail),TemporaryDirectory(dir='/tmp') as tmp,ExitStack() as stack:
                root=Path(tmp)
                out=root/x.OUT.name
                parked=root/'parked'
                parked.mkdir()
                for name,buf in self.parked.items():
                    (parked/name).write_bytes(buf)
                idle=root/'idle'
                idle.mkdir()
                (idle/'records.log').write_bytes(trace(self.rows,1))
                lock_file=root/'stub'
                lock_file.touch()
                for target,changes in ((x,dict(OUT=out,REVIEW=root/x.REVIEW.name,PARKED=parked)),
                        (x.o,dict(PEER=x.SELF.parent,ART=root,SELF=lock_file))):
                    stack.enter_context(patch.multiple(target,**changes))
                def swap(target,name,**kw):
                    return stack.enter_context(patch.object(target,name,**kw))
                swap(x,'_review',return_value=ENTRY)
                swap(x,'_prior',return_value=self.prior)
                swap(x,'_operator_static',return_value=None)
                swap(x,'_program',return_value=self.program)
                swap(x.o,'outdir',return_value=idle)
                swap(x.o.g,'probe_command',return_value=['simulated'])
                owners=swap(REF,'_owners',return_value=None)
                def synthetic_once(args,env,log):
                    self.assertEqual(args,['simulated'])
                    self.assertEqual(env['READOUT'],str(out))
                    if fail:
                        raise ValueError('simulated first failure')
                    for name,buf in self.fresh.items():
                        if name.endswith('.bin') and 'expected' not in name:
                            (out/name).write_bytes(buf)
                    (out/'records.log').write_bytes(trace(self.rows,3,env['STAGES_EXIT']))
                runner=swap(REF,'_run_once',side_effect=synthetic_once)
                if fail:
                    with self.assertRaisesRegex(ValueError,'simulated first failure'):
                        x.reread(MARK,cold_stability_required=True)
                    self.assertFalse((out/'isolation.json').exists())
                else:
                    result=x.reread(MARK,cold_stability_required=True)
                    self.assertEqual(len((out/'SHA256SUMS').read_text().splitlines()),58)
                    self.assertEqual(x.verify(MARK),result)
                    self.assertTrue(result['snapshot_verified'] and result['quarantine'])
                with self.assertRaises(ValueError):
                    x.reread(MARK,cold_stability_required=True)
                self.assertEqual(owners.call_count,3)
                runner.assert_called_once()
        self.guard.assert_not_called()


if __name__=='__main__':
    unittest.main()
