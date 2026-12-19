import pytest, numpy as np, json
from electrochem.domain.schemas import *
from electrochem.domain.adapters import *
from electrochem.model import load_config
from electrochem.alpha import run_simulation

@pytest.mark.parametrize('name',['conventional','mvp03_alpha'])
def test_legacy_roundtrip_and_parity(name):
    path=f'examples/{name}.yaml'; c=load_config(path); req=adapt_yaml(path)
    restored=LegacyRequest.from_json(req.to_json())
    assert restored.to_legacy()==c
    old=run_simulation(c); new=run_legacy_request(restored,'test')
    assert new.configuration_json==old.configuration_json
    assert new.numerical_quality==old.numerical_quality
    for k,v in old.data.items(): np.testing.assert_array_equal(new.data[k],v)
    assert SimulationResultRecord.from_json(new.to_json()).to_json()==new.to_json()
    assert new.readiness=='EXPLORATORY_ONLY'

def test_units():
    assert Quantity(value=1,units='mM',basis=Basis.OIL).si_value==1
    assert Quantity(value=25,units='degC',basis=Basis.NONE).si_value==298.15
    with pytest.raises(ValueError): Quantity(value=1,units='M',basis=Basis.NONE)
    with pytest.raises(ValueError): Quantity(value=float('nan'),units='V',basis=Basis.NONE)
    with pytest.raises(ValueError): Quantity(value=1,units='bogus',basis=Basis.NONE)

def test_unresolved():
    p=ParameterRecord(name='D',quantity=None,evidence=Evidence.UNRESOLVED,conflicts=['different conditions'])
    assert ParameterRecord.from_json(p.to_json())==p
    with pytest.raises(ValueError): ParameterRecord(name='D',quantity=None,evidence=Evidence.MEASURED)
    with pytest.raises(ValueError): ParameterBundle(parameters=[p,p])

def test_reaction():
    a=SpeciesTerm(species_id='Ox',coefficient=-1,charge=0,atoms={'C':1}); b=SpeciesTerm(species_id='Red',coefficient=1,charge=-1,atoms={'C':1})
    r=Reaction(terms=[a,b],electrons=1,reference_electrode='ref')
    assert Reaction.from_json(r.to_json())==r
    with pytest.raises(ValueError): Reaction(terms=[a,b],electrons=2,reference_electrode='ref')
    with pytest.raises(ValueError): Reaction(terms=[a,b],electrons=1,reference_electrode='ref',confirmed=True)

def test_phase():
    with pytest.raises(ValueError): PhaseAssessment(morphology='O/W')
    with pytest.raises(ValueError): PhaseAssessment(transport_environment_fractions={'a':.5})
    p=PhaseAssessment(transport_environment_fractions={'a':1},electrode_environment='a')
    assert p.morphology=='unknown'
    assert PhaseAssessment.from_json(p.to_json())==p

def test_strict_version_and_metadata():
    with pytest.raises(ValueError): RunPolicy(allow_exploratory=True,schema_version='2')
    with pytest.raises(ValueError): RunPolicy.from_dict({'allow_exploratory':True,'extra':1})
    req=adapt_yaml('examples/conventional.yaml'); req.policy.allow_exploratory=False
    with pytest.raises(ValueError): run_legacy_request(req,'test')

@pytest.mark.parametrize('name',['nmpi_microemulsion','nmpi_mvp02','nmpi_mvp02_package'])
def test_other_yaml_roundtrip(name):
    path=f'examples/{name}.yaml'; req=adapt_yaml(path)
    assert LegacyRequest.from_json(req.to_json()).to_legacy()==load_config(path)

def test_mass_loading_and_conflicts():
    q=Quantity(value=.1,units='mol/kg',basis=Basis.MASS_LOADING)
    assert q.si_units=='mol/kg'
    with pytest.raises(ValueError): Quantity(value=.1,units='mol/kg',basis=Basis.MIXTURE)
    s=Source(source_id='test',locator='test',method='test',version='1')
    with pytest.raises(ValueError): ParameterRecord(name='loading',quantity=q,evidence=Evidence.MEASURED,source=s,conflicts=['conflict'])
    p=ParameterRecord(name='loading',quantity=q,evidence=Evidence.MEASURED,source=s,uncertainty=Uncertainty(kind='interval',lower=.05,upper=.2))
    assert ParameterRecord.from_json(p.to_json())==p

def test_mesh_dt_adapter():
    req=adapt_yaml('examples/conventional.yaml'); old=run_simulation(req.to_legacy(),mesh=60,dt=.1); new=run_legacy_request(req,'override',mesh=60,dt=.1)
    assert old.configuration_json==new.configuration_json
    for k,v in old.data.items(): np.testing.assert_array_equal(new.data[k],v)
