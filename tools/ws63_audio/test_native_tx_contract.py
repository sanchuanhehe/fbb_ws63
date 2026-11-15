"""Fail-closed composition evidence; actual QEMU runs are separate evidence."""
import copy
import unittest
from native_tx_contract import independent_review, layout_check, VENDOR


def normal():
    before=bytes([0xa5]*28);pd=bytearray(before)
    pd[0:2]=bytes(2);pd[8:12]=bytes(4);pd[2:4]=b'\x00\x80'
    pd[4:6]=(516).to_bytes(2,'little');pd[18]=0x82
    pd[22:24]=bytes(2);pd[24:26]=(0xa000|324).to_bytes(2,'little');pd[26:28]=b'\x00\xa0'
    seed=0x63fbb831;payload=bytearray()
    for _ in range(320):seed=(seed*1664525+1013904223)&0xffffffff;payload.append(seed>>24)
    return dict(passed=True,status=1,line=0,kind=2,length=320,raw=324,offset=516,captures=1,
        pd_before=before.hex(),pd_after=pd.hex(),pcm=payload.hex(),
        native_entries=[dict(name=n,pc=hex(0xa70000+2*i)) for i,n in enumerate(VENDOR)],
        em_accesses=[dict(op='W',address=0x49010044)])


class TxCompositionEvidence(unittest.TestCase):
    def test_complete_known_descriptor_and_payload(self):
        self.assertTrue(independent_review(normal(),'secure-aligned'))

    def test_each_descriptor_byte_and_each_payload_byte_is_checked(self):
        for key in ('pd_after','pcm'):
            raw=bytes.fromhex(normal()[key])
            for index in range(len(raw)):
                row=normal();data=bytearray(raw);data[index]^=1;row[key]=data.hex()
                with self.subTest(key=key,index=index):self.assertFalse(independent_review(row,'secure-aligned'))

    def test_missing_execution_or_em_payload_write_is_not_a_pass(self):
        for mutate in (lambda r:r.update(native_entries=[]),lambda r:r.update(captures=2),
                       lambda r:r.update(status=2),lambda r:r.update(line=12),
                       lambda r:r.update(raw=320),lambda r:r.update(offset=514),
                       lambda r:r['native_entries'][0].update(pc='0xa60000'),
                       lambda r:r['em_accesses'].append(dict(op='W',address=0x49010202))):
            row=normal();mutate(row);self.assertFalse(independent_review(row,'secure-aligned'))

    def test_overlap_requires_rejection_and_unchanged_bytes(self):
        row=dict(passed=True,status=1,line=0,kind=11,captures=0,native_entries=[],
            overlap_submit_result=0xffffffff,overlap_unchanged=1,overlap_before='1234',overlap_after='1234')
        self.assertTrue(independent_review(row,'secure-aligned'))
        for field,value in (('overlap_submit_result',0),('overlap_unchanged',0),('overlap_after','1212')):
            bad=copy.deepcopy(row);bad[field]=value;self.assertFalse(independent_review(bad,'secure-aligned'))

    def test_constructor_and_actual_owner_cannot_be_placed_in_each_others_bank(self):
        symbols={n:0xa70000+i*4 for i,n in enumerate(VENDOR)}
        symbols.update({n:0xa60000+i*4 for i,n in enumerate(('ws63_contract_run','ws63_native_tx_open',
            'ws63_native_tx_submit','evt_task_gle_iob_prog_hci_data'))})
        symbols['ws63_test_em']=0x49010000;layout_check(symbols)
        for name in symbols:
            bad=symbols.copy();bad[name]=0
            with self.subTest(name=name),self.assertRaises(ValueError):layout_check(bad)


if __name__=='__main__':unittest.main()
