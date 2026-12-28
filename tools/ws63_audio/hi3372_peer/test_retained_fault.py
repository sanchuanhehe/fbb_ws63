"""Unit tests only. All mutations in RAM. No CLI and no synthetic artifacts are written."""
import json
import re
import struct
import unittest
from unittest.mock import patch
import rq01_fault as pinned

from retained_fault import review_fault_parked as review
import query_restart as q
from test_query_restart import fixture as synthetic_normal
from same_member_fault import fault_exit as historical
from rq01_release import read, ART

raw = read(ART/'hi3372-same-member-20261228/observe/23121309.uart.bin',
           'c2792bc5edbf86a5a9a8888e29364e80d7e810c7f5f333423909f4eda6eb6aa2')


def changed(buf, name, i=0, **values):
    """Change selected public counters only and keep the original immutable."""
    prefix = ('[AUDIO'+name.replace(' ','] ',1)+' ').encode()
    lines = buf.splitlines(keepends=True)
    pos = [k for k,s in enumerate(lines) if s.startswith(prefix)][i]
    for k,v in values.items():
        lines[pos],n = re.subn(rb' '+k.encode()+rb'=[^\s]+', (' '+k+'='+str(v)).encode(), lines[pos])
        assert n == 1, (name,k)
    return b''.join(lines)


def synthetic_subtotals():
    """Pure unit fixture with a shorter second TX prefix and one fewer RX bit. Not an experiment."""
    result=review(raw)
    a,b=result['tx_sources']
    b-=1
    total=a+b
    count=result['rx_sources'][0]-1
    data=raw
    def edit(tag,i=0,**values):
        nonlocal data
        data=changed(data,'PCM '+tag,i,**values)
    records=q.maps._rows(raw,'QUERY_RX_MAP')[0][1]
    bits=int(records['map'],16)
    indices=[i for i in range(300) if (bits>>i)&1]
    bits ^= 1<<indices[len(indices)//2]
    edit('QUERY_RX_MAP',rx=count,map=f'{bits:075x}')
    end=q.maps._one(raw,'END')[1]
    edit('END',submitted=total,received=count,tx_error=total,consumed=count,zero=end['zero']+1)
    edit('STATS',rx_bytes=count*320,unverified=count)
    edit('REARM_RETIRED',submitted=total,received=count)
    edit('RX_NATIVE',queued=count,delivered=count,released=count)
    edit('RX_CUSTODY',offered=count,freed=count,copied=count,copy_retired=count,queued=count,delivered=count)
    edit('RX_SERVICE',seen=count,pushed=count)
    edit('RX_PERIODIC_TOTAL',accepted=count,delivered=count)
    edit('CORE_FAULT_RX',accepted=count,delivered=count)
    edit('QUERY_WINDOW_RX',accepted=count,delivered=count,received=count,consumed=count,
         valid_consumed=count,zero=end['zero']+1)
    tx=q.maps._rows(raw,'QUERY_WINDOW')[1][1]
    for tag,index in [('QUERY_WINDOW',1),('FAULT_SOURCE_RUN',0)]:
        edit(tag,index,generated=b,last_index=b-1,last_us=tx['last_us']-tx['period_us'] if 'period_us' in tx else tx['last_us']-10000)
    edit('QUERY_WINDOW_TX',1,submitted=b,unconfirmed=b,errors=b)
    edit('QUERY_TX_FINAL',submitted=b,dispatch=b,unconfirmed=b)
    edit('TX_RAW_SCOPE',returned=total)
    edit('TX_RAW_SOURCE',samples=total,b13_00=total)
    edit('TX_RETIRE_TRACK',count=total)
    # Remove only the last whole public ticket and recompute all four status bins.
    def blocks(buf):
        return re.findall(rb'(?m)^\[AUDIOPCM\] TX_RETIRE_BLOCK offset=\d+ data=([0-9a-f]+)\r?$',buf)
    parts=blocks(raw)
    last=parts[-1].decode('ascii')
    assert isinstance(last,str) and len(last)==96
    edit('TX_RETIRE_BLOCK',len(parts)-1,data=last[:-48])
    words=[w for p in blocks(data)
           for w in struct.iter_unpack('>8H2I',bytes.fromhex(p.decode('ascii')))]
    assert len(words)==total
    bins=[0]*4
    for w in words:bins[((w[5]>>7)&1)|((w[6]>>6)&2)]+=1
    edit('TX_LEDGER',submitted=total,programmed=total,returned=total,collected=total,
         last8=words[-1][5],last10=words[-1][6],**dict(zip(('raw00','raw80','raw08','raw88'),bins)))
    return data,[a,b],[count,0]


class BoundTrial(unittest.TestCase):
    def test_reject_other_snapshot_before_pairing(self):
        with patch.object(pinned,'sha',return_value='0'*64), patch.object(pinned.w,'paired') as paired:
            with self.assertRaises(ValueError):
                pinned.check()
            paired.assert_not_called()

    def test_receipt_is_single_use(self):
        with patch.object(pinned,'check',return_value=({},b'')), patch.object(
                pinned.o,'absent',side_effect=ValueError('already read')) as absent:
            with self.assertRaisesRegex(ValueError,'already read'):
                pinned.eligible()
            self.assertIn('retired-operation.json',absent.call_args.args)

    def test_observation_must_end(self):
        with patch.object(pinned,'check',return_value=({},b'')), patch.object(
                pinned.o,'absent'), patch.object(pinned.w.r,'layout',return_value={}), patch.object(
                pinned.o,'get',side_effect=[{'g_start_unix_ns':0},{'window_end_monotonic_ns':2**63}]):
            with self.assertRaisesRegex(ValueError,'active observation'):
                pinned.eligible()


class Parked(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report=review(raw)
        cls.lines=raw.splitlines(keepends=True)

    def test_old_is_still_a_failed_window(self):
        result=self.report
        prior=historical(raw)
        self.assertTrue(all(result['fault_lines'].get(k)==v for k,v in prior.items()))
        self.assertEqual(result['tx_sources'],[300,98])
        self.assertEqual(result['rx_sources'],[59,0])
        self.assertEqual(result['no_rx_us'],1000358)
        self.assertTrue(result['failed_window'])
        self.assertFalse(result['normal_release'] or result['media_pass'] or result['reusable'] or q.quiet_t(raw))
        self.assertNotIn('permission',result)
        json.dumps(result,allow_nan=False)

    def test_changed_subtotals(self):
        altered,tx,rx=synthetic_subtotals()
        r=review(altered)
        self.assertEqual((r['tx_sources'],r['rx_sources']),(tx,rx))
        self.assertEqual(sum(tx),397)
        self.assertEqual(rx,[58,0])
        self.assertFalse(r['normal_release'] or r['media_pass'] or r['reusable'])
        with self.assertRaises(ValueError):historical(altered)

    def test_every_required_row(self):
        for key,number in self.report['fault_lines'].items():
            i=number-1
            for kind,rep in [('missing',b''),('duplicate',self.lines[i]*2)]:
                with self.subTest(key=key,kind=kind),self.assertRaises(ValueError):
                    review(b''.join(self.lines[:i]+[rep]+self.lines[i+1:]))

    def test_crossed_order(self):
        order=list(self.report['fault_lines'].values())
        for i,j in zip(order,order[1:]):
            copy=list(self.lines)
            copy[i-1],copy[j-1]=copy[j-1],copy[i-1]
            with self.subTest(i=i,j=j),self.assertRaises(ValueError):review(b''.join(copy))

    def test_unsafe_fields(self):
        errors=[
            ('CTRL QUERY_NATIVE_AUTH_READY',dict(protection=0)),
            ('CTRL SERVICE_CHANNEL_FAULT_RETIRED',dict(native_retired=0)),
            ('CTRL SERVICE_CHANNEL_FAULT_RETIRED',dict(native_fault=-8)),
            ('CTRL SERVICE_CHANNEL_FAULT_RETIRED',dict(parent_alive=1)),
            ('CTRL HCI_QUEUE_RETIRED',dict(queued=42,executed=42)),
            ('CTRL SERVICE_NOTIFICATIONS_RETIRED',dict(submitted=23,completed=23)),
            ('CTRL SECURITY_NOTIFICATIONS_RETIRED',dict(pending=1)),
            ('CTRL FAULT_CONTROL_RETIRED',dict(state='ready')),
            ('PCM REARM_POOLS',dict(txpd=1)),('PCM REARM_POOLS',dict(buffers=1)),
            ('PCM REARM_RETIRED',dict(credits=1)),('PCM REARM_RETIRED',dict(core_generation=2)),
            ('PCM REARM_RETIRED',dict(state='ready')),('CTRL FAULT_ENDPOINT_PARKED',dict(reconnect='started')),
            ('CTRL BMIC_INPUT_RETIRED',dict(checked=0)),('CTRL BMIC_INPUT_RETIRED',dict(matched=0)),
            ('CTRL SECURITY_CRYPTO_EPOCH_RETIRED',dict(closed=0)),
            ('CTRL SECURITY_CRYPTO_MESSAGES_RETIRED',dict(freeing=1)),
            ('CTRL PARENT_MATERIAL_RETIRED',dict(cleared=0)),('CTRL PARENT_AUTH_RETIRED',dict(fault=0)),
            ('PCM TX_RETIRE_TRACK',dict(first_count=299)),('PCM TX_LEDGER',dict(returned=397)),
            ('PCM TX_LEDGER',dict(free=1)),('PCM TX_DRAIN_SCOPE',dict(held=1)),
            ('PCM TX_DRAIN_SCOPE',dict(started=2,ended=2)),
            ('PCM RX_NATIVE',dict(used=1)),('PCM RX_CUSTODY',dict(borrowed=1)),
            ('PCM RX_CUSTODY',dict(active_bindings=1)),('PCM RX_DRAIN_SCOPE',dict(initialized=1)),
            ('PCM RX_PERIODIC_TOTAL',dict(active=1)),('PCM QUERY_TX_FINAL',dict(dispatch=97)),
            ('PCM QUERY_TX_FINAL',dict(credits=1)),('PCM CORE_FAULT',dict(result=-3)),
            ('CTRL DEVICE_SERVER_HANDOFF',dict(address='00')),('CTRL DEVICE_SERVER_HANDOFF',dict(radio_removed=0))]
        for tag,values in errors:
            with self.subTest(tag=tag,values=values),self.assertRaises(ValueError):
                review(changed(raw,tag,**values))

    def test_unmatched_or_late(self):
        normal=synthetic_normal()
        self.assertTrue(q.quiet_t(normal))
        for v in [b'',normal,raw+raw,raw+b'[AUDIOPCM] EVENT type=0\r\n',raw+b'boot.more\r\n',
                  raw+b'APP|exception:',raw+b'Load access fault',raw+b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1\r\n',
                  changed(raw,'PCM QUERY_WINDOW_RX',1,received=1),changed(raw,'PCM EVENT',6,generation=1),
                  raw.replace(b'state=parked ',b'state=parked state=parked ',1),
                  raw[:raw.index(b'[AUDIOCTRL] DEVICE_SERVER_HANDOFF')+42]]:
            with self.assertRaises(ValueError):review(v)
