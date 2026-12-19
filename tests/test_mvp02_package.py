import copy
import numpy as np
import pytest
from electrochem.model import load_config,simulate,effective_uncompensated_resistance
from electrochem.constitutive import conductivity_from_ions,equilibrium_distribution,transfer_partition_coefficient,resistance_from_conductivity

def test_partition_mass_balance():
    fr={'water':0.4,'oil':0.4,'interface':0.2}
    c=equilibrium_distribution(100,fr,{'water':1,'oil':5,'interface':2})
    assert sum(fr[k]*c[k] for k in fr)==pytest.approx(100)
    assert c['oil']/c['water']==pytest.approx(5)

def test_transfer_standard_states():
    assert transfer_partition_coefficient(0,298.15)==pytest.approx(1)
    assert transfer_partition_coefficient(0,298.15,gamma_reference=2)==pytest.approx(2)

def test_conductivity_units_and_geometry():
    k=conductivity_from_ions([{'charge':1,'diffusion_m2_s':1e-9,'concentration_mol_m3':100}],298.15,0.8,2)
    assert k['effective_S_m']==pytest.approx(k['local_S_m']*.4)
    assert resistance_from_conductivity(1,0.003,1e-4)==pytest.approx(30)

def test_conductivity_coupling():
    c=load_config('examples/nmpi_mvp02.yaml')
    expected=.003/(.3*np.pi*(.0015)**2)
    assert effective_uncompensated_resistance(c)==pytest.approx(expected)
    c['numerics'].update(grid_points=24,time_step_s=.4)
    r=simulate(c)
    assert np.isfinite(r['current_A']).all()
    assert np.max(abs(r['interface_potential_V']-r['potential_V']))>0

def test_invalid_morphology():
    with pytest.raises(ValueError):conductivity_from_ions([],298,conducting_fraction=0)
