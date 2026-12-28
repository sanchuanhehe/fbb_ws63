"""Synthetic UART only. No access to a serial port, G snapshot or deployment script."""
import json
from pathlib import Path
import struct
import sys
from unittest import TestCase, main
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import query_restart as qr


def fixture(first=300, second=299, rx=(300,297), cancel=1):
    """One member, two public STARTs. Slots consumed locally can be zero."""
    lines = []
    def emit(tag, text, owner='PCM', irq=True):
        lines.append(f'[AUDIO{owner}] {tag} {text}'+(' irq=0' if irq else ''))
    def ctrl(tag,text):
        emit(tag,text,'CTRL')
    def event(op,state,gen):
        emit('EVENT',f'type=0 op={op} result=0 state={state} sync=0 generation={gen}')
    def request(i,value):
        ctrl('SERVICE_MEDIA_REQUEST',f'handle=17 epoch={i} error=0 value={value}')
    def reply(i,value):
        ctrl('SERVICE_MEDIA_REPLY',f'epoch={i} error=0 value={value}')
    def sample(i,frame):
        data = struct.pack('<160H',*((0x1001+4*i+160*frame+j)&65535 for j in range(160)))
        return (f'seq={(base[i]+frame)&65535} frame={frame}', f'crc={zlib.crc32(data):08x}',
                f'capture_us={start[i]+400000+10000*frame}')
    def tail(i):
        a = start[i]+3400000
        return (f'version=1 generation={i+1} token={5+i*2} policy=0 phase=2 eligible=0 consumed=0 '
                f'cancel_before={cancel if not i else 0} cancel_after=0 expired=0 result=0 native_quiet=1 '
                f'associated={1-i} clock_valid=1 accepted_us={a} deadline_us={a+100000} '
                f'tx_retired_us={a} tail_done_us={end[i]} consume_us=0 consume_due_us=0 tardiness_max_us=0 '
                f'completed_us={end[i]} restarted_us={start[1] if not i else 0} released_us={end[i] if i else 0} '
                'scope=core-last-stop-not-peer-or-air')
    def failure(i):
        return (f'version=1 result=0 generation={i+1} token={5+i*2} seen=0 overflow=0 reason=0 seq=0 axis_seq=0 '
                'period_us=0 have_axis=0 due_valid=0 slot_state=0 quality=0 time_error_us=0 epoch=0 missed=0 '
                'decision_us=0 poll_us=0 previous_sink_us=0 axis_due_us=0 frame_due_us=0 arrival_us=0 '
                'reference_us=0 drain_deadline_us=0 previous_consume_us=0 scope=first-core-stop-decision')
    def source(i):
        return (f'generated=300 first_index=0 last_index=299 first_us={start[i]+5000} '
                f'last_us={start[i]+2995000} stop_observed_us={start[i]+3005000} stop_kind=1 clock_errors=0')
    def times(i):
        return f'request_us={start[i]-5000} start_us={start[i]}'
    def stats(i):
        r, c = rx[i], cancel if not i else 0
        return (f'accepted={r+c} delivered={r} consumed={r} cancel_before={c} cancel_after=0 '
                'expire_before=0 expire_after=0')
    def total(i):
        r, t = sum(rx[:i+1]),sum(tx[:i+1])
        return (f'submitted={t} received={r} consumed={r} tx_error={t} bad=0 duplicate=0 zero=0 '
                f'skipped=0 rejected={300*(i+1)-t}')
    tx = (first,second)
    n, k, a = sum(tx),sum(rx),sum(rx)+cancel
    start,end,base = (1000000,4500000),(4450000,7950000),(65534,351)
    owner = 'parent=1 session=1'
    emit('BOOT','ws63-audio-pcm-session-1 node=2 bytes=320 period_us=10000 buffer_us=60000 '
         'duration_us=3000000 security=required-experimental time=LOCAL',irq=False)
    emit('QUERY_RESTART','version=1 node=2 windows=2 frames=300 step=4 parent_reuse=1')
    ctrl('BOOT','ws63-audio-control-node-2 scope=control-candidate-not-full-PCM-service')
    ctrl('CONNECTION','id=0 state=1 reason=0')
    ctrl('QUERY_NATIVE_AUTH_READY','generation=1 conn=0 acb=0 auth_seen=1 pair_seen=1 protection=3840 sealed=1')
    ctrl('SERVICE_CHANNEL_BIND','generation=1 role=1')
    emit('ATTACH','session=1 parent=1 core_generation=1')
    event(0,1,1)
    event(1,2,1)
    reply(0,'01010200')
    ctrl('SERVICE_CHANNEL_SCOPE','generation=1 epoch=1')
    lines.append('[AUDIOCTRL] SERVICE_CHANNEL_READY generation=1 epoch=1 role=1 handle=1 associated=3 tx=1 rx=1 '
                 'observed_generation=1 status=32896 irq=0 wire=080008c5000050001a007d007d000100000000000024b2b540'
                 'b2b54000f5400114102700710247394a830611b1a50000b1a5000001016807 map=aaaa4a45555555455505')
    event(2,3,1)
    for i in range(2):
        request(2+2*i,'030102')
        reply(2+2*i,'03010200')
        ctrl('SERVICE_REMOTE_CALL','opcode=3 handle=22 value=030102')
        ctrl('SERVICE_REMOTE_REPLY','opcode=3 handle=22 value=03010200')
        event(3,4,i+1)
        request(3+2*i,'04020102')
        event(4,3,i+2)
        reply(3+2*i,'040201000200')
    request(6,'050201010201')
    ctrl('SERVICE_CHANNEL_RETIRED','generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 '
         'inflight=0 term_queued=1 term_ack=1 term_rx=0 term_failed=0 rx_used=0 txpd=0 buffers=0')
    reply(6,'050201000200')
    event(5,0,4)
    emit('REPORT_CAPTURE','version=2 session=1 parent=1 captured_us=8000000 stored=1 capacity=1 dropped=0')
    ctrl('CONNECTION','id=0 state=2 reason=16')
    ctrl('PCM_CONFIG_CLOSE','generation=1 active=0 ap1=0 ap2=0')
    for name in ('CONNECTION_RETIRED','SERVICE_NOTIFICATIONS_RETIRED','SECURITY_NOTIFICATIONS_RETIRED'):
        ctrl(name,'submitted=2 completed=2 rejected=0 pending=0 faults=0')
    emit('QUERY_START_SCOPE','version=1 parent=1 stream=1 open=1 instant=50440 associated_us=970000 count=2 overflow=0')
    for i in range(2):
        emit('QUERY_START_DECISION',f'parent=1 index={i} operation={2+2*i} prepared_us={start[i]-2500} '
             'associated=3 ready=1 queued=1 result=0')
    emit('OPEN_TIMING','generation=1 epoch=1 role=1 ready_us=965000 instant=50440')
    emit('TX_RETIRE_TRACK',f'version=2 parent=1 epoch=1 handle=1 count={n} capacity=600 overflow=0 words=12 '
         f'first_source=1 first_count={first} second_source=2 identity_errors=0')
    for j in range(0,n,3):
        data = ''
        for pos in range(j,min(j+3,n)):
            event_id = 14+pos+(0 if pos<first else 350-first)
            data += struct.pack('>8H2I',pos+1,event_id,event_id,7984,7984,1,264,255,100,92).hex()
        emit('TX_RETIRE_BLOCK',f'offset={j} data={data}',irq=False)
    emit('TX_LEDGER',f'generation=1 valid=1 submitted={n} programmed={n} returned={n} cancelled=0 expired=0 '
         f'security=0 collected={n} free=2 queued=0 inflight=0 done=0 raw00={n} raw80=0 raw08=0 raw88=0 last8=1 last10=264')
    emit('TX_DRAIN_SCOPE','version=1 generation=1 started=2 ended=2 collisions=0 held=0')
    emit('RX_RADIO_DELIVERY','generation=1 dropped=0 resyncs=0 lost=0')
    emit('RX_NATIVE',f'descriptors=715 errors=17 valid=698 queued={a} delivered={a} released={a} overflow=0 invalid=0 stale=0 used=0')
    emit('RX_DRAIN_SCOPE','version=1 generation=1 native_epoch=1 owner_epoch=1 handle=1 kind=0 cookie=1 '
         'sequence=2 epoch=2 started=2 ended=2 held=0 initialized=0 periodic_used=0')
    emit('RX_DRAIN_NATIVE','version=1 blocked_descriptors=0 discarded_copies=0 scope=component-lifetime-not-air')
    emit('RX_CUSTODY',f'version=1 parent=1 result=0 offered={a} freed={a} copied={a} blocked=0 stale=0 invalid=0 full=0 quarantined=0 '
         f'copy_retired={a} copy_cancelled=0 binds=1 unbinds=1 saturated=0 queued={a} delivered={a} used=0 borrowed=0 active_bindings=0 scope=component-lifetime')
    emit('RX_SERVICE',f'seen={a} foreign=0 prestart=0 stopped=0 faulted=0 stale=0 invalid=0 pushed={a} push_failed=0')
    emit('RX_PERIODIC',f'fragments=1 accepted={rx[1]} delivered={rx[1]} expired=0 cancelled=0 used=0')
    emit('RX_PERIODIC_TOTAL',f'epochs=2 active=0 accepted={a} delivered={a} expired=0 cancelled=0 used=0')
    ctrl('QUERY_VENDOR_CHILD','version=1 generation=1 epoch=1 handle=1 phy_result=0 installed=1 scheduled=1')
    emit('REPORT_EMIT_BEGIN','version=2 session=1 parent=1 captured_us=8000000')
    emit('SESSION','id=1 parent=1 endpoint_scope=session core_stats_scope=lifetime pattern_base=1')
    emit('BAD_PCM_SCOPE','rx=0 consume=0 capacity=2')
    for i in range(2):
        idx = f'index={i} generation={i+1}'
        emit('CYCLE_TIME',f'version=2 index={i} {owner} generation={i+1} {times(i)} end_us={end[i]} period_us=10000 bytes=320 '
             'valid=1 frozen=1 scope=accepted-request-to-completed-STOP-local')
        emit('CYCLE_SOURCE',f'version=2 {idx} {source(i)} scope=actual-generation-completion-local')
        emit('CYCLE_RX',f'version=2 {idx} {stats(i)} zero=0 skipped=0 returned=0 return_invalid=0 return_over_target=0 scope=per-stream-core-delta')
        emit('CYCLE_REJECT',f'version=2 {idx} unknown=0 valid=0 content_invalid=0 incomplete=0 host_late=0 scope=public-validity-gate-not-RF-loss')
        emit('CYCLE_LATE',f'version=2 {idx} accepted=0 dispatched=0 selected=0 returned=0 cancel_before=0 cancel_after=0 expire_before=0 expire_after=0 scope=per-stream-owned-v3-retirement')
        emit('CYCLE_STOP_TAIL',tail(i))
        emit('CYCLE_STOP_FAILURE',failure(i))
        emit('CYCLE',f'{idx} origin_us={start[i]+5000} end_us={end[i]} {total(i)} accepted={sum(rx[:i+1])+cancel} delivered={sum(rx[:i+1])} '
             f'cancel_before={cancel} cancel_after=0 tx_used=0 rx_used=0 credits=2 samples={min(4,rx[i])}')
        for f in range(min(4,rx[i])):
            emit('CYCLE_SAMPLE',f'cycle={i} generation={i+1} '+' '.join(sample(i,f)))
    emit('TRACE',f'generation=2 samples={min(4,rx[1])}')
    for j in range(min(4,rx[1])):
        seq,crc,at = sample(1,j)
        emit('SAMPLE',f'{seq} bytes=320 {crc} quality=0 {at} generation=2')
    emit('STOP_TAIL',tail(1))
    emit('STOP_FAILURE',failure(1))
    emit('END','node=2 fault=0 '+total(1)+' sent=0')
    emit('STATS',f'rx_bytes={k*320} tx_used=0 rx_used=0 credits=2',irq=False)
    emit('CONSUMPTION',f'consumed={k} zero=0 scope=core-lifetime')
    emit('RX_PUBLIC',f'ingress={a} accepted={a} delivered={k} consumed={k} reject_state=0 reject_stale=0 reject_invalid=0 '
         f'reject_late=0 reject_duplicate=0 reject_full=0 cancel_before={cancel} cancel_after=0 expire_before=0 expire_after=0 used=0')
    emit('SOURCE_CREDIT','generation=2 checks=0 collected=0 restored=0 errors=0 scope=latest-stream')
    emit('TX_OUTCOME',f'completed=0 unconfirmed={n} expired=0 cancelled=0 failed=0')
    emit('FIRST_FAILURE','version=1 parent=1 session=1 generation=0 phase=0 result=0')
    emit('SOURCE_RUN',f'version=1 parent=1 generation=2 {source(1)} scope=last-source-stream-actual-completion')
    emit('DEADLINE','active=0 armed=0')
    for i in range(2):
        who = f'version=1 {owner} index={i} generation={i+1}'
        emit('QUERY_WINDOW',f'{who} complete=1 fault=0 {times(i)} origin_us={start[i]+5000} end_us={end[i]} {source(i)}')
        emit('QUERY_WINDOW_TX',f'{who} submitted={tx[i]} sent=0 errors={tx[i]} rejected={300-tx[i]} skipped=0 completed=0 unconfirmed={tx[i]} '
             'failed=0 cancelled=0 expired=0 checks=0 collected=0 restored=0 credit_errors=0 tx_used=0 credits=2')
        emit('QUERY_WINDOW_RX',f'{who} {stats(i)} received={rx[i]} bad_rx=0 valid_consumed={rx[i]} bad_consume=0 zero=0 rx_used=0 valid=1 frozen=1')
        emit('QUERY_RX_MAP',f'version=1 {owner} generation={i+1} fault=0 rx={rx[i]} outside=0 dup=0 reorder=0 base={base[i] if rx[i] else 0} '
             f'changes=0 at=0 seq=0 frame=0 map={(1<<rx[i])-1:075x}')
    emit('REPORT_EMIT_END','version=2 session=1 parent=1 dropped=0')
    ctrl('BMIC_INPUT_RETIRED','version=1 generation=1 epoch=1 acb=0 iob=1 installed=1 checked=1 matched=1 retired=1')
    ctrl('PARENT_MATERIAL_RETIRED','generation=1 fault=0 cleared=1 scope=private-copy-only')
    ctrl('PARENT_AUTH_RETIRED','generation=1 fault=0 notification_error=0')
    emit('LLCP_END','close=0 destroyed=1 queued=0 submitted=0 received=0','CTRL',False)
    ctrl('QUERY_VENDOR_CONTEXT','version=1 generation=1 acb=0 group=8 label=0 precursor=1 proposal=1 member=0 '
         'instant=50440 ticks=80 sdu_g=320 sdu_t=320 error=0 retired=1')
    emit('END','bound=1 native_disconnect=1 detach_failed=0 scope=pcm-control','CTRL',False)
    emit('SCOPE','version=3 generation=1 phase=5 fault=0 removed=1 queued=0','DISC')
    ctrl('DEVICE_SERVER_HANDOFF','version=2 generation=1 parent=0 type=0 address=eeef339b8d5c known_peer_only=1 radio_removed=1')
    ctrl('QUERY_RESPONDER_END','version=2 generation=1 conn=0 state=98 down=1 reason=16 pair_events=1 pair_status=0 '
         'auth_events=1 auth_status=0 auth_info=1 foreign=0 invalid=0 first_control=17')
    return ('\r\n'.join(lines)+'\r\n').encode()


def alter(raw, before, after):
    a,b = before.encode(),after.encode()
    if a not in raw:
        raise AssertionError(before)
    return raw.replace(a,b,1)


class Restart(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = fixture()

    def test_identity_cumulative_and_window_deltas(self):
        report = qr.read_t(self.raw)
        self.assertTrue(qr.quiet_t(self.raw))
        self.assertTrue(report['quiet'] and report['complete'])
        self.assertFalse(report['full_acceptance'])
        self.assertEqual(report['identity']['generations'],[1,2])
        self.assertEqual(json.loads(json.dumps(report))['ledger']['tx']['collected'],599)
        a,b = report['windows']
        self.assertEqual((a['tail']['associated'],b['tail']['associated']),(1,0))
        self.assertEqual((a['rx']['cancel_before'],b['rx']['cancel_before']),(1,0))
        self.assertEqual((b['cycle']['received'],b['rx']['received'],b['rx']['valid_consumed']),(597,297,297))
        self.assertEqual((a['actual_source_span_us'],b['actual_source_span_us']),(2990000,2990000))
        self.assertEqual(a['map']['t_seq_by_ramp'][2],[2,0])
        self.assertEqual(b['map']['t_seq_by_ramp'][0],[0,351])
        self.assertEqual(b['map']['t_indices'],list(range(297)))
        self.assertNotEqual(a['samples'][0]['crc'],b['samples'][0]['crc'])
        self.assertEqual(report['retire_track']['source_counts'],[300,299])
        self.assertEqual(report['retire_track']['rows'][300]['event'],364)

    def test_distinct_endpoint_capture_clock_and_bounds(self):
        def edit(at, before, after):
            lines = self.raw.splitlines(keepends=True)
            i = [j for j,line in enumerate(lines) if b'] SAMPLE ' in line][at]
            lines[i] = alter(lines[i],before,after)
            return b''.join(lines)
        r = qr.read_t(edit(0,'capture_us=4900000','capture_us=4900029'))
        self.assertTrue(r['complete'],r['errors'])
        b = r['windows'][1]
        self.assertEqual(b['samples'][0]['capture_us'],4900000)
        self.assertEqual(b['endpoint_samples'][0]['capture_us'],4900029)
        for i,before,after in [(0,'4900000','4899999'),(0,'4900000','4910001'),
                               (3,'4930000','7950001'),(0,'capture_us=4900000 ',''),
                               (0,'seq=351','seq=352'),(0,'crc=c9efa090','crc=b9a27f3a')]:
            with self.subTest(i=i,after=after):
                r = qr.read_t(edit(i,before,after))
                self.assertTrue(r['quiet'])
                self.assertTrue(r['errors'])
                self.assertFalse(r['complete'])

    def test_stop_reply_cannot_precede_public_ready(self):
        for gen,epoch in ((2,3),(3,5)):
            lines = self.raw.splitlines(keepends=True)
            e = next(i for i,line in enumerate(lines) if b'] EVENT type=0 op=4 ' in line and
                     f'generation={gen} '.encode() in line)
            r = next(i for i,line in enumerate(lines) if f'] SERVICE_MEDIA_REPLY epoch={epoch} '.encode() in line)
            lines[e],lines[r] = lines[r],lines[e]
            self.assertFalse(qr.quiet_t(b''.join(lines)))

    def test_only_preassociation_refusal_may_precede_the_two_starts(self):
        prefix = b'[AUDIOPCM] QUERY_START_DECISION parent=1 index='
        early = prefix+b'0 operation=1 prepared_us=960000 associated=0 ready=0 queued=0 result=12 irq=0\r\n'
        raw = self.raw.replace(b'count=2 overflow=0', b'count=3 overflow=0', 1)
        raw = raw.replace(prefix+b'1',prefix+b'2').replace(prefix+b'0',early+prefix+b'1')
        data = qr.read_t(raw)
        self.assertTrue(data['complete'], data)
        self.assertEqual(len(data['start_decisions']),3)
        for wrong in (early.replace(b'result=12',b'result=0'),
                      early.replace(b'960000',b'970001'),
                      early.replace(b'queued=0',b'queued=1')):
            self.assertFalse(qr.read_t(raw.replace(early,wrong))['complete'])
        self.assertFalse(qr.read_t(raw.replace(early,b''))['complete'])

    def test_no_minimum_throughput_or_equal_halves(self):
        for x,y in [(300,300),(299,296),(0,3),(3,0),(0,0)]:
            with self.subTest(counts=(x,y)):
                raw = fixture(x,y,(0,1),0)
                report = qr.read_t(raw)
                self.assertTrue(report['quiet'] and report['complete'])
                self.assertFalse(report['full_acceptance'])
                self.assertIsNone(report['windows'][0]['map']['sequence_base'])
                self.assertEqual(report['retire_track']['source_counts'],[x,y])
                self.assertEqual([v['generation'] for v in report['retire_track']['rows']],[1]*x+[2]*y)

    def test_exit_never_inferred_from_a_suffix(self):
        for bad in (None,b'',b'old',self.raw[:-1],self.raw+self.raw,self.raw+b'boot.\r\n',
                    self.raw+b'[AUDIOCTRL] FAIL fake\n',self.raw+b'APP|exception:reset\n',
                    self.raw+b'[AUDIOCTRL] NEW_EPOCH irq=0\n'):
            self.assertFalse(qr.quiet_t(bad))
        for tag in ('QUERY_RESTART','ATTACH','SERVICE_CHANNEL_READY','SERVICE_REMOTE_REPLY',
                    'SERVICE_MEDIA_REPLY','SERVICE_CHANNEL_RETIRED','BMIC_INPUT_RETIRED',
                    'PARENT_AUTH_RETIRED','REPORT_CAPTURE','QUERY_RESPONDER_END'):
            line = next(r for r in self.raw.splitlines(keepends=True) if b'] '+tag.encode()+b' ' in r)
            for replacement in (b'',line+line,b'X'+line):
                self.assertFalse(qr.quiet_t(self.raw.replace(line,replacement,1)),tag)
        lines = self.raw.splitlines(keepends=True)
        for p,q in [('PARENT_AUTH_RETIRED','QUERY_RESPONDER_END'),('SERVICE_REMOTE_CALL','SERVICE_REMOTE_REPLY'),
                    ('CYCLE_STOP_TAIL','CYCLE_STOP_FAILURE'),('TX_LEDGER','TX_DRAIN_SCOPE')]:
            i,j = (next(i for i,l in enumerate(lines) if b'] '+t.encode()+b' ' in l) for t in (p,q))
            items = lines.copy()
            items[i],items[j] = items[j],items[i]
            self.assertFalse(qr.quiet_t(b''.join(items)),p)

    def test_reject_mixed_owners_faults_and_unretired_resources(self):
        for a,b in [('windows=2','windows=1'),('epoch=4 error=0 value=030102','epoch=2 error=0 value=030102'),
                    ('epoch=3 error=0 value=040201000200','epoch=3 error=0 value=04020100020c'),
                    ('opcode=3 handle=22','opcode=3 handle=17'),('epoch=1 role=1 handle=1','epoch=2 role=1 handle=1'),
                    ('op=3 result=0 state=4 sync=0 generation=2','op=3 result=0 state=4 sync=0 generation=1'),
                    ('wire=080008c5','wire=080009c5'),('state=98 down=1','state=99 down=1'),
                    ('term_ack=1','term_ack=0'),('cleared=1','cleared=0'),('retired=1','retired=0'),
                    ('sequence=2 epoch=2','sequence=2 epoch=1'),('started=2 ended=2','started=2 ended=1'),
                    ('collected=599 free=2','collected=598 free=1'),('borrowed=0','borrowed=1'),
                    ('active_bindings=0','active_bindings=1'),('active=0 armed=0','active=0 armed=1'),
                    ('state=98','state=98 state=98'),('credits=2','credits=1'),('credit_errors=0','credit_errors=1'),
                    ('associated=1 clock_valid=1','associated=0 clock_valid=1'),
                    ('restarted_us=4500000','restarted_us=4494000'),('token=7','token=6'),
                    ('index=1 generation=2 complete=1','index=1 generation=1 complete=1'),
                    ('generation=2 submitted=299','generation=2 submitted=298'),
                    ('session=1 index=1 generation=2 accepted=297','session=1 index=1 generation=2 accepted=298'),
                    ('notification_error=0','notification_error=1')]:
            with self.subTest(before=a):
                r = qr.read_t(alter(self.raw,a,b))
                self.assertFalse(r['quiet'])
                self.assertIsNotNone(r['exit_error'])
                self.assertIsNone(r['identity'])

    def test_corrupt_or_incomplete_content_does_not_hold_a_released_link(self):
        for a,b in [('QUERY_RX_MAP','LOST_QUERY_RX_MAP'),('base=351','base=300'),
                    ('generation=2 fault=0 rx=297','generation=1 fault=0 rx=297'),
                    ('crc=c9efa090','crc=b9a27f3a'),('seq=351 frame=0','seq=300 frame=0'),
                    ('capture_us=4900000','capture_us=4400000'),
                    ('received=597','received=297'),('valid_consumed=297','valid_consumed=298'),
                    ('operation=4 prepared_us','operation=2 prepared_us'),
                    ('count=2 overflow=0','count=2 overflow=1'),
                    ('CYCLE_SOURCE version=2 index=1','CYCLE_SOURCE version=2 index=0'),
                    ('last_index=299','last_index=300'),('rx_bytes=191040','rx_bytes=0'),
                    ('SOURCE_CREDIT generation=2','SOURCE_CREDIT generation=1'),
                    ('BAD_PCM_SCOPE rx=0','BAD_PCM_SCOPE rx=1')]:
            with self.subTest(before=a):
                r = qr.read_t(alter(self.raw,a,b))
                self.assertTrue(r['quiet'])
                self.assertTrue(r['errors'])
                self.assertFalse(r['complete'])
                self.assertIsNone(r['track_error'])

    def test_partial_clock_is_explicit_and_does_not_imply_rf(self):
        report = qr.read_t(alter(self.raw,'010800ff','010800f7'))
        self.assertTrue(report['quiet'])
        self.assertFalse(report['retire_track']['all_flags'])
        self.assertFalse(report['retire_track']['rows'][0]['clock_sampled'])
        self.assertFalse(report['full_acceptance'])

    def test_retirement_evidence_is_not_an_air_or_exit_gate(self):
        for a,b in [('first_count=300','first_count=299'),('second_source=2','second_source=1'),
                    ('identity_errors=0','identity_errors=1'),('TX_RETIRE_TRACK version=2','TX_RETIRE_TRACK version=1'),
                    ('capacity=600','capacity=300'),('TX_RETIRE_BLOCK offset=3 ','TX_RETIRE_BLOCK offset=4 '),
                    ('data=0001000e000e','data=0001000e000d'),('data=0001000e','data=0002000e'),
                    ('010800ff','010800fe'),('1f3000010108','1f3000810108')]:
            with self.subTest(before=a):
                r = qr.read_t(alter(self.raw,a,b))
                self.assertTrue(r['quiet'])
                self.assertFalse(r['errors'])
                self.assertIsNotNone(r['track_error'])
                self.assertIsNone(r['retire_track'])
                self.assertFalse(r['complete'])


if __name__=='__main__':
    main()
