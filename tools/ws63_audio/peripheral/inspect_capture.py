#!/usr/bin/env python3
"""Inspect raw DSLogic LA_CROSS_DATA, not an automatic GPIO identity verdict."""
import argparse
import json
from pathlib import Path
import numpy as np


def inspect(path, channels=32, rate=1_000_000):
    size = path.stat().st_size
    if not size or size % (channels * 8):
        raise ValueError('empty/truncated cross-channel data')
    raw = np.memmap(path, dtype='u1', mode='r').reshape(-1, channels, 8)
    result = {'raw_bytes': size, 'sample_rate': rate,
              'samples': size * 8 // channels, 'gpio_mapping_verified': False, 'channels': []}
    for channel in range(channels):
        bits = np.unpackbits(raw[:, channel, :].reshape(-1), bitorder='little')
        edges = np.flatnonzero(bits[1:] != bits[:-1]) + 1
        result['channels'].append({'channel': channel, 'initial': int(bits[0]),
                                   'high_samples': int(bits.sum()), 'edge_count': len(edges),
                                   'first_edge_samples': edges[:64].tolist()})
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('raw', type=Path)
    a = p.parse_args()
    print(json.dumps(inspect(a.raw), indent=2))
