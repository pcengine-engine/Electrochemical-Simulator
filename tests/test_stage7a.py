from dataclasses import FrozenInstanceError
import pytest
from test_stage5a import req
from test_stage5b import request
from electrochem.orchestration import propose

@pytest.mark.parametrize('factory',[req,request])
def test_proposal(factory):
    q=factory(); p=propose(q)
    assert p.route==q.model_version and p.status=='PROPOSED_ONLY'
    assert p.configuration_json==q.to_json() and p==propose(q)
    assert not p.predictive_authorized and p.experimental_validity=='NOT_VALIDATED'
    assert p.solver_execution=='NOT_STARTED' and p.numerical_screening=='NOT_ESTABLISHED'
    q.grid_points+=1; assert p.configuration_json!=q.to_json()
    with pytest.raises(FrozenInstanceError): p.route='other'

@pytest.mark.parametrize('case',['route','assumptions','phase','kinetics','stoich','gamma','reference'])
def test_block(case):
    q=request()
    if case=='route': q.model_version='cv.single_pair.1'
    if case=='assumptions': q.assumptions.append('migration')
    if case=='phase': q.species[1].phase='oil'
    if case=='kinetics': q.reaction.kinetic_model='concentration_bv'
    if case=='stoich': q.reaction.stoichiometry=None
    if case=='gamma': q.activity_coefficients={}
    if case=='reference': q.waveform_reference='other'
    assert propose(q).status=='BLOCKED'

def test_unknown(): assert propose({'model_version':'cv.single_pair.1'}).status=='BLOCKED'
