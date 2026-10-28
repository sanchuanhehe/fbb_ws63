"""Shared, versioned UART mapping for the two explicitly authorized boards."""
import json
import os
from pathlib import Path

AUTHORIZED = {'23121301', '23121305'}


def load_devices(output=None):
    source = Path(os.environ.get('WS63_DEVICES', Path(__file__).with_suffix('.json')))
    mapping = json.loads(source.read_text())
    if set(mapping) != AUTHORIZED:
        raise ValueError('device mapping must contain exactly 23121301 and 23121305')
    ports = [mapping[sn].get('uart') for sn in sorted(mapping)]
    if any(not isinstance(p, str) or not p.startswith('/dev/') for p in ports) or len(set(ports)) != 2:
        raise ValueError('two distinct absolute /dev UART paths required')
    if output is not None:
        (Path(output) / 'devices.json').write_text(json.dumps(mapping, indent=2) + '\n')
    return mapping
