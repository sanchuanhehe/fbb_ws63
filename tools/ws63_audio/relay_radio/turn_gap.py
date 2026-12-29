"""Additional G post-PUBLIC checks after the original TURN and UPDATE_TURN readers."""
import re
from ingress import rows

COUNTS = ('fit','bound','published','expired','other')
RESULTS = COUNTS[2:]


def check(ok, reason):
    if not ok:
        raise ValueError('TURN_GAP '+reason)


def audit(data, report, trace, role, native_deltas):
    """Use the same turn(..., require_edges=True), report after old_turn(), and per-START native deltas."""
    gaps = rows(data,b'TURN_GAP',b'parent slot stream fit bound published expired other',2,
                b' pending=0 overflow=0')
    updates = rows(data,b'UPDATE_TURN',b'parent slot stream waiting eligible due bound published expired other',2)
    check(updates == report['old_turn']['tx'] and
          len(re.findall(rb'^\[AUDIOPCM\] TURN_GAP [a-z_0-9= ]{1,256}\r?\n(?=\[AUDIOPCM\] UPDATE_TURN )',
                         data,re.M)) == 2, 'missing or crossed UPDATE_TURN')
    stops=rows(data,b'GAP_BARRIER',b'parent slot stream blocked:8',2)
    check(len(re.findall(rb'^\[AUDIOPCM\] GAP_BARRIER [a-z_0-9=, ]{1,256}\r?\n(?=\[AUDIOPCM\] TURN_GAP )',
                         data,re.M))==2, 'crossed GAP_BARRIER')
    t = trace['parent_totals']
    check(type(role) is int and role in (0,1) and t['parent']==report['parent']>0 and
          not t['pending'] and 'unresolved' not in trace, 'role, parent or open ticket')
    whole = trace['edges']['totals']
    low = whole['bound']+whole['credit']+whole['race']
    high = low+whole['early']+whole['late']+whole['owner']
    for i,(g,u,w,f,native) in enumerate(zip(gaps,updates,trace['edges']['by_START'],report['streams'],
                                             native_deltas,strict=True)):
        a = w['after']
        b = stops[i]
        blocked=sum(b['blocked'])
        check(all(b[k]==g[k] for k in ('parent','slot','stream')) and
              blocked<=a['early'] and not (role and blocked), 'blocked outside early on G')
        g['blocked']=b['blocked']
        g['before_lineage']=None if role else a['early']-blocked
        check(all(g[k]==u[k]==a[k]==f[k] for k in ('parent','slot','stream')) and
              g['parent']==t['parent'] and g['slot']==w['index']==i and g['stream']==w['generation']>0 and
              a['edge']==2 and max(g[k] for k in COUNTS)<65536, 'START, edge or counter width')
        # A single delivered predecessor can be seen again before a claim.
        # A successful bind consumes its source ordinal. Never equate fit and callbacks.
        valid = native['dispatch_valid']
        check((not role or not g['fit']) and (role or not u['eligible']) and
              g['bound']<=valid and (not g['fit'] or valid), 'wrong role or absent RX opportunity')
        check(g['bound']==sum(g[k] for k in RESULTS) and g['bound']<=g['fit'] and
              u['bound']==sum(u[k] for k in RESULTS) and u['bound']<=u['due']<=u['eligible']<=u['waiting'] and
              g['fit']+u['waiting']<=a['checks'] and
              all(g[k]+u[k]<=a[k] for k in ('bound',*RESULTS)), 'disjoint admission and issue counts')
        # A fit replaces an EARLY return after timing.considered. The caller
        # can still fail to read its source window (owner), lose credit or race.
        # Reserve the old path's earlier owner exits before using this margin.
        before = u['waiting']-u['eligible']+max(0,u['eligible']-u['due']-a['fifo']-a['early']-a['late'])
        unbound = g['fit']-g['bound']+u['due']-u['bound']
        after = max(0,unbound-a['credit']-a['race'])
        check(before+after<=a['owner'], 'insufficient owner or post-reservation exits')
        low+=after
        high-=before
    check(low<=t['considered']<=high, 'incompatible timing consideration count')
    return dict(version=1,role=role,streams=gaps,considered_bounds=[low,high],full_acceptance=False,
                scope='G post-PUBLIC gap fits count checks. Published means local submission. '
                      'The independent passive update remains part of the original TURN accounting.')


def rejoin(data, checked):
    """A subset of the existing post-PUBLIC admission, never an extra transmission."""
    items = rows(data,b'TURN_REJOIN',b'parent slot stream fit bound published expired other',2)
    check(len(re.findall(rb'^\[AUDIOPCM\] TURN_REJOIN [a-z_0-9= ]{1,256}\r?\n(?=\[AUDIOPCM\] GAP_BARRIER )',
                         data,re.M))==2,'missing or crossed rejoin record')
    for i,(sub,gap) in enumerate(zip(items,checked['streams'],strict=True)):
        check(all(sub[k]==gap[k] for k in ('parent','slot','stream')) and
              all(sub[k]<=gap[k] for k in COUNTS), 'rejoin identity or counts')
        # A failed claim also consumes a fit. Validate both subsets.
        check(sub['bound']==sum(sub[k] for k in RESULTS) and
              0<=sub['fit']-sub['bound']<=gap['fit']-gap['bound'], 'rejoin outcome')
        check(not sub['fit'] or (checked['role']==0 and i==0),'rejoin outside active G update stream')
    return dict(streams=items,full_acceptance=False,
                scope='Only local GAP checks after the normal phase updates. Included in TURN_GAP.')
