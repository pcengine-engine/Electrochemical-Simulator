import json
import pytest
from test_stage7c7b import case
from electrochem.domain.schemas import Source, Uncertainty
from electrochem.orchestration.interpretation import interpret
from electrochem.orchestration.physical_qualification import assess
from electrochem.presolver.qualification import digest
from electrochem.presolver.stokes_einstein import REQUIRED

def run(change=None):
    d,s,r=case()
    for p in r.inputs.parameters:
        p.uncertainty=Uncertainty(kind='interval',lower=p.quantity.value*.9,upper=p.quantity.value*1.1)
    d['temperature']=r.inputs.parameters[0].to_dict()
    r.interval_justification=Source(source_id='synthetic',locator='fixture',method='joint bounds',version='1',conditions={'kind':'joint_input_bounds'})
    raw=json.dumps(d); h=interpret(raw).configuration_sha256
    e={a:Source(source_id='synthetic',locator='fixture',method='test only',version='1',conditions=dict(configuration_sha256=h,request_sha256=digest(r.to_dict()),formulation='synthetic',phase=r.phase,chemical_id=s,assumption=a,finding='supported')).to_dict() for a in REQUIRED}
    if change: change(e)
    return assess(raw,s,r,expected_sha256=h,formulation='synthetic',evidence=e,assumed_consent=True)

def test_review_only():
    o=run(); assert o.status=='EVIDENCE_REVIEW_REQUIRED',o
    assert o.evidence_sha256 and not o.execution_authorized and not o.predictive_authorized and o.experimental_validity=='NOT_VALIDATED'

@pytest.mark.parametrize('key,value',[('configuration_sha256','stale'),('request_sha256','stale'),('chemical_id','wrong'),('phase','wrong'),('finding','conflicting'),('assumption','wrong')])
def test_mismatch(key,value):
    assert run(lambda e:next(iter(e.values()))['conditions'].update({key:value})).status=='BLOCKED'

def test_missing(): assert run(lambda e:e.pop(next(iter(e)))).status=='BLOCKED'
