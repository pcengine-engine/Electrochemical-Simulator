import json
import pytest
import yaml
from dataclasses import FrozenInstanceError
from test_stage5a import req
from test_stage5b import request
from electrochem.orchestration.interpretation import interpret

@pytest.mark.parametrize('factory',[req,request])
@pytest.mark.parametrize('fmt',['json','yaml','typed'])
def test_valid(factory,fmt):
    q=factory(); raw=q if fmt=='typed' else q.to_json() if fmt=='json' else yaml.safe_dump(q.to_dict())
    r=interpret(raw,fmt); assert r.proposal and r.proposal.route==q.model_version; assert r.normalized_request_json==q.to_json(); assert r.solver_execution=='NOT_STARTED' and not r.predictive_authorized
    with pytest.raises(FrozenInstanceError): r.original_input='changed'

def test_units():
    q=req(); q.temperature.quantity.value=25; q.temperature.quantity.units='degC'; r=interpret(q); assert r.proposal
    c=next(x for x in r.conversions if x.path=='/temperature/quantity'); assert json.loads(c.normalized_json)['value']==298.15; assert 'synthetic' in r.normalized_request_json

@pytest.mark.parametrize('case',['missing','unknown','unit','nan','identity','source','charge','atoms','gamma','standard','conflict','proxy','waveform','phase','defaulted','missing_applicability'])
def test_reject(case):
    d=request().to_dict()
    if case=='missing': del d['temperature']
    elif case=='unknown': d['extra']=1
    elif case=='unit': d['temperature']['quantity']['units']='bad'
    elif case=='nan': d['temperature']['quantity']['value']=float('nan')
    elif case=='identity': d['species'][0]['identity_state']='unknown'
    elif case=='source': d['reaction']['source']=None
    elif case=='charge': d['species'][0]['charge']=2
    elif case=='atoms': d['species'][0]['atoms']={'C':1}
    elif case=='gamma': d['activity_coefficients']={}
    elif case=='standard': d['standard_concentration']['quantity']['value']=2
    elif case=='conflict': d['temperature']['conflicts']=['other']
    elif case=='proxy': d['temperature']['applicability']='proxy'
    elif case=='waveform': d['end']['quantity']['value']=0
    elif case=='phase': d['species'][0]['phase']='oil'
    elif case=='defaulted': d['temperature']['origin']='defaulted'
    elif case=='missing_applicability': del d['temperature']['applicability']
    r=interpret(json.dumps(d)); assert not r.proposal and r.normalized_request_json is None and r.questions

@pytest.mark.parametrize('raw,fmt',[('{"model_version":1,"model_version":2}','json'),('a: 1\na: 2','yaml'),('a: &a [1]\nb: *a','yaml'),('a: .nan','yaml')])
def test_parser(raw,fmt): assert interpret(raw,fmt).errors

def test_text():
    r=interpret('Temperature: 25 degC\nscan rate: 100 mV/s\nmaybe iron in oil','text'); assert len(r.extracted)==2 and len(r.conversions)==2 and r.unresolved and r.questions and not r.proposal

def test_text_duplicate(): assert interpret('Temperature: 25 degC\nTemperature: 30 degC','text').errors
