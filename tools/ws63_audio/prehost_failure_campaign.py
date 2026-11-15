#!/usr/bin/env python3
"""Intrusive prehost fault capture: halt/reset only the authorized WS63 pair.

Stops G at the real connect API with a hardware breakpoint, holds T in nRESET,
then observes the real failed connection. Does not flash or synthesize callbacks.
Use the separate prehost_failure_evidence.py for read-only validation.
"""
from pathlib import Path
import argparse
import socket
import subprocess
import time
import json
import sys
import hashlib
import re
from prepare_overlay import ROOT


def rpc_script(command):
    if not command or any(c in command for c in ('{','}','\x1a','\n','\r')):
        raise ValueError('internal fixed Tcl command required')
    return ('if {[catch {capture {'+command+'}} value]} '
            '{format "ERROR:%s" $value} else {format "OK:%s" $value}')


def rpc_result(result):
    if not isinstance(result,str) or not result.startswith('OK:'):
        raise RuntimeError('Tcl command rejected or malformed reply: '+str(result))
    return result[3:]


def capture(name,client,software):
    r=ROOT;b=r/'artifacts/ws63-audio'
    from verify_evidence import verify
    from hardware_session import Session
    from compiled_evidence import Functions,edge
    from pcm_profile import campaign_profile
    sn=client
    if sn not in ('23121301','23121305') or Path(name).name!=name or name in ('.','..'):raise ValueError('authorized serial and fresh single-directory name required')
    peer='23121305' if sn=='23121301' else '23121301';o=b/name;o.mkdir(exist_ok=False)
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();soft=Path(software).resolve();binding=json.loads((soft/'release-binding.json').read_text());m_source_commit=binding['source_commit'];assert verify(soft/'index.json','index')['pass'];review=json.loads((soft/'review.json').read_text());c=r/'src/application/ws63/ws63_audio';assert review['component_inputs']=={str(p.relative_to(c)):sha(p) for p in c.rglob('*') if p.is_file()}
    assert review['sdk_entry_sha256']==sha(r/'src/application/ws63/ws63_liteos_application/CMakeLists.txt')
    for path,digest in review['component_inputs'].items():
     assert hashlib.sha256(subprocess.check_output(['git','show',m_source_commit+':src/application/ws63/ws63_audio/'+path])).hexdigest()==digest
    builds={};manifests={}
    for s,n in ((sn,1),(peer,2)):
     x=[x for x in review['builds'] if x['profile']=='secure320' and x['node']==n];assert len(x)==1;p=b/x[0]['name'];assert verify(p/'manifest.json','build')['pass'];builds[s]=p;manifests[s]=json.loads((p/'manifest.json').read_text())
    assert campaign_profile(manifests)==(10000,320,False)
    p=builds[sn];symbols=(p/'symbols.txt').read_text();rows=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) T sle_connect_remote_device$',symbols,re.M);assert len(rows)==1;address=int(rows[0][0],16);assert int(rows[0][1],16)>=2
    f=Functions((p/'linked.asm').read_text(),symbols);assert edge(f.code('audio_service_properties_retire_unbound'),'retire_never_connected') and edge(f.code('retire_never_connected'),'ws63_native_ssap_watch_quiescent')
    m=dict(version=1,scope='physical negative before real native connect; not PCM/secure/software recovery acceptance',source_commit=binding['source_commit'],client=sn,peer=peer,breakpoint_address=address,expected_boards={s:dict(build=str(builds[s]),node=n,image_sha256=manifests[s]['files']['ws63-audio-sign.bin']['sha256']) for s,n in ((sn,1),(peer,2))},operations=[],reset_offsets={},reset_proof={},trigger={},cleanup=[],terminal=False,full_acceptance=False)
    (o/'driver.py').write_bytes(Path(__file__).read_bytes());save=lambda:(o/'campaign.json').write_text(json.dumps(m,indent=2)+'\n');save();start=time.monotonic();hs=r.parent/'hs-openocd/output/openocd-linux-x64';servers={};session=None;bp=False;client_halted=False;peer_held=False;held=set();initial_pc=None
    class Debug:
     def __init__(self,s):
      reserve=socket.socket();reserve.bind(('127.0.0.1',0));port=reserve.getsockname()[1];reserve.close();self.s=s;self.sock=None;self.poisoned=False;self.phase=len(m.setdefault('servers',{}).get(s,[]));self.path=o/(s+f'.phase{self.phase}.openocd.log');self.log=self.path.open('xb')
      cmd=[str(hs/'openocd'),'-s',str(hs),'-f','jlink.cfg','-c',f'bindto 127.0.0.1; adapter serial {s}; adapter speed 4000; gdb_port disabled; tcl_port {port}; telnet_port disabled; set WS63_FLASH 0; reset_config srst_only srst_nogate','-f','ws63.cfg','-c','init; poll off']
      self.proc=subprocess.Popen(cmd,stdout=self.log,stderr=subprocess.STDOUT);self.record=dict(command=cmd,pid=self.proc.pid,port=port);m['servers'].setdefault(s,[]).append(self.record);servers[s]=self;save();deadline=time.monotonic()+15
      while time.monotonic()<deadline:
       if self.proc.poll() is not None:raise RuntimeError(f'OpenOCD {s} exited {self.proc.returncode}')
       if f'Listening on port {port} for tcl connections'.encode() in self.path.read_bytes():
        self.sock=socket.create_connection(('127.0.0.1',port),timeout=3);self.sock.settimeout(8);return
       time.sleep(.03)
      raise RuntimeError('OpenOCD still starting, preserve process identity')
     def command(self,cmd):
      assert self.sock and not self.poisoned and self.proc.poll() is None
      if len(m['operations'])>=512:raise RuntimeError('operation observation capacity exhausted')
      wrapped=rpc_script(cmd)
      self.sock.sendall(wrapped.encode()+b'\x1a');data=b''
      while b'\x1a' not in data:
       try:q=self.sock.recv(8192)
       except OSError:
        self.poisoned=True;raise
       if not q:self.poisoned=True;raise RuntimeError('Tcl connection closed')
       data+=q
       if len(data)>32768:self.poisoned=True;raise RuntimeError('Tcl response overflow')
      raw_result=data.split(b'\x1a',1)[0].decode(errors='replace')
      m['operations'].append(dict(serial=self.s,command=cmd,response=raw_result[3:] if raw_result.startswith('OK:') else raw_result,reply_ok=raw_result.startswith('OK:'),host_s=time.monotonic()-start));save()
      result=rpc_result(raw_result)
      if re.search(r'(^|\n)(?:Error:|invalid command|Target not examined)',result):raise RuntimeError(result)
      return result
     def close(self):
      if self.sock:
       try:self.sock.sendall(b'shutdown\x1a')
       except OSError:pass
       self.sock.close()
      if not self.sock and self.proc.poll() is None:self.proc.terminate()
      try:self.proc.wait(timeout=5)
      except subprocess.TimeoutExpired:raise RuntimeError(f'OpenOCD {self.s} pid{self.proc.pid} still live, do not restart')
      self.log.close();self.record['exit']=self.proc.returncode;save()
    def fresh(s):return bytes(session.data[s][m['reset_offsets'].get(s,0):])
    def pc():
     value=servers[sn].command('reg pc');rows=re.findall(r'pc\s*\([^)]*\)\s*:\s*(0x[0-9a-fA-F]+)',value)
     if len(rows)!=1:raise RuntimeError('unrecognized PC register response '+value)
     return int(rows[0],16)
    error=None
    try:
     with Session(o) as session:
      for s in (sn,peer):servers[s]=Debug(s)
      for s in (sn,peer):
       held.add(s);result=servers[s].command('adapter assert srst; echo NEG_RESET_ASSERTED');assert 'NEG_RESET_ASSERTED' in result
      peer_held=True;session.collect(.7)
      for s in (sn,peer):m['reset_offsets'][s]=len(session.data[s]);m['reset_proof'][s]=dict(assertion_observed=True,held_drain_s=.7,scope='host drain under asserted nRESET, not physical edge or latency calibration')
      save();servers[sn].command('adapter deassert srst; echo NEG_CLIENT_RELEASED');held.discard(sn)
      servers[sn].close();del servers[sn] # reset clears DM state; re-examine after real boot
      until=time.monotonic()+15
      while time.monotonic()<until and b'[AUDIOCTRL] READY node=1' not in fresh(sn):session.collect(.05)
      assert b'[AUDIOCTRL] READY node=1' in fresh(sn) and b'[AUDIOCTRL] CONNECTION ' not in fresh(sn)
      servers[sn]=Debug(sn);servers[sn].command('poll on; halt; wait_halt 2000; echo NEG_CLIENT_HALTED');client_halted=True;initial_pc=pc()
      assert 'halted' in servers[sn].command('WS63.cpu curstate');servers[sn].command(f'bp {address:#x} 2 hw');bp=True
      m['breakpoint_listing']=servers[sn].command('bp');save()
      servers[peer].command('adapter deassert srst; echo NEG_PEER_RELEASED');peer_held=False;held.discard(peer)
      until=time.monotonic()+15
      while time.monotonic()<until and b'[AUDIOCTRL] READY node=2' not in fresh(peer):session.collect(.05)
      assert b'[AUDIOCTRL] READY node=2' in fresh(peer) and b'[AUDIOCTRL] FAIL' not in fresh(peer)
      servers[sn].command('resume');client_halted=False;until=time.monotonic()+20
      while time.monotonic()<until:
       session.collect(.05);servers[sn].command('poll');state=servers[sn].command('WS63.cpu curstate')
       if state.strip()=='halted':
        client_halted=True;found=pc();assert found==address,(hex(found),hex(address));break
      else:raise RuntimeError('hardware connect breakpoint not observed; do not reset peer')
      before=fresh(sn);assert b'[AUDIOCTRL] CONNECTION ' not in before and b'[AUDIOPCM] SOURCE_RUN' not in before
      m['trigger']=dict(observed=True,pc=address,client_uart_offset=len(session.data[sn]),peer_uart_offset=len(session.data[peer]),before_sha256=hashlib.sha256(before).hexdigest(),host_s=time.monotonic()-start);save()
      held.add(peer);result=servers[peer].command('adapter assert srst; echo NEG_PEER_FAULT_ASSERTED');assert 'NEG_PEER_FAULT_ASSERTED' in result;peer_held=True
      assert pc()==address
      servers[sn].command(f'rbp {address:#x}');bp=False;servers[sn].command('resume');client_halted=False;m['trigger']['resumed_after_peer_assertion']=True;save()
      until=time.monotonic()+45
      while time.monotonic()<until:session.collect(.1)
      m['observation_seconds_after_resume']=45;m['terminal']=True;save()
    except BaseException as e:error=repr(e);m['error']=error;save()
    finally:
     if bp and sn in servers:
      try:servers[sn].command(f'rbp {address:#x}');bp=False;m['cleanup'].append('removed_owned_breakpoint')
      except BaseException as e:m['cleanup'].append('breakpoint_cleanup_error:'+repr(e))
     if client_halted and sn in servers:
      try:
       if pc() in (address,initial_pc):servers[sn].command('resume');m['cleanup'].append('resumed_owned_halt')
       else:m['cleanup'].append('unexpected_halt_retained')
      except BaseException as e:m['cleanup'].append('client_cleanup_error:'+repr(e))
     for held_serial in tuple(held):
      if held_serial not in servers:continue
      try:servers[held_serial].command('adapter deassert srst; echo NEG_FINAL_RELEASED');held.discard(held_serial);m['cleanup'].append('released_reset:'+held_serial)
      except BaseException as e:m['cleanup'].append('release_error:'+repr(e))
     for s,d in tuple(servers.items()):
      try:d.close()
      except BaseException as e:m['cleanup'].append('server_cleanup_error:'+repr(e))
     m['uart_sha256']={s:sha(o/(s+'.uart.bin')) for s in (sn,peer) if (o/(s+'.uart.bin')).exists()};m['finished_host_s']=time.monotonic()-start;save()
    print(json.dumps(dict(directory=str(o),terminal=m['terminal'],error=error,cleanup=m['cleanup'])),flush=True)
    clean=m['cleanup']==['released_reset:'+peer] and not held and not bp and all(q.get('exit')==0 for group in m.get('servers',{}).values() for q in group)
    return 0 if m['terminal'] and not error and clean else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name',help='fresh artifacts/ws63-audio directory')
    p.add_argument('--client',required=True,choices=('23121301','23121305'))
    p.add_argument('--software',type=Path,required=True,help='verified implementation software capsule')
    a=p.parse_args()
    try:return capture(a.name,a.client,a.software)
    except (OSError,ValueError,RuntimeError,AssertionError) as error:p.error(str(error))


if __name__=='__main__':raise SystemExit(main())
