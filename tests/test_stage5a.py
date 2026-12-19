import numpy as np
import pytest
from electrochem.general_cv import *
from electrochem.domain.schemas import Quantity
from electrochem.model import load_config
from electrochem.alpha import run_simulation

S=Source(source_id='synthetic',locator='test fixture',method='analytical inputs',version='1')
def p(name,x,u,b=Basis.NONE):
    return ParameterRecord(name=name,quantity=Quantity(value=x,units=u,basis=b),source=S,evidence=Evidence.ASSUMED,applicability=Applicability.TARGET)
def req(n=60,dt=.02):
    a=Species(species_id='ferric_example',phase='bulk',identity_state='user_confirmed',identity_source=S,charge=3,atoms={'Fe':1},diffusivity=p('D_a',1e-9,'m2/s'),initial_concentration=p('c_a',1,'mol/m3',Basis.ENVIRONMENT))
    b=Species(species_id='ferrous_example',phase='bulk',identity_state='user_confirmed',identity_source=S,charge=2,atoms={'Fe':1},diffusivity=p('D_b',1e-9,'m2/s'),initial_concentration=p('c_b',0,'mol/m3',Basis.ENVIRONMENT))
    r=ReactionSpec(reaction_id='synthetic_pair',stoichiometry={a.species_id:-1,b.species_id:1},electrons=1,source=S,potential=p('E0',0,'V'),potential_kind='formal',reference_electrode='theoretical',activity_convention='concentration_formal',kinetic_model='concentration_bv',rate_constant=p('k0',.01,'m/s'),transfer_coefficient=p('alpha',.5,'1'))
    return CVRequest(model_version=VERSION,species=[a,b],reaction=r,temperature=p('T',298.15,'K'),area=p('A',np.pi*1.5e-3**2,'m2'),length=p('L',600e-6,'m'),start=p('start',.25,'V'),vertex=p('vertex',-.25,'V'),end=p('end',.25,'V'),scan_rate=p('scan',.1,'V/s'),time_step=p('dt',dt,'s'),grid_points=n,cycles=1,assumptions=sorted(ASSUMPTIONS))
def test_roundtrip_and_conservation():
    q=req(); assert CVRequest.from_json(q.to_json()).to_json()==q.to_json(); o=run_general_cv(q)
    assert o['species_ids']==['ferric_example','ferrous_example']; assert o['profiles_mol_m3'].min()>=0; assert o['surface_mol_m3'].min()>=0
    assert np.max(abs(o['balance_residual_mol']))<1e-17
    charge=np.cumsum(o['current_A'][1:]*np.diff(o['time_s'])); np.testing.assert_allclose(charge,-F*(o['inventory_mol'][1:,1]-o['inventory_mol'][0,1]),atol=1e-12,rtol=1e-8)
    assert min(o['current_A'])<0<max(o['current_A'])
@pytest.mark.parametrize('case',['charge','atoms','unknown_charge','unknown_identity','unknown_stoich','activity','standard','missing_k','wrong_units','wrong_basis','phase','network','version','assumptions'])
def test_refusal(case):
    q=req(); a,b=q.species; r=q.reaction
    if case=='charge': b.charge=3
    elif case=='atoms': b.atoms={'C':1}
    elif case=='unknown_charge': b.charge=None
    elif case=='unknown_identity': b.identity_state='unknown'
    elif case=='unknown_stoich': r.stoichiometry=None
    elif case=='activity': r.activity_convention='activity'
    elif case=='standard': r.potential_kind='standard'
    elif case=='missing_k': r.rate_constant=ParameterRecord(name='k',quantity=None,evidence=Evidence.UNRESOLVED)
    elif case=='wrong_units': a.diffusivity=p('D',1,'V')
    elif case=='wrong_basis': a.initial_concentration=p('c',1,'mol/m3',Basis.UNKNOWN)
    elif case=='phase': b.phase='oil'
    elif case=='network': r.stoichiometry={a.species_id:-2,b.species_id:2}; r.electrons=2
    elif case=='version': q.model_version='other'
    elif case=='assumptions': q.assumptions=[]
    with pytest.raises(ValueError): run_general_cv(q)
def test_equilibrium_face():
    from electrochem.numerical import face_kinetics
    f,a,b,_=face_kinetics(1,1,10,10,.01,1,.5,40,0); assert f==0 and a==b==1
    f,a,b,_=face_kinetics(1,0,10,10,.01,1,.5,40,-10); assert f==pytest.approx(.1); assert a>=0 and b>=0
    f,a,b,_=face_kinetics(0,1,10,10,.01,1,.5,40,10); assert f==pytest.approx(-.1)
def test_slow_kinetics():
    q=req(); q.reaction.rate_constant=p('k',1e-20,'m/s'); assert max(abs(run_general_cv(q)['current_A']))<1e-15
@pytest.mark.parametrize('axis',['mesh','time'])
def test_refinement(axis):
    qs=[req(n,.005) for n in (60,120,240)] if axis=='mesh' else [req(240,dt) for dt in (.04,.02,.01)]
    runs=[run_general_cv(q) for q in qs]; peaks=np.array([min(o['current_A']) for o in runs]); print(axis,peaks)
    # Compare complete waveforms at common physical times; sampled extrema can be nonmonotonic.
    t=runs[0]['time_s']; currents=[np.interp(t,o['time_s'],o['current_A']) for o in runs]
    errors=[np.linalg.norm(currents[i+1]-currents[i])/np.linalg.norm(currents[i+1]) for i in (0,1)]; print('relative waveform differences',errors)
    assert errors[1]<errors[0] and errors[1]<.03
    assert abs(peaks[2]-peaks[1])/abs(peaks[2])<.03

def test_alpha_homogeneous_limit():
    o=run_general_cv(req(240,.01)); old=run_simulation(load_config('examples/mvp03_alpha.yaml')).data
    np.testing.assert_array_equal(o['time_s'],old['time_s']); np.testing.assert_allclose(o['current_A'],old['current_A'],rtol=1e-9,atol=1e-13)

def test_two_electron_pair():
    q=req(); q.reaction.electrons=2; q.species[1].charge=1
    o=run_general_cv(q); charge=np.cumsum(o['current_A'][1:]*np.diff(o['time_s']))
    np.testing.assert_allclose(charge,-2*F*(o['inventory_mol'][1:,1]-o['inventory_mol'][0,1]),atol=1e-12,rtol=1e-8)
    ionic_charge=o['inventory_mol']@np.array([3,1])*F
    np.testing.assert_allclose(ionic_charge[1:]-ionic_charge[0],charge,atol=1e-12,rtol=1e-8)

def test_reverse_initial_state():
    q=req(); q.species[0].initial_concentration=p('a',0,'mol/m3',Basis.ENVIRONMENT); q.species[1].initial_concentration=p('b',1,'mol/m3',Basis.ENVIRONMENT)
    o=run_general_cv(q); assert o['current_A'][1]>0; assert o['profiles_mol_m3'].min()>=0
