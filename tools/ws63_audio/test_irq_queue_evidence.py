"""Bounded IRQ-head observation contracts; no MCU/dispatch/CPU or RF proof."""
import contextlib,copy,io,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from irq_queue_evidence import observation,policy,memset28_path,registration_slot,runtime_dispatch

def build():return {k:1 for k in ('pcm_irq_queue_version','pcm_normal_stop_version','pcm_body_psk4m_version','pcm_tx_reject_cost_version','pcm_tx_irq_cost_version','pcm_tx_native_frontier_version')}
def fixture(kind=0,ready=True,type_=7,after=0):
    audit=dict(version=1,handler=0x14d400,dispatch=[0x132000+i*4 for i in range(25)])
    common=dict(version=1,slot=0,parent=1,generation=2,ticket=301,irq=0)
    c=dict(common,result=0,valid=1,begin_us=100,end_us=700,total_us=500)
    m=dict(common,calls=1,completed=1,nested=0,depth=1,errors=0,overflow=0,number=47,handler=audit['handler'],begin_us=150,end_us=650)
    word=(0x80000000 if ready else 0)|(type_<<25)|0x170001
    cb=audit['dispatch'][type_] if ready and type_<25 else 0
    q=dict(common,kind=kind,result=0,number=47,handler=audit['handler'],begin_us=150,end_us=650,state=1,
        head=0x49010100,offset=256,em_bytes=32768,capacity=4,index_before=3,index_after=after,
        word0_before=word,word1_before=123,word0_after=word&0x7fffffff,word1_after=123,
        callback_before=cb,callback_after=cb,clocks=0,scope='outer-hook-head-not-dispatch-count')
    return audit,c,m,q
def line(tag,values):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\n').encode()
def raw(c,m,q,kind=0):
    prefix='SERVICE_ACCEPT' if not kind else 'SERVICE_REJECT'
    return line(prefix+'_IRQ',c)+line(prefix+'_IRQ_MAX',m)+line('SERVICE_IRQ_QUEUE',q)

class IRQQueue(unittest.TestCase):
    def test_iob_span_joins_actual_outer_irq_and_preserves_missing_or_multi(self):
        audit,c,m,q=fixture(ready=False)
        audit['iob_span']={'version':1}
        chosen=dict(build(),pcm_irq_iob_span_version=1)
        span={k:q[k] for k in ('version','kind','slot','parent','generation','ticket','irq')}
        span.update(calls=1,handle=1,event=360,begin_us=200,delegate_us=300,end_us=550,result=0)
        original=raw(c,m,q)
        def read(**change):
            return observation(original+line('SERVICE_IRQ_IOB_SPAN',dict(span,**change)),chosen,audit)
        result=read()
        self.assertTrue(result['observation_pass'],result)
        self.assertEqual(result['records'][0]['classification'],'NO_READY_HEAD_AT_ENTRY')
        self.assertEqual(result['records'][0]['iob_start']['wall_us'],dict(pre_delegate_us=100,
            delegate_and_post_us=250,wrapper_us=350))
        self.assertEqual(read(calls=2)['records'][0]['iob_start']['status'],'MULTIPLE')
        self.assertEqual(read(delegate_us=0,end_us=0)['records'][0]['iob_start']['status'],'PARTIAL')
        self.assertEqual(read(calls=0,handle=0,event=0,begin_us=0,delegate_us=0,end_us=0)
            ['records'][0]['iob_start']['status'],'NOT_OBSERVED')
        for bad in (dict(ticket=302),dict(parent=2),dict(delegate_us=149),dict(end_us=651),dict(calls=0),
                    dict(delegate_us=0),dict(event=65536)):
            self.assertFalse(read(**bad)['observation_pass'])
        self.assertFalse(observation(original,chosen,audit)['observation_pass'])
        self.assertFalse(observation(original+line('SERVICE_IRQ_IOB_SPAN',span)*2,chosen,audit)['observation_pass'])
        self.assertFalse(observation(original+line('SERVICE_IRQ_IOB_SPAN',span),build(),audit)['observation_pass'])

    def test_relocated_registration_requires_the_actual_bss_and_stub(self):
        for base in (0x183920,0x183928):
            symbols=f'{base:08x} 00000014 B isr_reg_list\n'
            ops=[('push','{ra},-16'),('l.li',f'a5,{base:#x}'),('lw','a5,4(a5)'),
                 ('jalr','a5'),('li','a0,0'),('popret','{ra},16')]
            stub=[(0x14d400+i*2,*row) for i,row in enumerate(ops)]
            self.assertEqual(registration_slot(stub,symbols),base+4)
            with self.assertRaises(ValueError):registration_slot(stub,symbols.replace('00000014','00000010'))
            with self.assertRaises(ValueError):registration_slot(stub,symbols.replace(' B ',' D '))
            with self.assertRaises(ValueError):registration_slot(stub,symbols.replace(f'{base:08x}','00183930'))
            bad=stub[:2]+[(stub[2][0],'lw','a5,8(a5)')]+stub[3:]
            with self.assertRaises(ValueError):registration_slot(bad,symbols)

    def test_runtime_table_is_not_ELF_padding_or_hardware_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'symbols.txt').write_text('00139274 T evt_prog_start_isr\n')
            data=(0x139274).to_bytes(4,'little')+bytes(96);v=runtime_dispatch(p,data)
            self.assertEqual(v['entries'][0]['aliases'],['evt_prog_start_isr']);self.assertFalse(v['hardware_provenance'])
            with patch('irq_queue_evidence._executable_entries',return_value={0x14e988}):
                for bad in (data[:-1],bytes(100),(0x139275).to_bytes(4,'little')+bytes(96),(0x49010000).to_bytes(4,'little')+bytes(96)):
                    with self.assertRaises(ValueError):runtime_dispatch(p,bad)
    def test_real_TCM_function_entry_allowed_but_heap_or_midfunction_is_not(self):
        with tempfile.TemporaryDirectory() as d,patch('irq_queue_evidence._executable_entries',return_value={0x14e988}):
            p=Path(d);(p/'symbols.txt').write_text('0014e988 0000000c T evt_prog_finish_eeq_isr_ram\n')
            q=runtime_dispatch(p,(0x14e988).to_bytes(4,'little')+bytes(96));self.assertTrue(q['entries'][0]['ELF_executable_entry'])
            for value in (0xa70000,0x14e98a,0x14e989,0x230002):
                with self.assertRaises(ValueError):runtime_dispatch(p,value.to_bytes(4,'little')+bytes(96))
    def test_real_UART_needs_runtime_table_not_just_linked_extent(self):
        a,c,m,q=fixture();a.pop('dispatch')
        self.assertFalse(observation(raw(c,m,q),build(),a)['observation_pass'])
    def test_specific_libc28B_path_has_no_fabricated_FUNC_boundary(self):
        b=0xa0e8a8;code=[(b,'mv','t0,a0'),(b+2,'beqz',f'a2,{b+0x70:x} <memset+0x70>'),(b+4,'li','a3,32'),
            (b+8,'bltu',f'a2,a3,{b+0x62:x} <memset+0x62>'),(b+0x62,'add','a6,t0,a2'),(b+0x66,'sb','a1,0(t0)'),
            (b+0x6a,'addi','t0,t0,1'),(b+0x6c,'bltu',f't0,a6,{b+0x66:x} <memset+0x66>'),(b+0x70,'ret','')]
        self.assertEqual(memset28_path(code,b)['external_calls'],0)
        for i in range(len(code)):
            bad=copy.deepcopy(code);bad[i]=(bad[i][0],'nop','')
            with self.subTest(i=i),self.assertRaises(ValueError):memset28_path(bad,b)
    def test_both_prefixes_join_exact_maximum_not_nearby_ticket(self):
        for kind in (0,1):
            a,c,m,q=fixture(kind);v=observation(raw(c,m,q,kind),build(),a)
            self.assertTrue(v['observation_pass'],v);r=v['records'][0]
            self.assertEqual(r['native_type'],7);self.assertEqual(r['index_advance_modulo'],1)
            self.assertFalse(r['sole_dispatch_proven']);self.assertFalse(r['full_ring_wrap_excluded']);self.assertFalse(v['full_acceptance'])
    def test_unready_zero_modulo_and_changed_head_preserve_ambiguity(self):
        for ready,after,changed,category in ((False,0,False,'NO_READY_HEAD_AT_ENTRY'),(True,3,False,'HEAD_OR_INDEX_AMBIGUOUS'),(True,0,True,'HEAD_OR_INDEX_AMBIGUOUS')):
            a,c,m,q=fixture(ready=ready,after=after)
            if changed:q['word1_after']+=1
            v=observation(raw(c,m,q),build(),a);self.assertTrue(v['observation_pass'],v)
            self.assertEqual(v['records'][0]['classification'],category)
    def test_unguarded_or_stale_metadata_is_not_complete_evidence(self):
        for key,value in (('ticket',302),('generation',3),('parent',2),('kind',1),('version',2),('irq',1),('state',2),('head',0x49010102),('offset',255),('em_bytes',65537),('capacity',0),('index_before',4),('index_after',4),('callback_after',0),('callback_before',0),('clocks',1),('scope','unknown'),('begin_us',151)):
            a,c,m,q=fixture();q[key]=value
            with self.subTest(key=key):self.assertFalse(observation(raw(c,m,q),build(),a)['observation_pass'])
    def test_missing_duplicate_and_truncated_fail_without_protocol_result(self):
        a,c,m,q=fixture();data=raw(c,m,q)
        for bad in (b'',data+data,data.replace(b'head=',b'head=1 head='),data[:-2]):
            self.assertFalse(observation(bad,build(),a)['observation_pass'])
    def test_original_invalid_interval_cannot_supply_queue_proof(self):
        for field,value in (('version',2),('calls',0),('completed',0),('errors',1),('overflow',1),('depth',0),('begin_us',800),('end_us',800)):
            a,c,m,q=fixture();m[field]=value
            if field in q:q[field]=value
            with self.subTest(field=field):self.assertFalse(observation(raw(c,m,q),build(),a)['observation_pass'])
    def test_other_maximum_has_no_borrowed_head(self):
        a,c,m,q=fixture();m.update(number=3,handler=0x133000);q.update(number=3,handler=0x133000,state=0)
        from irq_queue_evidence import QUEUE
        for key in QUEUE:q[key]=0
        v=observation(raw(c,m,q),build(),a);self.assertTrue(v['observation_pass'],v);self.assertFalse(v['records'][0]['measured'])
        q['word0_before']=1;self.assertFalse(observation(raw(c,m,q),build(),a)['observation_pass'])
    def test_policy_and_disabled_output_are_explicit(self):
        self.assertEqual(policy(build()),1);self.assertEqual(policy({}),0)
        for k in build():
            for value in (True,2,'1',None):
                with self.subTest(k=k,value=value),self.assertRaises(ValueError):policy(dict(build(),**{k:value}))
        a,c,m,q=fixture();self.assertTrue(observation(b'',{},a)['observation_pass']);self.assertFalse(observation(raw(c,m,q),{},a)['observation_pass'])
    def test_irq_entry_bracket_is_same_ticket_and_outer_irq(self):
        manifest=dict(build(),pcm_irq_entry_clock_version=1,native_event_source_version=1,native_period_irq_clock_version=1)
        a,c,m,q=fixture(kind=1,ready=False);a['entry_clock']={'version':1}
        stamp=dict(version=1,kind=1,slot=0,parent=1,generation=2,ticket=301,
            sequence=19,before_us=160,after_us=560,irq=0)
        def report(s):return observation(raw(c,m,q,1)+line('SERVICE_IRQ_ENTRY_CLOCK',s),manifest,a)
        r=report(stamp);self.assertTrue(r['observation_pass'],r)
        result=r['records'][0]['entry_clock']
        self.assertEqual(result['wall_us'],dict(before_native_call_us=10,native_call_bracket_us=400,after_native_call_us=90))
        self.assertFalse(result['unique_inner_dispatch_proven'])
        for k,v in (('version',2),('generation',3),('ticket',302),('irq',1),('before_us',150),
                    ('before_us',561),('after_us',651),('sequence',0),('sequence',2**32)):
            with self.subTest(k=k,v=v):self.assertFalse(report(dict(stamp,**{k:v}))['observation_pass'])
        self.assertIsNone(report(dict(stamp,sequence=0,before_us=0,after_us=0))['records'][0]['entry_clock']['wall_us'])
        m.update(nested=1,depth=2)
        self.assertIsNone(report(stamp)['records'][0]['entry_clock']['wall_us'])
        data=raw(c,m,q,1)+line('SERVICE_IRQ_ENTRY_CLOCK',stamp)
        self.assertFalse(observation(data,build(),a)['observation_pass'])
        self.assertFalse(observation(data+line('SERVICE_IRQ_ENTRY_CLOCK',stamp),manifest,a)['observation_pass'])
        self.assertFalse(observation(raw(c,m,q,1),manifest,a)['observation_pass'])
        a.pop('entry_clock')
        self.assertFalse(observation(data,manifest,a)['observation_pass'])
    def test_bad_CLI_scope_does_not_create_build_or_device_output(self):
        import build_audio
        with tempfile.TemporaryDirectory() as d,contextlib.redirect_stderr(io.StringIO()),patch('sys.argv',['build_audio.py','invalid','--artifact-root',d,'--pcm-irq-queue']):
            with self.assertRaises(SystemExit):build_audio.main()
            self.assertFalse(any(Path(d).iterdir()))

if __name__=='__main__':unittest.main()
