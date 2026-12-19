import pytest
from electrochem.domain.morphology import *
from electrochem.model import load_config

def q(v,u='1',b=Basis.NONE): return Quantity(value=v,units=u,basis=b)
def conditions(t=298.15): return Conditions(temperature=q(t,'K'),preparation='synthetic mixing',equilibration='synthetic 24 h',pressure_description='ambient')
def source(method='direct_morphology_observation'): return Source(source_id='synthetic',locator='test fixture',method=method,version='1')
def obs(label=None,quantity=None,method='direct_morphology_observation',t=298.15): return Observation(state=State.KNOWN,label=label,quantity=quantity,source=source(method),conditions=conditions(t),applicability=Applicability.TARGET)
def req(**kw): return AssessmentRequest(feed=[],conditions=conditions(),**kw)
def test_roundtrip():
    r=req(phase_count=[obs(quantity=q(1))],morphology=[obs(label='O/W')]); a=assess(r)
    assert a.status=='assessed' and not a.solver_authorized
    assert AssessmentResult.from_json(a.to_json()).to_json()==a.to_json()
@pytest.mark.parametrize('name',['conventional','mvp03_alpha','nmpi_microemulsion','nmpi_mvp02','nmpi_mvp02_package'])
def test_legacy(name):
    c=load_config('examples/'+name+'.yaml'); r=from_legacy_config(c); a=assess(r)
    assert a.status=='unresolved' and a.phase_count.quantity is None and a.morphology.label is None
    assert AssessmentRequest.from_json(r.to_json()).to_json()==r.to_json()
def test_conflict():
    a=assess(req(morphology=[obs(label='O/W'),obs(label='W/O')]))
    assert a.morphology.state==State.CONFLICTING
@pytest.mark.parametrize('method',['recipe percentages','AI inference','visual guess'])
def test_unsupported(method): assert assess(req(morphology=[obs(label='O/W',method=method)])).morphology.state==State.UNKNOWN
@pytest.mark.parametrize('state',[State.UNKNOWN,State.NOT_MEASURED,State.CONFLICTING,State.OUT_OF_SCOPE])
def test_states(state): assert assess(req(morphology=[Observation(state=state)])).morphology.state==state

def test_fraction_basis():
    with pytest.raises(ValueError): ObservedPhase(phase_id='a',fraction=obs(quantity=q(.5)))
    with pytest.raises(ValueError): req(phases=[ObservedPhase(phase_id='a',fraction=obs(quantity=q(.5,b=Basis.MASS))),ObservedPhase(phase_id='b',fraction=obs(quantity=q(.5,b=Basis.VOLUME)))])

def test_map():
    r=req(); m=PhaseMapRecord(map_id='synthetic',version='1',source=source('validated_phase_map'),feed_sha256=feed_hash(r),conditions=conditions(),applicability=Applicability.TARGET,phase_count=obs(quantity=q(1)),morphology=obs(label='O/W',method='validated_phase_map'))
    assert assess(r,[m]).status=='assessed'
    m.conditions=conditions(310); a=assess(r,[m]); assert a.status=='unresolved' and a.morphology.label is None

def test_no_value_in_unknown():
    with pytest.raises(ValueError): Observation(state=State.UNKNOWN,label='O/W')
def test_no_authorization():
    a=assess(req()); a.solver_authorized=True
    with pytest.raises(ValueError): AssessmentResult.from_json(a.to_json())
def test_revision():
    with pytest.raises(ValueError): AssessmentRequest(feed=[],contract_revision='future')

def test_recipe_cannot_establish_count():
    assert assess(req(phase_count=[obs(quantity=q(1),method='recipe percentages')])).phase_count.state==State.UNKNOWN

def test_migration_preserves_old_claim_without_promoting():
    f=Formulation(components=[],temperature=q(298.15,'K'))
    p=PhaseAssessment(morphology='O/W',macroscopic_phase_count=1,source=source())
    r=migrate_legacy_phase(f,p)
    assert r.legacy_phase_snapshot.to_json()==p.to_json()
    assert assess(r).morphology.state==State.UNKNOWN

def test_incomplete_total():
    r=req(phase_count=[obs(quantity=q(1))],morphology=[obs(label='O/W')],phases=[ObservedPhase(phase_id='a',fraction=obs(quantity=q(.5,b=Basis.VOLUME)))])
    assert assess(r).status=='unresolved'
