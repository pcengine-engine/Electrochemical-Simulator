import copy
import numpy as np
import pytest
from electrochem.model import load_config,simulate,validate,waveform,concentration_molm3
from electrochem.analysis import battery_inventory,conductivity_nernst_einstein

C='examples/nmpi_microemulsion.yaml'

def test_loading_and_nominal_concentration():
    c=load_config(C)
    assert np.isclose(concentration_molm3(c['electrolyte']),0.5)
    assert np.isclose(battery_inventory(c)['single_side_theoretical_mAh'],0.2680148,rtol=1e-3)

def test_fraction_validation():
    c=load_config(C);c['electrolyte']['components']['water']=0.7
    with pytest.raises(ValueError):validate(c)

def test_waveform():
    c=load_config(C);a=waveform(c)
    assert np.isclose(a[0,1],-0.4)
    assert np.isclose(a[-1,1],-0.4)
    assert np.isclose(a[:,1].min(),-1.9)

def test_conservation_no_loss():
    c=load_config(C);c['numerics']['grid_points']=40;c['numerics']['time_step_s']=0.2
    r=simulate(c)
    assert np.isfinite(r['current_A']).all()
    assert np.max(abs(r['total_inventory_mol']-r['total_inventory_mol'][0]))<1e-10

def test_loss_reduces_inventory():
    c=load_config(C);c['numerics']['grid_points']=40;c['numerics']['time_step_s']=0.2
    c['electrolyte']['chemical_loss_rate_s']=0.3
    r=simulate(c)
    assert r['chemical_loss_inventory_mol'][-1]>0
    assert np.isclose(r['total_inventory_mol'][-1]+r['chemical_loss_inventory_mol'][-1],r['total_inventory_mol'][0],atol=1e-10)

def test_conductivity():
    out=conductivity_nernst_einstein([{'charge':1,'diffusion_m2_s':1e-9,'concentration_mol_m3':100}],298.15,conducting_fraction=0.8,tortuosity=2)
    assert np.isclose(out['effective_S_m'],out['local_nernst_einstein_S_m']*0.4)
