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


if __name__=='__main__':unittest.main()
