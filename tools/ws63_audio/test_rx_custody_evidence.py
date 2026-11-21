import unittest
from rx_custody_evidence import observe,FIELDS


def fixture(**changes):
    q=dict(version=1,parent=7,result=0,offered=28,freed=28,copied=24,blocked=4,stale=0,invalid=0,full=0,
        quarantined=0,copy_retired=24,copy_cancelled=0,binds=1,unbinds=1,saturated=0,queued=24,delivered=24,
        used=0,borrowed=0,active_bindings=0,irq=0,scope='component-lifetime');q.update(changes)
    return (('[AUDIOPCM] RX_CUSTODY '+' '.join(f'{k}={q[k]}' for k in FIELDS)+' scope='+q['scope']+'\n')+
        '[AUDIOPCM] RX_NATIVE queued=24 delivered=24 released=28 overflow=0 invalid=0 stale=0 used=0 irq=0\n'+
        '[AUDIOPCM] RX_DRAIN_NATIVE version=1 blocked_descriptors=4 discarded_copies=0 scope=component-lifetime-not-air irq=0\n').encode()


class Custody(unittest.TestCase):
    def test_descriptor_frees_and_copy_returns_are_distinct(self):
        q=observe(fixture(),1,7);self.assertTrue(q['observation_pass']);self.assertFalse(q['full_acceptance'])
        self.assertNotEqual(q['record']['freed'],q['record']['copy_retired'])

    def test_only_declared_actual_record_is_proof_not_arithmetic_waiver(self):
        for version in (0,2,True,None):
            with self.assertRaises(ValueError):observe(fixture(),version,7)
        for data in (b'',fixture().split(b'[AUDIOPCM] RX_NATIVE',1)[1],fixture()+fixture(),
                     fixture()+b'[AUDIOPCM] RX_CUSTODY malformed\n',fixture().replace(b'borrowed=0',b'borrowed=0 borrowed=0')):
            self.assertFalse(observe(data,1,7)['observation_pass'])

    def test_wrong_owner_scope_context_unknown_or_saturation_fails(self):
        for key,value in (('version',2),('parent',8),('result',-7),('scope','SDU-success'),('irq',1),
                          ('saturated',1),('freed',2**32-1),('offered',2**32),('copy_retired',-1),
                          ('binds',2),('unbinds',0),('active_bindings',1),('borrowed',1),('used',1)):
            with self.subTest(key=key):self.assertFalse(observe(fixture(**{key:value}),1,7)['observation_pass'])

    def test_lost_copy_double_free_or_unexplained_descriptor_never_closes(self):
        for key,value in (('offered',27),('freed',29),('copied',23),('copy_retired',23),('copy_cancelled',1),
                          ('blocked',3),('stale',1),('invalid',1),('full',1),('quarantined',1),('delivered',23)):
            with self.subTest(key=key):self.assertFalse(observe(fixture(**{key:value}),1,7)['observation_pass'])

    def test_cancelled_copy_and_descriptor_rejections_have_own_partitions(self):
        data=fixture(offered=31,freed=31,stale=1,invalid=1,full=1,copy_cancelled=2,delivered=22)
        data=data.replace(b'RX_NATIVE queued=24 delivered=24 released=28 overflow=0 invalid=0 stale=0',
            b'RX_NATIVE queued=24 delivered=22 released=31 overflow=1 invalid=1 stale=3')
        data=data.replace(b'discarded_copies=0',b'discarded_copies=1')
        self.assertTrue(observe(data,1,7)['observation_pass'])
        self.assertFalse(observe(data.replace(b'discarded_copies=1',b'discarded_copies=3'),1,7)['observation_pass'])

    def test_quarantine_can_balance_counts_without_safe_retirement(self):
        data=fixture(offered=29,quarantined=1).replace(b'invalid=0 stale=0 used=0',b'invalid=1 stale=0 used=0')
        q=observe(data,1,7);self.assertTrue(q['checks']['descriptor_partition']);self.assertFalse(q['checks']['no_quarantined_descriptor'])
        self.assertFalse(q['observation_pass'])


class InstructionRoutes(unittest.TestCase):
    @staticmethod
    def fixture():
        edges={'rx_custody_report':['ws63_native_iob_rx_custody_read','osal_printk'],
            'ws63_native_iob_rx_custody_read':['osal_in_interrupt','__wrap_osal_irq_lock','__wrap_osal_irq_restore'],
            'receive_descriptor':['release_rx_descriptor'],'release_rx_descriptor':['em_free_gle_rx_desc']}
        return ''.join(f'{0x1000+i*256:08x} <{name}>:\n'+''.join(f' {0x1000+i*256+j*4:x}: 123456ef jal ra,9999 <{x}>\n' for j,x in enumerate(targets))+'\n' for i,(name,targets) in enumerate(edges.items()))

    def test_real_task_getter_and_owned_free(self):
        from rx_custody_evidence import linked
        q=linked(self.fixture());self.assertTrue(all(q['checks'].values()));self.assertFalse(q['hardware_execution'])

    def test_default_stub_data_or_decoy_cannot_supply_instruction_edges(self):
        from rx_custody_evidence import linked
        for target in ('ws63_native_iob_rx_custody_read','em_free_gle_rx_desc','__wrap_osal_irq_lock'):
            bad=self.fixture().replace(' <'+target+'>',' <decoy>')
            with self.assertRaises(ValueError):linked(bad)
        bad=self.fixture().replace('jal ra,9999 <em_free_gle_rx_desc>','.word 9999 <em_free_gle_rx_desc>')
        with self.assertRaises(ValueError):linked(bad)
        with self.assertRaises(ValueError):linked(self.fixture()+'0000ffff <rx_custody_report>:\n ffff: 00008067 ret\n')


def pipeline_fixture():
    from pcm_profile import expected_wire
    from test_rx_controller_clock import data as clock_fixture
    def row(area,tag,**fields):
        return (f'[AUDIO{area}] {tag} '+' '.join(f'{k}={v}' for k,v in fields.items())+'\n').encode()
    wire=expected_wire(1200,psk4m=True).hex()
    ready=lambda generation,epoch,role:row('CTRL','SERVICE_CHANNEL_READY',generation=generation,epoch=epoch,
        role=role,associated=3,tx=1,rx=1,observed_generation=generation,irq=0,wire=wire)
    # Different LOCAL parent/native incarnations are intentional. A cross-peer
    # numeric generation comparison cannot establish shared event identity.
    local=ready(7,3,1)+row('CTRL','BODY_TRANSPORT',version=2,parent=7,epoch=3,role=1,business=320,body=323,mic=4,
        source='software-body-only',native='opaque',irq=0)
    local+=fixture(offered=9,freed=9,copied=5,copy_retired=5,queued=5,delivered=5).replace(
        b'RX_NATIVE queued=24 delivered=24 released=28',b'RX_NATIVE queued=5 delivered=5 released=9')
    local+=clock_fixture(1)
    local+=row('PCM','PERIODIC_PUSH_CAUSES',version=1,parent=7,stream=2,epoch=8,archived=1,attempts=3,
        accepted=2,late=0,full=0,invalid=0,duplicate=0,stale=0,clock=0,other=1,irq=0)
    local+=row('PCM','PERIODIC_DISPATCH_CAUSES',version=1,parent=7,stream=2,epoch=8,archived=1,
        dispatches=2,valid=2,invalid=0,incomplete=0,host_late=0,irq=0)
    local+=row('PCM','END',node=1,fault=0,received=2,consumed=1,zero=7,bad=0,duplicate=0,irq=0)
    peer=ready(11,5,0)+row('CTRL','BODY_TRANSPORT',version=2,parent=11,epoch=5,role=0,business=320,body=323,mic=4,
        source='software-body-only',native='opaque',irq=0)
    peer+=row('PCM','TX_LEDGER',generation=5,valid=1,submitted=11,programmed=11,returned=11,
        cancelled=0,expired=0,security=0,collected=11,free=2,queued=0,inflight=0,done=0,irq=0)
    return local,peer


class PeriodicPipeline(unittest.TestCase):
    def check(self,local=None,peer=None):
        from rx_custody_evidence import periodic_pipeline
        a,b=pipeline_fixture()
        return periodic_pipeline(a if local is None else local,b if peer is None else peer,parent=7,peer_parent=11)

    def test_mapped_gap_is_not_native_RX_offered_gap_or_zero_attribution(self):
        q=self.check();self.assertTrue(q['observation_pass'],q['checks'])
        n=q['counts'];self.assertEqual(n['peer_native_programmed']-n['RX_mapped'],9)
        self.assertEqual([n[k] for k in ('native_TX_to_RX_offered_UNKNOWN','native_RX_blocked',
            'before_BODY_UNCLASSIFIED','RX_clock_rejected')],[2,4,2,1])
        self.assertFalse(q['per_frame_attribution']);self.assertFalse(q['RF_proven']);self.assertFalse(q['full_acceptance'])
        self.assertNotIn('zero',n)

    def test_missing_duplicate_bad_owner_or_unsupported_geometry_fails(self):
        local,peer=pipeline_fixture()
        for a,b in ((b'BODY_TRANSPORT ',b'MISSING '),(b'parent=7',b'parent=8'),
                    (b'business=320',b'business=640'),(b'role=1',b'role=0'),
                    (b'source=software-body-only',b'source=unknown'),
                    (b'RX_NATIVE ',b'MISSING '),(b'Host_latch=0',b'Host_latch=1'),
                    (b'consumed=1',b'consumed=3'),(b'bad=0 duplicate=0',b'bad=1 duplicate=0')):
            with self.subTest(a=a):self.assertFalse(self.check(local.replace(a,b))['observation_pass'])
        self.assertFalse(self.check(local+local)['observation_pass'])
        self.assertFalse(self.check(peer=peer+peer)['observation_pass'])
        self.assertFalse(self.check(peer=peer.replace(b'generation=11',b'generation=12'))['observation_pass'])
        self.assertFalse(self.check(peer=peer.replace(b'BODY_TRANSPORT ',b'MISSING '))['observation_pass'])

    def test_wrong_peer_wire_pending_retirement_and_negative_gap_do_not_balance(self):
        local,peer=pipeline_fixture()
        from pcm_profile import expected_wire
        bad=peer.replace(expected_wire(1200,psk4m=True).hex().encode(),expected_wire(1280,psk4m=True).hex().encode())
        self.assertFalse(self.check(peer=bad)['observation_pass'])
        for a,b in ((b'inflight=0',b'inflight=1'),(b'returned=11',b'returned=10'),
                    (b'free=2',b'free=1'),(b'security=0',b'security=1')):
            with self.subTest(a=a):self.assertFalse(self.check(peer=peer.replace(a,b))['observation_pass'])
        self.assertFalse(self.check(peer=peer.replace(b'=11 ',b'=8 '))['observation_pass'])

    def test_local_other_is_not_automatically_called_clock_or_air_loss(self):
        raw,_=pipeline_fixture()
        # Valid periodic ledger with an extra OTHER still cannot be attributed
        # to the existing clock failures merely because the total can close.
        raw=raw.replace(b'attempts=3 accepted=2',b'attempts=4 accepted=2').replace(b'other=1',b'other=2')
        q=self.check(raw);self.assertFalse(q['checks']['clock_partition']);self.assertFalse(q['observation_pass'])

    def test_explicit_parents_and_cli_never_write_input_or_access_hardware(self):
        import contextlib,io,json,sys,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from rx_custody_evidence import periodic_pipeline,main
        local,peer=pipeline_fixture()
        for value in (None,True,0,2**32):
            with self.assertRaises(ValueError):periodic_pipeline(local,peer,parent=value,peer_parent=11)
        with tempfile.TemporaryDirectory() as directory:
            a=Path(directory)/'local.bin';b=Path(directory)/'peer.bin';a.write_bytes(local);b.write_bytes(peer)
            with patch.object(sys,'argv',['audit',str(a),str(b),'--parent','7','--peer-parent','11']),contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(),0)
            self.assertTrue(json.loads(out.getvalue())['observation_pass'])
            self.assertEqual((a.read_bytes(),b.read_bytes()),(local,peer))


if __name__=='__main__':unittest.main()
