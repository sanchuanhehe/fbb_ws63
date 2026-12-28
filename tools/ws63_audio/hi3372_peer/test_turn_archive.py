"""Offline historical checks and deliberately synthetic negative byte witnesses."""
from pathlib import Path
import json
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import turn_archive as a



class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.art=Path.cwd()/'artifacts/ws63-audio'
        cls.before=a.prediction(cls.art)
        cls.image=b'Z'*(a.OLD_N+2560)    # memory-only length labels, no firmware
        cls.after=a.expected(cls.image, cls.before)
        cls.bound='ab'*32

    def test_archived_seals_and_preimage(self):
        self.assertEqual(a.sha(self.before),a.BEFORE)
        self.assertEqual(a.sha(self.before[:a.SPAN]),a.RS)
        self.assertEqual(self.after[a.SPAN:],self.before[a.SPAN:])
        self.assertEqual(self.after[len(self.image):a.SPAN],b'\xff'*(a.SPAN-len(self.image)))

    def test_length_and_extent(self):
        for n in (a.OLD_SPAN+1, a.OLD_N+4500, a.OLD_N+4544):
            a.one_more_page(n,a.SCOPE,a.READ_SCOPE)
        for n in (None,False,a.OLD_N,a.OLD_SPAN,a.SPAN+1,a.OLD_N+4608,a.SPAN+4096):
            self.assertRaises(ValueError,a.one_more_page,n,a.SCOPE,a.READ_SCOPE)
        self.assertRaises(ValueError,a.one_more_page,a.SPAN,[a.BASE,0x3cb000],[a.BASE,0x3cc000])
        self.assertRaises(ValueError,a.one_more_page,a.SPAN,a.SCOPE,a.SCOPE)
        self.assertRaises(ValueError,a.one_more_page,a.SPAN,[a.BASE+4096,0x3ca000],a.READ_SCOPE)

    def test_package_layout(self):
        d=self.art/'build-fangge-media-309-retained-start-20261228'
        p=(d/'ws63-audio-app.fwpkg').read_bytes()
        img=(d/'ws63-audio-sign.bin').read_bytes()
        a.package_layout(p,img,p[116:31940])
        for offset in (6,8,12,52,64,96,100,104,108,112,116,31924,31940):
            self.assertRaises(ValueError,a.package_layout,flip(p,offset),img,p[116:31940])

    def test_retirement_is_separate(self):
        for section,field,bad in [('lifecycle','t_normal_exit',False),('lifecycle','g_release',None),
               ('g_credit','paired',599),('t_credit','expired',1),('t_credit','free',1)]:
            r=json.loads((self.art/'hi3372-restart-slots-result-20261228/receipt.json').read_bytes())
            r[section][field]=bad
            self.assertRaises(ValueError,a.lifecycle,r)

def flip(data,pos):
    return data[:pos]+bytes([data[pos]^1])+data[pos+1:]


if __name__=='__main__':
    unittest.main(verbosity=2)
