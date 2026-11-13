import unittest
from peer_session_evidence import board,ap_value
from test_peer_discovery_evidence import fixture

CODEC=bytes.fromhex('00000000001e010102020101030901000000000000000004010105010106024001070100')
QOS=bytes.fromhex('000201010010270040010014003c00')

def meta(media):return bytes([1,4,1,0,0,0,2,1,1,3,2,1,media])
def config(media):return b'\x01'+CODEC+b'\x02'+QOS+b'\x03'+meta(media)
def ap(group,identifier,media,reorder=False):
    values={1:CODEC,2:QOS,3:meta(media)}
    order=(3,2,1) if reorder else (1,2,3)
    part=b''.join(bytes([k,len(values[k])])+values[k] for k in order)
    return bytes([group,identifier])+len(part).to_bytes(2,'little')+part

def sample(node=1):
    data=fixture().replace(b'PEER_DISCOVERY_BUILD version=1 only=1 scope=real-read-not-configuration',b'PEER_SESSION_BUILD version=1 scope=selected-peer-formal-PCM')
    data=data.replace(b'scope=peer-discovery-not-PCM',b'scope=pcm-control')
    local,remote=(1,9) if node==1 else (9,1)
    before=[f'PCM_CONFIG_BIND generation=1 method=17 peer_method=289 local_media={local} peer_media={remote} irq=0 scope=configured-native-channel-partial-MCP',
        f'PEER_SESSION_BIND generation=1 revision=1 rx_ap=91 rx_group=7 rx_handle=275 tx_ap=42 tx_group=9 tx_handle=294 peer_media={remote} rate=16000 period=10000 sdu=320 irq=0 scope=binding-not-configuration']
    if node==1:
        p=bytes([1,2])+bytes([91])+len(config(remote)).to_bytes(2,'little')+config(remote)+bytes([42])+len(config(local)).to_bytes(2,'little')+config(local)
        before += [f'SERVICE_REMOTE_CALL opcode=1 handle=289 value={p.hex()} irq=0',
            'SERVICE_REMOTE_REPLY opcode=1 handle=289 value=01025b002a00 irq=0']
    prefix=''.join('[AUDIOCTRL] '+x+'\n' for x in before).encode()
    data=data.replace(b'[AUDIOCTRL] CONNECTION id=0 state=2',prefix+b'[AUDIOCTRL] CONNECTION id=0 state=2')
    after=[f'PEER_MEDIA version=1 generation=1 first=768 last=896 uuid=106f handle=853 length=1 sampled=1 status=0 media={remote} value={remote:02x} request_us=3000 verified_us=5000 irq=0 scope=source-instance-not-authentication']
    if node==1:
        after += ['PEER_VERIFY version=1 parent=1 generation=1 token=2 used=2 overflow=0 step=2 done=1 begin_us=60000 deadline_us=1060000 irq=0']
        for i,(handle,value) in enumerate(((275,ap(7,91,remote,True)),(294,ap(9,42,local)))):
            after += [f'PEER_AP_VERIFY version=1 parent=1 index={i} generation=1 token=2 direction={i} handle={handle} length={len(value)} status=0 result=0 request_us={60000+i*10000} verified_us={65000+i*10000} value={value.hex()} irq=0']
    else:after += ['PEER_VERIFY version=1 parent=1 generation=0 token=0 used=0 overflow=0 step=0 done=0 begin_us=0 deadline_us=0 irq=0']
    report=''.join('[AUDIOCTRL] '+x+'\n' for x in after).encode()
    return data.replace(b'[AUDIOCTRL] PEER_CACHE_RETIRED ',report+b'[AUDIOCTRL] PEER_CACHE_RETIRED ')

def prepared_sample(node=1):
    data=sample(node)
    if node==1:
        # Current values may differ but still have a semantic intersection.
        props=[l.replace(b' PEER_PROPERTY ',b' PEER_PREPARE_PROPERTY ') for l in data.splitlines(True) if b' PEER_PROPERTY ' in l]
        props=[l.replace(b'value=03000000',b'value=01000000') for l in props]
        rows=['PEER_PREPARE version=1 parent=1 revision=1 generation=1 token=2 jobs=1 properties=10 reads=8 bytes=106 done=1 begin_us=51000 deadline_us=1051000 finished_us=59000 irq=0 scope=latest-request-revalidation-not-rediscovery',
          'PEER_PREPARE_MEDIA version=1 parent=1 generation=1 token=2 handle=853 length=1 sampled=1 status=0 value=09 request_us=51010 verified_us=52000 irq=0']
    else:
        props=[];rows=['PEER_PREPARE version=1 parent=1 revision=1 generation=0 token=0 jobs=0 properties=0 reads=0 bytes=0 done=0 begin_us=0 deadline_us=0 finished_us=0 irq=0 scope=latest-request-revalidation-not-rediscovery']
    extra=''.join('[AUDIOCTRL] '+r+'\n' for r in rows).encode()+b''.join(props)
    return data.replace(b'[AUDIOCTRL] PEER_CACHE_RETIRED ',extra+b'[AUDIOCTRL] PEER_CACHE_RETIRED ')


class PeerSessionEvidence(unittest.TestCase):
    def test_request_scoped_current_values_media_and_unused_server(self):
        for node in (1,2):
            d=prepared_sample(node);r=board(d,node,1)
            self.assertTrue(r['handoff_observation_pass'],r)
            self.assertFalse(r['full_acceptance'])
            self.assertFalse(board(d,node,0)['handoff_observation_pass'])
            self.assertFalse(board(sample(node),node,1)['handoff_observation_pass'])
        d=prepared_sample(1)
        for line in d.splitlines(True):
            if b' PEER_PREPARE' in line:
                self.assertFalse(board(d.replace(line,b''),1,1)['handoff_observation_pass'],line)
                self.assertFalse(board(d+line,1,1)['handoff_observation_pass'],line)
        for old,new in ((b'jobs=1',b'jobs=2'),(b'bytes=106 done=1',b'bytes=105 done=1'),
            (b'finished_us=59000',b'finished_us=60001'),(b'begin_us=51000',b'begin_us=1000'),
            (b'status=0 value=09',b'status=9 value=09'),(b'status=0 value=09',b'status=0 value=08'),
            (b'sampled=1 status=0 value=09',b'sampled=2 status=0 value=09')):
            self.assertFalse(board(d.replace(old,new),1,1)['handoff_observation_pass'],old)
        for version in (True,'1',2,None):self.assertFalse(board(d,1,version)['handoff_observation_pass'])

    def test_changed_capability_purpose_or_reference_rejects_current_observation(self):
        d=prepared_sample()
        for line in d.splitlines(True):
            if b' PEER_PREPARE_PROPERTY ' not in line:continue
            changed=None
            if b'uuid=101a' in line:changed=line.replace(b'0602a005',b'06023f01')
            if b'uuid=1077' in line:changed=line.replace(b'value=01000000',b'value=00000000')
            if b'uuid=1019' in line:changed=line.replace(b'value=07232202',b'value=07239902')
            if b'uuid=1015' in line:changed=line.replace(b'value=075b',b'value=075c')
            if changed is not None:
                self.assertNotEqual(changed,line)
                self.assertFalse(board(d.replace(line,changed),1,1)['handoff_observation_pass'],line)

    def test_actual_identity_semantic_readback_and_server_role(self):
        self.assertEqual(len(CODEC),36);self.assertEqual(len(QOS),15);self.assertEqual(len(config(9)),67)
        for node in (1,2):
            r=board(sample(node),node);self.assertTrue(r['handoff_observation_pass'],r)
            self.assertFalse(r['full_acceptance'])
        self.assertFalse(board(fixture(),1)['handoff_observation_pass'])
        self.assertFalse(board(sample(1),2)['handoff_observation_pass'])
        self.assertFalse(board(sample(2),1)['handoff_observation_pass'])

    def test_missing_duplicate_and_inconsistent_identity_fail(self):
        data=sample()
        for line in data.splitlines(True):
            self.assertFalse(board(data.replace(line,b''),1)['handoff_observation_pass'],line)
            self.assertFalse(board(data+line,1)['handoff_observation_pass'],line)
        for old,new in ((b'uuid=106f',b'uuid=1063'),(b'value=09 ',b'value=00 '),
            (b'status=0 media=9',b'status=9 media=9'),(b'peer_media=9',b'peer_media=1'),
            (b'first=768',b'first=300'),(b'overflow=0 step=2',b'overflow=1 step=2'),
            (b'done=1',b'done=0'),(b'result=0 request_us',b'result=-8 request_us'),
            (b'handle=275 length=74',b'handle=276 length=74'),(b'length=74 status=0',b'length=73 status=0'),
            (b'verified_us=65000',b'verified_us=1060000'),(b'token=2',b'token=0'),
            (b'PEER_SESSION_BIND generation=1 revision=1',b'PEER_SESSION_BIND generation=1 revision=2'),
            (b'scope=pcm-control',b'scope=peer-discovery-not-PCM')):
            self.assertFalse(board(data.replace(old,new),1)['handoff_observation_pass'],old)
        self.assertFalse(board(data+b'[AUDIOCTRL] FAIL late\n',1)['handoff_observation_pass'])

    def test_ap_content_never_accepts_truncation_wrong_media_or_private_prefix(self):
        endpoint=dict(group=7,ap=91);value=ap(7,91,9)
        for n in range(len(value)):
            with self.assertRaises(ValueError):ap_value(value[:n],endpoint,9)
        for other in (1,8,42):
            with self.assertRaises(ValueError):ap_value(value,endpoint,other)
        with self.assertRaises(ValueError):ap_value(b'IB'+value,endpoint,9)
        with self.assertRaises(ValueError):ap_value(ap(9,91,9),endpoint,9)
        ap_value(ap(7,91,9,True),endpoint,9)

if __name__=='__main__':unittest.main()
