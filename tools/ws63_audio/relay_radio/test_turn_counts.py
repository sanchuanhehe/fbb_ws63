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


class Tests(unittest.TestCase):
    w=[dict(index=i,tx_generation=5+i,accepted=i+1,tx_expired=1-i,tx_other=0,stale=0,
            cancel_before_transport=0,select=1-i,generated=2) for i in (0,1)]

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
