"""Independent T301-only admission after the completed isolated G305 witness.

No combined installation, extra G interrogation, paired boot, media or recovery.
Peer integrity covers preserved evidence and process samples, not live RF.
"""
import hashlib
import os
from pathlib import Path
from types import ModuleType

SELF=Path(__file__).absolute()
READY_DRIVER='c27546f4d31b1743f490dc2b419ad1e71370161b1b207e223622e367e132c223'


def _load():
    p=SELF.with_name('maintenance_ready.py')
    raw=p.read_bytes()
    if p.resolve()!=p or hashlib.sha256(raw).hexdigest()!=READY_DRIVER:
        raise ValueError('ready identity')
    obj=ModuleType('idle_ready')
    obj.__file__=str(p)
    exec(compile(raw,str(p),'exec'),vars(obj))
    return obj


r=_load()
g,q,m,w,G,T=r.g,r.q,r.m,r.w,r.G,r.T
need,digest,sha=q.need,q.digest,q.sha


def _formal():
    r._formal()
    need(SELF.resolve()==SELF==q.HERE/'maintenance_t.py','production T only')


def plan():
    profile=q.plan()
    need(digest(profile)==m.PROFILE,'wrong quarantine')
    return g._plan(profile,T)


def _peer():
    # Replay the new G only. Its installation remains auditable during the later T stage.
    proof=r._proof(r._request(),G)
    need(proof['serial']==G and proof['new_g_resources_quiet'] is True,'missing G retirement')
    return proof


def _request():
    proof=_peer()
    profile=q.load(q.M/'plan.json')
    prior=q._context(profile,T)
    need(prior[G]['quiet']==proof['snapshot'] and prior['end_ns']<proof['end_ns'],'G predecessor')
    return dict(operator=sha(q.read(SELF)),ready_driver=READY_DRIVER,plan=g._plan(profile,T),
                action=T,profile=m.PROFILE,preceding=digest(prior),origin=prior['start_ns'],
                after=proof['end_ns'],g_ready=digest(proof),site_review_required=True,
                peer_isolation_required=True,**g.s.NO)


def _marker(edge):
    return q.R/('t-peer-'+edge+'.json')


def preflight():
    q._unused(T)
    r._stage(True,G)
    need(not any(os.path.lexists(p) for p in (_marker('before'),_marker('after'),
             r._intent(T),r._mark(T,'return'))),'previous T intent')
    request=_request()
    q._unused(T)
    return request


def _retain(request,state,edge):
    need(digest(_peer())==request['g_ready'],'G evidence changed')
    # state() enumerates six host nodes only. It does not open any endpoint.
    m._save(_marker(edge),dict(edge=edge,peer=request['g_ready'],request=digest(request),owner=state(G)))


def _replay(request):
    result=g._review(request)
    before,after=[q.load(_marker(k)) for k in ('before','after')]
    stamps=[]
    for edge,entry in (('before',before),('after',after)):
        point=entry['owner']
        need(entry==dict(edge=edge,peer=request['g_ready'],request=digest(request),owner=point),
             'T guard receipt')
        w.d.helpers()[0].compare(point['live'],point['topology'],point['bridge'])
        stamps.append(point['stamp'])
    need(all(type(x) is int for x in stamps) and request['after']<
         q.load(q.M/(T+'.json'))['owner']['stamp']<stamps[0]<q.load(g._out(T)/'before.json')['stamp']
         and result['end_ns']<stamps[1],'G exclusion order')
    return dict(serial=T,g_ready=request['g_ready'],peer_observations=digest([before,after]),
                transfer=result,end_ns=stamps[1],resources_separate=True,**g.s.NO)


def review():
    """After T readback, before or after T resources. No G access or approval."""
    return _replay(_request())


def _install(reviewed,site,state,tty,serial):
    _formal()
    request=preflight()
    need(reviewed==digest(request) and site==q.SITE,'independent T review required')
    g._single(request,site,state,tty,serial,peer=lambda:_retain(request,state,'before'))
    g._review(request)
    _retain(request,state,'after')
    return review()


def install(reviewed,site):
    """T only. Never starts the T resource capture."""
    _formal()
    with m._lock() as fd:
        import serial
        need(callable(serial.Serial),'serial support')
        m._drivers()
        m._backups()
        return _install(reviewed,site,m._state(fd),g._tty_state(fd,T),serial)


def _ready_request():
    transfer=review()
    return dict(scope=r.template(g._plan(q.load(q.M/'plan.json'),T)),after=transfer['end_ns'],
                boot=digest(transfer),site_review_required=True,g_ready=transfer['g_ready'])


def ready_preflight():
    r._stage(False,T)
    request=_ready_request()
    r._stage(False,T)
    return request


def review_ready():
    """Both isolated receipts. Preserve all older failures, no further action."""
    r._stage(True,T)
    request=_ready_request()
    proof=r._proof(request,T)
    receipts=q._context(q.load(q.M/'plan.json'),'complete')
    need(receipts[T]['quiet']==proof['snapshot'],'T proof mismatch')
    return dict(g_ready=request['g_ready'],t_ready=proof,isolated_receipts=digest(receipts),**g.s.NO)


def _capture_ready(reviewed,site,state):
    _formal()
    r._one(ready_preflight(),reviewed,site,state,T)
    return review_ready()


def capture_ready(reviewed,site):
    """Different approval from the transfer. No other device operation follows."""
    _formal()
    with m._lock() as fd:
        return _capture_ready(reviewed,site,m._state(fd))
