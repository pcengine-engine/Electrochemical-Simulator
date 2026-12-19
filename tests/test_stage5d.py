import numpy as np
import pytest
from test_stage5a import req,p
from electrochem.extensions.network_cv import *
from electrochem.general_cv import run_general_cv

def fixture(shared=True,n=60,dt=.02,L=.0006):
    a=req(); b=req(); b.reaction.reaction_id='second'; b.reaction.potential=p('E',-.07,'V'); x,y=b.species
    if shared:
        b.species[0]=a.species[1]; y.species_id='third'; y.charge=a.species[1].charge-1
    else:
        x.species_id='other'; y.species_id='third'
    b.reaction.stoichiometry={b.species[0].species_id:-1,y.species_id:1}
    for r in (a,b): r.grid_points=n; r.time_step=p('dt',dt,'s'); r.length=p('L',L,'m')
    return NetworkRequest(model_version=VERSION,pairs=[a,b],standard_state='conditional_concentration_formal',waveform_reference=a.reaction.reference_electrode)

def audit(o):
    assert o['profiles_mol_m3'].min()>=0 and o['surface_mol_m3'].min()>=0
    np.testing.assert_allclose(o['inventory_mol']-o['inventory_mol'][0],o['reaction_extent_mol']@o['stoichiometry'].T,atol=1e-17)
    np.testing.assert_allclose(o['faradaic_charge_C'],o['ionic_charge_change_C'],atol=1e-12)
    np.testing.assert_allclose(o['faradaic_charge_C'],o['reaction_charge_C'].sum(axis=1),atol=1e-12)
    np.testing.assert_array_equal(o['current_A'],o['reaction_current_A'].sum(axis=1))
@pytest.mark.parametrize('count',[1,2])
def test_reduction(count):
    q=fixture(False); q.pairs=q.pairs[:count]; o=run_network(q); audit(o)
    for j,r in enumerate(q.pairs):
        ref=run_general_cv(r); np.testing.assert_allclose(o['reaction_current_A'][:,j],ref['current_A'],rtol=1e-8,atol=1e-13)
def test_shared():
    o=run_network(fixture()); audit(o); np.testing.assert_allclose(o['species_flux_mol_m2_s'][:,1],o['reaction_flux_mol_m2_s'][:,0]-o['reaction_flux_mol_m2_s'][:,1]); assert np.max(abs(o['reaction_current_A'][:,1]))>0

def test_equilibrium():
    q=fixture(); E=.248
    for r in q.pairs:
        r.reaction.potential=p('E',E,'V')
        for s in r.species:s.initial_concentration=p('C',1,'mol/m3',Basis.ENVIRONMENT)
    o=run_network(q); assert max(abs(o['reaction_flux_mol_m2_s'][1]))<1e-14
@pytest.mark.parametrize('axis',['mesh','time','domain'])
def test_refinement(axis):
    configs={'mesh':[(n,.005,.0006) for n in (60,120,240)],'time':[(240,d,.0006) for d in (.04,.02,.01)],'domain':[(n,.01,L) for n,L in [(120,.0003),(240,.0006),(480,.0012)]]}[axis]
    runs=[run_network(fixture(True,*c)) for c in configs]; t=runs[0]['time_s']
    for o in runs:audit(o)
    for j in range(3):
        arr=[o['current_A'] if j==2 else o['reaction_current_A'][:,j] for o in runs]; a=[np.interp(t,o['time_s'],v) for o,v in zip(runs,arr)]; e=[np.linalg.norm(a[i+1]-a[i])/np.linalg.norm(a[i+1]) for i in (0,1)]; peak=max(abs(f(arr[2])-f(arr[1]))/max(abs(f(arr[2])),1e-12) for f in (min,max)); print(axis,j,e,peak); assert e[1]<.01 and peak<.01 and (e[1]<e[0] or e[1]<1e-10)
def test_conflict():
    q=fixture(); q.pairs[1].species[0]=q.pairs[1].species[0].from_json(q.pairs[1].species[0].to_json()); q.pairs[1].species[0].diffusivity=p('D',2e-9,'m2/s')
    with pytest.raises(ValueError,match='conflicting'):run_network(q)
