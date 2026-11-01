#!/usr/bin/python3
"""libvirt emulator entry: pinned QEMU, one physical WS73E, retained lab lock.

The generated launcher supplies CONFIG as argv[1]; remaining args belong to
libvirt/QEMU. Capability probes run without a lab lease. A real guest launch
must match the fixed UUID and guarded USB specification exactly.
"""
import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys


def validate_launch(config, args):
    if '-uuid' not in args or args[args.index('-uuid') + 1] != config['uuid']:
        raise ValueError('Unexpected or missing guest UUID')
    devices = [args[i+1] for i, a in enumerate(args[:-1]) if a == '-device']
    usb = [d for d in devices if 'usb-host' in d]
    if len(usb) != 1:
        raise ValueError('Expected exactly one WS73E')
    device = json.loads(usb[0])
    required = {'driver': 'usb-host', 'id': 'ua-ws73e', 'hostbus': 1,
                'hostport': '2.1.3', 'hostaddr': 0, 'port': '1',
                'guest-reset': False, 'guest-resets-all': False,
                'kernel-driver-detach': False, 'host-reset': False, 'host-retry': False}
    for key, value in required.items():
        if key not in device or device[key] != value or type(device[key]) is not type(value):
            raise ValueError('Missing or unexpected USB setting: ' + key)
    if config['usb_port'] != '1-2.1.3':
        raise ValueError('Only explicitly assigned physical WS73E is supported')


def acquire(config):
    lock = os.open(config['lab_lock'], os.O_RDWR | os.O_NOFOLLOW)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        device = Path('/sys/bus/usb/devices') / config['usb_port']
        if (device/'idVendor').read_text().strip() != 'ffff' or (device/'idProduct').read_text().strip() != '3733':
            raise ValueError('WS73E port identity changed')
        if (device/'serial').read_text().strip() != config['usb_serial']:
            raise ValueError('WS73E serial differs from the migration inventory')
        for interface in device.resolve().parent.glob(device.name + ':*'):
            if (interface/'driver').exists():
                raise ValueError('WS73E interface already has a host driver; refusing detach')
        bus, address = [(device / field).read_text().strip() for field in ('busnum', 'devnum')]
        if (int(bus), int(address)) != (config['usb_bus'], config['usb_address']):
            raise ValueError('USB bus address changed; refresh libvirt source address while stopped')
        node = Path(f'/dev/bus/usb/{int(bus):03d}/{int(address):03d}')
        if not os.access(node, os.R_OK | os.W_OK):
            raise ValueError(f'WS73E requires read/write permission on {node}')
        record = {'pid': os.getpid(), 'action': 'gtte-libvirt-ws73e',
                  'build_dir': config['vm_directory'],
                  'started_at': datetime.datetime.now(datetime.timezone.utc).isoformat()}
        os.ftruncate(lock, 0)
        os.write(lock, (json.dumps(record) + '\n').encode())
        os.set_inheritable(lock, True)
        return lock
    except BaseException:
        os.close(lock)
        raise


def main():
    config = json.loads(Path(sys.argv[1]).read_text())
    args = sys.argv[2:]
    binary = Path(config['qemu'])
    if hashlib.sha256(binary.read_bytes()).hexdigest() != config['qemu_sha256']:
        raise ValueError('Pinned guarded QEMU changed')
    if '-name' in args and args[args.index('-name')+1].split(',')[0] == 'guest=' + config['name']:
        validate_launch(config, args)
        lock = acquire(config)
        # Preserve the same open-file-description inside QEMU, so the native
        # laboratory tools see the lease for the whole VM/USB lifetime.
        args += ['-add-fd', f'fd={lock},set=27113,opaque=gtte-libvirt-ws73e']
    elif '-uuid' in args:
        raise ValueError('Unexpected real guest launch through GT-TE emulator')
    os.execv(str(binary), [str(binary), '-L', config['qemu_data'], *args])


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError) as error:
        print(f'GT-TE libvirt emulator: {error}', file=sys.stderr)
        raise SystemExit(1)
