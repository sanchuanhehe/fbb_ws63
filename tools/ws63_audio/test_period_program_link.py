"""Synthetic instruction-boundary/link counterexamples, never hardware evidence."""
import unittest
from build_audio import period_program_link

PAIRS=(('evt_task_gle_iob_start_cbk','period_install'),
       ('evt_task_gle_iob_start_cbk','period_programmed'),
       ('period_install','ws63_native_schedule_read'),
       ('period_install','ws63_native_event_check'),
       ('period_install','ws63_native_iob_tx_live'),
       ('period_programmed','period_fields'),
       ('period_fields','ws63_native_schedule_read'))

def assembly():
    rows={}
    for a,b in PAIRS:rows.setdefault(a,[]).append(b)
    names=list(dict.fromkeys([n for pair in PAIRS for n in pair]))
    addresses={name:0x100+i*0x100 for i,name in enumerate(names)};parts=[]
    for a in names:
        values=rows.get(a,[]);start=addresses[a];parts.append(f'{start:08x} <{a}>:\n')
        for j,b in enumerate(values):parts.append(f'  {start+j*4:x}: 12345678 jal ra,{addresses[b]:x} <{b}>\n')
        parts.append('\n')
    return ''.join(parts)

class PeriodLink(unittest.TestCase):
    def test_complete_positive_paths_keep_unregistered_scope(self):
        r=period_program_link(assembly());self.assertTrue(all(r['checks'].values()))
        self.assertFalse(r['protocol_owner_registered']);self.assertFalse(r['hardware_acceptance'])
    def test_missing_data_or_reference_in_other_function_does_not_count(self):
        data=assembly()
        for a,b in PAIRS:
            body=data.split(f'<{a}>:\n')[1].split('\n\n')[0]
            line=next(l+'\n' for l in body.splitlines() if f'<{b}>' in l and 'jal ra' in l)
            for replacement in ('',line.replace('jal ra,',' .word '),'\n00000800 <foreign>:\n'+line):
                with self.assertRaises(RuntimeError):period_program_link(data.replace(line,replacement,1))

if __name__=='__main__':unittest.main()
