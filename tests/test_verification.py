import copy, csv, json
import numpy as np
import pytest
from electrochem.model import *
from electrochem.report import balance

def config():
    c=load_config('examples/conventional.yaml');c['numerics']={'grid_points':160,'time_step_s':0.02}
    return c

@pytest.mark.parametrize('path,value',[(('numerics','time_step_s'),0),(('redox','electrons'),1.5),(('electrolyte','redox_concentration_M'),-1),(('cv','scan_rate_V_s'),float('nan')),(('cv','cycles'),1.5)])
def test_invalid(path,value):
    c=config();c[path[0]][path[1]]=value
    with pytest.raises(ValueError):validate(c)

def test_cycles():
    c=config();c['cv']['cycles']=3;w=waveform(c)
    assert np.all(np.diff(w[:,0])>0)
    assert np.allclose(abs(np.diff(w[:,1])/np.diff(w[:,0])),c['cv']['scan_rate_V_s'])
    c['cv']['end_V']+=.1
    with pytest.raises(ValueError):validate(c)

def test_diffusion_neumann():
    n=40;dx=1/n;dt=.001;D=.1;x=(np.arange(n)+.5)*dx
    initial=1+.2*np.cos(np.pi*x)
    actual=diffusion_matrix(D,dx,dt,n).solve(initial)
    expected=1+.2*np.cos(np.pi*x)*np.exp(-D*np.pi**2*dt)
    assert np.max(abs(actual-expected))<1e-6
    assert np.isclose(actual.sum(),initial.sum(),rtol=1e-14)

@pytest.mark.parametrize('loss',[0,.3])
def test_charge_and_mass(loss):
    c=config();c['electrolyte']['chemical_loss_rate_s']=loss;c['electrolyte']['redox_accessible_fraction']=.5
    c['electrolyte']['partition']={'accessible_to_reservoir_forward_s':.2,'reservoir_to_accessible_reverse_s':.1}
    r=simulate(c)
    assert balance(r)<1e-10
    assert r['profiles'].min()>-1e-12
    charge=np.sum(-r['faradaic_current_A'][1:]*np.diff(r['time_s']))/F
    dx=c['cell']['diffusion_domain_um']*1e-6/c['numerics']['grid_points']
    reduced=r['profiles'][-1,:,[1,3]].sum()*dx*area_m2(c['electrode'])
    assert np.isclose(charge,reduced+r['chemical_loss_inventory_mol'][-1],rtol=1e-8)

def test_reversible_benchmark_and_refinement():
    c=config();c['electrode']['electron_transfer_k0_m_s']=.01
    c['numerics']={'grid_points':400,'time_step_s':.01}
    r=simulate(c);p=r['potential_V'];i=r['current_A'];turn=np.argmin(p)
    cath=np.argmin(i[:turn]);anod=turn+np.argmax(i[turn:])
    assert .055 < p[anod]-p[cath] < .085
    # Randles–Sevcik for semi-infinite reversible planar diffusion at 298 K
    expected=.4463*F*area_m2(c['electrode'])*1*np.sqrt(F*8e-10*.1/(R*298.15))
    assert abs(i[cath])/expected==pytest.approx(1,rel=.08)
    fine=copy.deepcopy(c);fine['numerics']['grid_points']=800
    fine_r=simulate(fine)
    assert np.max(abs(fine_r['current_A']))/np.max(abs(i))==pytest.approx(1,rel=.04)
    fine['numerics']['time_step_s']=.005;finer=simulate(fine)
    assert np.max(abs(finer['current_A']))/np.max(abs(fine_r['current_A']))==pytest.approx(1,rel=.02)
    fine['cv']['scan_rate_V_s']=.2;fast=simulate(fine)
    assert abs(fast['current_A'].min()/finer['current_A'].min())==pytest.approx(np.sqrt(2),rel=.04)

def test_ir_and_export(tmp_path):
    c=config();c['cell']['uncompensated_resistance_ohm']=1000;c['electrolyte']['background']['cathodic_scale_A_m2']=.1
    r=simulate(c)
    assert np.allclose(r['interface_potential_V'],r['potential_V']-r['current_A']*1000,atol=1e-10)
    save_outputs(r,tmp_path,c)
    raw=np.genfromtxt(tmp_path/'cv.csv',delimiter=',',names=True)
    assert np.array_equal(raw['current_A'],r['current_A'])
    assert len(raw)==len(r['time_s'])
    assert json.loads((tmp_path/'manifest.json').read_text())['config']==c
    assert (tmp_path/'profiles.svg').exists()

def test_zero_analyte():
    c=config();c['electrolyte']['redox_concentration_M']=0
    assert np.all(simulate(c)['current_A']==0)


def test_mass_basis_and_config_roundtrip(tmp_path):
    c=load_config('examples/nmpi_microemulsion.yaml')
    c['electrolyte']['composition_basis']='mass_fraction'
    with pytest.raises(ValueError): validate(c)
    c['electrolyte']['redox_concentration_M_total']=.002
    validate(c)
    assert concentration_molm3(c['electrolyte'])==2
    for name in ['conventional','nmpi_microemulsion']:
        original=load_config('examples/'+name+'.yaml')
        p=tmp_path/(name+'.json');p.write_text(json.dumps(original))
        assert load_config(p)==original
