import pytest
from test_stage4a import q, conditions, source, obs
from electrochem.domain.morphology import *
from electrochem.domain.phase_intake import *

def fixture():
    r=AssessmentRequest(feed=[FeedComponent(name='synthetic',amount=q(1,b=Basis.MASS))],conditions=conditions(),phase_count=[obs(quantity=q(1))],morphology=[obs(label='O/W')],phases=[ObservedPhase(phase_id='a',fraction=obs(quantity=q(1,b=Basis.VOLUME),method='direct_phase_fraction_measurement'))])
    return ExperimentalRecord(record_id='test',source=source(),experiment=r,limitations=['synthetic test only'])
def run(x,target=None,review=True):
    return import_evidence(x.to_json(),target or x.experiment,reviewed_hashes=[digest(x)] if review else [])
def test_valid():
    x=fixture(); a=run(x); assert a.status=='assessed' and not a.source_authenticated and not a.solver_authorized
    assert a.record.to_json()==x.to_json() and a.raw_json==x.to_json()
    assert IntakeResult.from_json(a.to_json()).to_json()==a.to_json()
def test_unreviewed(): assert run(fixture(),review=False).status=='unresolved'
@pytest.mark.parametrize('raw',['{}','{','{"record_id":"a","record_id":"b"}','[]'])
def test_invalid(raw): assert import_evidence(raw,fixture().experiment).status=='unresolved'
@pytest.mark.parametrize('state',[State.UNKNOWN,State.NOT_MEASURED,State.CONFLICTING,State.OUT_OF_SCOPE])
def test_states(state):
    x=fixture(); x.experiment.morphology=[Observation(state=state)]
    assert run(x).status=={State.CONFLICTING:'conflicting',State.OUT_OF_SCOPE:'out_of_scope'}.get(state,'unresolved')
@pytest.mark.parametrize('kind',['feed','temperature','preparation','equilibration'])
def test_mismatch(kind):
    x=fixture(); t=AssessmentRequest.from_json(x.experiment.to_json())
    if kind=='feed': t.feed[0].name='different'
    elif kind=='temperature': t.conditions.temperature=q(310,'K')
    else: setattr(t.conditions,kind,'different')
    assert run(x,t).status=='out_of_scope'
@pytest.mark.parametrize('method',['recipe percentages','conductivity','AI inference'])
def test_method(method):
    x=fixture(); x.experiment.morphology=[obs(label='O/W',method=method)]; assert run(x).status=='unresolved'
def test_fraction_method():
    x=fixture(); x.experiment.phases[0].fraction.source.method='recipe percentages'; assert run(x).status=='unresolved'
def test_fraction_basis():
    x=fixture(); x.experiment.phases[0].fraction.quantity.basis=Basis.UNKNOWN; assert run(x).status=='unresolved'
def test_missing_fraction():
    x=fixture(); x.experiment.phases[0].fraction=Observation(); assert run(x).status=='unresolved'
def test_conflict():
    x=fixture(); x.experiment.morphology.append(obs(label='W/O')); assert run(x).status=='conflicting'
def test_batch_conflict():
    x=fixture(); y=fixture(); y.experiment.morphology=[obs(label='W/O')]; assert qualify_batch([x.to_json(),y.to_json()],x.experiment,reviewed_hashes=[digest(x),digest(y)])[0]=='conflicting'
def test_no_records(): assert qualify_batch([],fixture().experiment)[0]=='unresolved'
def test_unknown_feed_basis():
    x=fixture(); x.experiment.feed[0].amount.basis=Basis.UNKNOWN; assert run(x).status=='unresolved'
def test_conditions_observation():
    x=fixture(); x.experiment.phases[0].fraction.conditions=conditions(310); assert run(x).status=='out_of_scope'
def test_environments_not_phases():
    x=fixture(); x.experiment.environments=[TransportEnvironment(environment_id='numerical',configured_fraction=q(.2,b=Basis.VOLUME))]; assert run(x).status=='assessed'
def test_missing_conditions():
    x=fixture(); x.experiment.conditions=None; assert run(x).status=='unresolved'
