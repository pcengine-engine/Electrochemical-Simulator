import math
import pytest
from electrochem.presolver.stokes_einstein import *

def request():
    def src():return Source(source_id='synthetic',locator='test fixture',method='synthetic',version='1',conditions={'phase':'water'})
    def p(n,v,u):return ParameterRecord(name=n,quantity=Quantity(value=v,units=u,basis=Basis.NONE),source=src(),evidence=Evidence.ASSUMED,applicability=Applicability.TARGET,chemical_id='test:X')
    return DiffusivityRequest(phase='water',domain='homogeneous_liquid',identity=Identity(chemical_id='test:X',source=src(),state='user_confirmed'),inputs=ParameterBundle(parameters=[p('temperature',300,'K'),p('viscosity',1,'mPa s'),p('hydrodynamic_radius',1,'nm')]),assumptions=sorted(REQUIRED))

def test_dimension_and_provenance():
    r=request(); o=screen(r)
    assert o.quantity.si_units=='m2/s' and o.quantity.si_value==pytest.approx(2.197371130248822e-10)
    assert o.evidence==Evidence.ESTIMATED and o.applicability==Applicability.PROXY and o.uncertainty.kind=='unknown'
    assert o.source.conditions['request']==r.to_dict() and o.evidence_match_key() is None

@pytest.mark.parametrize('idx,factor,ratio',[(0,2,2),(1,2,.5),(2,2,.5)])
def test_scaling(idx,factor,ratio):
    r=request(); d=screen(r).quantity.si_value; r.inputs.parameters[idx].quantity.value*=factor
    assert screen(r).quantity.si_value==pytest.approx(d*ratio)

@pytest.mark.parametrize('idx',[0,1,2])
def test_missing(idx):
    r=request(); r.inputs.parameters.pop(idx); assert screen(r).quantity is None

@pytest.mark.parametrize('idx,value',[(0,0),(1,0),(2,0),(0,-1),(1,-1),(2,-1)])
def test_nonphysical(idx,value):
    r=request(); r.inputs.parameters[idx].quantity.value=value; assert screen(r).quantity is None

@pytest.mark.parametrize('idx',[0,1,2])
def test_wrong_units(idx):
    r=request(); r.inputs.parameters[idx].quantity.units='V'; assert screen(r).quantity is None

def test_basis():
    r=request(); r.inputs.parameters[1].quantity.basis=Basis.UNKNOWN; assert screen(r).quantity is None

@pytest.mark.parametrize('domain',['structured_microemulsion','unknown','bicontinuous'])
def test_domain(domain):
    r=request(); r.domain=domain; assert screen(r).quantity is None

@pytest.mark.parametrize('case',['identity','entered','assumptions','phase','radius_identity','applicability'])
def test_context(case):
    r=request()
    if case=='identity':r.identity=None
    if case=='entered':r.identity.state='user_entered'
    if case=='assumptions':r.assumptions=[]
    if case=='phase':r.phase='oil'
    if case=='radius_identity':r.inputs.parameters[2].chemical_id='other'
    if case=='applicability':r.inputs.parameters[1].applicability=Applicability.UNKNOWN
    assert screen(r).quantity is None

def test_interval():
    r=request()
    for p in r.inputs.parameters:p.uncertainty=Uncertainty(kind='interval',lower=p.quantity.value*.9,upper=p.quantity.value*1.1)
    assert screen(r).uncertainty.kind=='unknown'
    r.interval_justification=Source(source_id='synthetic',locator='fixture',method='joint bounds',version='1',conditions={'kind':'joint_input_bounds'})
    o=screen(r); d=o.quantity.value
    assert o.uncertainty.lower==pytest.approx(d*.9/1.1**2) and o.uncertainty.upper==pytest.approx(d*1.1/.9**2)

def test_invalid_interval():
    r=request(); r.inputs.parameters[1].uncertainty=Uncertainty(kind='interval',lower=0,upper=2); assert screen(r).quantity is None
