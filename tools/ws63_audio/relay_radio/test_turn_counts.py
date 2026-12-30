"""Only archived WINDOW boards. TX_TURN is synthetic and never inserted in the original UART."""
from pathlib import Path
import sys,unittest,json
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import turn_counts as x
A,B=x.SERIAL
SEALS={A:('f24c2f8e54146fcd2e4ef02ec4fe4ef49e4f095e5b261b730b517127f85954a2',
          '29e3a9e9d3dc2cd2de040ba64360d75fc201e0a30d1dd3ca7fbc718eac682014'),
       B:('c60abc39ac3c162304ea460292ad08c4548d7c208a25ed888476db2d6d6fac6a',
          'e784aaa44250c196797639a96171e2498149238d607b28290735092f30dd20a4')}

def fixture(g):
    suffix=g[-3:]+'-20261229'
    cu,bu=SEALS[g]
    read=x.sealed(x.pair.A/f'control-relay-window-g{suffix}-r1',cu)
    board=x.sealed(x.pair.A/f'relay-window-g{suffix}',bu)
    uart={s:read(s+'.uart.bin') for s in x.SERIAL}
    return json.loads(read('campaign.json')),json.loads(read('control-result.json')),uart,board


def packet(**kwargs):
    t=dict(parent=7,considered=51,before=2,after=2,matched=3,expired=1,other=0,different=1,pending=0)
    t.update(kwargs)
    return (b'[AUDIOPCM] TX_LEDGER ...\r\n'+x.MARK+b'version=1 '+
            b' '.join(k.encode()+b'='+str(v).encode() for k,v in t.items())+
            b' irq=0\r\n[AUDIOPCM] QUEUE_SLACK ...\r\n')


def detailed(change=None,**parent):
    # C order, independent of the decoder. Edge 1 in START 0 expires after binding.
    records=[]
    for n in range(4):
        group=n//2
        r=dict(parent=7,slot=group,stream=5+group,edge=n%2+1,checks=24,owner=1,
               control=1,priority=1,dirty_control=1,dirty_rx=1,empty=1,held=1,sink=1,fifo=1,
               early=11,late=1,credit=1,race=1,bound=1,published=int(n!=0),expired=int(n==0),other=0,overflow=0)
        r.update((change or {}).get(n,{}))
        records.append(b'[AUDIOPCM] TURN_EDGE version=1 '+b' '.join(
            k.encode()+b'='+str(v).encode() for k,v in r.items())+b' irq=0\r\n')
    return packet(**parent).replace(x.MARK,b''.join(records)+x.MARK)


class Tests(unittest.TestCase):
    w=[dict(index=i,tx_generation=5+i,accepted=i+1,tx_expired=1-i,tx_other=0,stale=0,
            cancel_before_transport=0,select=1-i,generated=2) for i in (0,1)]

    def test_preparation_local_bounds(self):
        starts=[dict(parent=4,session=8,cycle=i,generation=i+5,period_us=10000,
                     decision=0,arm_result=0,query_result=0,origin_us=8500+30000*i) for i in (0,1)]
        native=[dict(parent=4,index=i,generation=i+5,source_valid=1,result=0,
                     source_after_us=10000+30000*i,source_counter=300+i*3) for i in (0,1)]
        alignment=dict(observation_pass=True,rows=dict(SOURCE_ALIGNMENT=starts+[dict(starts[1],cycle=0xffffffff)]))
        w=[dict(generation=4,source_generation=6,slot=i,ticket=i+10,targeted=1,valid=1,
                target=303+i,wire=303+i,after_us=40010+10000*i,through_us=40500+10000*i) for i in range(4)]
        tx=dict(observation_pass=True,records=[dict(slot=i,ticket=i+10,before_us=40400+10000*i,
                after_us=40500+10000*i) for i in range(4)],samples=[dict(ticket=i+10,
                generated_to_native_acceptance_window_us=[500,600]) for i in range(4)])
        t=dict(checks=dict(actual_initial_origin=True,absolute_source_schedule=True,
                           target_bound_publication=True,T_preparation_grid=True),
               records=dict(TX_COLLECT=w),source_phase_budget=dict(observation_pass=True))
        b=dict(role=1,timing=t,formal=dict(native=dict(records=dict(CYCLE_NATIVE=native))))
        with patch.object(x,'source_alignment_observation',return_value=alignment), \
             patch.object(x,'acceptance_observation',return_value=tx):
            r=x.preparation(b'',b)
            self.assertFalse(r['full_acceptance'])
            self.assertEqual([s['initial_delta_us'] for s in r['starts']],[-1500,-1500])
            self.assertEqual(r['second_start'][0],dict(ticket=10,target=303,generated_delta_us=-110,
                             publication_delta_us=[390,490],minimum_slack_us=0))
            for row,key,v in ((w[0],'ticket',22),(w[0],'after_us',40400),(w[0],'through_us',40499),
                              (native[0],'generation',6),(t['checks'],'T_preparation_grid',False),
                              (alignment['rows']['SOURCE_ALIGNMENT'][2],'origin_us',10000)):
                with patch.dict(row,{key:v}), self.assertRaises(ValueError):
                    x.preparation(b'',b)

    def test_marginals(self):
        p,q=x.turn(packet(),7,self.w)['by_START']
        self.assertEqual(p['bounds']['matched'],(1,1))
        self.assertEqual(q['bounds']['matched'],(2,2))
        self.assertEqual(p['bounds']['different'],(1,1))
        self.assertEqual(q['bounds']['before'],(0,2))
        self.assertEqual(q['bounds']['considered'],(2,49))
        self.assertIsNone(x.turn(packet(matched=2,pending=405),7,self.w)['by_START'])
        self.assertEqual(x.turn(packet(matched=2,other=1),7,self.w)['parent_totals']['other'],1)

    def test_negative(self):
        for raw in (b'',packet()*2,packet(parent=8),packet(considered=3),packet(considered=2**32-1),
                    packet(matched='03'),packet(different=2),packet(matched=4,expired=0,different=0),
                    packet(matched=2,expired=2),packet(matched=1),packet().replace(b'irq=0',b'irq=1')):
            with self.assertRaises(ValueError):x.turn(raw,7,self.w)
        with self.assertRaises(ValueError):x.turn(packet(),7,self.w[::-1])

    def test_decision_trace(self):
        t=x.turn(detailed(),7,self.w,require_edges=True)['edges']
        a,b=t['by_START']
        self.assertEqual((a['before']['expired'],a['after']['published'],b['totals']['published']),(1,1,2))
        self.assertEqual((t['totals']['checks'],t['totals']['late'],t['totals']['expired']),(96,4,1))
        self.assertEqual((a['totals']['dirty_control'],b['totals']['dirty_rx']),(2,2))
        # Maximal uint16 without a subsequent lost increment is representable.
        x.turn(detailed({2:dict(checks=65535,empty=65512)}),7,self.w)
        for considered in (12,64):x.turn(detailed(considered=considered),7,self.w)
        p=x.turn(detailed({3:dict(published=0)},matched=2,pending=405),7,self.w)
        self.assertIsNone(p['by_START'])
        self.assertIn('unresolved',p)
        x.turn(detailed({0:dict(expired=0,other=1)},expired=0,other=1,different=0),7,self.w)
        self.assertNotIn('edges',x.turn(packet(),7,self.w))

    def test_decision_reject(self):
        raw=detailed()
        a,b,c,d,e,f,g=raw.splitlines(keepends=True)
        for bad in (packet(),a+b+c+d+f+g,a+b+c+d+e+e+f+g,a+c+b+d+e+f+g,a+b+c+d+f+e+g,
                    raw.replace(b'version=1',b'version=2',1),raw.replace(b'irq=0',b'irq=1',1),
                    raw.replace(b'dirty_control=1',b'dirty_control=01',1),
                    detailed(considered=11),detailed(considered=65),detailed(before=1,after=3),
                    detailed(matched=2,other=1),detailed({1:dict(published=0)},matched=2,pending=405),
                    detailed({0:dict(expired=0,published=1),3:dict(published=0,expired=1)})):
            with self.assertRaises(ValueError):x.turn(bad,7,self.w,require_edges=True)
        for edit in (dict(parent=8),dict(slot=1),dict(stream=6),dict(edge=2),dict(overflow=1),
                     dict(checks=65536,owner=65513),dict(checks=23),dict(expired=0),dict(published=1)):
            with self.assertRaises(ValueError):x.turn(detailed({0:edit}),7,self.w)

    def test_no_media(self):
        def bad(name):
            return {'campaign.json':b'{"reset_offsets": {"23121301":77}}',
                    'control-result.json':b'{"pass":false,"boards":{}}'}[name]
        with patch.object(x,'sealed',return_value=bad), patch.object(x.pair,'load',side_effect=AssertionError):
            r=x.supplement('control-relay-turn-g301-20261229-r1','',A,'','','')
            self.assertIsNone(r['directions'])
            self.assertFalse(r['original']['pass'])
            self.assertEqual(r['recorded_offsets'][A],77)
            with self.assertRaises(ValueError):x.supplement('control-relay-turn-g301-20261229-r1','',B,'','','')

    def test_application_window_lookup(self):
        import tempfile
        def bad(name):
            return {'campaign.json':b'{"reset_offsets": {"23121305":0}}',
                    'control-result.json':b'{"pass":false,"boards":{}}'}[name]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            alt=root/'relay-turn-g305-application-20261229'
            alt.mkdir()
            raw=b'0'*64+b'  ./board/final.json\n'
            (alt/'SHA256SUMS').write_bytes(raw)
            seal=x.sha256(raw).hexdigest()
            seen=[]
            def track(path,s):
                seen.append((path,s))
                return bad
            with patch.object(x.pair,'A',root), patch.object(x,'sealed',side_effect=track), patch.object(x.pair,'load',side_effect=AssertionError):
                x.supplement('control-relay-turn-g305-20261229-r1','',B,'','',seal)
                x.supplement('control-relay-turn-g305-20261229-r1','',B,'','','wrong')
            self.assertEqual(seen[1],(alt,seal))
            self.assertEqual(seen[3],(root/'relay-turn-g305-20261229','wrong'))

    def test_prefix(self):
        m,_,u,board=fixture(A)
        self.assertEqual(x.prefix(m,u,A,board)[A]['offset'],77)
        with self.assertRaises(ValueError):x.pair.held_prefix(m,{s+'.uart.bin':u[s] for s in x.SERIAL})
        for bad in (u[A].replace(b'66236',b'66235',1),u[A]+b'boot.\r\n',b'X'+u[A]):
            with self.assertRaises(ValueError):x.prefix(m,{**u,A:bad},A,board)

    def test_closed_legacy(self):
        for g,expected in ((A,[436,393]),(B,[341,468])):
            m,r,u,board=fixture(g)
            x.prefix(m,u,g,board)
            f=json.loads(board('board/final.json'))
            self.assertTrue(f['complete'] and f['quiet'])
            for s in x.SERIAL:
                v=json.loads(board('board/new/'+s+'/verify.json'))
                self.assertEqual(v['app'],m['expected_boards'][s]['image_sha256'])
                self.assertEqual(v['boot_sha'],x.sha256(board('board/new/'+s+'/solo.uart.bin')).hexdigest())
            cfg=m['expected_boards']
            logs={s:u[s][r['boards'][s]['selection']['pcm_epoch_offset']:] for s in x.SERIAL}
            local={s:x.local(logs[s],r['boards'][s],cfg[s]) for s in x.SERIAL}
            if g==B:
                first=local[B]['first_late'][0]
                self.assertEqual((first['stale'],first['strict_rejection']),(1,'unresolved rejection population'))
            for idx,(s,t) in enumerate((x.SERIAL,x.SERIAL[::-1])):
                d=x.pc.direction(s,t,logs,r,cfg,local)
                self.assertEqual(d['totals']['consumed'],expected[idx])
                with self.assertRaises(ValueError):x.turn(logs[s],1,d['windows'])


if __name__=='__main__':unittest.main()
