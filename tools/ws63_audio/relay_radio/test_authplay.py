"""Synthetic AUTH_PLAY on the D2b fixture. No ADVANCE or AUTHPLAY capture."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_advance as d2b
from test_advance import rx, q, tc
from rx_wake_drain_evidence import auth_cycles


A=b'[AUDIOPCM] AUTH_PLAY version=1 parent=1 slot=0 stream=1 checked=77 consumed=54 open=53 irq=0\r\n'
B=b'[AUDIOPCM] AUTH_PLAY version=1 parent=1 slot=1 stream=2 checked=0 consumed=0 open=0 irq=0\r\n'


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        old=d2b.Tests
        cls.addClassCleanup(old.doClassCleanups)
        old.setUpClass()
        cls.board=old.board
        cls.prior=rx.audit(old.data,cls.board,old.base)
        cls.manifest=deepcopy(old.base)
        cls.manifest['repository']['base_commit']='e'*40
        pins={k:sha256(('authplay/'+k).encode()).hexdigest() for k in q.AUTHPLAY}
        for k,h in pins.items():cls.manifest['files']['source/'+k]={'sha256':h}
        cls.enterClassContext(patch.dict(q.AUTHPLAY,pins))
        cls.enterClassContext(patch.object(q,'AUTHPLAY_COMMIT','e'*40))
        tag=b'[AUDIOPCM] SINK_SPLIT '
        x,y,z=old.data.split(tag)
        cls.raw=x+A+tag+y+B+tag+z

    def test_tail_play(self):
        m = deepcopy(self.manifest)
        m['repository']['base_commit'] = q.TAILPLAY_COMMIT
        for k,h in q.TAILPLAY.items():
            m['files']['source/'+k] = {'sha256':h}
        x = A.replace(b'AUTH_PLAY',b'TAIL_PLAY')
        y = B.replace(b'AUTH_PLAY',b'TAIL_PLAY')
        raw = self.raw.replace(A,x+A).replace(B,y+B)
        out = rx.audit(raw,self.board,m)
        trace = out.pop('tail_play')
        self.assertEqual(out,rx.audit(self.raw,self.board,self.manifest))
        self.assertEqual(trace['streams'][0]['consumed'],54)
        self.assertFalse(trace['full_acceptance'])
        for wrong in (self.raw,raw.replace(x,x+x),raw.replace(x+A,A+x),raw.replace(x,y),
                      raw.replace(x,x.replace(b'irq=0',b'irq=1')),
                      raw.replace(x,x.replace(b'open=53',b'open=55')),
                      raw.replace(x,x.replace(b'checked=77',b'checked=53')),
                      raw.replace(x,x.replace(b'77 consumed=54',b'149 consumed=149'))):
            with self.assertRaises(ValueError):
                rx.audit(wrong,self.board,m)
        with self.assertRaises(ValueError):
            rx.audit(raw,self.board,self.manifest)
        for file in ('platform/ws63_native_work.c','platform/ws63_service_channel.h','app/audio_control.c'):
            bad = deepcopy(m)
            bad['files']['source/'+file]['sha256'] = '1'*64
            with self.assertRaises(ValueError):
                rx.audit(raw,self.board,bad)

    def test_fastpoll_layout(self):
        m = deepcopy(self.manifest)
        m['repository']['base_commit'] = q.FASTPOLL_COMMIT
        for k,h in q.FASTPOLL.items():
            m['files']['source/'+k] = {'sha256':h}
        raw = self.raw.replace(A,A.replace(b'AUTH_PLAY',b'TAIL_PLAY')+A)
        raw = raw.replace(B,B.replace(b'AUTH_PLAY',b'TAIL_PLAY')+B)
        self.assertEqual(q.split_family(m),'fastpoll')
        self.assertFalse(rx.audit(raw,self.board,m)['tail_play']['full_acceptance'])
        for key in ('core/audio_core.c','core/audio_internal.h','platform/ws63_service_timing.c'):
            broken=deepcopy(m)
            broken['files']['source/'+key]['sha256']='a'*64
            with self.assertRaises(ValueError):
                rx.audit(raw,self.board,broken)
        with self.assertRaises(ValueError):
            rx.audit(self.raw,self.board,m)

    def test_reanchor_layout(self):
        m = deepcopy(self.manifest)
        m['repository']['base_commit'] = q.REANCHOR_COMMIT
        for k,h in q.REANCHOR.items():
            m['files']['source/'+k] = {'sha256':h}
        raw = self.raw.replace(A,A.replace(b'AUTH_PLAY',b'TAIL_PLAY')+A)
        raw = raw.replace(B,B.replace(b'AUTH_PLAY',b'TAIL_PLAY')+B)
        self.assertEqual(q.split_family(m),'reanchor')
        self.assertFalse(rx.audit(raw,self.board,m)['tail_play']['full_acceptance'])
        for tag in (b'TURN_REJOIN',b'TURN_GAP',b'RX_CROSS',b'UPDATE_TURN',b'RX_FIRST_BARRIER'):
            with self.assertRaises(ValueError):
                rx.audit(raw+tag,self.board,m)
        for key in ('app/audio_control.c','platform/ws63_service_update.c','platform/ws63_service_timing.c'):
            broken = deepcopy(m)
            broken['files']['source/'+key]['sha256'] = 'b'*64
            with self.assertRaises(ValueError):
                rx.audit(raw,self.board,broken)

    def test_quietlock_layout(self):
        m = deepcopy(self.manifest)
        m['repository']['base_commit'] = q.QUIETLOCK_COMMIT
        for k,h in q.QUIETLOCK.items():
            m['files']['source/'+k] = {'sha256':h}
        raw = self.raw.replace(A,A.replace(b'AUTH_PLAY',b'TAIL_PLAY')+A)
        raw = raw.replace(B,B.replace(b'AUTH_PLAY',b'TAIL_PLAY')+B)
        self.assertEqual(q.split_family(m),'quietlock')
        self.assertFalse(rx.audit(raw,self.board,m)['tail_play']['full_acceptance'])
        for tag in (b'TURN_REJOIN',b'TURN_GAP',b'RX_CROSS',b'UPDATE_TURN',b'RX_FIRST_BARRIER'):
            with self.assertRaises(ValueError):
                rx.audit(raw+tag,self.board,m)
        for key in ('app/audio_pcm_endpoint.c','platform/ws63_service_update.c','platform/ws63_service_timing.c','platform/ws63_service_channel.c'):
            broken = deepcopy(m)
            broken['files']['source/'+key]['sha256'] = 'c'*64
            with self.assertRaises(ValueError):
                rx.audit(raw,self.board,broken)

    def test_phaselock_layout(self):
        m = deepcopy(self.manifest)
        m['repository']['base_commit'] = q.PHASELOCK_COMMIT
        for k,h in q.PHASELOCK.items():
            m['files']['source/'+k] = {'sha256':h}
        raw = self.raw.replace(A,A.replace(b'AUTH_PLAY',b'TAIL_PLAY')+A)
        raw = raw.replace(B,B.replace(b'AUTH_PLAY',b'TAIL_PLAY')+B)
        self.assertEqual(q.split_family(m),'phaselock')
        self.assertFalse(rx.audit(raw,self.board,m)['tail_play']['full_acceptance'])
        for tag in (b'TURN_REJOIN',b'TURN_GAP',b'RX_CROSS',b'UPDATE_TURN',b'RX_FIRST_BARRIER'):
            with self.assertRaises(ValueError):
                rx.audit(raw+tag,self.board,m)
        for key in ('app/audio_pcm_endpoint.c','app/audio_service_session.c','platform/ws63_service_timing.c','platform/ws63_service_channel.c'):
            broken = deepcopy(m)
            broken['files']['source/'+key]['sha256'] = 'd'*64
            with self.assertRaises(ValueError):
                rx.audit(raw,self.board,broken)

    def test_rolelock_layout(self):
        m = deepcopy(self.manifest)
        m['repository']['base_commit'] = q.ROLELOCK_COMMIT
        for k,h in q.ROLELOCK.items():
            m['files']['source/'+k] = {'sha256':h}
        raw = self.raw.replace(A,A.replace(b'AUTH_PLAY',b'TAIL_PLAY')+A)
        raw = raw.replace(B,B.replace(b'AUTH_PLAY',b'TAIL_PLAY')+B)
        self.assertEqual(q.split_family(m),'rolelock')
        self.assertFalse(rx.audit(raw,self.board,m)['tail_play']['full_acceptance'])
        for tag in (b'TURN_REJOIN',b'TURN_GAP',b'RX_CROSS',b'UPDATE_TURN',b'RX_FIRST_BARRIER'):
            with self.assertRaises(ValueError):
                rx.audit(raw+tag,self.board,m)
        for key in ('app/audio_pcm_endpoint.c','app/audio_service_session.c','platform/ws63_service_timing.c','platform/ws63_service_channel.c'):
            broken = deepcopy(m)
            broken['files']['source/'+key]['sha256'] = 'e'*64
            with self.assertRaises(ValueError):
                rx.audit(raw,self.board,broken)

    def test_prelock_binds_t_grid_to_reviewed_pair(self):
        m=deepcopy(self.manifest)
        m['repository']['base_commit']=q.PRELOCK_COMMIT
        for k,h in q.PRELOCK.items():
            m['files']['source/'+k]={'sha256':h}
        self.assertEqual(q.split_family(m),'prelock')
        marker=b'[AUDIOPCM] SOURCE_PREP_GRID version=1 '
        def timing(role):
            checks=dict(actual_initial_origin=True,absolute_source_schedule=True)
            if role:checks['T_preparation_grid']=True
            return dict(body_policy=dict(scope_record=dict(role=role)),checks=checks)
        q.verify_grid(marker,m,timing(1))
        q.verify_grid(b'',m,timing(0))
        for raw,role in ((marker,0),(marker*2,1),(b'',1)):
            with self.assertRaises(ValueError):q.verify_grid(raw,m,timing(role))
        for key in timing(1)['checks']:
            bad=timing(1)
            bad['checks'][key]=False
            with self.assertRaises(ValueError):q.verify_grid(marker,m,bad)
        for key in ('app/audio_service_session.c','platform/ws63_service_timing.c','platform/ws63_service_timing.h'):
            bad=deepcopy(m)
            bad['files']['source/'+key]['sha256']=q.ROLELOCK[key]
            with self.assertRaises(ValueError):q.split_family(bad)
        with self.assertRaises(ValueError):q.verify_grid(marker,self.manifest,timing(1))

    def test_updopen_binds_t_grid_and_update_files(self):
        m=deepcopy(self.manifest)
        m['repository']['base_commit']=q.UPDOPEN_COMMIT
        for k,h in q.UPDOPEN.items():
            m['files']['source/'+k]={'sha256':h}
        self.assertEqual(q.split_family(m),'updopen')
        marker=b'[AUDIOPCM] SOURCE_PREP_GRID version=1 '
        def timing(role):
            checks=dict(actual_initial_origin=True,absolute_source_schedule=True)
            if role:checks['T_preparation_grid']=True
            return dict(body_policy=dict(scope_record=dict(role=role)),checks=checks)
        q.verify_grid(marker,m,timing(1))
        q.verify_grid(b'',m,timing(0))
        for raw,role in ((marker,0),(marker*2,1),(b'',1)):
            with self.assertRaises(ValueError):q.verify_grid(raw,m,timing(role))
        for key in ('app/audio_service_session.c','platform/ws63_service_timing.c',
                    'platform/ws63_service_timing.h','platform/ws63_service_update.c',
                    'platform/ws63_service_update.h'):
            bad=deepcopy(m)
            bad['files']['source/'+key]['sha256']=q.PRELOCK.get(key,'f'*64)
            with self.assertRaises(ValueError):q.split_family(bad)

    def test_dueturn_binds_t_grid_and_decoupled_play_files(self):
        m=deepcopy(self.manifest)
        m['repository']['base_commit']=q.DUETURN_COMMIT
        for k,h in q.DUETURN.items():
            m['files']['source/'+k]={'sha256':h}
        self.assertEqual(q.split_family(m),'dueturn')
        marker=b'[AUDIOPCM] SOURCE_PREP_GRID version=1 '
        def timing(role):
            checks=dict(actual_initial_origin=True,absolute_source_schedule=True)
            if role:checks['T_preparation_grid']=True
            return dict(body_policy=dict(scope_record=dict(role=role)),checks=checks)
        q.verify_grid(marker,m,timing(1))
        q.verify_grid(b'',m,timing(0))
        for raw,role in ((marker,0),(marker*2,1),(b'',1)):
            with self.assertRaises(ValueError):q.verify_grid(raw,m,timing(role))
        for key in ('app/audio_pcm_endpoint.c','app/audio_service_session.c',
                    'platform/ws63_service_channel.c'):
            bad=deepcopy(m)
            bad['files']['source/'+key]['sha256']=q.UPDOPEN.get(key,'f'*64)
            with self.assertRaises(ValueError):q.split_family(bad)

    def test_mergeturn_binds_t_grid_and_converged_files(self):
        m=deepcopy(self.manifest)
        m['repository']['base_commit']=q.MERGETURN_COMMIT
        for k,h in q.MERGETURN.items():
            m['files']['source/'+k]={'sha256':h}
        self.assertEqual(q.split_family(m),'mergeturn')
        marker=b'[AUDIOPCM] SOURCE_PREP_GRID version=1 '
        def timing(role):
            checks=dict(actual_initial_origin=True,absolute_source_schedule=True)
            if role:checks['T_preparation_grid']=True
            return dict(body_policy=dict(scope_record=dict(role=role)),checks=checks)
        q.verify_grid(marker,m,timing(1))
        q.verify_grid(b'',m,timing(0))
        for raw,role in ((marker,0),(marker*2,1),(b'',1)):
            with self.assertRaises(ValueError):q.verify_grid(raw,m,timing(role))
        for key in ('app/audio_control.c','app/audio_pcm_endpoint.c','core/audio_core.c'):
            bad=deepcopy(m)
            bad['files']['source/'+key]['sha256']=q.DUETURN.get(key,'f'*64)
            with self.assertRaises(ValueError):q.split_family(bad)

    def test_openwake_binds_t_grid_and_post_channel_settle_files(self):
        m=deepcopy(self.manifest)
        m['repository']['base_commit']=q.OPENWAKE_COMMIT
        for k,h in q.OPENWAKE.items():
            m['files']['source/'+k]={'sha256':h}
        self.assertEqual(q.split_family(m),'openwake')
        marker=b'[AUDIOPCM] SOURCE_PREP_GRID version=1 '
        def timing(role):
            checks=dict(actual_initial_origin=True,absolute_source_schedule=True)
            if role:checks['T_preparation_grid']=True
            return dict(body_policy=dict(scope_record=dict(role=role)),checks=checks)
        q.verify_grid(marker,m,timing(1))
        q.verify_grid(b'',m,timing(0))
        for raw,role in ((marker,0),(marker*2,1),(b'',1)):
            with self.assertRaises(ValueError):q.verify_grid(raw,m,timing(role))
        for key in ('app/audio_pcm_endpoint.c','app/audio_service_session.c',
                    'platform/ws63_service_channel.c','platform/ws63_service_timing.c',
                    'platform/ws63_service_update.c'):
            bad=deepcopy(m)
            bad['files']['source/'+key]['sha256']=q.DUETURN.get(key,'f'*64)
            with self.assertRaises(ValueError):q.split_family(bad)

    def test_cross_arm_requires_both_retired_blocks(self):
        m=deepcopy(self.manifest)
        m['repository']['base_commit']=q.RXGAP_COMMIT
        for k,h in q.RXGAP.items():
            m['files']['source/'+k]={'sha256':h}
        self.assertEqual(q.split_family(m),'rxgap')
        m['repository']['base_commit']=q.REJOIN_COMMIT
        with self.assertRaises(ValueError):
            q.split_family(m)
        for k,h in q.REJOIN.items():
            m['files']['source/'+k]={'sha256':h}
        self.assertEqual(q.split_family(m),'rejoin')
        with self.assertRaisesRegex(ValueError,'missing or unexpected TURN_REJOIN'):
            rx.audit(self.raw,self.board,m)
        m['repository']['base_commit']=q.RXGAP_COMMIT
        for k,h in q.RXGAP.items():
            m['files']['source/'+k]={'sha256':h}
        for tag in (b'',b'TURN_GAP',b'RX_CROSS'):
            with self.assertRaisesRegex(ValueError,'missing or unexpected (TURN_GAP|RX_CROSS)'):
                rx.audit(self.raw+tag,self.board,m)
        for k in ('platform/ws63_native_work.c','platform/ws63_service_channel.c','app/audio_pcm_endpoint.c'):
            o=deepcopy(m)
            o['files']['source/'+k]['sha256']='0'*64
            with self.assertRaises(ValueError):
                q.split_family(o)

    def test_old_axis(self):
        m=deepcopy(self.manifest)
        m['repository']['base_commit']=q.OLDTURN_COMMIT
        for k,h in q.OLDTURN.items():
            m['files']['source/'+k]={'sha256':h}
        raw=self.raw
        for i,auth in enumerate((A,B)):
            new=(f'[AUDIOPCM] UPDATE_TURN version=1 parent=1 slot={i} stream={i+1} waiting=0 eligible=0 '
                 'due=0 bound=0 published=0 expired=0 other=0 irq=0\r\n').encode()
            raw=raw.replace(auth,new+auth.replace(b'AUTH_PLAY',b'TAIL_PLAY')+auth)
            s=self.prior['streams'][i]
            extra=(f'[AUDIOPCM] RX_FIRST_BARRIER version=1 parent=1 slot={i} stream={i+1} epoch={i+1} '
                   'n=0,0,0,0,0,0 late=0,0,0,0,0,0 edge=0,0,0 edge_late=0,0,0 early=0 past=0 '
                   f'rest={s["push_late"]} unknown=0 pending=0 span=0,0,0,0 irq=0\r\n').encode()
            fifo=[x for x in raw.splitlines(keepends=True) if b'RX_FIFO_WAIT' in x][i]
            raw=raw.replace(fifo,fifo+extra)
        self.assertEqual(q.split_family(m),'oldturn')
        self.assertFalse(rx.audit(raw,self.board,m)['old_turn']['full_acceptance'])
        for a,b in ((b'pending=0 span',b'pending=1 span'),(b'span=0,0,0,0',b'span=0,1,0,0'),
                    (b'edge_late=0,0,0',b'edge_late=1,0,0'),(b'waiting=0 eligible=0',b'waiting=0 eligible=1'),
                    (b'due=0 bound=0',b'due=0 bound=1'),(extra,b''),(new,b'')):
            broken=raw.replace(a,b,1)
            self.assertNotEqual(raw,broken)
            with self.assertRaises(ValueError):
                rx.audit(broken,self.board,m)

    def test_separate_domains(self):
        out=rx.audit(self.raw,self.board,self.manifest)
        auth=out.pop('auth_play')
        self.assertEqual(out,self.prior)
        self.assertFalse(out['full_acceptance'] or auth['full_acceptance'])
        a,b=auth['streams']
        self.assertEqual((a['ready'],a['taken'],a['checked'],a['consumed'],a['open']),(77,0,77,54,53))
        self.assertEqual((a['early_play'],a['sink_pcm'],a['sink_zero']),(43,245,55))
        self.assertEqual((b['ready'],b['taken'],b['checked'],b['open']),(37,1,0,0))

    def test_width_order_and_population(self):
        for old,new in ((b'parent=1',b'parent=2'),(b'stream=1',b'stream=2'),(b'slot=0',b'slot=1'),
                        (b'version=1',b'version=2'),(b'irq=0',b'irq=1'),(b'open=53',b'open=55'),
                        (b'consumed=54',b'consumed=78'),(b'checked=77',b'checked=78'),
                        (b'open=53',b'open=4294967296'),(b'open=53',b'open=01'),
                        (A,b''),(A,A+A),(A,B),(A,A.rstrip())):
            with self.subTest(new=new),self.assertRaises(ValueError):
                rx.audit(self.raw.replace(A,A.replace(old,new)),self.board,self.manifest)
        shifted=self.raw.replace(A,b'').replace(B,A+B)
        for bad in (shifted,self.raw.replace(b'ready=77 deferred=77',b'ready=77 deferred=76'),
                    self.raw.replace(b'consumed=245',b'consumed=244')):
            with self.assertRaises(ValueError):rx.audit(bad,self.board,self.manifest)

    def test_zero_cannot_pad(self):
        raw=self.raw.replace(b'empty=168 ready=77 deferred=77',b'empty=42 ready=203 deferred=203')
        board=deepcopy(self.board)
        board['timing']['source_after_auth']=auth_cycles(raw,1,board['formal']['timing']['records']['CYCLE_TIME'],1)
        edge=raw.replace(A,A.replace(b'checked=77 consumed=54',b'checked=203 consumed=202'))
        rx.audit(edge,board,self.manifest)  # 202 + 43 == 245 real PCM
        with self.assertRaisesRegex(ValueError,'AUTH_PLAY population'):
            rx.audit(edge.replace(b'consumed=202 open=',b'consumed=203 open='),board,self.manifest)

    def test_identity(self):
        old=d2b.Tests
        for data,m in ((self.raw,old.base),(old.data,self.manifest),
                       (self.raw,dict(self.manifest,pcm_source_after_auth_version=0)),
                       (self.raw,dict(self.manifest,repository=old.base['repository']))):
            with self.assertRaises(ValueError):rx.audit(data,self.board,m)
        self.assertIn('app/audio_pcm_endpoint.h',q.AUTHPLAY)
        for k in q.AUTHPLAY:
            with self.subTest(name=k),patch.dict(self.manifest['files']['source/'+k],sha256='0'*64):
                with self.assertRaises(ValueError):rx.audit(self.raw,self.board,self.manifest)
        with patch.object(q,'AUTHPLAY_COMMIT','UNBOUND'):
            with self.assertRaisesRegex(ValueError,'AUTHPLAY'):rx.audit(self.raw,self.board,self.manifest)
        with self.assertRaisesRegex(ValueError,'AUTHPLAY'):
            tc.supplement('control-relay-authplay-g305-20261229-r1','','23121305','','','',source='a'*40)
        with patch.object(tc,'sealed',side_effect=ValueError('seal')):
            with self.assertRaisesRegex(ValueError,'seal'):
                tc.supplement('control-relay-authplay-g301-20261229-r1','','23121301','','','',source='e'*40)

    def test_same_uart_and_publishers(self):
        # Same channel and all three publisher hashes. The post-auth fixture
        # retained above is synthetic, not another trial or new arm.
        name='authplay-test'
        commit='f'*40
        timer='platform/ws63_service_timing.c'
        def source(k):return ('authplay/'+k).encode()
        old=rx.audit(self.raw,self.board,self.manifest)
        for changed in ('core/audio_core.c',timer):
            pins={**q.AUTHPLAY,changed:sha256(b'changed').hexdigest()}
            m=deepcopy(self.manifest)
            m['repository']['base_commit']=commit
            m['files']['source/'+changed]['sha256']=pins[changed]
            arms={**q.strict_arms(),name:(commit,'20000101','authplay',pins)}
            with patch.object(q,'strict_arms',return_value=arms),patch.dict(q.SPLIT_PINS,{name:pins}):
                self.assertEqual(q.split_family(m),name)
                self.assertEqual(rx.audit(self.raw,self.board,m),old)
                self.assertEqual(q.timing_digest(m,source),pins[timer])
                self.assertEqual(q.timing_digest(self.manifest,source),q.AUTHPLAY[timer])
                with self.assertRaises(ValueError):q.timing_digest(m,lambda k:b'wrong')
                for bad in (dict(m,repository=self.manifest['repository']),
                            dict(m,repository={'base_commit':'0'*40}),
                            dict(m,files=self.manifest['files']),dict(m,pcm_source_slack_version=2)):
                    with self.assertRaises(ValueError):q.split_family(bad)
                with self.assertRaises(ValueError):rx.audit(d2b.Tests.data,self.board,m)
                with patch.object(tc,'sealed',side_effect=ValueError('seal')):
                    def read(label,day):
                        tc.supplement(f'control-relay-{label}-g305-{day}-r1','','23121305','','','',source=commit)
                    with self.assertRaisesRegex(ValueError,'seal'):read(name,'20000101')
                    for label in ('authplay','advance','balance','duplex','turn',name):
                        with self.assertRaisesRegex(ValueError,'identity'):read(label,'20261229')

    def test_reject_ambiguous_or_partial_registration(self):
        pins={**q.AUTHPLAY,'core/audio_core.c':'1'*64}
        partial={k:v for k,v in pins.items() if k!='app/audio_pcm_endpoint.h'}
        for commit,layout,current in ((q.AUTHPLAY_COMMIT,'authplay',pins),('f'*40,'advance',pins),
                                      ('f'*40,'authplay',partial),('f'*40,'authplay',q.AUTHPLAY)):
            arms={**q.strict_arms(),'test':(commit,'20000101',layout,current)}
            with patch.object(q,'strict_arms',return_value=arms),patch.dict(q.SPLIT_PINS,test=current):
                with self.assertRaises(ValueError):q.arm_for_commit(commit)


if __name__=='__main__':unittest.main()
