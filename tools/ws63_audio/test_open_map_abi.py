"""Final table data counterexamples; no native queue or hardware success."""
import struct
import unittest
from build_audio import audit_open_map_dispatch

NM='00001000 00000208 T g_lm_gle_acb_conn_tbl\n00002000 00000032 T lm_gle_req_map_upd_act\n00003000 T native_lm_gle_req_map_upd_act\n'


def fixture(op=0xb007f,action=0x2000):
    data=bytearray(0xa0);struct.pack_into('<II',data,0x98,op,action)
    h=struct.pack('<16sHHIIIIIHHHHHH',b'\x7fELF\x01\x01\x01'+b'\0'*9,
        2,243,1,0,0,52+len(data),0,52,0,0,40,2,0)
    return h+data+bytes(40)+struct.pack('<10I',0,1,6,0x1000,52,len(data),0,0,4,0)


class Dispatch(unittest.TestCase):
    def test_exact_native_request_data_slot(self):
        x=audit_open_map_dispatch(fixture(),NM)
        self.assertEqual(x['bytes'],'7f000b0000200000')
        self.assertFalse(x['full_acceptance'])

    def test_native_bypass_wrong_event_or_aliased_symbol_fails(self):
        for raw,nm in ((fixture(action=0x3000),NM),(fixture(op=0xb007e),NM),
            (fixture(),NM.replace('00003000','00002000')),(fixture(),NM+NM),
            (fixture(),NM.replace('lm_gle_req_map_upd_act','missing'))):
            with self.assertRaises(ValueError):audit_open_map_dispatch(raw,nm)

    def test_malformed_or_not_file_backed_cannot_be_a_dispatch_witness(self):
        for raw in (b'',fixture()[:40],fixture()[:-1],fixture().replace(b'\x7fELF\x01',b'\x7fELF\x02',1)):
            with self.assertRaises(ValueError):audit_open_map_dispatch(raw,NM)


if __name__=='__main__':unittest.main()
