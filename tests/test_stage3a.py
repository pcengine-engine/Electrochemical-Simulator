import hashlib
import pytest
from electrochem.domain.adapters import adapt_yaml
from electrochem.domain.schemas import Evidence, Basis, Quantity
from electrochem.presolver.contracts import *

@pytest.fixture
def context():
    r=adapt_yaml('examples/mvp03_alpha.yaml')
    return ProviderContext(formulation=r.formulation,experiment=r.experiment,reaction=r.reaction,phase=r.phase,parameters=r.parameters,route=r.execution_route,configuration_sha256=hashlib.sha256(r.to_json().encode()).hexdigest())

@pytest.mark.parametrize('kind',list(PropertyKind))
def test_unresolved(kind,context):
    req=PropertyRequest(kind=kind,target_id='target',chemical_id='unverified:test',basis=Basis.MIXTURE,dependency_ids=['missing'])
    out=UnresolvedProvider(kind).assess(context,req)
    assert out.unresolved.quantity is None and out.unresolved.evidence==Evidence.UNRESOLVED
    assert out.unresolved.evidence_match_key() is None
    assert set(out.reasons)==set(Blocker)
    assert out.context.to_json()==context.to_json()
    assert out.validated_snapshot().to_json()==out.to_json()
    assert out.unresolved.source is None
    if kind==PropertyKind.PHASE: assert out.phase_assessment.morphology=='unknown'
    context.parameters.parameters[0].assumptions.append('later edit')
    assert out.context.to_json()!=context.to_json()

def test_tamper(context):
    context.parameters.parameters[0].conflicts.append('injected')
    with pytest.raises(ValueError): UnresolvedProvider(PropertyKind.DIFFUSIVITY).assess(context,PropertyRequest(kind=PropertyKind.DIFFUSIVITY,target_id='D'))

def test_wrong_kind(context):
    with pytest.raises(ValueError): UnresolvedProvider(PropertyKind.DIFFUSIVITY).assess(context,PropertyRequest(kind=PropertyKind.KINETICS,target_id='k'))

def test_output_tamper(context):
    out=UnresolvedProvider(PropertyKind.KINETICS).assess(context,PropertyRequest(kind=PropertyKind.KINETICS,target_id='k'))
    out.unresolved.quantity=Quantity(value=1,units='m/s',basis=Basis.NONE)
    with pytest.raises(ValueError): out.validated_snapshot()
