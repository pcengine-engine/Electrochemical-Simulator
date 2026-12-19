from dataclasses import replace
import pytest
from test_stage7c5 import graph
from electrochem.orchestration.applicability import Conditions, qualify_chain
from electrochem.presolver.estimation import EstimateRequest
from electrochem.domain.schemas import Uncertainty, ParameterRecord
C=Conditions('synthetic formulation','aqueous',298)
def setup():
    nodes=[]
    for n in graph():
        r=EstimateRequest.from_json(n.request_json)
        for p in r.inputs.parameters:
            p.source.conditions=dict(formulation=C.formulation,phase=C.phase,temperature_K=C.temperature_K)
            v=p.quantity.value
            p.uncertainty=Uncertainty(kind='interval',lower=v,upper=v)
        nodes.append(replace(n,request_json=r.to_json()))
    return nodes

def change(n,key,fn):
    r=EstimateRequest.from_json(n.request_json); fn(next(p for p in r.inputs.parameters if p.name==key)); return replace(n,request_json=r.to_json())

def test_exact():
    a,b=setup(); o=qualify_chain(a,b,C); assert o.status=='SCREENED'; assert o.resistance_interval_ohm[0]==pytest.approx(ParameterRecord.from_json(o.records[-1]).quantity.value); assert o.model_discrepancy=='unknown' and not o.predictive_authorized

def test_interval():
    a,b=setup(); b=change(b,'spacing',lambda p:setattr(p,'uncertainty',Uncertainty(kind='interval',lower=1,upper=3))); o=qualify_chain(a,b,C); v=ParameterRecord.from_json(o.records[-1]).quantity.value; assert o.resistance_interval_ohm==pytest.approx((v/2,v*1.5))

@pytest.mark.parametrize('key,value',[('phase','oil'),('formulation','other'),('temperature_K',300)])
def test_conditions(key,value):
    a,b=setup(); b=change(b,'area',lambda p:p.source.conditions.update({key:value})); assert qualify_chain(a,b,C).status=='UNRESOLVED'

def test_unknown():
    a,b=setup(); a=change(a,'X/D',lambda p:setattr(p,'uncertainty',Uncertainty())); o=qualify_chain(a,b,C); assert o.status=='SCREENED' and o.resistance_interval_ohm is None and o.conductivity_interval_S_m is None

def test_invalid_interval():
    a,b=setup(); b=change(b,'spacing',lambda p:setattr(p,'uncertainty',Uncertainty(kind='interval',lower=0,upper=3))); assert qualify_chain(a,b,C).status=='UNRESOLVED'

def test_singular():
    a,b=setup(); a=change(a,'X/D',lambda p:setattr(p,'uncertainty',Uncertainty(kind='interval',lower=0,upper=2e-9))); assert qualify_chain(a,b,C).status=='UNRESOLVED'
