#!/usr/bin/env python3
"""Offline, finite-band known-sync search for the frozen normal IOB capture.

No target, SSH, factory commands, expected PCM or CRC-driven synchronization.
Reuse the reference PHY model; freeze its exact Python sources before import.
This version deliberately stops before data decoding: the reused FT2 decoder
requires confirmed no-whitening, which this normal encrypted link has not proven.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sync_hypotheses(phy):
    """Four explicit SED serialization hypotheses, not a syncword brute force."""
    words = [phy['sync' + str(i)] for i in range(4)]
    if any(type(w) is not int or not 0 <= w < 65536 for w in words):
        raise ValueError('four actual SED sync halfwords required')
    result = {}
    for reverse_words in (False, True):
        for reverse_bits in (False, True):
            seq = words[::-1] if reverse_words else words
            if reverse_bits:
                seq = [int(f'{w:016b}'[::-1], 2) for w in seq]
            name = f'word_reverse{int(reverse_words)}_bit_reverse{int(reverse_bits)}'
            result[name] = sum(w << (16 * i) for i, w in enumerate(seq))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment', type=Path)
    p.add_argument('model', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--frozen-model',action='store_true',help='model argument is an earlier hash-indexed offline-sync review; reuse exact sources')
    p.add_argument('--rounds',type=int,nargs='+',choices=(1,2,3,4))
    p.add_argument('--labels',nargs='+',help='explicit capture subset frozen before search; no CRC-based selection')
    a = p.parse_args()
    import numpy as np
    a.output.mkdir(exist_ok=False)
    frozen = a.output / 'model/nearlink_sdr'
    frozen.mkdir(parents=True)
    sources = {}
    prior=json.loads((a.model/'inputs.json').read_text()) if a.frozen_model else None
    source_root=a.model/('model/nearlink_sdr' if a.frozen_model else 'src/nearlink_sdr')
    for path in sorted(source_root.rglob('*.py')):
        rel = path.relative_to(source_root)
        if prior and prior['model_sources'].get(str(rel))!=sha(path):raise ValueError('frozen model source changed')
        dst = frozen / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dst)
        sources[str(rel)] = sha(dst)
    if not sources or prior and sources!=prior['model_sources']:raise ValueError('complete exact model source inventory required')
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(frozen.parent))
    from nearlink_sdr.phy.psk import PSKModulator, acquire_psk_capture
    (a.output / 'driver.executed.py').write_bytes(Path(__file__).read_bytes())
    manifest = dict(model_commit=prior['model_commit'] if prior else subprocess.check_output(
        ['git', '-C', str(a.model), 'rev-parse', 'HEAD'], text=True).strip(),
        model_status=prior['model_status'] if prior else subprocess.check_output(
        ['git', '-C', str(a.model), 'status', '--porcelain=v1'], text=True),
        frozen_model_review_sha256=sha(a.model/'inputs.json') if prior else None,
        selected_rounds=a.rounds,selected_labels=a.labels,
        model_sources=sources, command=sys.argv, numpy=np.__version__,
        frequency_offsets_hz=list(range(-3000000, 3000001, 1000000)),
        symbol_hz=4000000, sample_hz=16000000, energy_window_symbols=16,
        timing_subdivisions=1, sync_threshold=.85,
        selection='energy and maximum known-sync differential correlation only; no payload/CRC',
        limits=['finite 10MHz analog bandwidth, not full hopping',
                'RF passband, gain and sample-loss uncertainty not corrected',
                'four SED serialization hypotheses, not proven on-air order',
                'no data decode without verified normal-link whitening contract',
                'no per-packet TX/RF/RX join from timing or similar payload'])
    write = lambda n, v: (a.output / n).write_text(json.dumps(v, indent=2) + '\n')
    write('inputs.json', manifest)

    def iq(path):
        raw = np.fromfile(path, dtype='<i2').reshape(-1, 2)
        return raw[:, 0].astype(np.float64) + 1j * raw[:, 1]

    rows = []
    for rpath in sorted(a.experiment.glob('round-*/result.json')):
        r = json.loads(rpath.read_text())
        if a.rounds and r['plan']['index'] not in a.rounds:continue
        campaign = json.loads((Path(r['campaign']) / 'control-result.json').read_text())
        phys = [b['timing']['body_policy']['PSK_native']['phy'] for b in campaign['boards'].values()]
        hypotheses = sync_hypotheses(phys[0])
        if any(sync_hypotheses(v) != hypotheses for v in phys):
            raise ValueError('paired actual sync mismatch')
        state = json.loads((rpath.parent / 'receiver/receiver.json').read_text())
        controls = [c for c in state['captures'] if c['label'] in ('pre', 'post')]
        if r.get('precontrol_reused'):
            controls.insert(0, r['precontrol_reused'])
        if not controls or not all(c['complete'] and sha(c['local_path']) == c['summary']['sha256'] for c in controls):
            raise ValueError('quiet control provenance missing')
        q = np.concatenate([iq(c['local_path']) for c in controls])
        for capture in state['captures']:
            if not capture['label'].startswith(('media-','prearm-')) or a.labels and capture['label'] not in a.labels:
                continue
            path = Path(capture['local_path'])
            if not capture['complete'] or sha(path) != capture['summary']['sha256']:
                raise ValueError('IQ identity/integrity failure')
            x = iq(path)
            t = np.arange(len(x)) / 16000000
            tq = np.arange(len(q)) / 16000000
            record = dict(round=r['plan'], label=capture['label'], input=str(path),
                sha256=sha(path), actual_rf=state['actual'], samples=len(x),
                duration_s=len(x)/16000000, controls=controls,
                raw_integrity=capture['summary'], actual_phy=phys,
                hypotheses={k:f'{v:016x}' for k,v in hypotheses.items()}, searches=[])
            # Large fixed envelope arrays are already in raw_integrity above;
            # preserve them in the raw receiver JSON, not duplicate here.
            record['raw_integrity'] = {k:v for k,v in capture['summary'].items() if k != 'envelope_power_codes2'}
            record['controls'] = [{k:c[k] for k in ('label','local_path','complete')} |
                {'sha256':c['summary']['sha256']} for c in controls]
            for offset in manifest['frequency_offsets_hz']:
                shifted = x * np.exp(-2j*np.pi*offset*t)
                quiet = q * np.exp(-2j*np.pi*offset*tq)
                for name, word in hypotheses.items():
                    sync = PSKModulator('QPSK', sps=1).map_symbols(np.array(
                        [(word >> i) & 1 for i in range(64)]))
                    result = acquire_psk_capture(shifted, quiet, 16000000, 4000000,
                        sync, timing_subdivisions=1, energy_window_symbols=16)
                    counts = collections.Counter(b['status'] for b in result['bursts'])
                    for b in result['bursts']:
                        symbols = b.pop('symbols', None)
                        if symbols is not None:
                            # Preserve independently acquired symbols for later
                            # version-controlled header/data decoder work.
                            filename = f"r{r['plan']['index']}-{capture['label']}-{offset}-{name}-{b['start_raw']}.npy"
                            np.save(a.output / filename, symbols)
                            b.update(symbols_file=filename, symbols_sha256=sha(a.output/filename),
                                     decoded=False, status='sync_only_no_whitening_contract')
                    result.update(offset_hz=offset, sync_hypothesis=name, counts=dict(counts))
                    record['searches'].append(result)
                    print(r['plan']['index'], capture['label'], offset, name, dict(counts), flush=True)
            filename = f"round-{r['plan']['index']:02d}-{capture['label']}.json"
            write(filename, record)
            rows.append(dict(round=r['plan']['index'], label=capture['label'], detail=filename,
                synchronized=sum(s['counts'].get('synchronized_unparsed',0) for s in record['searches'])))
            write('progress.json', rows)
    write('summary.json', dict(captures=rows, RF_packets_CRC_decoded=0,
        exact_TX_RF_RX_joins=0, unique_envelope_owner_proven=False,
        full_acceptance=False, goal_complete=False))


if __name__ == '__main__':
    main()
