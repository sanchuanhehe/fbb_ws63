"""Offline replay and current host C, no operator or SDK build."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ft2_p0_budget as b


def fixture(pilot):
    # Only test fields. PID and CRC values stay zero. Not a valid session.
    p=bytearray(60)
    p[:9]=bytes.fromhex('b00038000800500024')
    p[15:23]=bytes.fromhex('1027007102110101')
    p[33]=p[41]=1
    p[35:41]=bytes.fromhex('be0adf00df00' if pilot==0 else 'ca088d008d00')
    p[42:48]=(p[35:37]+b'\x00')*2
    p[48:50]=bytes.fromhex('1105' if pilot==0 else '11a5')
    p[50:60]=bytes.fromhex('4001281c85a3b0000b00' if pilot==0 else '4001281c85a390000900')
    return p


ORACLE=r"""
#include <stdio.h>
#include <assert.h>
#include "audio_iob_airtime.h"
#include "audio_iob_budget.h"

int main(void)
{
    static const unsigned sizes[]={324,330,331};
    const audio_iob_psk2_mode mode={.version=1,.standard_mcs=6};
    for(unsigned p=0;p<=2;p+=2)for(unsigned k=0;k<3;k++) {
        unsigned n=sizes[k];
        audio_iob_slot_request s={.group_ticks=80,.events=1};
        audio_iob_psk2_measurement m={0};
        for(unsigned i=0;i<2;i++) {
            audio_iob_direction d={.frame=1,.bandwidth=1,.pilot=p,.crc_type=0,.feedback=i?7:26,
                .pdu_max=n-4,.storage_bytes=n,.new_packets=1,.flush_groups=1};
            assert(audio_iob_psk2_measure(&mode,&d,&m)==AUDIO_OK);
            assert(m.input_bits==8*n+24 && m.bits_per_symbol==2);
            s.direction[i]=(audio_iob_slot_direction){.frame_us=m.rounded_us,.gap_us=125,.required_new=1,.new_cap=1};
        }
        audio_iob_slot_budget out={0};
        assert(audio_iob_slots_measure(&s,&out)==AUDIO_OK);
        unsigned ticks=out.offset_ticks[0];
        assert(out.offset_ticks[1]==ticks && out.occupied_us==250*ticks);
        for(unsigned i=0;i<2;i++)s.direction[i].offset_ticks=p?9:11;
        audio_result tested=audio_iob_slots_measure(&s,&out);
        assert(tested==((p && n==331)?AUDIO_E_UNSUPPORTED:AUDIO_OK));
        if(p==0 && n==331) {
            audio_iob_parent_window w={.parent_ticks=80,.group_ticks=80,.parent_busy_ticks=8,
                .advance_ticks=4,.phase_us=5000,.occupied_us=out.occupied_us,.before_us=1000,.after_us=500};
            audio_iob_parent_budget b={0};
            audio_iob_parent_phase_range r={0};
            assert(audio_iob_parent_phase_bounds(&w,&r)==AUDIO_OK && r.first_tick==20 && r.last_tick==54);
            assert(audio_iob_parent_measure(&w,&b)==AUDIO_OK && b.reservation_ticks==26);
            assert(b.start_us==4500 && b.end_us==7750 && b.after_slack_us==1750);
        }
        printf("%u %u %u %u %u %u\n",p,n,m.quarter_us,m.rounded_us,ticks,tested==AUDIO_OK);
    }
    return 0;
}
"""


class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report=b.review()

    def test_controller_and_fresh_member(self):
        r=self.report
        self.assertEqual(json.loads(json.dumps(r)),r)
        t=r['controller_tables']
        self.assertEqual([t[k] for k in ('mcs_byte','rate','polar_index','polar_factor')],[26,2,6,40])
        self.assertEqual(t['pilot_factors'],[16,18,20,17])
        self.assertEqual(t['instructions'],538)
        self.assertEqual(set(r['rom_byte_witnesses']),{'0xaed4e','0xaede0'})
        self.assertFalse(any(r[k] for k in b.NO))

    def test_p0_and_p2_separate(self):
        for p,native,ns,us,gap,std,time,delta,wire,phy in (
                (0,2,11,1152,223,11,4730,67,'be0adf00df00','1105'),
                (2,3,9,984,141,10,4046,-12,'ca088d008d00','11a5')):
            x=self.report[f'p{p}']
            self.assertEqual(x['first'],x['second'])
            self.assertEqual(x['predicted_b0'],dict(interval_us=250*ns,slots=[ns]*2,
                residual_us=[gap]*2,bytes_35_40=wire,bytes_48_49=phy))
            self.assertEqual([x['first'][k] for k in ('native_pilot','controller_us',
                             'required_ticks','rounded_margin_us')],[native,us,std,delta])
            self.assertEqual(x['standard'][-1]['blocks'],[2,2,1,1,3])
            self.assertEqual(x['standard'][-1]['quarter_us'],time)
            self.assertEqual(x['standard_bound_fits'],p==0)
        self.assertEqual([(q['storage_bytes'],q['required_ticks']) for q in self.report['p2']['standard']],
                         [(324,9),(330,9),(331,10)])

    def test_compare_bound_fields_only(self):
        for p in (0,2):
            d=b.compare_b0(fixture(p),pilot=p)
            self.assertTrue(d['prediction_match'])
            self.assertEqual(d['p0_schedule_fields_only'],p==0)
            self.assertFalse(d['actual_mcs_proven'] or d['may_start'])
            self.assertTrue(d['external_identity_required'])
            self.assertEqual(d['observed']['capacity_time_us'],[1152 if p==0 else 984]*2)
            self.assertFalse(b.compare_b0(fixture(p),pilot=2-p)['prediction_match'])

    def test_independent_fields_and_padding(self):
        with patch.object(b,'review',return_value=self.report):
            for i in (8,15,20,21,22,31,32,33,34,35,36,37,38,39,40,41,42,44,45,47,
                      48,49,50,54,56,57,58,59):
                f=fixture(0)
                f[i]^=0x80 if i in (57,59) else 1
                d=b.compare_b0(f)
                self.assertFalse(d['prediction_match'] or d['p0_schedule_fields_only'],i)
            x=fixture(2)
            x[35:41]=bytes.fromhex('c4090a010a01')  # Forced to 10 ticks per direction, leaving 266 us each
            x[42:48]=(x[35:37]+b'\x00')*2
            x[56]=0xa0
            x[58]=10
            q=b.compare_b0(x,pilot=2)
            self.assertFalse(q['prediction_match'] or q['p0_schedule_fields_only'])
            self.assertEqual(q['observed']['capacity_time_us'],[984,984])

    def test_invalid_inputs(self):
        f=fixture(0)
        for p in (True,False,None,-1,1,3,0.0):
            with self.assertRaises(ValueError):b.compare_b0(f,pilot=p)
        for raw in (None,[],f[:-1],f+b'x',bytes(60)):
            with self.assertRaises(ValueError):b.compare_b0(raw)

    def test_group_parameters_must_be_symmetric(self):
        original=b.ft2_read.profile(0)
        t=self.report['controller_tables']
        rows={(v['storage_bytes'],p):v for p in (0,2) for v in self.report[f'p{p}']['standard']}
        for i in (0,2,8,10,18,20,22,24,26,27,28,29,30,31,32,33,34,35):
            wrong=bytearray(original)
            wrong[i]^=1
            with patch.object(b.ft2_read,'profile',return_value=bytes(wrong)),self.assertRaises(ValueError):
                b.branches(0,t,rows)

    def test_fail_if_evidence_changes(self):
        original=b.read
        for path in (b.CODE/'0xaed4e.bin',b.CODE/'0xaede0.bin',b.HOST/'0xaede0.elf',
                     b.HOST/'receipt.json',b.AIR/'c-records.csv.gz',b.CORE/'audio_iob_airtime.c'):
            def corrupt(file,digest=None):
                raw=original(file,digest)
                if file!=path:return raw
                modified=bytes((raw[0]^1,))+raw[1:]
                if digest and hashlib.sha256(modified).hexdigest()!=digest:raise ValueError('bad hash')
                return modified
            with patch.object(b,'read',side_effect=corrupt),self.assertRaises(ValueError):
                b.review()

    def test_current_pure_c_airtime_and_slot_boundaries(self):
        # Host cc only, using the actual core and no SDK or project build.
        with tempfile.TemporaryDirectory() as td:
            src=Path(td)/'test.c'
            src.write_text(ORACLE)
            exe=Path(td)/'host'
            env=dict(os.environ,TMPDIR=td)
            subprocess.run(['/usr/bin/cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-ffunction-sections',
                 '-fdata-sections','-Wl,--gc-sections','-I',b.CORE,'-I',b.CORE.parent/'include',
                 src,b.CORE/'audio_iob_airtime.c',b.CORE/'audio_iob_budget.c','-o',exe],check=True,env=env,cwd=td)
            out=subprocess.check_output([exe],text=True,cwd=td).splitlines()
        expected=[]
        for p in (0,2):
            case=self.report[f'p{p}']
            for row in case['standard']:
                expected.append([p,row['storage_bytes'],row['quarter_us'],row['rounded_us'],row['required_ticks'],
                                 int(row['required_ticks']<=case['first']['ticks'])])
        self.assertEqual([list(map(int,line.split())) for line in out],expected)


if __name__=='__main__':
    unittest.main(verbosity=2)
