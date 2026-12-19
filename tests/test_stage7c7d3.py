import json
import pytest
from test_stage7c7b import case
from electrochem.domain.schemas import Source, Uncertainty
from electrochem.orchestration.interpretation import interpret
from electrochem.orchestration.review_policy import review, _review
from electrochem.presolver.qualification import digest
from electrochem.presolver.stokes_einstein import REQUIRED

def fixture():
    d,s,r=case()
    for p in r.inputs.parameters:
        p.uncertainty=Uncertainty(kind='interval',lower=p.quantity.value*.9,upper=p.quantity.value*1.1)
    d['temperature']=r.inputs.parameters[0].to_dict()
    r.interval_justification=Source(source_id='synthetic',locator='fixture',method='joint bounds',version='1',conditions={'kind':'joint_input_bounds'})
    raw=json.dumps(d); h=interpret(raw).configuration_sha256
    e={a:Source(source_id='synthetic',locator='fixture',method='test only',version='1',conditions=dict(configuration_sha256=h,request_sha256=digest(r.to_dict()),formulation='synthetic',phase=r.phase,chemical_id=s,assumption=a,finding='supported')).to_dict() for a in REQUIRED}
    return (raw,s,r),dict(expected_sha256=h,formulation='synthetic',evidence=e,exploratory_consent=True,assumed_consent=True)

def test_production_empty():
    a,k=fixture(); o=review(*a,**k); assert o.status=='REVIEW_REQUIRED',o
    assert o.review_sha256 and not o.execution_authorized and not o.predictive_authorized and o.experimental_validity=='NOT_VALIDATED'

def test_private_exact_match_not_execution():
    a,k=fixture(); o=review(*a,**k)
    p=_review(*a,**k,approved={o.review_sha256}); assert p.status in ('REVIEW_MATCHED','BLOCKED_INPUT_AUTHORIZATION'),p
    assert not p.execution_authorized
    assert _review(*a,**k,approved={'wrong'}).status=='REVIEW_REQUIRED'

def test_changed_evidence():
    a,k=fixture(); o=review(*a,**k)
    next(iter(k['evidence'].values()))['locator']='changed'
    p=_review(*a,**k,approved={o.review_sha256}); assert p.status=='REVIEW_REQUIRED' and p.review_sha256!=o.review_sha256

@pytest.mark.parametrize('key,value',[('exploratory_consent',False),('assumed_consent',False),('expected_sha256','wrong'),('formulation','wrong'),('evidence',{})])
def test_block(key,value):
    a,k=fixture(); k[key]=value; assert review(*a,**k).status=='BLOCKED'

def test_no_public_approval_override():
    a,k=fixture()
    with pytest.raises(TypeError): review(*a,**k,approved={'fake'})
