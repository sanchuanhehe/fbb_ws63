"""Offline SLE V2.2.0 Annex F and FT1 length checks, using only pinned public vectors.

No device interface, session inputs or secret output. The sole RF input is
the sealed FT1 decoder report, never its protected payload.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile


DOC = '19c117b710a66ca24a17defb6f90e77a62481675eba7cdbc6a3665fdc7a07ad5'
PDF = '2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7'
REPORT = 'd20826d6aaac169510c34d5e6a6b7fa492982d5c5652f12c67d930ff77a94412'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pinned(path, digest):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, 'unexpected input ' + path.name)
    return raw


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b, strict=True))


def examples(text):
    # No cryptographic API for arbitrary caller data. The complete standard
    # text must match the independently extracted reference before parsing.
    require(hashlib.sha256(text).hexdigest() == DOC, 'expected the public SLE reference')
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    from cryptography.exceptions import UnsupportedAlgorithm
    if not hasattr(algorithms, 'SM4'):
        raise ValueError('Annex F requires a cryptography build with SM4')
    section = text.decode().split('加/解密计算示例\n')[-1]
    aes, sm4 = section.split('AES-CCM：',1)[1].split('SM4-CCM：',1)
    results = {}
    for name, cipher, block in [('AES',algorithms.AES,aes), ('SM4',algorithms.SM4,sm4)]:
        fields = re.findall(r'([^\n：]+)：([0-9a-fA-F]+)',block)[:19]
        v = {key.strip():bytes.fromhex(value) for key,value in fields}
        require(len(v) == 19, 'public vector structure')
        plain = v['加密/消息完整性检查前待发送数据']
        clear = v['消息完整性检查输入0']
        require(len(plain)==17 and clear[0]==0x49 and len(clear)==16 and
                int.from_bytes(clear[-2:],'big')==len(plain), 'CCM data extent')
        blocks = [clear,b'\x00\x01'+bytes(14),plain[:16],plain[16:].ljust(16,b'\0')]
        # The block cipher is a primitive for reproducing the specified
        # intermediate values. There is no traffic encryption or decryption.
        try:
            engine = Cipher(cipher(v['密钥']),modes.ECB()).encryptor()
        except UnsupportedAlgorithm as exc:
            raise ValueError(f'Annex F requires a {name} block implementation') from exc
        state = bytes(16)
        for n, item in enumerate(blocks):
            state = engine.update(xor(item,state))
            require(item == v[f'消息完整性检查输入{n}'] and
                    state == v[f'消息完整性检查输出{n}'], 'Annex F integrity block')
        require(state[:4] == v['未加密消息完整性检查'], 'Annex F truncation')
        masks = []
        for n in range(3):
            counter = b'\x01' + clear[1:14] + n.to_bytes(2,'big')
            require(counter == v[f'加密输入{n}'], 'Annex F counter input')
            masks.append(engine.update(counter))
        require(not engine.finalize(), 'unexpected block padding')
        # Only the four transmitted octets from output 0 are relevant.
        tag = xor(state[:4], masks[0][:4])
        encoded = [xor(a,b) for a,b in zip(blocks[2:],masks[1:],strict=True)]
        require(tag == v['加密后消息完整性检查'] == v['加密输出0'][:4] and
                encoded == [v['加密输出1'],v['加密输出2']] and
                b''.join(encoded)[:len(plain)]+tag == v['加密/消息完整性检查后待发送数据'],
                'Annex F protected data and MIC')
        results[name] = dict(integrity_input_bytes=len(plain), mic_bytes=len(tag),
                             transmitted_bytes=len(plain)+len(tag), mac_blocks=len(blocks),
                             counter_blocks=len(masks), matched=True)
    return results


HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
ARTIFACTS = ROOT/'artifacts/ws63-audio'
RADIO = 'hi3372-tx-wire-gated-window-20261213'
LEAD = 'hi3372-rx-lead-window-20261213'
MEDIA = 'c4a4d105f19a14cd98c2dfa871ccb73e06c74c74ef44f4d2c359d26c745c277c'
HOST = 'fbd8c0134f9cfbccf468d163ecf67510d0787c77b41a4e2c3d70b2b5ed6b2672'
RECEIPT = '178233eec81f929da5b76ea29f415adc8beffd3698aa952d75690aa15ee1c3f6'


def observed_a3(report):
    """Independently extract the A3 fields from each existing CRC-checked view."""
    packets = [r for r in report['packets'] if r['status']=='crc24']
    require(len(packets)==report['crc24_payloads']==9 and report['rf_to_pcm_joins']==0 and
            report['crc24_payload_views']==10, 'RF population')
    for row in packets:
        h = row['header28']
        fields = {'kind': (0,2), 'empty': (2,1), 'tx': (3,5), 'rx': (8,5), 'flow': (13,1),
                  'async_flag': (14,1), 'reserved': (15,2), 'length': (17,11)}
        require(0 <= h < 1<<28 and all((h>>i)&((1<<n)-1)==row[k] for k,(i,n) in fields.items())
                and not any(row[k] for k in ('kind','empty','reserved'))
                and row['length']==324 and row['crc24']=={'installed':True,'b0':False},
                'unexpected A3 field or CRC result')
    return dict(window=RADIO, crc24_distinct=len(packets), ft1_a3_octets=324,
                phy_crc_octets_excluded=3, data_if_mic4=320, rf_to_pcm=0)


def endpoints(raw, media, lead):
    """Cross-check the independent local length domains. No RF join here."""
    row, = lead['observations']
    host = media['first_tx_icb']
    frame = raw[68:397]
    require(row['trial']==LEAD and media['rf_samples']==0 and len(raw)==400 and
            hashlib.sha256(frame).hexdigest()==host['captured_sha256'] and
            row['g']['g_handle']==host['member'] and host['complete_vector'] and host['returned']==1 and
            host['transport_return']==0 and host['psn_matches_ramp'], 'unbound G receipt')
    kind, member, extent, psn, n = struct.unpack_from('<BHHHH',frame)
    require((kind,member,extent,psn,n)==(0xa4,host['member'],len(frame)-5,0,320) and
            (len(frame),extent,n)==(host['length'],host['dli_extent'],host['sdu_field']) and
            frame[9:]==struct.pack('<160H',*range(0x1001,0x1001+160)), 'G DLI boundary')
    obs = row['observed']
    require(len(obs)==2 and all(x['h']==0 and x['tx_mic_enabled'] and x['rx_mic_enabled']
                                  for x in obs), 'G configuration scope')
    samples = media['tx_selection']['samples']
    require(media['tx_selection']['complete'] and media['tx_selection']['selected'] and
            [s['event'] for s in samples]==row['start']['t_load_events']==[13,14,15,16],
            'T first four TXPDs')
    for s in samples:
        d,w = s['descriptor'],s['words']
        require(s['native']['bytes']==s['accepted']['bytes']==320 and
                d['f']==d['prog4']==w['w4']==((d['p0']+3)&~3) and
                d['prog24']==w['w24']==s['length']==324 and
                s['installed']['head']==s['installed']['end']==d['pd'] and
                d['ticket']==w['ticket']==s['native']['ticket']==s['ticket'],
                'T TXPD length, selection or alignment')
    rejected = [r for r in media['ws63']['RXPD_ERROR'] if r['raw11']]
    native, = media['ws63']['RX_NATIVE']
    require(rejected and all(r['rejected'] and ((r['word']>>5)&2047)==r['raw11']==324 for r in rejected)
            and sum(r['count'] for r in rejected)==row['start']['t_nonzero_rejected']==78
            and native['queued']==native['delivered']==0,
            'T RXPD length')
    return dict(window=LEAD, g_host=dict(dli_total=len(frame), dli_extent=extent, sdu=n,
                h_reads=[x['h'] for x in obs], final_txpd=None),
                t_tx=dict(sdu=320, txpd=324, selected=len(samples)),
                t_rx=dict(rxpd=324, rejected=78, admitted=native['queued']), matched_radio_packet=None)


def budget_rows(text, observed):
    """Check every C output column independently against the linked single segment."""
    rows = [list(map(int,r.split())) for r in text.splitlines()]
    require(all(len(r)==7 for r in rows) and
            [(r[0],r[1]) for r in rows]==[(i,m) for i in (-1,0,1) for m in (0,4)],
            'incomplete or repeated geometry cases')
    cases = []
    for index,mic,outer,body,pdu,phy,us in rows:
        linked = index >= 0
        outside = 2+2*index if linked else 0
        inside = 2+1 if linked else 0
        minimum = 320 + outside + inside
        require((outer,body,pdu,phy)==(outside,323 if linked else 0,minimum,minimum+mic)
                and us==10+(32+40+phy*8+24)//2, 'C extent or FT1 duration mismatch')
        cases.append(dict(linked_periodic=linked, type_index=bool(index) if linked else None,
                          mic_octets=mic, pdu_without_mic=pdu, a3_octets=phy, gfsk_2mhz_us=us,
                          available_for_one_sdu=observed-outside-inside-mic,
                          fits_320_in_observed=phy<=observed))
    return cases


def budgets(observed):
    src = ROOT/'src/application/ws63/ws63_audio'
    with tempfile.TemporaryDirectory(prefix='ws63-ft1-') as tmp:
        exe = Path(tmp)/'check'
        subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror',
                        '-I',src/'include','-I',src/'core',HERE.with_suffix('.c'),
                        src/'core/audio_iob_frame.c',src/'core/audio_iob_airtime.c',
                        '-o',exe], check=True)
        text = subprocess.check_output([exe],text=True)
    return budget_rows(text,observed)


def review(root=ARTIFACTS):
    ref = root/'radio-reference-20261102-r2'
    index = json.loads((ref/'evidence-index.json').read_bytes())['files']
    pdf, = [Path(k) for k,v in index.items() if v==PDF]
    pinned(pdf,PDF)
    v = examples(pinned(ref/'T-XS-10002-2025_V2.2.0_.txt',DOC))
    report = json.loads(pinned(root/RADIO/'ft1-review.json',REPORT))
    pinned(root/RADIO/'ft1-replay.json',REPORT)
    lengths = observed_a3(report)
    local = endpoints(pinned(root/LEAD/'observed-3372/first-tx-icb.bin',HOST),
                      json.loads(pinned(root/LEAD/'tx-selection.json',MEDIA)),
                      json.loads(pinned(root/'hi3372-rx-lead-analysis-20261213/lead.json',RECEIPT)))
    return dict(version=1, standard_pdf=PDF, standard_text=DOC, report=REPORT, examples=v,
                observed=lengths, endpoints=local, length_models=budgets(lengths['ft1_a3_octets']),
                scope='Separate trials. No actual MIC, plaintext, same-packet, header-owner or delivery proof.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ARTIFACTS)
    print(json.dumps(review(parser.parse_args().root),indent=2))
