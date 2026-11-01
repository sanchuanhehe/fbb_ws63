#!/usr/bin/python3
"""Refresh persistent USB bus/address after replug, only while GT-TE is off.

Physical port AND serial must match. Does not reset USB, start a VM or load firmware.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as E

URI = 'qemu:///system'
NAME = 'sparklink-gtte-jammy'
Q = 'http://libvirt.org/schemas/domain/qemu/1.0'
E.register_namespace('qemu', Q)


def update_address(xml, bus, address):
    root = E.fromstring(xml)
    if root.findtext('name') != NAME:
        raise ValueError('Unexpected domain')
    devices = [d for d in root.findall('./devices/hostdev')
               if d.find('alias') is not None and d.find('alias').get('name') == 'ua-ws73e']
    if len(devices) != 1:
        raise ValueError('Expected exactly one WS73E hostdev')
    source = devices[0].find('source')
    if (source.find('vendor').get('id'), source.find('product').get('id')) != ('0xffff', '0x3733'):
        raise ValueError('Unexpected USB identity')
    source.find('address').set('bus', str(bus))
    source.find('address').set('device', str(address))
    E.indent(root)
    return E.tostring(root, encoding='unicode')+'\n'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runtime', type=Path, default=Path('/var/lib/libvirt/images/sparklink-gtte-runtime'))
    a = p.parse_args()
    config = json.loads((a.runtime/'config.json').read_text())
    env = dict(os.environ, LC_ALL='C')
    def virsh(*args):
        return subprocess.check_output(['virsh', '-c', URI, *args], text=True, env=env)
    with open(config['lab_lock'], 'r+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if virsh('domstate', NAME).strip() != 'shut off':
            raise ValueError('GT-TE must be shut off')
        if config['usb_port'] != '1-2.1.3':
            raise ValueError('Unexpected physical port')
        dev = Path('/sys/bus/usb/devices')/config['usb_port']
        actual = [(dev/x).read_text().strip() for x in ('idVendor', 'idProduct', 'serial')]
        if actual != ['ffff', '3733', config['usb_serial']]:
            raise ValueError('Physical port or serial does not match the assigned WS73E')
        bus, address = [int((dev/x).read_text()) for x in ('busnum', 'devnum')]
        current = virsh('dumpxml', NAME, '--inactive')
        if E.fromstring(current).findtext('uuid') != config['uuid']:
            raise ValueError('Unexpected UUID')
        updated = update_address(current, bus, address)
        with tempfile.NamedTemporaryFile(mode='w', suffix='.xml') as xml:
            xml.write(updated); xml.flush()
            virsh('define', xml.name)
        # Domain first: an interrupted update fails closed at the emulator's
        # address check. Write in place to retain the installed SELinux labels.
        config.update(usb_bus=bus, usb_address=address)
        (a.runtime/'config.json').write_text(json.dumps(config, indent=2)+'\n')
        (a.runtime/'domain.xml').write_text(updated)
        print(f'Persisted WS73E 1-2.1.3 -> USB {bus}/{address}; VM remains off')


if __name__ == '__main__':
    main()
