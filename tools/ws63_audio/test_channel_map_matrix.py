"""Synthetic receipt/firmware/real live-map parser checks; never hardware passes."""
import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from channel_map_evidence import matrix
from test_channel_map_evidence import evidence,MAP

SERIALS=('23121305','23121301')
PROTO='feffbfffffffffffff3f'

def fixture(root):
    builds={};flags=dict(pcm_session_audit=False,service_channel_audit=True,service_channel_live_map_version=1,service_channel_map_binding_version=1)
    for n in (1,2):
        p=root/f'build{n}';p.mkdir();raw=f'modeled image{n}'.encode();(p/'ws63-audio-sign.bin').write_bytes(raw)
        sha=hashlib.sha256(raw).hexdigest();(p/'manifest.json').write_text(json.dumps(dict(flags,control_node=n,files={'ws63-audio-sign.bin':dict(sha256=sha)})));builds[n]=(p,sha)
    receipts=[]
    for i,g in enumerate(SERIALS):
        t=next(s for s in SERIALS if s!=g);p=root/f'run{i}';p.mkdir();expected={};flashed={}
        for n,sn in ((1,g),(2,t)):
            expected[sn]=dict(flags,node=n,build=str(builds[n][0]));raw=f'[AUDIOCTRL] BOOT ws63-audio-control-node-{n}\n'.encode()+evidence(n,revision=1)
            raw=raw.replace(b'old=06000000000000000000 new=0c000000000000000000',f'old={PROTO} new={PROTO}'.encode())
            raw+=f'[AUDIOCTRL] FIRST_MAP_BIND version=1 parent=1 child=1 role={n-1} handle=3 installation=9 valid=1 bound_parent=1 acb=0 head=1 revision=1 effective=48000 begin=48820 begin_fine=20 remote=48820 remote_fine=20 span=6000 ref=2 age=100 map={MAP} irq=0\n'.encode()
            raw+=f'FIXTURE_CASE={i}\n'.encode();(p/f'{sn}.uart.bin').write_bytes(raw)
            meta=p/f'{sn}.flash.json';meta.write_text(json.dumps(dict(serial=sn,entry='ws63-audio',flash_exit=0,reset_exit=0,image_sha256=builds[n][1])))
            flashed[sn]=dict(exit=0,image=builds[n][1],metadata=str(meta))
        (p/'campaign.json').write_text(json.dumps(dict(expected_boards=expected)))
        (p/'control-result.json').write_text(json.dumps({'pass':True,'configured_channel_pair_matches':True}))
        receipt=root/f'receipt{i}.json';receipt.write_text(json.dumps(dict(name=p.name,g=g,t=t,source_commit='modeled',started_monotonic=100+i*100,finished_monotonic=190+i*100,flash=flashed,capture=dict(exit=0),independent=dict(exit=0),original_control_pass=True)));receipts.append(receipt)
    return receipts

def change(path,field,value):
    x=json.loads(path.read_text());x[field]=value;path.write_text(json.dumps(x))

class Matrix(unittest.TestCase):
    def test_raw_parser_roles_order_images_and_readonly_replay(self):
        with tempfile.TemporaryDirectory() as tmp,patch('analyze_control.analyze',return_value={'pass':True}) as replay:
            root=Path(tmp);rs=fixture(root);before={p:p.read_bytes() for p in root.rglob('*') if p.is_file()}
            x=matrix(rs,1);self.assertTrue(x['map_matrix_pass'],x);self.assertFalse(x['full_acceptance']);self.assertEqual(x['clock_retry_records'],0)
            self.assertEqual({p:p.read_bytes() for p in before},before)
            self.assertTrue(all(c.kwargs=={'write_result':False} for c in replay.call_args_list))
            self.assertFalse(matrix(rs)['map_matrix_pass']);self.assertFalse(matrix(rs[::-1],1)['checks']['sequential_receipts'])
            self.assertFalse(matrix([rs[0],rs[0]],1)['checks']['unique_receipts'])
            with patch('analyze_control.analyze',return_value={'pass':False}):self.assertFalse(matrix(rs,1)['map_matrix_pass'])

    def test_receipt_failure_missing_lives_and_original_fail_cannot_promote(self):
        for which in ('unfinished','flash','boolean_exit','role','original','missing_first','protocol_map','mixed_image','manifest'):
            with self.subTest(which=which),tempfile.TemporaryDirectory() as tmp,patch('analyze_control.analyze',return_value={'pass':True}):
                root=Path(tmp);rs=fixture(root);p=root/'run0';sn=SERIALS[0]
                if which=='unfinished':
                    x=json.loads(rs[0].read_text());del x['finished_monotonic'];rs[0].write_text(json.dumps(x))
                elif which=='flash':change(p/f'{sn}.flash.json','flash_exit',1)
                elif which=='boolean_exit':change(p/f'{sn}.flash.json','flash_exit',False)
                elif which=='role':change(rs[0],'g',SERIALS[1])
                elif which=='original':change(p/'control-result.json','pass',False)
                elif which=='mixed_image':(root/'build1/ws63-audio-sign.bin').write_bytes(b'foreign image')
                elif which=='manifest':change(root/'build1/manifest.json','service_channel_audit',1)
                else:
                    uart=p/f'{sn}.uart.bin';raw=uart.read_bytes()
                    raw=raw.replace(b'FIRST_EVENT_MAP ',b'ABSENT_FIRST_MAP ') if which=='missing_first' else raw.replace(f'new={PROTO}'.encode(),b'new=fcffbfffffffffffff3f')
                    uart.write_bytes(raw)
                x=matrix(rs,1);self.assertFalse(x['map_matrix_pass'],x)
                if which=='protocol_map':self.assertFalse(x['rows'][0]['checks']['protocol_map_to_live_sed'])

if __name__=='__main__':unittest.main()
