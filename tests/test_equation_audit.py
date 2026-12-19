import copy
import numpy as np
import pytest
from electrochem.model import load_config,simulate,diagnostics,concentration_molm3,validate,F,R,area_m2
from electrochem.constitutive import volume_fractions_from_mass,equilibrium_effective_diffusion


def reversible_case():
    c=load_config('examples/conventional.yaml')
    c['transport']={'mode':'phase_resolved','reference_environment':'bulk','electrode_environment':'bulk','environments':[{'name':'bulk','fraction':1.,'partition_oxidized':1.,'partition_reduced':1.,'diffusion_oxidized_m2_s':2e-11,'diffusion_reduced_m2_s':2e-11}],'exchange':[]}
    c['redox'].update(initial_reduced_fraction=1.,formal_potential_V=.3)
    c['electrolyte'].update(temperature_K=293.15,redox_concentration_M=.001,chemical_loss_rate_s=0.)
    c['cv'].update(start_V=-.1,vertex_V=.7,end_V=-.1,scan_rate_V_s=.01)
    c['electrode']['electron_transfer_k0_m_s']=.01
    c['numerics'].update(grid_points=240,time_step_s=.05,electrode_boundary='linear_face')
    return c


def test_ferrocene_initialization_and_face_boundary():
    c=reversible_case();r=simulate(c)
    assert r['reduced_inventory_mol'][0]==pytest.approx(r['total_inventory_mol'][0])
    assert r['current_A'].max()>0 and r['current_A'].min()<0
    assert np.max(abs(r['total_inventory_mol']/r['total_inventory_mol'][0]-1))<1e-9
    net=np.cumsum(-r['faradaic_current_A'][1:]*np.diff(r['time_s']))/F
    assert np.allclose(net,r['reduced_inventory_mol'][1:]-r['reduced_inventory_mol'][0],atol=1e-20,rtol=1e-8)
    d=diagnostics(r,1e-12);expected=.4463*F*area_m2(c['electrode'])*np.sqrt(F*2e-11*.01/(R*293.15))
    assert d['anodic_peak_A']/expected==pytest.approx(1,rel=.025)
    assert d['peak_separation_V']==pytest.approx(2.218*R*293.15/F,abs=.003)
    # Fick half-cell relation and BV residual evaluated on recorded face values.
    idx=-1;dx=c['cell']['diffusion_domain_um']*1e-6/c['numerics']['grid_points'];flux=-r['faradaic_current_A'][idx]/(F*area_m2(c['electrode']))
    assert r['surface_oxidized_mol_m3'][idx]==pytest.approx(r['phase_profiles'][-1,0,0,0]-flux*dx/(2*2e-11),abs=1e-12)
    eta=r['interface_potential_V'][1:]-.3;beta=F/(R*293.15)
    bv=.01*(r['surface_oxidized_mol_m3'][1:]*np.exp(-.5*beta*eta)-r['surface_reduced_mol_m3'][1:]*np.exp(.5*beta*eta))
    assert np.max(abs(bv+r['faradaic_current_A'][1:]/(F*area_m2(c['electrode']))))<1e-8


def test_first_cycle_and_endpoint_detection():
    p=np.array([0,.1,.2,.3,.2,.1,0,.1,.2,.3,.2,.1,0.])
    i=np.array([0,3,1,0,-1,-2,0,0,10,0,-1,-9,0.])*1e-6
    d=diagnostics({'potential_V':p,'current_A':i})
    assert d['first_cycle_end_index']==6
    assert d['anodic_peak_A']==pytest.approx(3e-6) and d['cathodic_peak_A']==pytest.approx(-2e-6)
    r={'potential_V':p[:7],'current_A':np.array([0,1,2,3,-1,-2,-3])*1e-6}
    d=diagnostics(r)
    assert d['peak_separation_V'] is None and d['anodic_extremum_at_endpoint']


def test_mass_basis_is_not_volume_basis():
    e={'type':'microemulsion','composition_basis':'mass_fraction','redox_loading_mol_kg_mixture':.04}
    with pytest.raises(ValueError):concentration_molm3(e)
    e['mixture_density_kg_m3']=950
    assert concentration_molm3(e)==38.
    f=volume_fractions_from_mass({'water':.5,'oil':.5},{'water':1000,'oil':800},assumption='additive_component_volumes')
    assert f['oil']==pytest.approx(5/9)
    with pytest.raises(ValueError):volume_fractions_from_mass({'water':1.},{'water':1000},assumption='unknown')
    assert equilibrium_effective_diffusion({'a':.4,'b':.6},{'a':1.,'b':2.},{'a':1e-11,'b':3e-11})==pytest.approx((.4e-11+3.6e-11)/1.6)


def test_initial_state_legacy_and_invalid_face():
    c=load_config('examples/conventional.yaml');c['redox']['initial_reduced_fraction']=1.;c['numerics'].update(grid_points=24,time_step_s=.5)
    r=simulate(c)
    assert r['surface_oxidized_mol_m3'][0]==0 and r['surface_reduced_mol_m3'][0]==1
    c['redox']['initial_reduced_fraction']=1.1
    with pytest.raises(ValueError):validate(c)
    c=reversible_case();c['transport']['environments'][0]['diffusion_oxidized_m2_s']=0
    with pytest.raises(ValueError):validate(c)


def test_fast_exchange_diffusion_limit():
    """Independent spatial eigenmode limit for the justified D_eff relation."""
    from scipy.sparse import eye
    from scipy.sparse.linalg import splu
    from electrochem.multiphase import transport_operator
    c=reversible_case();c['transport']={'mode':'phase_resolved','reference_environment':'a','electrode_environment':'a','environments':[{'name':'a','fraction':.4,'partition_oxidized':1.,'partition_reduced':1.,'diffusion_oxidized_m2_s':.1,'diffusion_reduced_m2_s':.1},{'name':'b','fraction':.6,'partition_oxidized':2.,'partition_reduced':2.,'diffusion_oxidized_m2_s':.3,'diffusion_reduced_m2_s':.3}],'exchange':[{'from':'a','to':'b','rate_s':1e4}]}
    n=40;dx=1/n;dt=.001;x=(np.arange(n)+.5)*dx;bulk=1+.2*np.cos(np.pi*x);weights=np.array([.4,1.2])/1.6
    y=(weights[:,None]*bulk).ravel();lu=splu(eye(2*n,format='csc')-dt*transport_operator(c,'oxidized',n,dx))
    for _ in range(100):y=lu.solve(y)
    effective=equilibrium_effective_diffusion({'a':.4,'b':.6},{'a':1.,'b':2.},{'a':.1,'b':.3})
    expected=1+.2*np.cos(np.pi*x)*np.exp(-effective*np.pi**2*.1)
    assert np.max(abs(y.reshape(2,n).sum(axis=0)-expected))<2e-4
    assert y.sum()==pytest.approx(bulk.sum(),rel=1e-10)


def test_transfer_electrochemical_potential_balance():
    from electrochem.constitutive import transfer_partition_coefficient
    t=293.15;dg=2000.;z=1;dphi=-.02;gref=1.4;gtarget=.7
    k=transfer_partition_coefficient(dg,t,gref,gtarget,z,dphi)
    # Compatible standard states and equal electrochemical potentials.
    assert dg+R*t*np.log(gtarget*k/gref)+z*F*dphi==pytest.approx(0,abs=1e-10)


def test_mass_based_ferrocene_ui_connection():
    from pathlib import Path
    AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
    root=Path(__file__).resolve().parents[1]
    at=AppTest.from_file(str(root/'app.py'),default_timeout=60)
    at.session_state['config']=load_config(root/'benchmarks/peng2021/case_A.json')
    at.run()
    next(s for s in at.selectbox if s.label=='Recipe basis').select('mass_fraction').run()
    assert not at.exception
    assert next(n for n in at.number_input if n.label=='Tween20 fraction').value==pytest.approx(.368*.825)
    assert 'sls fraction' not in [n.label for n in at.number_input]
    assert 'volume_fraction' not in next(s for s in at.selectbox if s.label=='Recipe basis').options
    assert next(n for n in at.number_input if n.label=='Mixture density (kg/m³); record measured or assumed provenance').value==1000.
    assert next(s for s in at.selectbox if s.label=='Electrode concentration reconstruction').value=='linear_face'
    next(b for b in at.button if b.label=='Run scientific CV simulation').click().run()
    assert not at.exception
    r,c,bundle=at.session_state['run']
    assert c['electrolyte']['composition_basis']=='mass_fraction'
    assert c['redox']['initial_reduced_fraction']==1.
    assert r['surface_reduced_mol_m3'][0]==pytest.approx(40.)
    assert r['surface_oxidized_mol_m3'][0]==0.
