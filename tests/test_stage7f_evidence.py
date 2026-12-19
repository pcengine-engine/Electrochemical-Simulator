import pytest
from electrochem.formulation_evidence import assess
from electrochem.formulation_intake import review
from test_stage7f_formulation import inputs,q

def setup():
    d=review(*inputs()); h=assess(d,[])['context_sha256']; return d,h

def records(h):
    return [dict(name=n,quantity=q(v,u),evidence='measured',applicability='target_conditions',source=dict(source_id='synthetic',locator='test fixture',method='synthetic',version='1',conditions=dict(phase='liquid',formulation_context_sha256=h)),chemical_id='tracer' if n=='hydrodynamic_radius' else None) for n,v,u in [('temperature',298.15,'K'),('viscosity',1,'mPa s'),('hydrodynamic_radius',1,'nm')]]

def request(p,domain='homogeneous_liquid'):
    from electrochem.presolver.stokes_einstein import REQUIRED
    return dict(phase='liquid',domain=domain,identity=dict(chemical_id='tracer',state='user_confirmed',source=p[0]['source']),inputs=dict(parameters=p),assumptions=sorted(REQUIRED))

def test_catalog():
    d,h=setup(); r=assess(d,[]); assert len(r['model_catalog'])==7 and not r['execution_authorized']
def test_screen():
    d,h=setup(); p=records(h); r=assess(d,p,request(p)); assert r['screening']['evidence']=='estimated'; assert r['screening']['quantity']['value']==pytest.approx(2.18382e-10,rel=1e-4); assert not r['predictive_authorized']; assert r['properties'][1]['normalized_value']==.001

def test_structured_liquid():
    d,h=setup(); p=records(h); assert assess(d,p,request(p,'microemulsion'))['screening']['evidence']=='unresolved'
def test_stale_context():
    d,h=setup(); p=records(h); d['formulation']['temperature']['value']=30; assert not assess(d,p)['properties'][0]['context_bound'];
    with pytest.raises(ValueError): assess(d,p,request(p))
def test_temperature_mismatch():
    d,h=setup(); p=records(h); p[0]['quantity']['value']=300
    with pytest.raises(ValueError): assess(d,p,request(p))
def test_substitution():
    d,h=setup(); p=records(h); r=request(records(h)); r['inputs']['parameters'][1]['quantity']['value']=2
    with pytest.raises(ValueError): assess(d,p,r)
def test_missing_source():
    d,h=setup(); p=records(h); p[0]['source']=None
    with pytest.raises(ValueError): assess(d,p)
