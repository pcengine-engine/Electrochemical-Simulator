import pytest
from dataclasses import FrozenInstanceError
from test_stage5a import req
from test_stage5b import request
from electrochem.orchestration.authorization import authorize
from electrochem.orchestration.interpretation import interpret, walk
from electrochem.domain.schemas import ParameterRecord

def setup(factory=req):
    q=factory().to_dict()
    for path,obj in walk(q):
        if isinstance(obj,dict) and {'name','quantity','evidence'} <= obj.keys():
            obj['origin']='supplied'
            obj['source']['conditions']=dict(formulation='synthetic',phase='bulk',temperature_K=298.15)
            if path.startswith('/species/'):
                obj['chemical_id']=q['species'][int(path.split('/')[2])]['species_id']
            elif path.startswith('/activity_coefficients/'):
                obj['chemical_id']=path.split('/')[-1]
    return q

def check(q,**kw):
    import json
    raw=json.dumps(q); args=dict(expected_sha256=interpret(raw).configuration_sha256,formulation='synthetic',exploratory_consent=True,assumed_consent=True); args.update(kw)
    return authorize(raw,**args)

@pytest.mark.parametrize('factory',[req,request])
def test_ready(factory):
    q=setup(factory); o=check(q)
    assert o.status=='EXPLORATORY_READY' and o.configuration_json
    assert all(e[1:] == ('assumed','unknown') for e in o.evidence)
    assert not o.predictive_authorized and o.experimental_validity=='NOT_VALIDATED' and o.solver_execution=='NOT_STARTED'
    with pytest.raises(FrozenInstanceError): o.status='other'

@pytest.mark.parametrize('field,val',[('evidence','estimated'),('evidence','calculated'),('applicability','proxy'),('origin','defaulted'),('active',False),('conflicts',['conflict']),('dependencies',['proxy']),('chemical_id','wrong'),('quantity',None)])
def test_block(field,val):
    q=setup(); q['species'][0]['diffusivity'][field]=val; assert check(q).status=='BLOCKED'

@pytest.mark.parametrize('kw',[{'expected_sha256':'stale'},{'exploratory_consent':False},{'assumed_consent':False},{'formulation':'other'}])
def test_consent(kw): assert check(setup(),**kw).status=='BLOCKED'

def test_conditions():
    q=setup(); q['area']['source']['conditions']['temperature_K']=300; assert check(q).status=='BLOCKED'
