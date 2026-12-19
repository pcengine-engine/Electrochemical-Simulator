import pytest
from electrochem.orchestration import convergence as c
from electrochem.orchestration.reference_cv_authorization import reference_request
from electrochem.orchestration.interpretation import interpret

def call(q,**kw):
    args=dict(expected_sha256=interpret(q).configuration_sha256,exploratory_consent=True,assumed_consent=True,study_consent=True); args.update(kw); return c.study(q,**args)
@pytest.mark.parametrize('kw',[{'study_consent':False},{'study_consent':1},{'assumed_consent':False},{'expected_sha256':'bad'}])
def test_block(kw): assert call(reference_request(),**kw)['status']=='BLOCKED'
def test_changed():
    q=reference_request(); q.grid_points=200; assert call(q)['status']=='BLOCKED'
def test_variants():
    q=reference_request(); base=q.to_json()
    for level in c.LEVELS:
        v=c._variant(base,level); v.grid_points=q.grid_points; v.time_step.quantity.value=q.time_step.quantity.value; v.length.quantity.value=q.length.quantity.value; assert v.to_json()==base

def test_metrics():
    a=dict(time=[0,1,2],potential=[1,0,1],current=[0,-1e-21,1e-21]); assert all(x==0 for x in c.compare(a,a).values())
    b=dict(a,current=[0,0,0]);
    with pytest.raises(ValueError): c.compare(a,b)

def test_timeout(monkeypatch):
    def fail(*a,**k): raise c.subprocess.TimeoutExpired('study',90)
    monkeypatch.setattr(c.subprocess,'run',fail); r=call(reference_request()); assert r['status']=='STUDY_FAILED' and not r['predictive_authorized']
