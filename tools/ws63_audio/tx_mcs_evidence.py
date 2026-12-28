#!/usr/bin/env python3
"""Selected ELF edges and retired owned TXPD evidence; no device or RF verdict."""
import hashlib
from pathlib import Path
from build_audio import cold_control_call_witness
from pcm_profile import tx_mcs_policy
from secure_pcm_evidence import _row
from wake_budget_evidence import _body, _sites


def linked(build):
    import json
    build=Path(build)
    m=json.loads((build/'manifest.json').read_text());revision=tx_mcs_policy(m)
    assembly=(build/'linked.asm').read_text()
    checks={'image_hash':hashlib.sha256((build/'ws63-audio.elf').read_bytes()).hexdigest()==m['files']['ws63-audio.elf']['sha256']}
    if revision:
        checks.update(original_programmer_calls_owner=cold_control_call_witness(assembly,
            'evt_task_gle_iob_prog_tx_node','evt_task_gle_iob_fill_txpd'),
            owner_calls_original_fill=cold_control_call_witness(assembly,
            'evt_task_gle_iob_fill_txpd','native_evt_task_gle_iob_fill_txpd'))
        body=_body(assembly,'evt_task_gle_iob_prog_tx_node')
        positions=[_sites(body,n) for n in ('evt_task_gle_iob_fill_txpd','list_tail','list_insert_back')]
        checks['fill_before_original_queue']=all(len(p)==1 for p in positions) and positions[0][0]<positions[1][0]<positions[2][0]
        overlay=json.loads((build/'controller-overlay/manifest.json').read_text())
        checks['pinned_fill_alias']=overlay.get('tx_mcs_version')==1
        raw=(build/'ws63-audio.bin').read_bytes()
        checks['retired_TX_PHY_record_linked']=b'TX_PHY version=1 ' in raw
    else:
        checks['default_has_no_owner_fill_call']=not cold_control_call_witness(assembly,
            'evt_task_gle_iob_fill_txpd','native_evt_task_gle_iob_fill_txpd')
    return dict(version=revision,checks=checks,observation_pass=all(checks.values()),
        scope='selected final ELF edges/order and image identity; not CFG, hardware scheduling, per-PDU RF or MIC proof',full_acceptance=False)


def observation(data,manifest,envelope):
    revision=tx_mcs_policy(manifest)
    stock=manifest.get('vendor_ft2_p0') is True
    expected=10 if stock else 11 if revision else 2
    mask=63 if stock else 15
    phy=_row(data,'TX_PHY','version generation checked applied faults before after irq','PCM')
    ledger=_row(data,'TX_LEDGER','generation programmed','PCM')
    checks={'envelope_complete':envelope.get('observation_pass') is True,
            'ledger':ledger is not None,'record':False,'descriptor':False}
    captures=envelope.get('captures',{})
    try:
        pd=bytes.fromhex(captures['5'])
        checks['descriptor']=len(pd)==28 and (pd[18]&mask)==expected
    except (KeyError,TypeError,ValueError,AssertionError):pass
    if revision:
        checks['record']=bool(phy and ledger and phy['version']==1 and phy['generation']==ledger['generation'] and
            phy['checked']>0 and phy['applied']>=ledger['programmed']>0 and phy['faults']==phy['irq']==0 and
            0<=phy['before']<=255 and 0<=phy['after']<=255 and
            phy.get('scope')=='owned-construction-not-RF' and (phy['before']&mask)==2 and (phy['after']&mask)==expected and
            (phy['before']&240)==(phy['after']&240))
    else:
        checks['record']=phy is None and b'[AUDIOPCM] TX_PHY ' not in data
    return dict(version=revision,checks=checks,record=phy,observation_pass=all(checks.values()),
        scope='retired own counters and one bounded final TXPD; not every air packet, PHY decoding, MIC, callback delivery or latency',full_acceptance=False)
