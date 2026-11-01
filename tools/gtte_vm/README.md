# GT-TE system libvirt adapter

Uses `qemu:///system`, the existing `default` storage pool, and a flattened
`/var/lib/libvirt/images/sparklink-gtte-jammy.qcow2`. Runtime files reside in the
separate directory pool `/var/lib/libvirt/images/sparklink-gtte-runtime`.
See `docs/ws63_audio/gtte-vm-setup.txt` for the migration evidence and boundaries.

Dependencies: Python 3 standard library, virsh/libvirt, qemu-img, SELinux chcon,
POSIX ACL tools, installed QEMU keymaps, the pinned guarded QEMU from the existing
GT-TE manifest. The native shared WS73 laboratory lock remains authoritative.
No keys, licenses, VM disks or generated runtime configuration belong in Git.

- `prepare_libvirt.py OLD_VM EMPTY_RUNTIME --disk FLATTENED_DISK`: verifies the
  pinned QEMU and USB identity, copies runtime files, writes the launcher and domain
  XML. Does not create/copy the system disk, define/start a domain or attach USB.
  Runtime directory must be empty. Requires write access to its destination.
- `emulator.py`: installed launcher backend, not an interactive tool. Validates
  UUID, every USB guard, physical port, serial and current bus/address; takes the
  existing shared lab lease and retains it inside QEMU. Rejects occupied hardware,
  host driver binding or stale addressing. Capability probes do not take a lease.
- `refresh_usb.py`: after host reboot/replug changes USB enumeration, run while
  this VM is off. Checks port AND serial, takes the shared lease, updates only the
  persistent hostdev bus/address and matching runtime inventory. Does not start,
  reset, flash, detach a host driver or acquire another board. If interrupted,
  rerun while off; the emulator fails closed until config and device agree.

```sh
python3 -m unittest discover -s tools/gtte_vm -v
virsh -c qemu:///system list --all
virsh -c qemu:///system shutdown sparklink-gtte-jammy
# Wait for domstate to report 'shut off', then refresh only if address changed:
python3 tools/gtte_vm/refresh_usb.py
virsh -c qemu:///system start sparklink-gtte-jammy
```

Start/shutdown affect the dedicated guest and assigned WS73E. Never run the old
standalone launcher or hot-add another copy of the hostdev. USB QEMU overrides are
validated at cold start; arbitrary virt-manager USB edits/hotplug are outside this
adapter's contract. Host boot autostart is intentionally not enabled: starting the
VM takes the exclusive laboratory USB lease. Persistent domain configuration and
GT-TE service autostart inside the guest are enabled.

Migration recipe: stop standalone VM, flatten its backing chain with
`qemu-img convert -O qcow2`, verify `qemu-img compare` and `qemu-img check`, create a
new volume in the default pool, `virsh vol-upload --sparse`, refresh the pool.
Create/build a dedicated directory pool for runtime files, generate configuration,
apply `qemu_exec_t` to both launcher and QEMU binary and `virt_content_t` to config,
Python and firmware/keymaps. Grant qemu traversal to the shared-lock parent and
read/write only to the existing lab lock. Do not disable SELinux. Define the XML,
verify guest license/USB and shutdown/start, then retire only the old definition.
The original image chain stays archived; never boot both copies of this identity.
