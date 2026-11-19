"""Accepted TX prefix ownership and clock joins; no hardware verdict."""
import copy
import unittest
from service_timing_evidence import tx_accept_prefix_observation
from test_body_restart_evidence import restart_build
from pcm_profile import periodic_body_profile,periodic_body_capture_profile


def fixture():
    rows=[]
    def row(tag,**fields):rows.append(('[AUDIOPCM] '+tag+' '+' '.join(k+'='+str(v) for k,v in fields.items())+'\n').encode())
    row('SERVICE_ACCEPT_FRONTIER_SCOPE',version=1,parent=7,generation=19,accepted=9,samples=4,omitted=5,capacity=4,scope='task-wall-not-CPU-or-RF',irq=0)
    for i in range(4):
        d=i*10000
        row('SERVICE_ACCEPT_FRONTIER',version=1,slot=i,parent=7,generation=19,ticket=10+i,selected_us=d+1300,finished_us=d+1580,read=0,irq=0)
        row('SERVICE_ACCEPT_NATIVE',version=1,slot=i,generation=7,source_generation=19,ticket=10+i,handle=1,serial=20+i,valid=1,flags=15,result=0,enter_us=d+1400,locked_us=d+1401,eligible_us=d+1480,copied_us=d+1520,published_us=d+1540,unlock_us=d+1550,irq=0)
        row('SERVICE_SDU_RECEIPT',version=1,kind=0,slot=i,parent=7,stream=19,ticket=10+i,before_us=d+1100,after_us=d+1101,observed_us=d+1200,assigned=1,target=90+i,opening_us=d+1000,cutoff_us=d+2000,result=0,irq=0)
        row('SERVICE_T_CAPTURE',slot=i,kind=0,generation=7,source_generation=19,ticket=10+i,current=89+i,counter=90+i,observed_us=d+1200,before_us=d+1150,after_us=d+1160,local=10,remote=10,fine=0,irq=0)
        row('TX_ACCEPT',slot=i,generation=7,source_generation=19,ticket=10+i,valid=1,copy_begin_us=d+1480,before_us=d+1520,after_us=d+1540,deadline_us=d+9000,bytes=323,irq=0)
    return b''.join(rows)


def irq_fixture():
    raw=fixture();extra=[]
    for i in range(4):
        d=i*10000
        def row(tag,**q):extra.append(('[AUDIOPCM] '+tag+' '+' '.join(k+'='+str(v) for k,v in q.items())+'\n').encode())
        row('SERVICE_ACCEPT_IRQ',version=1,slot=i,parent=7,generation=19,ticket=10+i,result=0,valid=1,begin_us=d+1120,end_us=d+1580,total_us=60,irq=0)
        row('SERVICE_ACCEPT_IRQ_MAX',version=1,slot=i,parent=7,generation=19,ticket=10+i,calls=1,completed=1,nested=0,depth=1,errors=0,overflow=0,number=42,handler=0x271000,begin_us=d+1320,end_us=d+1380,irq=0)
        row('SERVICE_ACCEPT_TASK',version=1,slot=i,parent=7,generation=19,ticket=10+i,switches=0,away_us=0,number=0,begin_us=0,end_us=0,irq=0)
    return raw+b''.join(extra)


class AcceptedTxPrefix(unittest.TestCase):
    def test_actual_same_ticket_join_and_wall_partition(self):
        q=tx_accept_prefix_observation(fixture(),7,19,1)
        self.assertTrue(q['observation_pass'],q)
        w=q['records'][0]['wall_us']
        self.assertEqual(w,dict(receipt_to_clock=49,clock_bracket=10,clock_return=40,selection=100,
            selected_to_native=100,entry_to_lock=1,native_guard=79,copy=40,publication=20,native_finish=10,publisher_return=30))
        self.assertEqual(sum(w.values()),479);self.assertTrue(q['prefix_only']);self.assertFalse(q['full_acceptance'])

    def test_missing_mixed_stale_corrupt_or_backward_records_are_not_evidence(self):
        raw=fixture()
        bad=[raw.replace(b'ticket=10 ',b'ticket=99 ',1),raw.replace(b'read=0 ',b'read=-3 ',1),
            raw.replace(b'copied_us=1520',b'copied_us=1500',1),raw.replace(b'selected_us=1300',b'selected_us=1700',1),
            raw.replace(b'flags=15',b'flags=7',1),raw.replace(b'source_generation=19',b'source_generation=18',1),
            raw.replace(b'samples=4',b'samples=3',1),raw.replace(b'omitted=5',b'omitted=4',1),
            raw+raw.splitlines(keepends=True)[1],b''.join(x for x in raw.splitlines(keepends=True) if not x.startswith(b'[AUDIOPCM] TX_ACCEPT ')),
            raw.replace(b'irq=0',b'irq=1',1)]
        for data in bad:
            with self.subTest(data=data[:160]):self.assertFalse(tx_accept_prefix_observation(data,7,19,1)['observation_pass'])
        self.assertFalse(tx_accept_prefix_observation(raw,8,19,1)['observation_pass'])
        self.assertFalse(tx_accept_prefix_observation(raw,7,20,1)['observation_pass'])

    def test_explicit_revision_legacy_absence_and_pairing(self):
        self.assertTrue(tx_accept_prefix_observation(b'',7,19,0)['observation_pass'])
        self.assertFalse(tx_accept_prefix_observation(fixture(),7,19,0)['observation_pass'])
        self.assertFalse(tx_accept_prefix_observation(b'',7,19,1)['observation_pass'])
        a=dict(restart_build(1),pcm_tx_accept_frontier_version=1);b=dict(restart_build(2),pcm_tx_accept_frontier_version=1)
        self.assertEqual(periodic_body_profile(a)['accept_frontier_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for value in (True,'1',2):
            with self.subTest(value=value),self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_tx_accept_frontier_version=value))
        with self.assertRaises(ValueError):periodic_body_profile(dict(a,pcm_tx_native_frontier_version=0))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':restart_build(2)})
        with self.assertRaises(ValueError):tx_accept_prefix_observation(fixture(),7,19,True)


class AcceptedIrqPrefix(unittest.TestCase):
    def observe(self,raw):
        from service_timing_evidence import tx_irq_cost_observation
        return tx_irq_cost_observation(raw,7,19,1,tx_accept_prefix_observation(raw,7,19,1))

    def test_nested_union_input_and_maximum_interval_are_not_CPU_time(self):
        q=self.observe(irq_fixture());self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['records'][0]['maximum_outer_overlap_us']['selected_to_native'],60)
        self.assertEqual(q['records'][0]['unattributed_wall_us'],400)
        self.assertFalse(q['CPU_bound']);self.assertFalse(q['full_acceptance'])

    def test_bad_identity_coverage_nesting_or_critical_section_overlap_fails(self):
        raw=irq_fixture()
        bad=[raw.replace(b'calls=1 completed=1',b'calls=2 completed=1',1),raw.replace(b'overflow=0',b'overflow=1',1),
            raw.replace(b'total_us=60',b'total_us=6000',1),raw.replace(b'depth=1',b'depth=5',1),
            raw.replace(b'number=42',b'number=-1',1),raw.replace(b'begin_us=1320',b'begin_us=1480',1),
            raw.replace(b'end_us=1380',b'end_us=1520',1),raw.replace(b'result=0 valid=1',b'result=-3 valid=0',1),
            raw+raw.splitlines(keepends=True)[-1],b''.join(l for l in raw.splitlines(keepends=True) if not l.startswith(b'[AUDIOPCM] SERVICE_ACCEPT_IRQ_MAX '))]
        for data in bad:
            with self.subTest(data=data[-400:]):self.assertFalse(self.observe(data)['observation_pass'])
        from service_timing_evidence import tx_irq_cost_observation
        self.assertFalse(tx_irq_cost_observation(raw,7,19,0,{})['observation_pass'])

    def test_mode_is_paired_and_stays_in_exact_retained_owner(self):
        a=dict(restart_build(1),pcm_tx_accept_frontier_version=1,pcm_tx_irq_cost_version=1)
        b=dict(restart_build(2),pcm_tx_accept_frontier_version=1,pcm_tx_irq_cost_version=1)
        self.assertEqual(periodic_body_profile(a)['irq_cost_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_tx_irq_cost_version',True),('pcm_tx_irq_cost_version','1'),('pcm_tx_irq_cost_version',2),
            ('pcm_tx_accept_frontier_version',0),('pcm_source_priority_version',0),('pcm_body_restart_version',0)):
            with self.subTest(k=k,v=v),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_tx_irq_cost_version=0)})

    def test_task_residence_is_separate_and_can_overlap_IRQ_time(self):
        raw=irq_fixture().replace(b'switches=0 away_us=0 number=0 begin_us=0 end_us=0',
            b'switches=2 away_us=50 number=33 begin_us=1325 end_us=1375',1)
        q=self.observe(raw);self.assertTrue(q['observation_pass'],q)
        self.assertEqual(q['records'][0]['task']['away_us'],50)
        self.assertEqual(q['records'][0]['unattributed_wall_us'],400) # do not subtract overlapping task time twice
        for old,new in ((b'number=33',b'number=999'),(b'away_us=50',b'away_us=900'),
                        (b'begin_us=1325',b'begin_us=1475'),(b'end_us=1375',b'end_us=1525')):
            with self.subTest(old=old):self.assertFalse(self.observe(raw.replace(old,new,1))['observation_pass'])

    def test_current_kernel_provider_requires_weak_empty_machine_functions(self):
        from kernel_context_evidence import irq_provider_empty
        names=('OsIntConsumeTimeEnter','OsIntConsumeTimeExit')
        sym='\n'.join('1: 00000000 12 FUNC WEAK DEFAULT 4 '+n for n in names)
        instructions='0: 1141 addi sp,sp,-16\n2: c622 sw s0,12(sp)\n4: 0800 addi s0,sp,16\n6: 4432 lw s0,12(sp)\n8: 0141 addi sp,sp,16\na: 8082 ret\n'
        asm='\n'.join('00000000 <'+n+'>:\n'+instructions for n in names)
        self.assertEqual(set(irq_provider_empty(sym,asm)),set(names))
        for sy,a in ((sym.replace('WEAK','GLOBAL',1),asm),(sym,asm.replace('ret','jal ra,20 <other>',1)),
                     (sym,asm.replace('sw s0,12(sp)','sw a0,0(a1)',1))):
            with self.assertRaises(ValueError):irq_provider_empty(sy,a)
