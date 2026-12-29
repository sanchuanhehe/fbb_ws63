"""G305 entry and shared single-board resource observation. No reset or automatic chaining."""
import hashlib
import os
from pathlib import Path
import sys
from types import ModuleType

SELF=Path(__file__).absolute()
G_DRIVER='79ea149310ab5b672bc6b58f97c8fd8a5c30329d9571e09b0e718df90b2a1bd9'
# These imports are otherwise lazy in periodic_native_snapshot.capture.
POLICIES={
    'secure_pcm_evidence':'86b9e28ac6116160b0009097462f328004a594d70c0b8b4e55540a891ad93981',
    'application_radio_role':'ab0262b8113926b24a953b58974e38b2da2cccdb8253086b1e7e16f6aecbc78e',
    'relay_source_evidence':'22fa772399c10aa04ce1d2dd94eb8dc3f4352cd5a3e2d36239cd104b1cfa4490',
    'pcm_profile':'8322c729def32d6e836d12ef898b2aebe56582728d0100a62db35f0826fc6cdd',
}
FLAGS=dict(body_restart=True,fault_public=True,crypto_worker=True)
DRIVER='59e2a34e50995c8b8ce76862b1b4454c5b1f2f66d48ef61422fb997b0b467f76'


def _load():
    p=SELF.with_name('maintenance_g.py')
    raw=p.read_bytes()
    if p.resolve()!=p or hashlib.sha256(raw).hexdigest()!=G_DRIVER:
        raise ValueError('G operator identity')
    obj=ModuleType('idle_g')
    obj.__file__=str(p)
    exec(compile(raw,str(p),'exec'),vars(obj))
    return obj


g=_load()
q,m,w,G,T=g.q,g.m,g.w,g.G,g.T
need,digest,sha,js=q.need,q.digest,q.sha,q.js


def _folder(sn=G):
    return q.S/'ready'/g._role(sn)


def _mark(sn,what):
    role='g' if g._role(sn)==G else 't'
    return q.R/(role+'-ready-'+what+'.json')


def _intent(sn=G):
    return _mark(sn,'intent')


def _formal():
    g._formal()
    need(SELF.resolve()==SELF==q.HERE/'maintenance_ready.py','production ready only')


def _stage(complete,sn=G):
    boards={G} if g._role(sn)==G else {G,T}
    ready=boards if complete else boards-{sn}
    for name,want in (('flash',boards),('new',boards),('ready',ready)):
        folder=q.S/name
        if not want:
            need(not os.path.lexists(folder),'ready consumed')
        else:
            need(folder.resolve()==folder and folder.is_dir() and {p.name for p in folder.iterdir()}==want,
                 'wrong ready stage')
    need({p.name for p in q.M.iterdir()}=={'plan.json','preimages.json',*(k+'.json' for k in boards)}
         and not any(os.path.lexists(p) for p in (q.TRIAL,q.S/'used',q.S/'campaign-process.json',
                 q.S/'before-quiet')),'outside isolated stage')
    if not complete:
        need(not os.path.lexists(_intent(sn)) and not os.path.lexists(_mark(sn,'return')),'ready consumed')


def _policies():
    for name,hashcode in POLICIES.items():
        p=q.HERE.parent/(name+'.py')
        q.read(p,hashcode)
        if name not in sys.modules:
            sys.modules[name]=q.pinned(p,hashcode)
        else:
            need(Path(sys.modules[name].__file__).absolute()==p,'unexpected import '+name)
    return sys.modules['pcm_profile'],sys.modules['relay_source_evidence']


def template(p=None):
    if p is None:p=g.plan()
    sn=g._role(p['serial'])
    pcm,relay=_policies()
    build=q.A/p['candidate']['build']
    manifest=q.decode(q.read(build/'manifest.json',p['candidate']['files']['manifest.json']))
    need(pcm.body_restart_policy(manifest)==relay.owner_policy(manifest)==1,'wrong retained mode')
    q.read(q.HERE.parent/'periodic_native_snapshot.py',DRIVER)
    img=q.read(build/'ws63-audio-sign.bin',q.solo.SIGNED[sn])
    names=q.decode(q.due('ready/'+sn+'/snapshot.json'))['expressions']
    need(len(names)==60 and all(names.get(k)==v for k,v in q.snap.QUIET.items()),'resource scope')
    return dict(operator=sha(q.read(SELF)),prior=G_DRIVER,driver=DRIVER,policies=POLICIES,
        options=FLAGS,periodic=False,serial=sn,expressions=digest(list(names.items())),fields=len(names),
        image_checks={hex(a):sha(x) for a,x in q.snap.image_witnesses(img).items()},
        halts=1,resets=0,attempts=1,**g.s.NO)


def _request():
    result=g.review()
    return dict(scope=template(g._plan(q.load(q.M/'plan.json'))),after=result['end_ns'],
                boot=digest(result),site_review_required=True)


def preflight():
    _stage(False)
    request=_request()
    _stage(False)
    return request


def _clean(report,sn=G):
    need('values' in report and 'error' not in report,'no complete resource sample')
    values=report['values']
    need(report['serial']==sn and report['quiet'] is report['resumed'] is report['halt_requested'] is True
         and report['image_witness']['matches'] is True and type(report['exit']) is int and report['exit']==0
         and q.snap.quiet(values) and not any(values[k] for k in ('retired_used','retired_dropped',
             'worker_pending','worker_faults','source_owner_active','source_owner_busy'))
         and values['worker_allocated']==values['worker_freed']==values['worker_deleted']+values['worker_already_gone'],
         'incomplete IDLE retirement')
    for key in ('source_slot','source_account','source_relay','source_timer'):
        need(report[key]['quiet'] is True,'resource '+key)


def _script(report,sn=G):
    """Replay the pinned DUE envelope. Substitute the two new signed witnesses
    and the new named DWARF fields, never the old addresses."""
    old=q.due('ready/'+sn+'/snapshot.tcl').decode('ascii').splitlines()
    start=old.index('proc snapshot_check_image {address expected} {')
    middle=old.index('set snapshot_halt_requested 1')
    end=old.index('} result]')
    build=q.A/f'build-host-relay-idle-node{1 if sn==G else 2}-20261228'
    need(report['serial']==sn,'wrong board')
    need(report['build']==str(build),'wrong image')
    signed=q.read(build/'ws63-audio-sign.bin',q.solo.SIGNED[sn])
    witnesses=q.snap.image_witness_commands(q.snap.image_witnesses(signed))
    rows=[f'echo SNAPSHOT_{k}=[read_memory {v["address"]} 8 {v["size"]}]' for k,v in report['layout'].items()]
    return ('\n'.join(old[:start]+witnesses+old[middle:middle+4]+rows+old[end:])+'\n').encode()


def _proof(request,sn=G):
    need(request['scope']['serial']==sn,'wrong ready request')
    folder=_folder(sn)
    before=q.load(_intent(sn))
    after=q.load(_mark(sn,'return'))
    need(before['reviewed']==digest(request) and before['site']==q.SITE,'ready scope')
    owner=w.d.helpers()[0]
    for point in (before['owner'],after):
        owner.compare(point['live'],point['topology'],point['bridge'])
    need(type(after['stamp']) is type(before['owner']['stamp']) is int and
         request['after']<before['owner']['stamp']<after['stamp'],'ready chronology')
    q.read(folder/'driver.py',DRIVER)
    report=q.load(folder/'snapshot.json')
    _clean(report,sn)
    need(digest(list(report['expressions'].items()))==request['scope']['expressions'],'field order')
    profile=q.load(q.M/'plan.json')
    context=q._context(profile,sn)
    stamp=q._review(profile,sn,context,q.load(q.M/(sn+'.json')))
    proof=q._installed(profile,sn,stamp,context['start_ns'])
    need(_script(report,sn)==q.read(folder/'snapshot.tcl'),'unreviewed snapshot reads')
    return dict(ready=digest(request),snapshot=proof['quiet'],records=digest(proof),
                intent=digest(before),after=digest(after),serial=sn,end_ns=after['stamp'],
                **({'new_g_resources_quiet':True} if sn==G else {'new_t_resources_quiet':True}),**g.s.NO)


def review():
    _stage(True)
    return _proof(_request())


def _one(request,reviewed,site,state,sn):
    _formal()
    _stage(False,sn)
    need(request['scope']['serial']==sn,'wrong board')
    need(reviewed==digest(request) and site==q.SITE,'fresh board review and continuous exclusion required')
    p=g._plan(q.load(q.M/'plan.json'),sn)
    owner=state(sn)
    need(owner['stamp']>request['after'],'stale ready')
    m._save(_intent(sn),dict(reviewed=reviewed,site=site,owner=owner))
    folder=_folder(sn)
    if sn==G:folder.parent.mkdir(mode=0o700)
    m._drivers()
    state(sn)
    try:
        r=q.snap.capture(sn,q.A/p['candidate']['build'],folder,g._flash(sn)/'metadata.json',False,**FLAGS)
    finally:
        m._save(_mark(sn,'return'),state(sn))
    _clean(r,sn)
    need(js(r)==js(q.load(folder/'snapshot.json')) and digest(list(r['expressions'].items()))==
         request['scope']['expressions'] and _script(r,sn)==q.read(folder/'snapshot.tcl'),'snapshot drift')
    m._save(folder/'quiet.json',dict(serial=sn,quiet=True,live_image=True,sha256=sha(q.read(folder/'snapshot.json'))))


def _capture(reviewed,site,state):
    _formal()
    _one(preflight(),reviewed,site,state,G)
    return review()


def capture(reviewed,site):
    """The single protected old halt/read/resume path, after the full new G witness."""
    _formal()
    with m._lock() as fd:
        return _capture(reviewed,site,m._state(fd))
