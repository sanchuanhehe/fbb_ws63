"""Counterexamples for configuration evidence (synthetic, no device effects)."""
import unittest
from service_config_evidence import vectors, config_checks, config_pair_matches


def transcript():
    lines=['PCM_CONFIG_BIND generation=1 method=17 peer_method=33 local_media=1 peer_media=9 irq=0 scope=prechannel-config-partial-MCP']
    states=(0,0,0,7,7,0,4,5,5,7,0)
    for n in range(11):
        request,reply,reads=vectors(n,1,9)
        served,response,_=vectors(n,9,1)
        lines += [f'PCM_CONFIG_CALL step={n} handle=33 length={len(request)} value={request.hex()} irq=0',
                  f'PCM_CONFIG_SERVE handle=17 error=0 ap1={states[n]} ap2={states[n]} request={served.hex()} response={response.hex()} irq=0',
                  f'PCM_CONFIG_REPLY step={n} length={len(reply)} value={reply.hex()} irq=0']
        for ap,value in reads.items():
            lines.append(f'PCM_AP_READ step={n} ap={ap} length={len(value)} value={value.hex()} irq=0')
    lines += ['PCM_CONFIG_DONE transactions=11 reads=10 irq=0 scope=prechannel-not-ISO',
              'PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0','END expected_rejection=1']
    return ('\n'.join(lines)+'\n').encode()


class ConfigurationEvidence(unittest.TestCase):
    def check(self,log):
        return config_checks(log,{'local_method':17,'peer_method':33},{'peer_media':9})

    def test_full_trace_and_standard_lengths(self):
        checks,row=self.check(transcript());self.assertTrue(all(checks.values()),checks)
        self.assertEqual(len(bytes.fromhex(row['calls'][3])),142)
        self.assertEqual(row['replies'][0],'0202010c020c')
        self.assertEqual(row['replies'][3],'010201000200')
        self.assertEqual(row['calls'][5],'050201010201')
        self.assertEqual(row['calls'][10],'050201010201')
        self.assertEqual(len(vectors(3,1,9)[2][1]),74)
        self.assertEqual(len(bytes.fromhex(row['replies'][6])),82)

    def test_release_indication_cannot_be_omitted_or_reserved(self):
        data=transcript()
        for malformed in (b'05020102',b'050201010202',b'0502010102',b'05020101020100'):
            # Mutate both ends consistently: matching peers alone is not proof
            # of a standard request. The literal table16 oracle must reject.
            bad=data.replace(b'050201010201',malformed)
            checks,_=self.check(bad)
            self.assertFalse(checks['config_wire'])
            self.assertFalse(checks['config_server_state'])

    def test_missing_duplicate_irq_and_corrupt_evidence(self):
        log=transcript()
        for marker in (b'PCM_CONFIG_BIND ',b'PCM_CONFIG_CALL ',b'PCM_CONFIG_REPLY ',
                       b'PCM_CONFIG_SERVE ',b'PCM_AP_READ ',b'PCM_CONFIG_DONE ',b'PCM_CONFIG_CLOSE '):
            with self.subTest(marker=marker):
                self.assertFalse(all(self.check(log.replace(marker,b'ABSENT ',1))[0].values()))
        for bad in (log+log,log.replace(b'irq=0',b'irq=1',1),log.replace(b'peer_media=9',b'peer_media=0'),
                    log.replace(b'peer_media=9',b'peer_media=999'),log.replace(b'length=142',b'length=141',1),
                    log.replace(b'PCM_AP_READ step=3',b'PCM_AP_READ step=999',1),
                    log.replace(b'ap1=7 ap2=7',b'ap1=0 ap2=0',1),
                    log.replace(b'value=010201000200',b'value=0102010c0200',1),
                    log.replace(b'END expected_rejection=1',b'FAILED')):
            self.assertFalse(all(self.check(bad)[0].values()))

    def test_read_before_response_and_pair_mismatch(self):
        lines=transcript().splitlines(keepends=True)
        read=next(i for i,line in enumerate(lines) if b'PCM_AP_READ step=3 ap=1' in line)
        lines[read-1],lines[read]=lines[read],lines[read-1]
        self.assertFalse(self.check(b''.join(lines))[0]['config_order'])
        _,row=self.check(transcript())
        opposite={'calls':row['served_requests'],'replies':row['served_replies'],
                  'served_requests':row['calls'],'served_replies':row['replies']}
        pair={'a':{'service_config':row},'b':{'service_config':opposite}}
        self.assertTrue(config_pair_matches(pair))
        opposite['served_replies']=[]
        self.assertFalse(config_pair_matches(pair))

    def test_extended_property_discovery_and_serving(self):
        from lifecycle_evidence import property_checks
        values={0x1015:'01010000',0x1016:'02020000',0x1019:'012122002300',
                0x101a:'0100000000001401020400020102030101040102050101060240010101000000',
                0x1077:'01000000',0x101f:'022125002600',
                0x1020:'0100000000001401020400020102030101040102050101060240010101000000',
                0x1078:'01000000',0x1063:b'WS63 PCM source'.hex(),0x106f:'09'}
        handles=[19,20,33,34,35,36,37,38,49,50]
        lines=['PCM_PROPERTY_SERVICE uuid=0605 first=16 last=20 irq=0',
               'PCM_PROPERTY_SERVICE uuid=0606 first=32 last=38 irq=0',
               'PCM_PROPERTY_SERVICE uuid=0614 first=48 last=50 irq=0']
        for (u,value),h in zip(values.items(),handles):
            lines += [f'PCM_PROPERTY_LOCAL uuid={u:04x} handle={h} irq=0',
                      f'PCM_PROPERTY_READ uuid={u:04x} handle={h} length={len(value)//2} value={value} irq=0',
                      f'PCM_PROPERTY_SERVE handle={h} request=1 status=0 length={len(value)//2} result=0 irq=0']
        for h in (19,20):
            for n in (4,74,4,74,4):
                lines.append(f'PCM_PROPERTY_SERVE handle={h} request=1 status=0 length={n} result=0 irq=0')
        log=('\n'.join(lines)+'\n').encode();checks,row=property_checks(log,True)
        self.assertTrue(all(checks.values()),checks);self.assertEqual(row['peer_media'],9)
        self.assertFalse(all(property_checks(log,False)[0].values()))
        self.assertFalse(all(property_checks(log.replace(b'length=74',b'length=4',1),True)[0].values()))
        self.assertFalse(all(property_checks(log.replace(b'uuid=106f handle=50',b'uuid=106f handle=49'),True)[0].values()))


if __name__=='__main__':unittest.main()
