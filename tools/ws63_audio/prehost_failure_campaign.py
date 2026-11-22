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


def debug_factory(hs,o,m,save,start,servers):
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
      if self.proc.poll() is None and (not self.sock or self.poisoned):raise RuntimeError(f'OpenOCD {self.s} pid{self.proc.pid} has no safe control channel; preserve live process')
      if self.sock:
       try:self.sock.sendall(b'shutdown\x1a')
       except OSError:pass
       self.sock.close()
      try:self.proc.wait(timeout=5)
      except subprocess.TimeoutExpired:raise RuntimeError(f'OpenOCD {self.s} pid{self.proc.pid} still live, do not restart')
      self.log.close();self.record['exit']=self.proc.returncode;save()

    return Debug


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
    Debug=debug_factory(hs,o,m,save,start,servers)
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


def initial_binding(path):
    """Validate the fixed one-attempt diagnostic before opening any device."""
    from prehost_failure_evidence import initial_timeout_linked
    from pcm_profile import periodic_body_capture_profile
    from verify_evidence import verify
    path=Path(path).resolve();q=json.loads(path.read_text())
    if (any(type(q.get(k)) is not int for k in ('version','attempts','retries','boot_wait_s','trigger_wait_s','retire_observe_s')) or q.get('version')!=1 or q.get('mode') not in ('initial-acb-timeout','observe-acb-timeout') or
        q.get('attempts')!=1 or q.get('retries')!=0 or
        q.get('T')!='23121301' or q.get('G')!='23121305' or
        q.get('boot_wait_s')!=15 or q.get('trigger_wait_s')!=(40 if q.get('mode')=='observe-acb-timeout' else 20) or q.get('retire_observe_s')!=20):
        raise ValueError('fixed one-attempt authorized T301/G305 diagnostic required')
    if set(q['boards'])!={q['T'],q['G']}:raise ValueError('exact two-board inventory required')
    contracts={};manifests={}
    for serial,n in ((q['T'],1),(q['G'],2)):
        row=q['boards'][serial];build=(ROOT/row['build']).resolve();receipt=(ROOT/row['flash_record']).resolve()
        if not build.is_relative_to(ROOT/'artifacts/ws63-audio') or not receipt.is_relative_to(ROOT/'artifacts/ws63-audio'):
            raise ValueError('owned artifact bindings required')
        if not verify(build/'manifest.json','build')['pass']:raise ValueError('build verification failed')
        m=json.loads((build/'manifest.json').read_text());f=json.loads(receipt.read_text())
        if (m['control_node']!=n or hashlib.sha256((build/'manifest.json').read_bytes()).hexdigest()!=row['manifest_sha256'] or
            m['files']['ws63-audio-sign.bin']['sha256']!=row['image_sha256'] or
            hashlib.sha256(receipt.read_bytes()).hexdigest()!=row['flash_record_sha256'] or
            f.get('serial')!=serial or f.get('flash_exit')!=0 or f.get('reset_exit')!=0 or f.get('image_sha256')!=row['image_sha256']):
            raise ValueError('fixed firmware/last successful receipt identity mismatch')
        contracts[serial]=initial_timeout_linked(build);manifests[serial]=dict(m,node=n)
    if periodic_body_capture_profile(manifests)!=(10000,320,False):raise ValueError('existing 320B/10ms candidate required')
    return q,contracts


def capture_initial(name,binding):
    """One fixed native-disconnect capture using existing firmware.

    initial-acb-timeout deliberately holds T before CON_IND; observe-acb-timeout
    arms only G before releasing T and never forces a peer failure. Any hit
    perturbs subsequent timing. Neither is RF, latency or recovery acceptance.
    """
    from hardware_session import Session
    from prehost_failure_evidence import initial_timeout_operands
    if Path(name).name!=name or name in ('.','..'):raise ValueError('fresh single-directory name required')
    q,contracts=initial_binding(binding);controlled=q['mode']=='initial-acb-timeout';o=ROOT/'artifacts/ws63-audio'/name;o.mkdir(exist_ok=False)
    T,G=q['T'],q['G'];sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    m=dict(version=1,mode=q['mode'],binding=q,binding_sha256=sha(Path(binding)),contracts=contracts,
        source_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        operations=[],servers={},reset_offsets={},held_trigger={},native_trigger={},cleanup=[],terminal=False,
        no_flash=True,forced_peer_hold=controlled,full_acceptance=False,scope=capture_initial.__doc__)
    if not controlled:
        m.update(periodic_body_capture_version=1,reset_boundary_version=1,reset_boundaries={},reset_events=[],expected_boards={})
        for sn,n in ((T,1),(G,2)):
            row=q['boards'][sn];v=json.loads((ROOT/row['build']/'manifest.json').read_text())
            m['expected_boards'][sn]=dict(v,node=n,build=str(ROOT/row['build']),image_sha256=row['image_sha256'],build_manifest_sha256=row['manifest_sha256'])
    (o/'driver.py').write_bytes(Path(__file__).read_bytes())
    def save():(o/'campaign.json').write_text(json.dumps(m,indent=2)+'\n')
    save();start=time.monotonic();servers={};held=set();armed={};owned_halts={};error=None;session=None
    Debug=debug_factory(ROOT.parent/'hs-openocd/output/openocd-linux-x64',o,m,save,start,servers)
    def fresh(s):return bytes(session.data[s][m['reset_offsets'][s]:])
    def reg(s,n):
        text=servers[s].command('reg '+n)
        rows=re.findall(r'\b'+re.escape(n)+r'\s*\([^)]*\)\s*:\s*(0x[0-9a-fA-F]+)',text)
        if len(rows)!=1 or not 0<=int(rows[0],16)<2**32:raise RuntimeError('unambiguous RV32 register required: '+n)
        return int(rows[0],16)
    def state(s):
        text=servers[s].command('poll; echo STATE=[WS63.cpu curstate]')
        rows=re.findall(r'^STATE=(running|halted)$',text,re.M)
        if len(rows)!=1:raise RuntimeError('unambiguous CPU state required: '+text)
        return rows[0]
    def verify_code(s,n):
        v=contracts[s]['code'][n];p=o/(s+'-'+n+'.bin')
        servers[s].command(f'ws63_ap1_dump {p} {v["address"]:#x} {v["size"]}')
        if p.read_bytes().hex()!=v['hex']:raise RuntimeError('actual native Flash code mismatch')
        m.setdefault('actual_code',{}).setdefault(s,{})[n]=dict(path=str(p),sha256=sha(p),matches=True);save()
    def install(s,n):
        servers[s].command('poll on; halt; wait_halt 2000');owned_halts[s]=reg(s,'pc')
        for key in ('evt_task_gle_acb_check_timeout','evt_task_gle_acb_disc_without_terminate') if s==G else (n,):verify_code(s,key)
        existing=servers[s].command('bp')
        if re.search(r'(?:address|breakpoint|0x[0-9a-fA-F]+)',existing,re.I):raise RuntimeError('pre-existing breakpoint inventory; do not alter it')
        a=contracts[s]['code'][n]['address'];armed[s]=a
        servers[s].command(f'bp {a:#x} 2 hw');m.setdefault('breakpoints',{})[s]=servers[s].command('bp');save()
        servers[s].command('resume');owned_halts.pop(s,None)
    def cleanup():
        # Only remove our own breakpoint and resume a proven owned halt. Never
        # reset/restart a live process merely because observation timed out.
        for s,a in tuple(armed.items()):
            try:servers[s].command(f'rbp {a:#x}');armed.pop(s);m['cleanup'].append('removed_owned_breakpoint:'+s)
            except Exception as e:m['cleanup'].append('breakpoint_error:'+s+':'+repr(e))
        for s in (G,T):
            d=servers.get(s)
            if d is None or s in held:continue
            try:
                if state(s)=='halted':
                    a=reg(s,'pc');allowed={contracts[s]['code']['evt_task_gle_acb_disc_without_terminate' if s==G else 'evt_task_gle_initiate_parse_con_ind']['address'],owned_halts.get(s)}
                    if a not in allowed:raise RuntimeError('unexpected halt retained '+hex(a))
                    d.command('resume');m['cleanup'].append('resumed_owned_halt:'+s)
            except Exception as e:m['cleanup'].append('resume_error:'+s+':'+repr(e))
        for s in tuple(held):
            try:servers[s].command('adapter deassert srst; echo INITIAL_FINAL_RELEASED');held.remove(s);m['cleanup'].append('released_owned_reset:'+s)
            except Exception as e:m['cleanup'].append('release_error:'+s+':'+repr(e))
        save()
    try:
        with Session(o) as session:
            try:
                for s in (T,G):servers[s]=Debug(s)
                for s in (T,G):
                    held.add(s);result=servers[s].command('adapter assert srst; echo '+('INITIAL_RESET_ASSERTED' if controlled else 'CAPTURE_RESET_ASSERTED'))
                    if not controlled:
                        (o/(s+'.reset.log')).write_text(result)
                        m['reset_events'].append(dict(serial=s,pid=servers[s].proc.pid,started_s=time.monotonic()-start,scope='existing Tcl server assertion/release phase, not a physical edge'))
                if controlled:
                    session.collect(.7)
                    for s in (T,G):m['reset_offsets'][s]=len(session.data[s])
                else:
                    from control_campaign import held_reset_boundary
                    for s in (G,T):
                        boundary=held_reset_boundary(session,s,o/(s+'.reset.log'))
                        m['reset_boundaries'][s]=boundary;m['reset_offsets'][s]=boundary['offset']
                    save()
                if controlled:
                    save();servers[T].command('adapter deassert srst; echo INITIAL_T_RELEASED');held.remove(T)
                    servers[T].close();servers.pop(T)
                    until=time.monotonic()+q['boot_wait_s']
                    while time.monotonic()<until and b'[AUDIOCTRL] READY node=1' not in fresh(T):session.collect(.05)
                    if b'[AUDIOCTRL] READY node=1' not in fresh(T) or b'[AUDIOCTRL] CONNECTION ' in fresh(T):raise RuntimeError('T clean pre-peer READY not observed')
                    servers[T]=Debug(T);install(T,'evt_task_gle_initiate_parse_con_ind')
                    servers[G].command('adapter deassert srst; echo INITIAL_G_RELEASED');held.remove(G)
                    servers[G].close();servers.pop(G)
                    until=time.monotonic()+q['boot_wait_s']
                    while time.monotonic()<until and b'[AUDIOPCM] BOOT ' not in fresh(G):session.collect(.02)
                    if b'[AUDIOPCM] BOOT ' not in fresh(G):raise RuntimeError('G boot not observed')
                    servers[G]=Debug(G);install(G,'evt_task_gle_acb_disc_without_terminate')
                else:
                    def release_observed(s):
                        result=servers[s].command('adapter deassert srst; echo CAPTURE_RESET_RELEASED');held.remove(s)
                        with (o/(s+'.reset.log')).open('a') as log:log.write(result)
                        d=servers[s];d.close();servers.pop(s)
                        event=next(v for v in m['reset_events'] if v['serial']==s)
                        event.update(exit=d.proc.returncode,finished_s=time.monotonic()-start);save()
                    # No peer can connect while the exact original G code/BP is
                    # checked. T never receives an application/CON_IND halt.
                    release_observed(G);until=time.monotonic()+q['boot_wait_s']
                    while time.monotonic()<until and b'[AUDIOCTRL] READY node=2' not in fresh(G):session.collect(.05)
                    if b'[AUDIOCTRL] READY node=2' not in fresh(G) or b'[AUDIOCTRL] CONNECTION ' in fresh(G):raise RuntimeError('G clean pre-peer READY not observed')
                    servers[G]=Debug(G);install(G,'evt_task_gle_acb_disc_without_terminate')
                    m['observation_begin_host_s']=time.monotonic()-start;save();release_observed(T)
                until=time.monotonic()+q['trigger_wait_s']
                while time.monotonic()<until:
                    session.collect(.08 if controlled else .12)
                    if controlled and not m['held_trigger'] and state(T)=='halted':
                        pc=reg(T,'pc')
                        if pc!=armed[T]:raise RuntimeError('T unexpected halt')
                        m['held_trigger']=dict(pc=pc,host_s=time.monotonic()-start,UART_offset=len(session.data[T]));save()
                    if state(G)=='halted':
                        pc=reg(G,'pc')
                        if pc!=armed[G]:raise RuntimeError('G unexpected halt')
                        names=('pc','ra','a0','a1','a2','a3','a4','a5','a6','mstatus')
                        registers={n:reg(G,n) for n in names};env=registers['a0']
                        if env%4 or not 0xa00000<=env<=0xa85f00-124:raise RuntimeError('native env outside fixed SRAM bound')
                        servers[G].command('ws63_ap1_sync_dcache');servers[G].command('targets WS63.ap1')
                        memory={}
                        try:
                            for k,(offset,size) in contracts[G]['memory_fields'].items():
                                raw=servers[G].command(f'echo FIELD=[read_memory {env+offset:#x} 8 {size}]')
                                rows=re.findall(r'^FIELD=([^\r\n]*)$',raw,re.M)
                                if len(rows)!=1:raise RuntimeError('raw field response missing')
                                data=[int(x,0) for x in rows[0].split()]
                                if len(data)!=size or any(not 0<=x<256 for x in data):raise RuntimeError('raw field size mismatch')
                                memory[k]=dict(address=env+offset,size=size,bytes=data)
                        finally:servers[G].command('targets WS63.cpu')
                        after={n:reg(G,n) for n in names}
                        m['native_trigger']=dict(registers=registers,memory=memory,after_cache_sync=after,
                            registers_preserved=after==registers,host_s=time.monotonic()-start,UART_offset=len(session.data[G]))
                        m['operand_review']=initial_timeout_operands(m['native_trigger'],contracts[G]);save();break
                else:
                    if controlled:raise RuntimeError('fixed hardware breakpoint window expired; no retry')
                    m['native_disconnect_not_observed']=True
                if not controlled:
                    m['observation_end_host_s']=time.monotonic()-start
                    if not m['native_trigger'] and state(G)=='running':
                        # A brief owned halt to remove the hardware trigger,
                        # after the fixed observation window, never a fault.
                        servers[G].command('halt; wait_halt 2000');owned_halts[G]=reg(G,'pc')
                        m['end_observation_halt_pc']=owned_halts[G];save()
                m['terminal']=True;save()
            except BaseException as e:error=repr(e);m['error']=error;save()
            finally:
                cleanup()
                if not any('_error:' in x for x in m['cleanup']):
                    try:session.collect(q['retire_observe_s']);m['retirement_observation_s']=q['retire_observe_s']
                    except BaseException as e:error=error or repr(e);m['retirement_error']=repr(e)
    except BaseException as e:error=error or repr(e);m['error']=error;cleanup()
    finally:
        for s,d in tuple(servers.items()):
            try:d.close()
            except Exception as e:m['cleanup'].append('server_error:'+s+':'+repr(e))
        m['uart_sha256']={s:sha(o/(s+'.uart.bin')) for s in (T,G) if (o/(s+'.uart.bin')).exists()}
        m['finished_host_s']=time.monotonic()-start;save()
    sampled=bool(m['native_trigger'].get('registers_preserved') and m.get('operand_review',{}).get('initial_timeout_predicate_matches'))
    observed=bool(sampled and m['held_trigger']) if controlled else bool(sampled or m.get('native_disconnect_not_observed'))
    ok=bool(not error and m['terminal'] and observed and not held and not armed and
        not any('_error:' in x for x in m['cleanup']) and all(v.get('exit')==0 for group in m['servers'].values() for v in group))
    print(json.dumps(dict(directory=str(o),mode=q['mode'],bounded_observation_complete=ok,initial_timeout_operands_observed=sampled,
        error=error,cleanup=m['cleanup'],full_acceptance=False)),flush=True)
    return 0 if ok else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name',help='fresh artifacts/ws63-audio directory')
    p.add_argument('--client',choices=('23121301','23121305'))
    p.add_argument('--software',type=Path,help='verified implementation software capsule')
    p.add_argument('--initial-acb-binding','--acb-binding',dest='initial_acb_binding',type=Path,help='fixed one-attempt native operand diagnostic; no flash, incompatible with client/software')
    a=p.parse_args()
    if a.initial_acb_binding and (a.client or a.software):p.error('initial ACB diagnostic is separate from the old physical negative')
    if not a.initial_acb_binding and not (a.client and a.software):p.error('client and software are required for the old physical negative')
    try:
        if a.initial_acb_binding:return capture_initial(a.name,a.initial_acb_binding)
        return capture(a.name,a.client,a.software)
    except (OSError,ValueError,RuntimeError,AssertionError) as error:p.error(str(error))


if __name__=='__main__':raise SystemExit(main())
