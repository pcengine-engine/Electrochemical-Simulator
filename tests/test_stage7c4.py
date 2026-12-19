import pytest
from electrochem.orchestration.property_models import REGISTRY, screen_model
from electrochem.presolver.estimation import EstimateRequest, estimate, MODELS
from electrochem.presolver.stokes_einstein import DiffusivityRequest, screen
from electrochem.domain.schemas import ParameterBundle

def test_registry():
    assert set(REGISTRY) == MODELS | {'stokes_einstein'}
    assert all(s.dependencies and s.authorization == 'SCREENING_ONLY' for s in REGISTRY.values())
    with pytest.raises(TypeError): REGISTRY['new'] = None

@pytest.mark.parametrize('model', sorted(MODELS))
def test_provider_refusal_parity(model):
    r = EstimateRequest(model=model, inputs=ParameterBundle(parameters=[]))
    assert [x.to_json() for x in screen_model(model,r)] == [x.to_json() for x in estimate(r)]
    assert all(x.quantity is None for x in screen_model(model,r))

def test_diffusivity_parity():
    r = DiffusivityRequest(phase='water',domain='unknown',inputs=ParameterBundle(parameters=[]))
    assert screen_model('stokes_einstein',r)[0].to_json() == screen(r).to_json()

def test_dispatch_rejects():
    r = EstimateRequest(model='partition',inputs=ParameterBundle(parameters=[]))
    for name in ('unknown','resistance','stokes_einstein'):
        with pytest.raises(ValueError): screen_model(name,r)
