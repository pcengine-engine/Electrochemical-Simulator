import pytest
from electrochem.presolver.estimation import *
from electrochem.presolver.matching import match
from test_stage3b import fixture

def p(n,v,u,b=Basis.NONE,chemical_id=None):
    return ParameterRecord(name=n,quantity=Quantity(value=v,units=u,basis=b),evidence=Evidence.ASSUMED,applicability=Applicability.PROXY,source=Source(source_id='synthetic',locator='test only',method='fixture',version='1'),chemical_id=chemical_id)
def req(model,ps,**kw):return EstimateRequest(model=model,inputs=ParameterBundle(parameters=ps),assumptions=kw.pop('assumptions',['synthetic screening']),**kw)
def test_retired():
    q,s,b,e=fixture();assert match(q,s,b,[e],qualified_routes=[s.route_id]).status=='unresolved'
def test_resistance():
    r=req('resistance',[p('kappa',2,'S/m'),p('spacing',2,'mm'),p('area',1,'cm2'),p('geometry_factor',1,'1')]);o=estimate(r)[0];assert o.quantity.value==10;assert o.evidence==Evidence.ESTIMATED;assert o.source.conditions['request']==r.to_dict();assert o.uncertainty.kind=='unknown'
    for key in ('spacing','area','geometry_factor','kappa'):
        x=EstimateRequest.from_json(r.to_json());x.inputs.parameters=[a for a in x.inputs.parameters if a.name!=key];assert estimate(x)[0].quantity is None
    r.inputs.parameters[0].quantity.units='V';assert estimate(r)[0].quantity is None
@pytest.mark.parametrize('case',['valid','basis','zero_temperature','missing','charge'])
def test_ne(case):
    r=req('conductivity',[p('X/charge',1,'1',chemical_id='X'),p('X/D',1e-9,'m2/s',chemical_id='X'),p('X/c',1,'mM',Basis.ENVIRONMENT,'X'),p('T',298,'K'),p('fraction',.5,'1',Basis.VOLUME),p('tortuosity',2,'1'),p('correlation',1,'1')],ions=['X'])
    if case=='basis':r.inputs.parameters[2].quantity.basis=Basis.UNKNOWN
    if case=='zero_temperature':r.inputs.parameters[3].quantity.value=0
    if case=='missing':r.inputs.parameters.pop()
    if case=='charge':r.inputs.parameters[0].quantity.value=.5
    o=estimate(r)
    if case=='valid':assert o[1].quantity.value==pytest.approx(o[0].quantity.value/4);assert 'micellar' in o[0].assumptions[-1]
    else:assert o[0].quantity is None
@pytest.mark.parametrize('dg',[0,1e9])
def test_partition(dg):
    r=req('partition',[p('charge',0,'1'),p('dG',dg,'J/mol'),p('gamma_ref',1,'1'),p('gamma_target',1,'1'),p('dphi',0,'V'),p('T',298,'K')],chemical_id='X',reference='a',target='b',assumptions=['compatible_standard_states']);o=estimate(r)[0];assert (o.quantity.value==1 if dg==0 else o.quantity is None)
@pytest.mark.parametrize('model',['distribution','fast_exchange_diffusion','feed_volume'])
def test_mixture(model):
    ps=[p(i+'/fraction',.5,'1',Basis.VOLUME) for i in ['a','b']]+[p('a/K',1,'1'),p('b/K',2,'1'),p('total',3,'mol/m3',Basis.MIXTURE),p('a/D',1,'m2/s'),p('b/D',2,'m2/s')]+[p(i+'/w',.5,'1',Basis.MASS) for i in ['a','b']]+[p('a/density',1,'kg/m3'),p('b/density',2,'kg/m3')]
    r=req(model,ps,environments=['a','b'],reference='a',chemical_id='X',assumptions=['local_equilibrium','fast_exchange_long_wave','additive_component_volumes']);o=estimate(r);assert o[0].quantity.value==pytest.approx({'distribution':2,'fast_exchange_diffusion':5/3,'feed_volume':2/3}[model]);r.assumptions=[];assert estimate(r)[0].quantity is None
