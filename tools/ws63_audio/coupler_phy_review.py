#!/usr/bin/env python3
"""Offline normal-link FT2/A3 review using the frozen reference primitives.

Known-sync choices are fixed before CRC. SLE6.10.4 permits64 event-slot seeds;
enumeration is diagnostic and does NOT establish the actual event or channel.
No decrypt, expected PCM, target access or RF retry. MIC bytes remain opaque.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys


def scalar_crc_matches(bits,width,poly,seed):
    """Independent bit-register check of standard6.10.1, no model CRC helper."""
    state=[(seed >> (width-1-i)) & 1 for i in range(width)]
    for bit in bits[:-width]:
        feedback=int(bit)^state[0]
        state=state[1:]+[0]
        if feedback:
            state=[v^((poly >> (width-1-i)) & 1) for i,v in enumerate(state)]
    return state==list(map(int,bits[-width:]))


def select_sync_candidates(detail):
    """Deduplicate offset hypotheses by raw sync position, solely by sync score."""
    all_rows = []
    for search in detail['searches']:
        for row in search['bursts']:
            if 'symbols_file' in row:
                all_rows.append(dict(row, offset_hz=search['offset_hz'],
                    hypothesis=search['sync_hypothesis']))
    winners = []
    for row in sorted(all_rows, key=lambda b: -b['sync_score']):
        if not any(abs(row['sync_start_raw']-b['sync_start_raw']) <= 8 for b in winners):
            winners.append(row)
    return sorted(winners, key=lambda b: b['sync_start_raw'])


def control_candidates(symbols, sync_word, seeds):
    import numpy as np
    from nearlink_sdr.phy.psk import PSKDemodulator
    from nearlink_sdr.phy.control_info import polar_decode_control, ControlInfoA3
    from nearlink_sdr.common.scrambler import descramble
    if len(symbols) < 65:
        return []
    coded = PSKDemodulator('QPSK', sps=1).demap_symbols(symbols[32:65],32).reshape(-1,2)
    coded = np.delete(coded,16,axis=0).reshape(-1)
    results = []
    for seed in seeds:
        if type(seed) is not int or not 0 <= seed <= 127:
            raise ValueError('explicit7bit seed required')
        raw = polar_decode_control(descramble(coded,seed),48)
        try:
            lqi, head = ControlInfoA3.unpack(raw,sync_word & 0xfff,has_lqi=True)
        except ValueError:
            continue
        results.append(dict(seed=seed,lqi=lqi,head=vars(head),control_crc=True,
            control_crc_independent=scalar_crc_matches(raw,12,0x80f,sync_word&0xfff)))
    return results


def decode_data(symbols, control, crc_seed, pilot_interval=16):
    """SLE6.10.4 continuous64-coded-head offset, actual baseline CRC24.

    Reuse model code-block sizing, carrier, demapper, Polar and CRC. Length
    includes optional MIC (A3 table4); ciphertext/MIC are not PCM or MIC proof.
    """
    import numpy as np
    from nearlink_sdr.common.code_block_seg import segment_without_crc
    from nearlink_sdr.phy.psk import PSKDemodulator, refine_psk_carrier
    from nearlink_sdr.phy.rx_pipeline import decode_payload
    from nearlink_sdr.phy.tx_pipeline import TxConfig
    mcs = control['lqi'] & 15
    row = dict(status='unsupported_mcs',data_crc=None)
    if mcs not in (6,8,10,12):
        return row
    if pilot_interval not in (0,4,8,16) or not 0 <= crc_seed <= 0xffffff:
        raise ValueError('explicit standard pilot/CRC24 seed required')
    cfg = TxConfig(frame_type=2,mcs_index=mcs,whitening_seed=control['seed'],
                   crc_seed=crc_seed,crc_len=24,ctrl_bits_len=36)
    length = control['head']['data_length']
    if length == 0 and control['head']['empty_packet'] == 1:
        return dict(status='control_only_empty',data_crc=None,
                    length_including_MIC=0,mcs=mcs)
    nbits = length*8+24
    if not cfg.is_uncoded:
        nbits = sum(n for n,_ in segment_without_crc(np.zeros(nbits,dtype=int),cfg.rate_str,crc_len=24))
    bps = 2 if cfg.mod_str == 'QPSK' else 3
    ndata = -(-nbits//bps)
    nwire = ndata+(ndata-1)//pilot_interval if pilot_interval else ndata
    start = 66 if pilot_interval else 65
    row.update(status='truncated_data',length_including_MIC=length,mcs=mcs,
               frame_end_symbol=start+nwire,available_symbols=len(symbols),pilot_interval=pilot_interval)
    if len(symbols) < start+nwire:
        return row
    data,carrier = refine_psk_carrier(symbols[start:start+nwire],cfg.mod_str,start)
    bits = PSKDemodulator(cfg.mod_str,sps=1).demap_symbols(data,start).reshape(-1,bps)
    if pilot_interval:
        positions = np.arange(pilot_interval,len(data),pilot_interval+1)
        bits = np.delete(bits,positions,axis=0)
    # Observe the unchanged frozen pipeline's post-FEC CRC boundary. Reuse its
    # Polar/segmentation implementation; independently check its actual result,
    # never select timing/sync/seed by expected PCM or force a decoder outcome.
    from nearlink_sdr.phy import rx_pipeline
    original_crc=rx_pipeline.crc_check;audited=[]
    def audit_crc(raw,poly,width,seed=0):
        result=original_crc(raw,poly,width,seed=seed)
        independent=scalar_crc_matches(raw,width,poly,seed)
        if independent!=bool(result):raise ValueError('independent post-FEC CRC disagreement')
        audited.append(dict(valid=independent,width=width,bits=''.join(str(int(v)) for v in raw[-width:])))
        return result
    try:
        rx_pipeline.crc_check=audit_crc
        decoded,ok = decode_payload(bits.reshape(-1)[:nbits],cfg,length*8)
    finally:rx_pipeline.crc_check=original_crc
    if len(audited)!=1 or audited[0]['width']!=24:raise ValueError('one actual packet CRC24 boundary required')
    row.update(status='valid_ciphertext_or_data' if ok else 'bad_data_crc',data_crc=bool(ok),carrier=carrier)
    row.update(data_crc_independent=audited[0]['valid'],received_crc24_bits=audited[0]['bits'],
        modulation=cfg.mod_str,coding=cfg.rate_str,post_FEC_CRC_observed=True)
    if cfg.is_uncoded:
        from nearlink_sdr.common.scrambler import scramble_sequence
        raw=bits.reshape(-1)[:nbits]^scramble_sequence(64+nbits,control['seed'])[64:]
        row['data_crc_independent']=scalar_crc_matches(raw,24,0x65b,crc_seed)
        row['received_crc24_bits']=''.join(str(int(v)) for v in raw[-24:])
        if row['data_crc_independent'] != bool(ok):
            raise ValueError('independent CRC disagreement')
    if ok:
        row['payload_hex'] = np.packbits(decoded,bitorder='little').tobytes().hex()
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment',type=Path)
    p.add_argument('sync_review',type=Path)
    p.add_argument('output',type=Path)
    a = p.parse_args()
    a.output.mkdir(exist_ok=False)
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(a.sync_review/'model'))
    import numpy as np
    (a.output/'driver.executed.py').write_bytes(Path(__file__).read_bytes())
    rows=[]
    for path in sorted(list(a.sync_review.glob('round-*-media-*.json'))+list(a.sync_review.glob('round-*-prearm-*.json'))):
        d=json.loads(path.read_text())
        from business_review_evidence import decode_wire
        round_state=json.loads((a.experiment/f"round-{d['round']['index']:02d}/result.json").read_text())
        campaign_path=Path(round_state['campaign'])/'control-result.json'
        campaign=json.loads(campaign_path.read_text())
        wires={v['ready_wire'] for v in campaign['boards'].values()}
        if len(wires)!=1:raise ValueError('actual paired wire differs')
        wire=decode_wire(wires.pop())
        if not (wire['first_pilot']==wire['second_pilot']==2 and
                wire['first_crc_type']==wire['second_crc_type']==0 and
                wire['first_crc']==wire['second_crc']==0x555555):
            raise ValueError('review only supports actual paired baseline CRC24/pilot16:1')
        for b in select_sync_candidates(d):
            symbols=a.sync_review/b['symbols_file']
            if hashlib.sha256(symbols.read_bytes()).hexdigest()!=b['symbols_sha256']:
                raise ValueError('acquired symbols changed')
            y=np.load(symbols)
            word=int(d['hypotheses'][b['hypothesis']],16)
            controls=control_candidates(y,word,range(64,128))
            row=dict(input=path.name,sync=b,controls=controls,
                     actual_wire=wire,campaign_sha256=hashlib.sha256(campaign_path.read_bytes()).hexdigest(),
                     actual_event_seed_proven=False,actual_channel_proven=False,
                     exact_TX_RF_RX_join=False)
            if len(controls)==1:
                # Both actual negotiated directions useCRC0x555555/pilot16:1.
                # This baseline-only diagnostic is not a general profile decoder.
                row['data']=decode_data(y,controls[0],wire['first_crc'],16)
            rows.append(row)
    result=dict(scope=__doc__,seeds=list(range(64,128)),rows=rows,
        acquisition_manifest_sha256=hashlib.sha256((a.sync_review/'inputs.json').read_bytes()).hexdigest(),
        decoder_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        unique_sync_candidates=len(rows),control_crc_candidates=sum(len(r['controls']) for r in rows),
        data_crc_valid=sum(r.get('data',{}).get('data_crc') is True for r in rows),
        exact_TX_RF_RX_joins=0,envelope_owner_proven=False,full_acceptance=False)
    (a.output/'review.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':main()
