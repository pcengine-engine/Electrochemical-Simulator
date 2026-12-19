import pytest
import numpy as np
from pathlib import Path
from electrochem.domain.adapters import *
from electrochem.domain.field_audit import audit,migrate_legacy_request

@pytest.mark.parametrize('path',sorted(Path('examples').glob('*.yaml')))
def test_inventory(path):
    c=load_config(path); rows=audit(c)
    assert not [k for k,v in rows.items() if v['classification']=='unclassified']
    req=adapt_config(c); old=run_simulation(c,mesh=30,dt=.1); new=run_legacy_request(req,'audit',mesh=30,dt=.1)
    for k,v in old.data.items():np.testing.assert_array_equal(v,new.data[k])

def test_unused_and_clamp():
    c=load_config('examples/conventional.yaml');c['transport']={'mode':'legacy','environments':'ignored','exchange':'ignored'};c['electrode']['width_mm']='ignored';c['electrolyte']['background'].update(cathodic_scale_A_m2=.01,cathodic_slope_V=1e-8)
    req=adapt_config(c);p={x.name:x for x in req.parameters.parameters};assert p['/effective/background_slope'].quantity.value==1e-6
    old=run_simulation(c,mesh=30,dt=.1);new=run_legacy_request(req,'audit',mesh=30,dt=.1)
    for k,v in old.data.items():np.testing.assert_array_equal(v,new.data[k])

def test_identity_migration():
    c=load_config('examples/mvp03_alpha.yaml');c['electrolyte']['conductivity_model']={'mode':'nernst_einstein','ions':[{'charge':1,'diffusion_m2_s':1e-9,'concentration_mol_m3':100,'chemical_id':'test:ion'}]}
    req=adapt_config(c);p={x.name:x for x in req.parameters.parameters};ion=p['ion/test%3Aion/concentration_mol_m3'];assert ion.quantity.basis==Basis.UNKNOWN;assert ion.evidence_match_key() is None
    assert migrate_legacy_request({'schema_version':'1.0','legacy_config':c}).to_json()==req.to_json()
    ion.conflicts.append('tampered');
    with pytest.raises(ValueError):ion.evidence_match_key()
