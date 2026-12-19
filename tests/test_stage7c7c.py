import json
import pytest
from test_stage7c7b import case
from electrochem.orchestration.interpretation import interpret
from electrochem.orchestration.estimate_authorization import authorize_estimate

def run(d,s,r,**kw):
    raw=json.dumps(d)
    args=dict(expected_sha256=interpret(raw).configuration_sha256, formulation='synthetic', exploratory_consent=True, assumed_consent=True)
    args.update(kw)
    return authorize_estimate(raw,s,r,**args)

def test_prequalification_not_approval():
    o=run(*case())
    assert o.status=='BLOCKED_MODEL_QUALIFICATION',o
    assert o.prequalification_status=='PREQUALIFIED_PROXY_ONLY'
    assert not o.estimated_execution_authorized and not o.predictive_authorized
    assert o.experimental_validity=='NOT_VALIDATED' and o.solver_execution=='NOT_STARTED'

@pytest.mark.parametrize('kw',[{'expected_sha256':'stale'},{'exploratory_consent':False},{'assumed_consent':False},{'formulation':'other'}])
def test_reject(kw):
    assert run(*case(),**kw).status=='BLOCKED'

def test_wrong_domain():
    d,s,r=case(); r.domain='microemulsion'
    assert run(d,s,r).status=='BLOCKED'

def test_wrong_value():
    d,s,r=case(); d['species'][0]['diffusivity']['quantity']['value']*=2
    assert run(d,s,r).status=='BLOCKED'
