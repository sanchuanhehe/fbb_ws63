"""Offline model only. FT1 controls are immutable, FT2 substitutions live only in test RAM."""
import json
from pathlib import Path
import unittest

import ft2_p0_media as f
import test_ft2_p0_group as groups
import test_restart_turn as turns
from ft2_p0_media import q,cp,slots,turn,v,tm
import re
def simulate(raw):
    wire=bytes.fromhex(q._one(raw,'CTRL SERVICE_CHANNEL_READY')['wire'])
    w=bytearray(wire)
    w[8]=22
    w[28:30]=b'\x11\x05'
    bits=int.from_bytes(w,'little')
    for shift in (326,335):bits=(bits&~(511<<shift))|(11<<shift)
    raw=raw.replace(wire.hex().encode(),bits.to_bytes(56,'little').hex().encode())
    b0=bytes.fromhex(cp.ws63_events(raw,'QUERY_VENDOR_OPEN_RX')[0]['pdu'])
    shape=bytearray(b0)
    shape[35:41]=bytes.fromhex('be0adf00df00')
    shape[42:48]=bytes.fromhex('be0a00be0a00')
    shape[48:]=bytes.fromhex('11054001281c85a3b0000b00')
    raw=raw.replace(b0.hex().encode(),shape.hex().encode())
    raw=raw.replace(b'slot_g=13 slot_t=13 frame=0 bw=1 pilot=3',b'slot_g=11 slot_t=11 frame=1 bw=1 pilot=0')
    raw=raw.replace(b' reservation=30 ',b' reservation=26 ').replace(b' reservation=3750 ',b' reservation=3250 ').replace(b' span=4000 ',b' span=3500 ')
    pid=int.from_bytes(wire[22:25],'little')
    sw=f.sync.encode(pid,1)
    raw=re.sub(rb'profile=2 checks=(\d+) mismatches=0 format_tx=0 format_rx=0 bw_tx=1 bw_rx=1 sed92=[^\r\n]*? handle=1 irq=0',rb'profile=3 checks=\1 mismatches=0 format_tx=2 format_rx=2 bw_tx=1 bw_rx=1 sed92=16641 sed126=42 sed154=16384 sed168=2048 '+b' '.join(f'sync{i}={sw>>(16*i)&65535}'.encode() for i in range(4))+b' handle=1 irq=0',raw)
    raw=raw.replace(b'env_event=26 env_first=13 env104=30 env108=30',b'env_event=22 env_first=11 env104=26 env108=26')
    raw=raw.replace(b'sed100=26 sed156=13',b'sed100=22 sed156=11').replace(b' w18=0 ',b' w18=10 ')
    raw=raw.replace(b'[AUDIOPCM] TX_RAW_SCOPE ',b'[AUDIOPCM] TX_PHY version=1 generation=1 checked=730 applied=600 faults=0 before=2 after=10 scope=owned-construction-not-RF irq=0\r\n[AUDIOPCM] TX_RAW_SCOPE ')
    return raw

A=Path(cp.__file__).resolve().parents[3]/'artifacts/ws63-audio'
RS=A/'hi3372-restart-slots-20261228'
TURN=A/'hi3372-turn-20261228'


class Media(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old=(RS/'observe/23121309.uart.bin').read_bytes()
        cls.raw=simulate(cls.old)
        cls.model=groups.records('restart-slots',simulate=True)
        cls.t=q.read_t(cls.raw)
        cls.life=f.group.lifetime(cls.fetch)

    @classmethod
    def fetch(cls,k):
        return cls.model[k] if k in cls.model else (RS/'observed-3372'/(k+'.bin')).read_bytes()

    def test_retained_no_turn(self):
        # An otherwise intact RS01-based model has no TURN. Neither missing
        # events nor incomplete delivery can be promoted to a good run.
        out=f.review(self.fetch,self.raw)
        json.dumps(out)
        self.assertEqual(set(out['errors']),{'turn_decode'})
        self.assertTrue(out['normal_release'])
        self.assertFalse(out['media_pass'])
        self.assertFalse(out['full_acceptance'])
        self.assertIsNone(out['paired_events'])
        self.assertIsNone(out['rf'])
        self.assertEqual(out['windows']['projection']['second_psn'],361)
        self.assertTrue(out['windows']['g_credit']['balanced'])
        self.assertEqual([(w['g_to_t']['valid'],w['t_to_g']['valid']) for w in
                          out['windows']['windows']],[(197,247),(205,250)])
        self.assertEqual([r['descriptor']['ticket'] for r in out['tx']['witnesses']],[301,302,303,304])
        self.assertEqual(out['association']['budget']['residual_us'],[223,223])
        self.assertTrue(all(out['association']['maps']['checks'].values()))
        self.assertTrue(any(not r['observed_head_self'] for r in out['tx']['witnesses']))

    def test_no_ft1_fallback(self):
        old=lambda k:(RS/'observed-3372'/(k+'.bin')).read_bytes()
        for fetch,u in ((old,self.raw),(self.fetch,self.old),(old,self.old)):
            r=f.review(fetch,u)
            self.assertTrue(r['t']['quiet'])
            self.assertIn('association',r['errors'])
            self.assertIsNone(r['normal_release'])
            self.assertIsNone(r['media_pass'])

    def test_air_defects(self):
        for old,new in [(b'profile=3 checks=',b'profile=2 checks='),(b' slot_t=11 ',b' slot_t=10 '),
                        (b' sed126=42 ',b' sed126=43 '),(b' sed92=16641 ',b' sed92=257 '),
                        (b' sed154=16384 ',b' sed154=0 '),(b' sed168=2048 ',b' sed168=0 '),
                        (b' sync3=',b' sync3=9'),(b' wire=080068c4',b' wire=080069c4'),
                        (b'be0adf00df00',b'be0ade00de00'),(b'11054001281c85a3b0000b00',b'11a54001281c85a3b0000b00'),
                        (b'pdu=b20021080000',b'pdu=b20021080001'),(b' initial=00594d ',b' initial=00594e '),
                        (b'first_checks=3',b'first_checks=2'),(b'reservation=3250',b'reservation=3750'),
                        (b' policy=2 irq=0',b' policy=1 irq=0'),(b' updates=0 overflow=0',b' updates=1 overflow=0'),
                        (b'parent_sed=ffffff',b'parent_sed=feffff'),(b' env_first=11 ',b' env_first=13 '),
                        (b' published=1 expected_ref=',b' published=0 expected_ref='),
                        (b' env108=26 ',b' env108=30 '),(b' projected_coarse=70136',b' projected_coarse=70135'),
                        (b' raw_g=ed00594d',b' raw_g=ed005940')]:
            self.assertIn(old,self.raw)
            with self.subTest(old=old),self.assertRaises(ValueError):
                f._air(self.fetch,self.raw.replace(old,new,1),self.life)

    def test_tx_defects(self):
        for old,new in [(b' applied=600 faults=',b' applied=599 faults='),(b' before=2 after=10 ',b' before=66 after=10 '),
                        (b' w18=10 ',b' w18=2 '),(b' w24=324 ',b' w24=327 '),
                        (b' sed100=22 ',b' sed100=26 '),(b' sed156=11 ',b' sed156=13 '),
                        (b'source=2 ticket=301',b'source=1 ticket=301'),(b' ticket=301 handle=',b' ticket=302 handle='),
                        (b' w4=26352 ',b' w4=26353 '),(b' ticket=301 observed=1 ',b' ticket=301 observed=0 '),
                        (b' ticket=301 w4=',b' ticket=301 ticket=301 w4=')]:
            self.assertIn(old,self.raw)
            with self.subTest(old=old),self.assertRaises(ValueError):
                f._tx(self.raw.replace(old,new,1),self.t)
        mark=b'[AUDIOPCM] TX_PHY '
        self.assertRaises(ValueError,f._tx,self.raw+self.raw.split(mark)[1][:1]+mark,self.t)

    def test_crossed_or_missing(self):
        stale=lambda k:bytes(64) if k==slots.RECORD else self.fetch(k)
        r=f.review(stale,self.raw)
        self.assertIn('windows',r['errors'])
        self.assertIsNone(r['normal_release'])
        for u in (self.raw.split(b'[AUDIOCTRL] QUERY_RESPONDER_END')[0],
                  self.raw.replace(b'TX_LEDGER generation=1 valid=1',b'TX_LEDGER generation=1 valid=0')):
            self.assertFalse(q.quiet_t(u))
            self.assertIsNone(f.review(self.fetch,u)['normal_release'])

    def test_archived_turn_fault_and_real_rows(self):
        # Replay exact older TURN independently. Do not combine its rows with RS01.
        u=(TURN/'observe/23121309.uart.bin').read_bytes()
        get=lambda k:(TURN/'observed-3372'/(k+'.bin')).read_bytes()
        out=f.review(get,u)
        self.assertIn('t_exit',out['errors'])
        self.assertIsNone(out['normal_release'])
        t,ready,c=tm.station_media(u)
        assoc=tm.associate(get,u,t,ready,c)
        s=slots.decode(get(slots.RECORD))
        g=v.pair.ge.observe_restart(get,second_psn=s['newbase'])
        j=dict(t=t,g=g,association=assoc,windows=[dict(t_to_g=dict(receiver=v.pair._g_rx(i,w)))
                                                for i,w in enumerate(g['windows'])])
        rx=v.rx_summary(u)
        d=turn.decode(u)
        data=f._turn(u,t,d,rx)
        self.assertEqual((data['count'],len(data['tickets'])),(729,600))
        both=f._paired_events(u,j,rx,d,data)
        self.assertEqual([w['rx_classes']['clean_nonzero'] for w in both],[210,195])
        self.assertEqual([w['rx_classes']['0x8008/324'] for w in both],[43,47])
        self.assertRaises(ValueError,f._turn,u.replace(b'm080=101',b'm080=102'),t,d,rx)

    def test_synthetic_complete_turn(self):
        u,j,_=turns.dual()
        t,rx=j['joint']['t'],j['joint']['native_rx']
        data=f._turn(u,t,turn.decode(u),rx)
        self.assertEqual(data['classes'],{'clean_zero':70,'clean_nonzero':600})
        self.assertRaises(ValueError,f._turn,u.replace(b'normal=670',b'normal=669'),t,turn.decode(u),rx)


if __name__=='__main__':
    unittest.main()
