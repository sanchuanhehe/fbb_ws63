"""Synthetic selected UART only. No artifact lookup or deployment dependency."""
import unittest
from copy import deepcopy
import rx_cross


def fixture(total=1,kept=None,*,history=0,result=0,saved=False,stage=9,held=False,later=False):
    if kept is None:
        kept=min(total,6)
    a=b'[AUDIOPCM] '
    def line(tag,fields):
        return a+tag.encode()+b' version=1 '+fields.encode()+b' irq=0\r\n'
    streams=[];bars=[];phases=[];chain=[];wake=dict(rows=[],entry_irq=dict(rows=[]));raw=b''
    for i in range(2):
        n=int(not i or later)
        u=i*10000
        who=dict(parent=2,slot=i,stream=i+1,epoch=i+1)
        identity=' '.join(f'{k}={v}' for k,v in who.items())
        token=22+10*i
        cross=dict(notify_token=token,notify_post=token-1,take_token=token+1,take_post=token)
        streams.append(dict(who,n=1,active=[0,n],bins=[1-n,0,0,n,0,0],push_late=n,max_us=n*1200,
                            peak=[54,2,token-1,token],admission_omitted=n,notices=[]))
        bins=[0]*6
        bins[rx_cross.marker_bin(stage)]=n
        phases.append(dict(who,routes=[{},dict(cross=1,late=bins)],all=[0,0,n] if held else [n,0,0]))
        bars.append(dict(who,late=[n,0,0,0,0,0],edge_late=[0,n,0],rest=0,early=0 if held else n,past=0))
        raw+=line('RX_FIRST_BARRIER',identity)
        raw+=line('RX_CROSS_SELECT',f'{identity} n={n} max_us={n*1200} result={result if n else 0}')
        if n:
            target='complete=0 projected=0 target=0' if held else f'complete={u+2240} projected={u+2300} target={u+1900}'
            raw+=line('RX_CROSS_TIME',f'slot={i} group={54+i} queued={u+1000} check={u+1200} edge=1 reason=1 '
                      f'take={u+2200} parsed={u+2220} {target} decision={u+2350}')
            raw+=line('RX_CROSS_ID',f'slot={i} stage={stage} '+' '.join(f'{k}={v}' for k,v in cross.items()))
            if not result:
                mark=70+100*i
                raw+=line('RX_CROSS_PRIOR',f'slot={i} entered={u+300} exit={u+1500} before={u+990} age=200 '
                          f'reserve={u+1600} next_enter={u+1800} at={u+800} mark={mark} '
                          f'total={total} used={kept} overflow={int(total>kept)} history_overflow={history}')
                raw+=line('RX_PRIOR_TICKET',f'slot={i} post={token-1} parent=0 stream=0 index=0 ticket=0 matches=0')
                for j in range(kept):
                    raw+=line('RX_CROSS_NEXT',f'slot={i} i={j} at={u+1100+20*j} mark={mark+1+j} stage=13')
            if saved:
                w=dict(parent=2,generation=i+1,epoch=i+1,ordinal=0,slot=i,group=54+i)
                notice=dict(w,notify_stage=stage,notify_age_us=200,route_class='cross',wait_us=1200,raw=streams[-1]['peak'])
                streams[-1].update(notices=[notice],admission_omitted=0)
                ctx=dict(post=token,previous_post=token-1,previous_exit_us=u+1500,host_enter_us=u+1800)
                r=dict(w,native_base=54+i,enqueue_before_us=u+990,enqueue_after_us=u+1000,dequeued_us=u+2200,
                       preproject_us=u+2220,projected_us=u+2300)
                chain.append(dict(record=r,host_post_context=ctx,target_us=u+1900,decision_us=u+2350))
                wake['rows'].append(dict(receipt=dict(w,**cross,reserve_us=u+1600)))
                wake['entry_irq']['rows'].append(dict(record=dict(w,at_us=u+300)))
        raw+=line('RX_FIFO_PHASE',identity)
    report=dict(parent=2,streams=streams,limits_us=[250,500,1000,2000,3000],
                old_turn=dict(rx=bars),fifo_phase=dict(streams=phases))
    return raw,report,chain,wake


def parse(f):
    data,r,c,w=f
    return rx_cross.audit(data,r,2,c,wake=w)['streams']


class Cross(unittest.TestCase):
    def test_previous_publisher_needs_ticket_and_result(self):
        data,r,c,w=fixture()
        tag=b'parent=0 stream=0 index=0 ticket=0 matches=0 irq=0\r\n'
        first=b'parent=2 stream=1 index=2 ticket=4 matches=1 irq=0\r\n'
        second=(b'[AUDIOPCM] RX_PRIOR_SUBMIT version=1 slot=0 ticket=4 edge=2 intended=55 '
                b'assigned=1 target=55 cutoff=1699 selected=1200 stage=3 result=0 irq=0\r\n')
        sample=data.replace(tag,first+second)
        def audit(x):
            return parse((x,r,c,w))[0]['prior']['tx']
        self.assertEqual(audit(data)['evidence'],'no_ticket_mark')
        self.assertEqual(audit(sample)['evidence'],'matched')
        self.assertEqual(audit(sample.replace(b'stream=1 index',b'stream=2 index'))['evidence'],'other_stream')
        self.assertEqual(audit(sample.replace(b'stage=3 result=0',b'stage=2 result=-8'))['submit']['result'],-8)
        for old,new in ((b'edge=2',b'edge=0'),(b'selected=1200',b'selected=1510'),
                        (b'intended=55',b'intended=54'),(b'cutoff=1699',b'cutoff=1199'),
                        (b'stage=3 result',b'stage=1 result'),(b'ticket=4 edge',b'ticket=5 edge'),
                        (b'matches=1',b'matches=2'),(second,b'')):
            with self.assertRaises(ValueError):
                audit(sample.replace(old,new))

    def test_complete_exit_and_empty(self):
        f=fixture(total=0)
        original=deepcopy(f)
        a,z=parse(f)
        self.assertEqual(f,original)
        self.assertEqual((a['status'],z['status']),('complete','no_cross_late'))
        self.assertEqual(a['parts']['intervals'],[dict(stage=9,mark=70,begin_us=1000,end_us=1500)])
        self.assertEqual(a['parts']['unassigned_tail_us'],0)
        self.assertIsNone(z['parts'])

    def test_after_verified_ingress(self):
        import ingress
        d,r,c,w=fixture(saved=True,later=True)
        after=dict(checks=1,owner=0,bound=0,published=0,expired=0,other=0)
        r.update(lifetime=dict(records=[dict(held=1,play=0,ready=0)]*6),
                 sink_split=dict(streams=[dict(rx_due=[0]*3,no_hint=[0]*3)]*2))
        for i in (1,0):
            f=r["streams"][i]
            f.update(unknown=0,queued_or_write=0,push_accepted=0)
            name=f'parent=2 slot={i} stream={i+1}'.encode()
            d=b'[AUDIOPCM] UPDATE_TURN version=1 '+name+(
                b' waiting=0 eligible=0 due=0 bound=0 published=0 expired=0 other=0 irq=0\r\n')+d
            name+=f' epoch={i+1}'.encode()
            b=b'[AUDIOPCM] RX_FIRST_BARRIER version=1 '+name
            d=d.replace(b,b+b' n=1,0,0,0,0,0 late=1,0,0,0,0,0 edge=0,1,0 edge_late=0,1,0 '
                        b'early=1 past=0 rest=0 unknown=0 pending=0 span=0,0,0,0')
            a=b'[AUDIOPCM] RX_FIFO_PHASE version=1 '+name
            d=d.replace(a,a+b' cross=0 n=0,0,0,0,0,0 late=0,0,0,0,0,0 all=1,0,0 adjacent=0,0,0 irq=0\r\n'+
                        a+b' cross=1 n=0,0,1,0,0,0 late=0,0,1,0,0,0 all=1,0,0 adjacent=0,0,0')
        r['old_turn']=ingress.old_turn(d,r,[dict(after=after)]*2)
        r['fifo_phase']=ingress.fifo_phase(d,r,c)
        self.assertEqual([s['status'] for s in parse((d,r,c,w))],['complete']*2)

    def test_prefix_truncation(self):
        for n,k,h in ((7,6,0),(8,1,1),(35,6,1)):
            a,z=parse(fixture(n,k,history=h,later=True))
            self.assertEqual(a['status'],'truncated')
            self.assertEqual(len(a['parts']['intervals']),k)
            self.assertEqual(a['parts']['unassigned_tail_us'],400-20*(k-1))
            self.assertEqual(z['parts']['queued_to_exit_us'],500)
        self.assertEqual(parse(fixture(6))[0]['status'],'complete')

    def test_failed_lookup_and_no_fresh_target(self):
        for code in (-7,-11,-12,-13):
            a=parse(fixture(result=code,held=True))[0]
            self.assertEqual(a['status'],'unknown')
            self.assertEqual(a['time']['decision'],2350)
            self.assertIsNone(a['prior'])
            self.assertIsNone(a['parts'])
        self.assertEqual(parse(fixture(stage=0,result=-11))[0]['identity']['stage'],0)
        with self.assertRaises(ValueError):parse(fixture(stage=0))

    def test_r1_and_forged_prefix(self):
        f=fixture(saved=True,later=True)
        self.assertEqual([s['r1_slot'] for s in parse(f)],[0,1])
        for table,key in ((f[2][0]['record'],'enqueue_before_us'),(f[2][0],'decision_us'),
                          (f[2][0]['host_post_context'],'host_enter_us'),
                          (f[3]['rows'][0]['receipt'],'reserve_us'),(f[3]['entry_irq']['rows'][0]['record'],'at_us')):
            table[key]+=1
            with self.assertRaises(ValueError):parse(f)
            table[key]-=1

    def test_population_and_first_maximum(self):
        f=fixture()
        for obj,key,value in ((f[1]['streams'][0],'max_us',1400),
                              (f[1]['streams'][0],'peak',[54,2,27,28]),
                              (f[1]['streams'][0],'admission_omitted',0),
                              (f[1]['fifo_phase']['streams'][0],'all',[0,1,0]),
                              (f[1]['old_turn']['rx'][0],'early',0),
                              (f[1]['old_turn']['rx'][0],'edge_late',[0,0,1])):
            original=obj[key];obj[key]=value
            with self.assertRaises(ValueError):parse(f)
            obj[key]=original
        # The first retained wait wins equal-length ties, even when
        # a later sample could supply a more complete history.
        d,r,c,w=fixture(saved=True)
        r['streams'][0].update(n=2,active=[0,2],bins=[0,0,0,2,0,0],admission_omitted=1,push_late=2)
        r['fifo_phase']['streams'][0]['routes'][1]['late'][2]=2
        r['fifo_phase']['streams'][0]['all'][0]=2
        d=d.replace(b'n=1 max_us',b'n=2 max_us')
        self.assertEqual(parse((d,r,c,w))[0]['r1_slot'],0)
        with self.assertRaises(ValueError):parse((d.replace(b'group=54',b'group=60'),r,c,w))

    def test_barrier_after_entry_and_no_barrier(self):
        d,r,c,w=fixture()
        bar=r['old_turn']['rx'][0]
        bar.update(early=0,past=1)
        self.assertEqual(parse((d.replace(b'check=1200',b'check=1900'),r,c,w))[0]['barrier'],'held_due')
        bar.update(past=0,rest=1,late=[0]*6,edge_late=[0]*3)
        self.assertIsNone(parse((d.replace(b'check=1200 edge=1 reason=1',b'check=0 edge=0 reason=0'),r,c,w))[0]['barrier'])

    def test_late_copy_after_take_and_stage_version(self):
        d,r,c,w=fixture(stage=24)
        d=d.replace(b'target=1900',b'target=2240')
        r['fifo_phase']['streams'][0]['all']=[0,1,0]
        self.assertEqual(parse((d,r,c,w))[0]['late_observation'],'after_take')
        with self.assertRaises(ValueError):rx_cross.audit(d,r,1,c,wake=w)
        d=d.replace(b'age=200',b'age=0').replace(b'before=990',b'before=1000').replace(b'at=800',b'at=1000')
        self.assertEqual(parse((d,r,c,w))[0]['status'],'complete')
        with self.assertRaises(ValueError):
            parse((d.replace(b'at=1100 mark=71 stage=13',b'at=1000 mark=71 stage=24'),r,c,w))

    def test_reject_malformed(self):
        d,r,c,w=fixture()
        for old,new in ((b'parent=2 slot=0 stream=1',b'parent=2 slot=0 stream=0'),
            (b'RX_CROSS_ID version=1',b'RX_CROSS_ID version=2'),(b'max_us=1200',b'max_us=01200'),
            (b'n=1 max_us',b'n=2 max_us'),(b' max_us=0 result=0',b' max_us=0 result=-11'),
            (b'check=1200',b'check=1600'),(b'edge=1',b'edge=0'),(b'reason=1',b'reason=7'),
            (b'notify_token=22',b'notify_token=21'),(b'take_post=22',b'take_post=21'),
            (b'group=54',b'group=549755813888'),(b'queued=1000',b'queued=18446744073709551616'),
            (b'stage=9',b'stage=25'),(b'before=990',b'before=790'),(b'age=200',b'age=201'),
            (b'reserve=1600',b'reserve=1400'),(b'next_enter=1800',b'next_enter=2300'),
            (b'take=2200',b'take=2201'),(b'projected=2300',b'projected=0'),
            (b'complete=2240',b'complete=1900'),(b'target=1900',b'target=2260'),
            (b'next_enter=1800',b'next_enter=4294967296000'),(b'overflow=0',b'overflow=1'),
            (b'used=1',b'used=7'),(b'mark=71',b'mark=72'),(b'i=0',b'i=1'),
            (b'at=1100',b'at=999'),(b' result=0 irq=0',b' result=-8 irq=0'),
            (b'stage=13 irq=0',b'stage=13 irq=1')):
            with self.subTest(old=old,new=new),self.assertRaises(ValueError):
                # 'parent' occurs in the barrier too. Use all occurrences in this test.
                parse((d.replace(old,new),r,c,w))
        for raw in (d+b'RX_CROSS_NEXT',d+d,d.replace(b'RX_CROSS_ID',b'RX_CROSS_NEXT'),d[:d.index(b'RX_CROSS_NEXT')]):
            with self.assertRaises(ValueError):parse((raw,r,c,w))
        for f in (fixture(4,1),fixture(1,1,history=1),fixture(3,0,history=1),fixture(32)):
            with self.assertRaises(ValueError):parse(f)


if __name__=='__main__':
    unittest.main()
