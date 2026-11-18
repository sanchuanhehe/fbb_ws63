"""Fail-closed synthetic oracle tests; RV32 instruction runs stay separate."""
import copy
import contextlib
import io
import sys
import unittest
from unittest.mock import patch
from native_tx_contract import independent_review,VENDOR,COUNTERS,layout_check,main
from test_native_tx_contract import normal


def fixture(kind=77,mic=0,arg=0):
    r=normal();accepted=2 if kind==82 else int(kind in (77,81));programmed=2 if kind==82 else int(kind==77)
    attempts=2 if kind==82 else int(kind!=79)
    r.update(kind=kind,arg=arg,captures=programmed,restores=2,sed168=0x800 if arg else 0,
        timed_sdu_version=1,native_input_contract_version=3,counter_functions_version=1,counter_boundary_checks=0,
        timed_values=[{78:-8,79:-2,80:-7}.get(kind,0)&0xffffffff,attempts,accepted,int(kind in (78,80)),
            accepted+int(kind==78),int(kind==78),accepted,2,0,0,1,1],timed_records=[],native_entries=[],counter_calls=[])
    r['timed_rejection']=([1000000,1000000,1005000,1005000,1005000,99,99,997626,1003874,2,3,1,(-8)&0xffffffff,(-8)&0xffffffff] if kind==78 else
        [1000000,1000000,1000000,1000000,1000000,99,0,0,0,2,3,0,(-7)&0xffffffff,(-7)&0xffffffff] if kind==80 else [0]*14)
    for i in range(2):
        if i>=(2 if kind==82 else 1):r['timed_records'].append([0]*12)
        elif not accepted:r['timed_records'].append([21+i,99+i]+[0]*10)
        else:r['timed_records'].append([21+i,99+i,1000000+i*10000,1000000+i*10000,99+i,99+i,
            997626+i*10000,1003874+i*10000,1000000+i*10000,99+i,0 if kind==81 else 99+i,(-9 if kind==81 else -14)&0xffffffff])
    for i in range(attempts):
        wire=99+i
        for name in ([COUNTERS[1],COUNTERS[0],COUNTERS[1],COUNTERS[0],COUNTERS[1]] if programmed else [COUNTERS[1]]):
            if name==COUNTERS[0]:args=[1,1,0xa68000];raw=(wire+1).to_bytes(2,'little')+bytes(8);result=wire+1
            else:args=[1,0];raw=wire.to_bytes(5,'little')+bytes(6);result=wire
            c=dict(name=name,pc=hex(0xa70100+2*COUNTERS.index(name)),args=args,input_hex=raw.hex(),result=result)
            r['counter_calls'].append(c);r['native_entries'].append(dict(name=name,pc=c['pc']))
    for _ in range(programmed):r['native_entries'] += [dict(name=n,pc=hex(0xa70200+2*i)) for i,n in enumerate(VENDOR)]
    r['em_accesses']=[dict(op='R',address=0x49010e24)] if attempts else []
    if programmed:
        r['pcm']='000a00'+r['pcm'];r['length']=323;r['raw']=323+mic
        pd=bytearray.fromhex(r['pd_after']);pd[18]=0x82 if arg else 0x80;pd[24:26]=(0xa000+323+mic).to_bytes(2,'little');r['pd_after']=pd.hex()
        r['em_accesses'].append(dict(op='W',address=0x49010044))
    else:r.update(pcm='',length=0,raw=0,offset=0,pd_after=bytes(28).hex())
    return r


def review(row,profile='plain'):
    return independent_review(row,profile,counter_functions_required=True,timed_sdu_required=True)


class TimedSduEvidence(unittest.TestCase):
    def test_block_start_is_explicit_and_exact_constructor_address_not_relabelled(self):
        for kind in range(77,83):
            for arg in (0,1):
                r=fixture(kind,4,arg);r['block_start_version']=1
                if r['captures']:
                    r['offset']=512;pd=bytearray.fromhex(r['pd_after']);pd[4:6]=(512).to_bytes(2,'little');r['pd_after']=pd.hex()
                self.assertTrue(independent_review(r,'secure',counter_functions_required=True,timed_sdu_required=True,block_start_required=True))
                self.assertFalse(review(r,'secure'))
                bad=copy.deepcopy(r);bad['block_start_version']=True
                self.assertFalse(independent_review(bad,'secure',counter_functions_required=True,timed_sdu_required=True,block_start_required=True))
                if r['captures']:
                    bad=copy.deepcopy(r);bad['offset']=516
                    self.assertFalse(independent_review(bad,'secure',counter_functions_required=True,timed_sdu_required=True,block_start_required=True))
        self.assertFalse(independent_review(fixture(77,4),'secure',block_start_required=True))

    def test_cli_requires_explicit_native_and_excludes_FIFO_before_IO(self):
        base=['native_tx_contract.py','never-created','--qemu','/missing/qemu','--probe-dir','/missing/probe',
            '--case-set','timed-sdu','--profiles','plain']
        for extra,text in (([],'requires explicit original'),(['--counter-functions','native','--formal-local-fifo'],'requires explicit formal-sdu')):
            errors=io.StringIO()
            with patch.object(sys,'argv',base+extra),contextlib.redirect_stderr(errors),self.assertRaises(SystemExit) as stopped:
                main()
            self.assertEqual(stopped.exception.code,2);self.assertIn(text,errors.getvalue())

    def test_exact_declared_modes_and_legacy_isolation(self):
        for k in range(77,83):
            for mic in (0,4):
                for arg in (0,1):
                    r=fixture(k,mic,arg);profile='secure' if mic else 'plain'
                    self.assertTrue(review(r,profile),(k,mic,arg))
                    self.assertFalse(independent_review(r,profile,counter_functions_required=True))
                    self.assertFalse(independent_review(r,profile,timed_sdu_required=True))
        for flag in (0,1,None):
            self.assertFalse(independent_review(fixture(),'plain',counter_functions_required=True,timed_sdu_required=flag))
        self.assertFalse(independent_review(fixture(),'plain',counter_functions_required=True,timed_sdu_required=True,formal_core_required=None))

    def test_receipt_window_generation_and_retirement_are_exact(self):
        r=fixture(82)
        for i in range(12):
            for value in (r['timed_values'][i]^1,True):
                bad=copy.deepcopy(r);bad['timed_values'][i]=value;self.assertFalse(review(bad),(i,value))
            for stream in (0,1):
                bad=copy.deepcopy(r);bad['timed_records'][stream][i]^=1;self.assertFalse(review(bad),(stream,i))
        for key in ('timed_values','timed_records','timed_sdu_version','counter_calls','native_entries'):
            bad=copy.deepcopy(r);bad.pop(key);self.assertFalse(review(bad),key)

    def test_every_body_and_descriptor_byte_matters(self):
        r=fixture(77,4,1)
        for field in ('pcm','pd_after'):
            for i in range(len(bytes.fromhex(r[field]))):
                bad=copy.deepcopy(r);raw=bytearray.fromhex(bad[field]);raw[i]^=1;bad[field]=raw.hex()
                self.assertFalse(review(bad,'secure'),(field,i))
        bad=copy.deepcopy(r);bad['offset']=514;self.assertFalse(review(bad,'secure'))

    def test_no_descriptor_store_on_rejection_or_queued_cancel(self):
        for kind in (78,79,80,81):
            r=fixture(kind);self.assertTrue(review(r))
            bad=copy.deepcopy(r);bad['em_accesses'].append(dict(op='W',address=0x49010044));self.assertFalse(review(bad))
            bad=copy.deepcopy(r);bad['captures']=1;self.assertFalse(review(bad))
            bad=copy.deepcopy(r);bad['timed_values'][0]=0 if kind!=81 else (-8)&0xffffffff;self.assertFalse(review(bad))
            for i in range(14):
                bad=copy.deepcopy(r);bad['timed_rejection'][i]^=1;self.assertFalse(review(bad),(kind,i))

    def test_original_call_identity_and_counter_contents(self):
        r=fixture(82)
        for i in range(len(r['counter_calls'])):
            for field,value in (('result',r['counter_calls'][i]['result']^1),('pc','0xa60000')):
                bad=copy.deepcopy(r);bad['counter_calls'][i][field]=value;self.assertFalse(review(bad),(i,field))
        # Internally consistent arithmetic from the WRONG group must fail too.
        bad=copy.deepcopy(r)
        for c in bad['counter_calls']:
            raw=bytearray.fromhex(c['input_hex']);raw[0]+=1;c['input_hex']=raw.hex();c['result']+=1
        self.assertFalse(review(bad))
        bad=copy.deepcopy(r);bad['em_accesses'].append(dict(op='W',address=0x49010202));self.assertFalse(review(bad))

    def test_actual_bridge_functions_must_be_in_the_C_bank(self):
        symbols={n:0xa70000+2*i for i,n in enumerate(VENDOR+COUNTERS)}
        names=('ws63_contract_run','ws63_native_tx_open','ws63_service_timing_submit_periodic',
            'ws63_service_timing_submit','ws63_native_tx_submit_input_window','evt_task_gle_iob_prog_hci_data')
        symbols.update({n:0xa60000+2*i for i,n in enumerate(names)});symbols['ws63_test_em']=0x49010000
        layout_check(symbols,'timed-sdu',True)
        for name in names:
            bad=dict(symbols);bad[name]=0xa70000
            with self.assertRaises(ValueError):layout_check(bad,'timed-sdu',True)


if __name__=='__main__':unittest.main()
