"""Offline PHY boundary tests; requires the explicitly frozen reference model.

No target access. Synthetic frames test decoder plumbing, never RF acceptance.
"""
import unittest
import numpy as np
from coupler_rf_analysis import sync_hypotheses
from coupler_phy_review import control_candidates, decode_data, select_sync_candidates
from nearlink_sdr.phy.control_info import ControlInfoA3
from nearlink_sdr.phy.sync_sequence import sync_signal_2
from nearlink_sdr.phy.tx_pipeline import TxConfig, encode_head, encode_payload
from nearlink_sdr.phy.psk import PSKModulator
from nearlink_sdr.phy.pilot import pilot_symbol


class OfflinePHY(unittest.TestCase):
    def frame(self,mcs,seed,data):
        pid=0x100001
        sync=sync_signal_2(pid)
        word=sum(int(b)<<i for i,b in enumerate(sync))
        cfg=TxConfig(frame_type=2,mcs_index=mcs,pid=pid,whitening_seed=seed,
            crc_seed=0x555555,crc_len=24,ctrl_bits_len=36,pilot_interval=16,
            symbol_rate_mhz=4)
        head=ControlInfoA3(0,0,3,7,0,0,0,len(data)).pack(word&0xfff,lqi=mcs)
        bits=np.unpackbits(np.frombuffer(data,dtype=np.uint8),bitorder='little')
        # Build symbol positions with absolute parity AFTER pilot insertion.
        # The reference's generic frame_to_symbols premodulates an entire
        # data section before inserting pilots; that synthetic shortcut does
        # not preserve the alternating rotation at later odd pilot positions.
        parts=[PSKModulator('QPSK',sps=1).map_symbols(sync)]
        position=32
        for coded,mod,bps,is_head in ((encode_head(head,cfg),'QPSK',2,True),
                                     (encode_payload(bits,cfg),cfg.mod_str,2 if mcs==8 else 3,False)):
            coded=np.pad(coded,(0,(-len(coded))%bps))
            for first in range(0,len(coded),16*bps):
                group=coded[first:first+16*bps]
                parts.append(PSKModulator(mod,sps=1).map_symbols(group,position))
                position+=len(group)//bps
                if first+len(group)<len(coded) or is_head:
                    parts.append(np.array([pilot_symbol(mod,position)]));position+=1
        symbols=np.concatenate(parts)
        return word,symbols

    def test_continuous_head_data_whitening_mcs8_and10(self):
        data=bytes((i*37+11)&255 for i in range(327))
        for mcs,seed in ((8,68),(10,117)):
            with self.subTest(mcs=mcs):
                word,y=self.frame(mcs,seed,data)
                self.assertEqual(control_candidates(y,word,[0]),[])
                controls=control_candidates(y,word,range(64,128))
                self.assertEqual(len(controls),1)
                self.assertEqual(controls[0]['seed'],seed)
                row=decode_data(y,controls[0],0x555555)
                self.assertTrue(row['data_crc'])
                self.assertTrue(row['data_crc_independent'])
                self.assertTrue(row['post_FEC_CRC_observed'])
                self.assertEqual(row['payload_hex'],data.hex())
                self.assertEqual(decode_data(y[:-30],controls[0],0x555555)['status'],'truncated_data')
                wrong=decode_data(y,controls[0],0x555554)
                self.assertFalse(wrong['data_crc'])
                self.assertFalse(wrong['data_crc_independent'])
                self.assertNotIn('payload_hex',wrong)

    def test_sync_selection_independent_of_decoder_result(self):
        a=dict(sync_start_raw=100,sync_score=.98,symbols_file='good_sync_bad_crc')
        b=dict(sync_start_raw=103,sync_score=.90,symbols_file='worse_sync_good_crc')
        c=dict(sync_start_raw=500,sync_score=.91,symbols_file='separate')
        detail={'searches':[dict(offset_hz=0,sync_hypothesis='a',bursts=[a,c]),
                            dict(offset_hz=1000000,sync_hypothesis='b',bursts=[b])]}
        self.assertEqual([v['symbols_file'] for v in select_sync_candidates(detail)],
                         ['good_sync_bad_crc','separate'])

    def test_invalid_sync_and_seed_and_control_only(self):
        with self.assertRaises(ValueError):sync_hypotheses(dict(sync0=-1,sync1=0,sync2=0,sync3=0))
        with self.assertRaises(ValueError):control_candidates(np.ones(66,dtype=complex),1,[128])
        self.assertEqual(control_candidates(np.ones(64,dtype=complex),1,[64]),[])
        c={'lqi':10,'seed':64,'head':{'data_length':0,'empty_packet':1}}
        self.assertEqual(decode_data(np.ones(78,dtype=complex),c,0x555555)['status'],'control_only_empty')


if __name__=='__main__':unittest.main()
