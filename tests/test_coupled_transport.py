import copy
import numpy as np
import pytest
from electrochem.model import load_config,simulate,validate,area_m2,F
from electrochem.multiphase import exchange_generator,phase_parameters
from electrochem.constitutive import conductivity_from_ions,transfer_partition_coefficient
from electrochem.report import balance


def case():
    c=load_config('examples/nmpi_mvp02.yaml');c['numerics'].update(grid_points=32,time_step_s=.3)
    return c

@pytest.mark.parametrize('species,index',[('oxidized',2),('reduced',3)])
def test_detailed_balance(species,index):
    c=case();names,eps,ko,kr=phase_parameters(c);g=exchange_generator(c,species);w=eps*(ko if index==2 else kr)
    assert np.allclose(g.sum(axis=0),0,atol=1e-16)
    assert np.allclose(g@w,0,atol=1e-16)
    for i in range(len(w)):
        for j in range(len(w)): assert g[i,j]*w[j]==pytest.approx(g[j,i]*w[i])

@pytest.mark.parametrize('loss',[0.,.3])
def test_coupled_mass_charge_nonnegative(loss):
    c=case();c['electrolyte']['chemical_loss_rate_s']=loss;c['electrode']['double_layer_capacitance_F_m2']=.2
    r=simulate(c)
    assert balance(r)<1e-10
    assert r['phase_profiles'].min()>=0
    charge=np.cumsum(-r['faradaic_current_A'][1:]*np.diff(r['time_s']))/F
    assert np.allclose(charge,r['reduced_inventory_mol'][1:]+r['chemical_loss_inventory_mol'][1:],rtol=1e-8,atol=1e-20)
    capcharge=np.cumsum(r['capacitive_current_A'][1:]*np.diff(r['time_s']))
    assert np.allclose(capcharge,r['capacitive_charge_C'][1:],rtol=1e-8,atol=1e-15)
    from electrochem.model import effective_uncompensated_resistance
    assert np.allclose(r['interface_potential_V'],r['potential_V']-r['current_A']*effective_uncompensated_resistance(c),rtol=0,atol=1e-10)


def test_one_environment_reduces_to_legacy():
    c=load_config('examples/conventional.yaml');c['numerics'].update(grid_points=40,time_step_s=.2)
    old=simulate(c)
    c['transport']={'mode':'phase_resolved','reference_environment':'bulk','electrode_environment':'bulk','environments':[{'name':'bulk','fraction':1.,'partition_oxidized':1.,'partition_reduced':1.,'diffusion_oxidized_m2_s':8e-10,'diffusion_reduced_m2_s':8e-10}],'exchange':[]}
    new=simulate(c)
    assert np.allclose(new['current_A'],old['current_A'],rtol=1e-7,atol=1e-12)


def test_partition_equilibrium_no_electrode_perturbation():
    c=case();c['electrode']['electron_transfer_k0_m_s']=1e-30
    r=simulate(c);ko=phase_parameters(c)[2]
    first=r['phase_profiles'][0,:, :,0];last=r['phase_profiles'][-1,:,:,0]
    assert np.allclose(first,last,rtol=1e-10,atol=1e-12)
    assert np.allclose(first[:,1]/first[:,0],ko[1])


def test_separate_partition_and_transport_influence():
    c=case();base=simulate(c)
    c['transport']['environments'][1]['partition_reduced']=20.
    changed=simulate(c)
    assert not np.allclose(base['current_A'],changed['current_A'],rtol=.005,atol=1e-12)
    c=case();c['transport']['environments'][1]['diffusion_oxidized_m2_s']=1e-8
    changed=simulate(c)
    assert np.max(abs(base['current_A']-changed['current_A']))>1e-9


def test_coupled_refinement():
    c=case();c['numerics'].update(grid_points=80,time_step_s=.1);a=simulate(c)
    c['numerics']['grid_points']=160;b=simulate(c)
    space=np.linalg.norm(a['current_A']-b['current_A'])/np.linalg.norm(b['current_A'])
    c['numerics']['time_step_s']=.05;d=simulate(c)
    pred=np.interp(b['time_s'],d['time_s'],d['current_A'])
    time=np.linalg.norm(pred-b['current_A'])/np.linalg.norm(pred)
    assert space<.08
    assert time<.03


def test_partition_transfer_and_finite_validation():
    assert transfer_partition_coefficient(0,298,charge=-1,delta_phi_V=.05)>1
    for change in [lambda c:c['transport']['environments'][0].update(fraction=.1),lambda c:c['transport']['environments'][1].update(partition_reduced=0),lambda c:c['transport']['exchange'][0].update(rate_s=-1),lambda c:c['electrolyte'].update(conductivity_model={'mode':'nernst_einstein','ions':[{'charge':1,'diffusion_m2_s':float('nan'),'concentration_mol_m3':100}]})]:
        c=case();change(c)
        with pytest.raises(ValueError):validate(c)
    with pytest.raises(ValueError): conductivity_from_ions([{'charge':1,'diffusion_m2_s':float('nan'),'concentration_mol_m3':1}],298)
    k=conductivity_from_ions([{'charge':1,'diffusion_m2_s':1e-9,'concentration_mol_m3':100}],298,correlation_factor=.4)
    assert k['effective_S_m']==pytest.approx(k['local_S_m']*.4)


def test_capacitive_blank_ramp_and_volume_scope():
    c=case();c['electrolyte']['redox_concentration_M_total']=0.;c['electrode']['double_layer_capacitance_F_m2']=.2;c['cell']['resistance_mode']='manual';c['cell']['uncompensated_resistance_ohm']=0
    r=simulate(c)
    expected=area_m2(c['electrode'])*.2*np.diff(r['potential_V'])/np.diff(r['time_s'])
    assert np.allclose(r['capacitive_current_A'][1:],expected,rtol=1e-10)
    assert np.all(r['faradaic_current_A']==0)
    c=case();r=simulate(c);c['cell']['electrolyte_volume_mL']*=2
    assert np.array_equal(r['current_A'],simulate(c)['current_A'])
    c['cell']['diffusion_domain_um']=30
    assert np.max(abs(r['current_A']-simulate(c)['current_A']))>1e-8


def test_export_phase_units_and_implicit_ec(tmp_path):
    from electrochem.model import save_outputs
    import csv,json
    c=case();c['electrolyte']['chemical_loss_rate_s']=.4;r=simulate(c);save_outputs(r,tmp_path,c)
    rows=list(csv.DictReader((tmp_path/'phase_profiles.csv').open()))
    assert len(rows)==len(r['profile_time_s'])*len(r['x_m'])*3
    assert float(rows[0]['oxidized_mol_m3_phase'])==r['phase_profiles'][0,0,0,0]
    summary=json.loads((tmp_path/'summary.json').read_text())
    assert summary['relative_faradaic_material_balance_error']<1e-8
    assert summary['relative_mass_balance_error']<1e-10
    assert 'detailed balance' in (tmp_path/'report.md').read_text()
    # Independently verify the uniform reduced-species backward-Euler loss limit.
    from electrochem.multiphase import transport_operator
    from scipy.sparse import eye
    from scipy.sparse.linalg import splu
    n=20;dt=.1;loss=.4
    op=transport_operator(c,'reduced',n,1e-5)-loss*eye(3*n)
    _,eps,_,kr=phase_parameters(c);start=np.repeat((eps*kr)[:,None],n,axis=1).ravel()
    end=splu((eye(3*n)-dt*op).tocsc()).solve(start)
    assert np.allclose(end,start/(1+dt*loss),rtol=1e-12)
