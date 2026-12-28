"""PH01 to EDGE. Offline preparation and verification only."""
import json
import sys

import ft2_media_bind as bind
from ft2_media_bind import ph as prior, prev as previous
from ft2_phase_release import (rs,g,ART,START,PAGE,SIZE,PAGES,CONTROLLER,need,fields,read,sha,
                               _pin,_profile,up,boot,boot_receipt)

BUILD=ART/'hi3372-ft2-edge-sdk-20261228'
ROOT=ART/'hi3372-ft2-edge-g-install-20261228'
W=ART/'hi3372-ft2-edge-20261228'
PACK=ROOT/'verified-pack'
PRIOR=prior.ROOT
PRIOR_INPUTS=ART/'hi3372-ft2-phase-result-20261228/input.sha256'
PRIOR_SEAL='897b9036c9094a4621e61cfe41022fb43457158adc4fb9bd632300ab25c1b5cf'
PRIOR_PLAN='70f32cea5995044f37357ce63454a52c25410c57bf0b7b2a00c1e79b88df23b2'
BEFORE,RESTORE,RESTORE_TARGET=prior.FULL,prior.INSTALL,'FT2_PHASE'
# Pin the SDK, physical image and independently checked package only after review.
SEAL='d09ac151148a226dc2f7eca5bbc7b0541e7971f075d812a0d904502cf46053af'
ELF='1476b9cdad657709171d1f6162af4df002bc0d375a363b9e53b3bd2a70d93422'
SIGNED='6a2177ccdc1d5279f9f1fd01ddc05ebcc00ea0fe19b6a5516c7993524a620bff'
AUDIT='255bcc760fd33dca481731e318d251089f0e31656eb96bd717fbfc4400e3957b'
MANIFEST='1000793a19dcba4114f44e2a453b57752f96f5fdea5579382e5f5634e61482f4'
LENGTH=1216208
FULL='472cc40dbaf3a9584900c171b09720e1d61cfe3f0bbba85ad0fcf5cd913b1fd9'
INSTALL='2fa8de257a07b1e79c046ef60677c8f96a6f3baa123891c7b9a1bbde3e45accf'
PROBE=dict(version=2,bytes=248,symbol='hi3372_restart_probe',attempts=2,
           limit_us=2000,second_window_only=True)


def manifest():
    m=json.loads(read(BUILD/'bounded/manifest.json',_pin(MANIFEST)))
    fields(m['output'],**{'application.elf':_pin(ELF),'application_signed.bin':_pin(SIGNED)})
    fields(m['tx_dispatch'],link_sha256=_pin(AUDIT))
    fields(m['stock_peer_phy_control'],frame=1,bandwidth=1,mcs=6,pilot=0,scope='pre_installation')
    fields(m['ft2_events'],version=1,bytes=96,diagnostic_only=True,symbol='hi3372_ft2_events',dli=[97,98])
    fields(m['ft2_sed'],version=2,bytes=96,points=4,symbol='hi3372_ft2_sed',
           first_window_only=True,diagnostic_only=True)
    fields(m['first_phase'],version=1,bytes=536,symbol='hi3372_first_phase',
           first_window_only=True,points=[1,9,250,270,290],lead_us=400000)
    fields(m['restart_probe'],**PROBE)
    need(type(LENGTH) is int and SIZE-PAGE<LENGTH<=SIZE and not LENGTH%16,'wrong EDGE length')
    fields(m['restart_slots'],sectors=297,tail_bytes=SIZE-LENGTH,signed_bytes=LENGTH)
    native=json.loads(read(BUILD/'second-audit.json',AUDIT))['native_layout']
    for key in ('ft2_events','ft2_sed','first_phase','restart_probe'):
        row=m[key]
        fields(native[row['symbol']],size=row['bytes'])
    return m


_pack=bind.packaging(sys.modules[__name__],prior)
predecessor_files,baseline,images=_pack.predecessor_files,_pack.baseline,_pack.images
d,_files,audit,transfer=_pack.d,_pack._files,_pack.audit,_pack.transfer
prepare,check,arguments=_pack.prepare,_pack.check,_pack.arguments
