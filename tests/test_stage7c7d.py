import json
import pytest
from test_stage7c7b import case
from electrochem.domain.schemas import Source, Uncertainty
from electrochem.orchestration.interpretation import interpret
from electrochem.orchestration.model_qualification import qualify, reference

def run(change=None):
    d,s,r=case()
    for p in r.inputs.parameters:
        p.uncertainty=Uncertainty(kind='interval',lower=p.quantity.value*.9,upper=p.quantity.value*1.1)
    d['temperature']=r.inputs.parameters[0].to_dict()
    r.interval_justification=Source(source_id='synthetic',locator='fixture',method='joint bounds',version='1',conditions={'kind':'joint_input_bounds'})
    if change: change(d,r)
    raw=json.dumps(d)
    return qualify(raw,s,r,expected_sha256=interpret(raw).configuration_sha256,formulation='synthetic',assumed_consent=True)

def test_reference():
    assert reference(300,.001,1e-9)==pytest.approx(2.197371130248822e-10,rel=1e-12,abs=0)

def test_qualified():
    o=run(); assert o.status=='CONDITIONAL_MATH_QUALIFIED',o
    assert o.input_interval[0]<o.nominal<o.input_interval[1]
    assert not o.execution_authorized and not o.predictive_authorized and o.experimental_validity=='NOT_VALIDATED'

@pytest.mark.parametrize('change',[lambda d,r:setattr(r,'interval_justification',None),lambda d,r:setattr(r.inputs.parameters[1],'uncertainty',Uncertainty()),lambda d,r:setattr(r,'domain','microemulsion'),lambda d,r:r.assumptions.append('unsupported'),lambda d,r:r.inputs.parameters[1].source.conditions.update(formulation='wrong')])
def test_block(change): assert run(change).status=='BLOCKED'
