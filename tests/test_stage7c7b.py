import json
import pytest
from test_stage7c3 import fixture
from electrochem.orchestration.estimate_qualification import prequalify_diffusivity
from electrochem.orchestration.interpretation import interpret
from electrochem.presolver.stokes_einstein import screen

def case():
    d,s,r=fixture()
    t=r.inputs.parameters[0].quantity.si_value
    for p in r.inputs.parameters:
        p.origin='supplied'; p.source.conditions.update(formulation='synthetic',temperature_K=t)
    d['temperature']=r.inputs.parameters[0].to_dict()
    d['species'][0]['diffusivity']['quantity']=screen(r).quantity.to_dict()
    return d,s,r

def run(d,s,r,**kw):
    raw=json.dumps(d); args=dict(expected_sha256=interpret(raw).configuration_sha256,formulation='synthetic',assumed_consent=True); args.update(kw)
    return prequalify_diffusivity(raw,s,r,**args)

def test_prequalified():
    out=run(*case()); assert out.status=='PREQUALIFIED_PROXY_ONLY',out.reason
    assert not out.execution_authorized and not out.predictive_authorized and out.experimental_validity=='NOT_VALIDATED'

@pytest.mark.parametrize('change',['stale','consent','formulation','temperature','target','identity','domain'])
def test_block(change):
    d,s,r=case(); kw={}
    if change=='stale':kw['expected_sha256']='bad'
    if change=='consent':kw['assumed_consent']=False
    if change=='formulation':kw['formulation']='other'
    if change=='temperature':r.inputs.parameters[1].source.conditions['temperature_K']=999
    if change=='target':d['species'][0]['diffusivity']['quantity']['value']*=2
    if change=='identity':r.identity.chemical_id='other'
    if change=='domain':r.domain='microemulsion'
    assert run(d,s,r,**kw).status=='BLOCKED'
