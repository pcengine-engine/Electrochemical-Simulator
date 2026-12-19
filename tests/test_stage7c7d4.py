import pytest
from electrochem.orchestration.ideal_reference import authorize_reference, POLICY
from electrochem.orchestration.review_policy import review
from test_stage7c7d3 import fixture

def test_reference():
    r=authorize_reference(scenario=POLICY,exploratory_consent=True,assumed_consent=True)
    assert r.status=='IDEAL_REFERENCE_READY'
    assert r.diffusivity==pytest.approx(2.197371130248822e-13,rel=1e-12)
    assert r.interval[0]<r.diffusivity<r.interval[1]
    assert not r.execution_authorized and not r.predictive_authorized and r.experimental_validity=='NOT_VALIDATED'

@pytest.mark.parametrize('scenario,explore,assume', [('real',True,True),(POLICY,False,True),(POLICY,True,False),(POLICY,1,True),(None,True,True)])
def test_block(scenario,explore,assume):
    assert authorize_reference(scenario=scenario,exploratory_consent=explore,assumed_consent=assume).status=='BLOCKED'

def test_real_review_still_blocked():
    a,k=fixture(); assert not review(*a,**k).execution_authorized
