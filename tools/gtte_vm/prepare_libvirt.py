#!/usr/bin/python3
"""Prepare a system libvirt domain; does not start it or transfer disk images."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import xml.etree.ElementTree as E

Q = 'http://libvirt.org/schemas/domain/qemu/1.0'
E.register_namespace('qemu', Q)
PIN = '05a3b654eb2801ed1ddb60fc6c6fa9bd5cd48eefa8194f999170eab90b26185a'
GUARDS = ('guest-reset', 'guest-resets-all', 'kernel-driver-detach', 'host-reset', 'host-retry')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('vm_directory', type=Path)
    p.add_argument('output', type=Path, help='empty runtime directory, normally a dedicated libvirt directory pool')
    p.add_argument('--disk', type=Path, required=True, help='flattened system disk in the default pool')
    a = p.parse_args(); vm = a.vm_directory.resolve(); out = a.output.resolve()
    data = json.loads((vm/'vm.json').read_text())
    if data['name'] != 'sparklink-gtte-jammy' or data['directory'] != str(vm):
        raise ValueError('Unexpected VM')
    binary = vm/'qemu/qemu-system-x86_64'
    if hashlib.sha256(binary.read_bytes()).hexdigest() != PIN:
        raise ValueError('Unreviewed QEMU')
    dev = Path('/sys/bus/usb/devices/1-2.1.3')
    if [(dev/x).read_text().strip() for x in ('idVendor', 'idProduct')] != ['ffff', '3733']:
        raise ValueError('Unexpected USB')
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError('Runtime directory must be empty')
    shutil.copytree(vm/'qemu', out/'qemu')
    shutil.copytree('/usr/share/qemu/keymaps', out/'qemu/data/keymaps')
    config = dict(name=data['name'], uuid=data['uuid'], vm_directory=str(out),
                  qemu=str(out/'qemu/qemu-system-x86_64'), qemu_data=str(out/'qemu/data'),
                  qemu_sha256=PIN, usb_port='1-2.1.3', usb_serial=(dev/'serial').read_text().strip(),
                  usb_bus=int((dev/'busnum').read_text()), usb_address=int((dev/'devnum').read_text()),
                  lab_lock=str(vm.parents[3]/'.dev/ws73-lab.lock'))
    (out/'config.json').write_text(json.dumps(config, indent=2)+'\n')
    shutil.copyfile(Path(__file__).with_name('emulator.py'), out/'emulator.py')
    launcher = out/'qemu-system-x86_64'
    launcher.write_text('#!/bin/sh\nexec /usr/bin/python3 '+shlex.quote(str(out/'emulator.py'))+' '+shlex.quote(str(out/'config.json'))+' "$@"\n')
    launcher.chmod(0o755)
    d = E.Element('domain', type='kvm')
    def add(parent, tag, text=None, **attrs):
        x = E.SubElement(parent, tag, attrs); x.text = text; return x
    add(d, 'name', data['name']); add(d, 'uuid', data['uuid'])
    add(d, 'description', 'GT-TE Ubuntu22, qemu:///system. Pinned guarded QEMU; WS73E physical port 1-2.1.3 and serial validated before start. No RF qualification implied.')
    add(d, 'memory', str(data['memory_mib']), unit='MiB'); add(d, 'vcpu', str(data['cpus']))
    os = add(d, 'os'); add(os, 'type', 'hvm', arch='x86_64', machine='pc-q35-9.2')
    features = add(d, 'features'); add(features, 'acpi'); add(features, 'apic')
    add(d, 'cpu', mode='host-passthrough', migratable='off')
    add(d, 'clock', offset='utc')
    for event, action in [('on_poweroff', 'destroy'), ('on_reboot', 'restart'), ('on_crash', 'destroy')]:
        add(d, event, action)
    devices = add(d, 'devices'); add(devices, 'emulator', str(launcher))
    disk = add(devices, 'disk', type='file', device='disk'); add(disk, 'driver', name='qemu', type='qcow2')
    add(disk, 'source', file=str(a.disk.resolve())); add(disk, 'target', dev='vda', bus='virtio'); add(disk, 'boot', order='1')
    # Seed/input ISOs were installation media; installed guest does not require them.
    add(devices, 'controller', type='usb', model='qemu-xhci', ports='1')
    nic = add(devices, 'interface', type='user'); add(nic, 'mac', address=data['nic_mac'])
    add(nic, 'model', type='virtio'); add(nic, 'backend', type='passt')
    add(nic, 'ip', family='ipv4', address='10.0.2.15', prefix='24')
    forward = add(nic, 'portForward', proto='tcp', address='127.0.0.1')
    add(forward, 'range', start='22273', to='22'); add(forward, 'range', start='28089', to='8089')
    hostdev = add(devices, 'hostdev', mode='subsystem', type='usb', managed='no')
    source = add(hostdev, 'source'); add(source, 'vendor', id='0xffff'); add(source, 'product', id='0x3733')
    add(source, 'address', bus=str(config['usb_bus']), device=str(config['usb_address']))
    add(hostdev, 'alias', name='ua-ws73e'); add(hostdev, 'address', type='usb', bus='0', port='1')
    serial = add(devices, 'serial', type='pty'); add(serial, 'target', port='0')
    console = add(devices, 'console', type='pty'); add(console, 'target', type='serial', port='0')
    graphics = add(devices, 'graphics', type='vnc', autoport='yes'); add(graphics, 'listen', type='address', address='127.0.0.1')
    video = add(devices, 'video'); add(video, 'model', type='vga')
    override = add(d, '{'+Q+'}override')
    device = add(override, '{'+Q+'}device', alias='ua-ws73e')
    frontend = add(device, '{'+Q+'}frontend')
    for name in GUARDS:
        add(frontend, '{'+Q+'}property', name=name, type='bool', value='false')
    add(frontend, '{'+Q+'}property', name='hostdevice', type='remove')
    add(frontend, '{'+Q+'}property', name='hostbus', type='unsigned', value='1')
    add(frontend, '{'+Q+'}property', name='hostport', type='string', value='2.1.3')
    add(frontend, '{'+Q+'}property', name='hostaddr', type='unsigned', value='0')
    E.indent(d); E.ElementTree(d).write(out/'domain.xml', encoding='unicode', xml_declaration=True)
    print(out/'domain.xml')


if __name__ == '__main__':
    main()
