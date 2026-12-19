import pytest
from pathlib import Path
from electrochem.domain.adapters import *
from electrochem.domain.coverage import parameter_coverage

@pytest.mark.parametrize('path',sorted(Path('examples').glob('*.yaml')))
def test_coverage(path):
    req=adapt_yaml(path); p={x.name:x for x in req.parameters.parameters}
    assert p['/effective/resistance'].quantity.value>=0
    assert all(d in p for x in p.values() for d in x.dependencies)
    assert LegacyRequest.from_json(req.to_json()).to_json()==req.to_json()
    if req.legacy_config.get('transport',{}).get('mode')=='phase_resolved':
        assert sum(x.name.endswith('/diffusion') for x in p.values())==2*len(req.legacy_config['transport']['environments'])

def test_tampering():
    req=adapt_yaml('examples/mvp03_alpha.yaml'); req.parameters.parameters[0].conflicts.append('conflict')
    with pytest.raises(ValueError):run_legacy_request(req,'bad')
    with pytest.raises(ValueError):req.parameters.validated_snapshot()

def test_bounds():
    s=Source(source_id='x',locator='x',method='x',version='1')
    q=Quantity(value=1,units='cm2/s',basis=Basis.NONE)
    p=ParameterRecord(name='D',quantity=q,evidence=Evidence.ASSUMED,source=s,physical_rule='positive',expected_unit='m2/s',uncertainty=Uncertainty(kind='interval',lower=.5,upper=2))
    assert p.normalized_uncertainty()=={'lower':.00005,'upper':.0002}
    p.uncertainty.lower=-1
    with pytest.raises(ValueError):ParameterBundle(parameters=[p])
    with pytest.raises(ValueError):ParameterRecord(name='D',quantity=q,evidence=Evidence.UNRESOLVED)

def test_constitutive_modes():
    c=adapt_yaml('examples/mvp03_alpha.yaml').to_legacy();e=c['electrolyte'];e['conductivity_model']={'mode':'nernst_einstein','ions':[{'charge':1,'diffusion_m2_s':1e-9,'concentration_mol_m3':100}]};c['cell']['resistance_mode']='conductivity';e['redox_loading_mol_kg_mixture']=.001;e['mixture_density_kg_m3']=1000
    c['transport']['environments'][0]['partition_oxidized']={'mode':'transfer_free_energy','delta_g_standard_J_mol':0}
    req=adapt_config(c);p={x.name:x for x in req.parameters.parameters};assert p['/effective/concentration'].quantity.value==1;assert p['/effective/resistance'].quantity.value>0;assert p['environment/bulk/oxidized/partition/effective'].quantity.value==1
    assert all(d in p for x in p.values() for d in x.dependencies)
    assert not p['/electrolyte/conductivity_S_m'].active
    import numpy as np
    old=run_simulation(c,mesh=30,dt=.1);new=run_legacy_request(req,'test',mesh=30,dt=.1)
    for k,v in old.data.items():np.testing.assert_array_equal(new.data[k],v)
