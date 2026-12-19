import pytest
from electrochem.orchestration.reference_cv_authorization import *
from electrochem.orchestration.authorization import authorize
from electrochem.orchestration.interpretation import interpret
from electrochem.domain.schemas import Evidence, Applicability

def check(q,**kwargs):
    args=dict(expected_sha256=interpret(q).configuration_sha256,exploratory_consent=True,assumed_consent=True); args.update(kwargs)
    return authorize_reference_cv(q,**args)

def test_positive():
    q=reference_request(); r=check(q)
    assert r.status=='EXPLORATORY_READY' and r.estimated_path=='/species/0/diffusivity'
    assert CVRequest.from_json(r.configuration_json).species[0].diffusivity.evidence==Evidence.ESTIMATED
    assert r.interval[0]<q.species[0].diffusivity.quantity.value<r.interval[1]
    assert not r.predictive_authorized and r.experimental_validity=='NOT_VALIDATED' and r.solver_execution=='NOT_STARTED'
    assert authorize(q,expected_sha256=r.configuration_sha256,formulation=FORMULATION,exploratory_consent=True,assumed_consent=True).status=='BLOCKED'

@pytest.mark.parametrize('kw',[{'expected_sha256':'stale'},{'exploratory_consent':False},{'assumed_consent':False},{'exploratory_consent':1}])
def test_consent(kw): assert check(reference_request(),**kw).status=='BLOCKED'

@pytest.mark.parametrize('case',['value','other','proxy','identity','temperature','interval','conflict','unresolved','phase','grid'])
def test_changes(case):
    q=reference_request(); p=q.species[0].diffusivity
    if case=='value': p.quantity.value*=1.01
    elif case=='other': q.area.quantity.value*=2
    elif case=='proxy': p.applicability=Applicability.PROXY
    elif case=='identity': p.chemical_id='real'
    elif case=='temperature': q.temperature.quantity.value=301
    elif case=='interval': p.uncertainty.upper*=2
    elif case=='conflict': p.conflicts=['conflict']
    elif case=='unresolved': p.evidence=Evidence.UNRESOLVED; p.quantity=None; p.uncertainty=Uncertainty()
    elif case=='phase': q.species[0].phase='oil'
    elif case=='grid': q.grid_points+=1
    assert check(q).status=='BLOCKED'
