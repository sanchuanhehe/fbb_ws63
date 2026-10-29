#!/usr/bin/env python3
"""Preserve pinned SSAP builder/registered-item ABI evidence; no device access."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from prepare_overlay import HOST_LIB, HOST_PIN, ROOT, TOOL
from provenance import repository_state

FUNCTIONS = (
    'check_property_info', 'ssaps_add_property_sync', 'sapi_ssaps_add_service',
    'ssapc_find_structure', 'ssapc_discovery_services_req', 'ssapc_discovery_services_decode',
    'sapi_ssaps_add_property', 'cs_add_property', 'cs_reg_service',
    'cs_server_reg_tree', 'cs_reg_character', 'cs_item_reg', 'cs_item_new',
    'cs_find_item_by_handle', 'cs_free_service_var', 'cs_free_properties',
    'uuid_check_std_base', 'ssapc_split_service_by_type.constprop.16', 'ssapc_discovery_service_rsp',
    'uuid_setu2', 'uuid_getu2', 'uuid_get', 'ssapc_create_service',
    'ssapc_internal_discovery_service_cbk', 'ssapc_encode_discovery_service.isra.12',
    'ssaps_read_req_handle', 'ssaps_read_req_cbk_handle', 'ssaps_read_by_uuid_req_handle',
    'ssaps_send_response', 'gle_ssaps_send_response', 'ssapc_read_req', 'ssapc_read_req_by_uuid',
    'uapi_ssaps_send_response', 'ssaps_send_user_response',
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='fresh artifacts/ws63-audio directory')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('.', '..'):
        parser.error('fresh single directory name required')
    if hashlib.sha256(HOST_LIB.read_bytes()).hexdigest() != HOST_PIN:
        raise RuntimeError('Host ABI changed; do not reuse offsets')
    out = ROOT/'artifacts/ws63-audio'/args.name
    out.mkdir(parents=True, exist_ok=False)

    def run(tool, *args):
        return subprocess.check_output([TOOL/('riscv32-linux-musl-'+tool), *args])

    symbols = run('nm', '-A', HOST_LIB).decode()
    (out/'host-symbols.txt').write_text(symbols)
    records = {}
    for function in FUNCTIONS:
        owners = re.findall(r'^[^\n]*\.a:([^:]+):[0-9a-f]+ [Tt] '+re.escape(function)+r'$', symbols, re.M)
        if len(owners) != 1:
            raise RuntimeError('Unexpected definition count: '+function)
        obj = out/owners[0]
        if not obj.exists():
            obj.write_bytes(run('ar', 'p', HOST_LIB, owners[0]))
            (out/(obj.name+'.asm')).write_bytes(run('objdump', '-dr', obj))
        table = run('objdump', '-t', obj).decode()
        if not any(line.startswith('00000000') and '.text.'+function in line and line.endswith(' '+function) for line in table.splitlines()):
            raise RuntimeError('Function section/offset changed: '+function)
        evidence = out/(function+'.asm')
        evidence.write_bytes(run('objdump', '-dr', '-j', '.text.'+function, obj))
        records[function] = {'object':obj.name, 'sha256':hashlib.sha256(evidence.read_bytes()).hexdigest()}
    (out/'manifest.json').write_text(json.dumps({
        'repository':repository_state(), 'host_sha256':HOST_PIN, 'functions':records,
        'scope':'static original native ABI evidence only; no service discovery or method/event RF pass',
    }, indent=2)+'\n')
    print(out)


if __name__ == '__main__':
    main()
