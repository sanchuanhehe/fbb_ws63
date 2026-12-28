"""TURN synthetic UART delimiters, exact C fixture words and independent dual-owner checks."""
from copy import deepcopy
from unittest import TestCase,main
from unittest.mock import patch

import restart_turn as v
from test_query_restart import fixture

# Actual six-word expectations in tests/test_vendor_turn.c, scenario 0.
C = [(0x8081,0xc000,0x4000,4,0x1c01,0x9ffd),
     (0x80c8,0xb944,0x4000,4,0xac02,0x9ffd),
     (0x8081,0xc000,0x4000,4,0x0803,0x9ffd)]
EMPTY = (0x8080,0xc000,0x4000,0,0,0)


def packet(rows, n=3):
    lines = [f'TX_PD10_SCOPE version=1 parent=1 epoch=1 handle=1 rows={n} omitted=0 returned={n} '
             f'm000=0 m080=0 m100={n} m180=0 irq=0',
             f'RX_TURN version=1 parent=1 handle=1 install=1 count={len(rows)} capacity=768 errors=0 overflow=0 words=6 irq=0']
    for off in range(0,len(rows),6):
        data = ''.join(f'{w:04x}' for row in rows[off:off+6] for w in row)
        lines.append(f'RX_TURN_BLOCK offset={off} data={data}')
    return b''.join(b'[AUDIOPCM] '+s.encode()+b'\r\n' for s in lines)


def frame(rows=C):
    return (b'[AUDIOPCM] TX_RETIRE_BLOCK offset=0 data='+b'0'*144+b'\r\n'+packet(rows)+
            b'[AUDIOPCM] TX_LEDGER generation=1 irq=0\r\n')


def tickets():
    return [dict(ticket=i+1,event=i,retire_event=max(1,i),deadline=0x40000007,
                 adjusted=4,flags=255,r10=264) for i in range(3)]


class Framing(TestCase):
    def test_c_fixture(self):
        data = v.decode(frame())
        rows = data['events']
        self.assertEqual([r['words'] for r in rows],list(map(list,C)))
        self.assertEqual([r['end_code'] for r in rows],[9,8,9])
        self.assertEqual([r['category'] for r in rows],['0x8001/0','0x8008/324','0x8001/0'])
        self.assertEqual([r['rx_from_10'] for r in rows],[False,True,False])
        tx = v._tickets(rows,tickets())
        self.assertEqual([r['selected_predicate'] for r in tx],[0,1,None])
        self.assertEqual([r['mode'] for r in tx],[1,1,0])
        self.assertTrue(tx[1]['other_free'])
        self.assertEqual(v._pd10(frame(),tickets())['m100'],3)
        with self.assertRaises(ValueError):
            v._pd10(frame().replace(b'm100=3',b'm100=2'),tickets())

    def test_exact_extent(self):
        for n in (1,5,6,7,767,768):
            self.assertEqual(len(v.decode(frame([EMPTY]*n))['events']),n)
        for n in (0,769):
            self.assertRaises(ValueError,v.decode,frame([EMPTY]*n))

    def test_framing(self):
        raw=frame(C+[EMPTY]*4)
        with self.assertRaises(ValueError):
            v.decode(fixture())
        for old,new in [(b'TURN version=1',b'TURN version=2'),(b'parent=1 handle=1',b'parent=2 handle=1'),
                        (b'handle=1 install=1',b'handle=1 install=2'),(b'count=7',b'count=07'),
                        (b'count=7',b'count=6'),(b'words=6',b'words=5'),(b'capacity=768',b'capacity=767'),
                        (b'irq=0\r\n[AUDIOPCM] RX_TURN_BLOCK offset=0',b'irq=1\r\n[AUDIOPCM] RX_TURN_BLOCK offset=0'),
                        (b'errors=0',b'errors=1'),(b'overflow=0',b'overflow=1'),
                        (b'offset=6',b'offset=0'),(b'offset=6',b'offset=06'),(b'offset=6',b'offset=7'),
                        (b'data=8081c',b'data=8081C'),(b'data=8081',b'data=081'),
                        (b'TX_PD10_SCOPE',b'TX_OTHER'),(b' TX_LEDGER ',b' TX_LEDG '),
                        (b'offset=6 data=',b'offset=6 bad=1 data='),
                        (b'[AUDIOPCM] RX_TURN_BLOCK offset=6',b'gap\n[AUDIOPCM] RX_TURN_BLOCK offset=6')]:
            with self.subTest(old=old):
                self.assertIn(old,raw)
                self.assertRaises(ValueError,v.decode,raw.replace(old,new,1))
        for bad in (raw+raw,raw+b'RX_TURN',raw+b'TX_FLUSH_FIRST_SCOPE',raw.split(b'[AUDIOPCM] TX_LEDGER')[0]):
            self.assertRaises(ValueError,v.decode,bad)

    def test_word_defects(self):
        for i,w in [(0,0x80),(1,0),(1,0x4000),(1,0xe000),(1,0xc800),(2,0),(2,0xc000),
                    (4,0x1801),(4,0x3c01),(4,0x0c00),(4,0x0401),(4,0x0fff),
                    (5,0),(5,0x7fff),(5,0xa000)]:
            row=list(C[0]);row[i]=w
            with self.subTest(field=i,word=w):
                self.assertRaises(ValueError,v.decode,frame([row]))
        for rows in ([C[0],C[0]],[C[1]],[EMPTY,(0x8080,0xc143,0x4000,0,0,0)]):
            self.assertRaises(ValueError,v.decode,frame(rows))
        # Dispatch 10 may be seen without the only RX_PD being published in that callback.
        r=v.decode(frame([(0x8080,0xd000,0x4000,0,0,0)]))['events'][0]
        self.assertTrue(r['rx10'])
        self.assertFalse(r['rx_from_10'])

    def test_wrap_age_mode_and_native_deadline_bits(self):
        rows = [(0x8080,0xc000,0x4000,2,0x4c01,0xdfff), (0x8080,0xc000,0x7fff,0xffff,0,0)]
        t=tickets()[0]|dict(adjusted=2,deadline=1<<30)
        r,=v._tickets(v.decode(frame(rows))['events'],[t])
        self.assertEqual((r['first_shifted_tick'],r['first_event'],r['retire_minus_first_ticks']),
                         (v.MASK,1,3))
        self.assertEqual(r['first_minus_stats_ticks'],0)
        self.assertTrue(r['other_head'])
        self.assertIsNone(r['selected_predicate'])
        self.assertEqual(r['deadline'],1<<30)

    def test_ticket_disagreement(self):
        rows=v.decode(frame())['events']
        for i,change in [(0,dict(ticket=3)),(1,dict(event=0)),(1,dict(retire_event=0)),
                         (1,dict(retire_event=2)),(1,dict(adjusted=5)),(0,dict(adjusted=3)),
                         (0,dict(retire_event=0)),(2,dict(adjusted=3)),(2,dict(flags=247)),(2,dict(adjusted=1<<30))]:
            tx=tickets();tx[i].update(change)
            with self.subTest(i=i,change=change):
                self.assertRaises(ValueError,v._tickets,rows,tx)
        self.assertRaises(ValueError,v._tickets,rows,tickets()[:-1])
        late=v.decode(frame([C[0][:-1]+(0xdffd,),EMPTY]))['events']
        self.assertRaises(ValueError,v._tickets,late,[tickets()[0]|dict(retire_event=0)])

    def test_other_first_free_reference(self):
        # A clock can cover the previous node. Distinguish that walk from a predicate on this ticket.
        r=v.decode(frame(C))['events']
        self.assertEqual(v._tickets(r,tickets())[1]['selected_predicate'],1)
        shifted=deepcopy(r)
        shifted[1]['walk']['other_free']=False
        tx=tickets()
        tx[0].update(adjusted=3)
        self.assertEqual(v._tickets(shifted,tx)[0]['retire_minus_first_ticks'],-1)

    def test_unique_axis_and_census(self):
        out=v.decode(frame(C+[EMPTY]))['events']
        labels=[r['category'] for r in out]
        census=dict(descriptors=4,kept=2,total=dict(v.Counter(labels)))
        v._population(out,labels[:2],census,[])
        self.assertRaises(ValueError,v._population,out,labels[1:3],census,[])
        self.assertRaises(ValueError,v._population,out,labels[:2],census,[3])
        out[-1]['category']='0x8001/0'
        self.assertRaises(ValueError,v._population,out,labels[:2],census,[])


def dual():
    """Fully synthetic query_restart dual track, with head/tail at different clock positions."""
    raw=fixture(300,300,rx=(300,300),cancel=0).replace(b'base=65534 changes=',b'base=50 changes=')
    for k in range(4):
        left=b'CYCLE_SAMPLE cycle=0 generation=1 seq='
        raw=raw.replace(left+str((65534+k)&65535).encode()+b' ',left+str(50+k).encode()+b' ')
    n=670
    rows=[]
    for e in range(n):
        t=e-13 if 14<=e<314 else e-63 if 364<=e<664 else 0
        nz=50<=e<350 or 351<=e<651
        tick=50440+80*e+10
        rows.append((0x8080,0xc144 if nz else 0xc000,0x4000|(tick>>16),tick&65535,
                     (0x800|t) if t else 0,0xa008 if t else 0))
    start=b'[AUDIOPCM] TX_LEDGER '
    raw=raw.replace(start,packet(rows,600)+start)
    extra=[f'[AUDIOCTRL] NATIVE_EVENT_FENCE version=1 parent=1 child=1 role=1 handle=1 installation=1 '
           f'result=0 next={n} settled={n} normal={n} late=0 skipped=0 cancelled=0 active=0 fault=0 pending=0 completed=0 irq=0',
           f'[AUDIOPCM] RX_EVENT_TRACK version=1 generation=1 handle=1 cookie=1 first=0 descriptors={n} '
           f'kept=384 capacity=384 discontinuities=0 overflow={n-384} irq=0',
           f'[AUDIOPCM] RX_PHASE result=0 generation=1 group_ticks=80 event_step=1 descriptors={n} '
           f'errors=0 bit0=0 missing_done=0 samples=16 saturated=0 first=0 last=0 first_event=0 last_event=0 irq=0']
    for i,e in enumerate([0,1,2,3,*range(31,384,32)]):
        extra.append(f'[AUDIOPCM] RX_PHASE_ROW i={i} n={e+1} event={e} scheduled={e} status=32896 irq=0')
    extra.append(f'[AUDIOPCM] RX_STAMP_SCOPE version=1 result=0 generation=1 handle=1 descriptors={n} '
                 'clean=670 sync=0 other=0 missing=0 sampled=4 overflow=0 irq=0')
    for i in range(4):
        extra.append(f'[AUDIOPCM] RX_STAMP_ROW i={i} n={i+1} event={i} scheduled={i} status=32896 irq=0')
    end=b'[AUDIOPCM] QUERY_WINDOW version=1 '
    raw=raw.replace(end,('\r\n'.join(extra)+'\r\n').encode()+end,1)
    t=v.q.read_t(raw)
    assert t['complete'] and t['quiet'],t['errors']
    rx=dict(descriptors=n,kept=384,errors={},clean_empty=70,clean_nonempty=600,
            legend={'1':'clean_zero','2':'clean_nonzero'},codes='1'*50+'2'*300+'1'+'2'*33)
    tx=t['retire_track']['rows']
    items=[dict(ticket=r['ticket'],index=(r['ticket']-1)%300,event=r['event'],retire_event=r['retire_event'],
                head='self',g_dli=r['event'],g_consumed=True) for r in tx]
    return raw,dict(joint=dict(t=t,native_rx=rx)),dict(windows=[dict(tickets=items[:300]),dict(tickets=items[300:])])


class Dual(TestCase):
    def test_joint_interfaces_and_old_ledger_unchanged(self):
        raw,result,led=dual()
        old=deepcopy(result)
        # Only the already-tested external G ledger is stubbed. UART, query TX retirement,
        # T callback maps, RX coverage and all TURN fields use the real parsers.
        with patch.object(v.ledger,'summarize',return_value=led) as prior:
            out=v.crosscheck(raw,result)
            prior.assert_called_once_with(result,raw)
        self.assertEqual(result,old)
        self.assertEqual((len(out['events']),len(out['tickets'])),(670,600))
        self.assertEqual([(x['first'],x['end_exclusive']) for x in out['rx_axes']],[(50,350),(351,651)])
        self.assertEqual(out['events'][351]['t_callback_index'],0)
        self.assertIsNone(out['events'][350]['g_window'])
        self.assertEqual(out['events'][600]['stats_minus_nominal_ticks'],10)
        self.assertEqual(out['tickets'][300]['generation'],2)
        self.assertEqual(out['tickets'][300]['g_dli'],364)
        self.assertEqual(out['tx_pd10']['m100'],600)

    def test_population_and_event_fence(self):
        raw,result,led=dual()
        with patch.object(v.ledger,'summarize',return_value=led):
            for a,b in [(b'normal=670',b'normal=669'),(b'discontinuities=0',b'discontinuities=1'),
                        (b'i=0 n=1 event=0 scheduled=0 status=32896',b'i=0 n=1 event=0 scheduled=0 status=32960'),
                        (b'RX_STAMP_ROW i=2 n=3',b'RX_STAMP_ROW i=2 n=4'),
                        (b'other=0 missing=0 sampled=4',b'other=1 missing=0 sampled=4'),
                        (b'm100=600',b'm100=599')]:
                with self.subTest(before=a):
                    self.assertIn(a,raw)
                    self.assertRaises(ValueError,v.crosscheck,raw.replace(a,b,1),result)
            led['windows'][1]['tickets'][0]['event']+=1
            self.assertRaises(ValueError,v.crosscheck,raw,result)


if __name__=='__main__':
    main()
