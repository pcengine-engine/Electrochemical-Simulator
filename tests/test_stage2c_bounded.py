import pytest
import numpy as np
from electrochem.domain.adapters import adapt_config,load_config,run_legacy_request,run_simulation
from electrochem.domain.field_audit import audit

@pytest.mark.parametrize('phase,boundary',[(False,'cell_center'),(True,'cell_center'),(True,'linear_face')])
@pytest.mark.parametrize('ru',['manual','conductivity'])
@pytest.mark.parametrize('bg',[False,True])
def test_route(phase,boundary,ru,bg):
    c=load_config('examples/mvp03_alpha.yaml'); c['transport']['mode']='phase_resolved' if phase else 'legacy'; c['numerics']['electrode_boundary']=boundary;c['cell']['resistance_mode']=ru
    c['electrolyte']['background']['cathodic_scale_A_m2']=.001 if bg else 0
    req=adapt_config(c); rows=audit(c)
    assert rows['/electrolyte/background/cathodic_slope_V']['usage']==('computational' if bg else 'validation_only')
    assert all(p.evidence_match_key() is None for p in req.parameters.parameters)
    old=run_simulation(c,mesh=20,dt=.25);new=run_legacy_request(req,'bounded',mesh=20,dt=.25)
    for k,v in old.data.items():np.testing.assert_array_equal(v,new.data[k])
    assert old.configuration_json==new.configuration_json

def test_unknown_basis_related_ion():
    c=load_config('examples/mvp03_alpha.yaml');c['electrolyte']['conductivity_model']={'mode':'nernst_einstein','ions':[{'chemical_id':'unverified:X','charge':1,'diffusion_m2_s':1e-9,'concentration_mol_m3':100}]}
    p=adapt_config(c).parameters.parameters
    assert all(x.evidence_match_key() is None for x in p)
