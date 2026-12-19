import numpy as np
import pytest
from test_stage5a import req,p
from test_stage5b import request
from electrochem.extensions.multi_cv import *
from electrochem.domain.schemas import Basis
from electrochem.activity_cv import nernst
from electrochem.model import R

def fixture(n=60,dt=.02,formal=False):
    a=request(2.,.4); b=req() if formal else request(.7,1.3)
    for q in (a,b): q.grid_points=n; q.time_step=p('dt',dt,'s')
    b.reaction.reaction_id='second'; b.reaction.electrons=2; b.reaction.potential=p('E',-.07,'V'); b.reaction.transfer_coefficient=p('alpha',.35,'1')
    old=b.species; mapping={s.species_id:'second_'+s.species_id for s in old}
    b.reaction.stoichiometry={mapping[k]:v for k,v in b.reaction.stoichiometry.items()}
    if not formal: b.activity_coefficients={mapping[k]:v for k,v in b.activity_coefficients.items()}
    for s in old: s.species_id=mapping[s.species_id]; s.atoms={'X':1}
    old[1].charge=1; old[0].diffusivity=p('D',.8e-9,'m2/s'); old[1].diffusivity=p('D',1.2e-9,'m2/s')
    return MultiCVRequest(model_version=VERSION,couples=[Couple(request=a,standard_state='concentration',waveform_reference='theoretical'),Couple(request=b,standard_state='conditional_concentration_formal' if formal else 'concentration',waveform_reference='theoretical')],assumptions=['independent_couples','no_shared_species','no_side_reactions','prescribed_common_potential','constant_independent_properties'])

def test_single():
    q=fixture(); q.couples=q.couples[:1]; o=run_multi_cv(q); ref=run_activity_cv(q.couples[0].request)
    for k,v in ref.items():
        if isinstance(v,np.ndarray): np.testing.assert_array_equal(o['reactions']['synthetic_pair'][k],v)
    np.testing.assert_array_equal(o['current_A'],ref['current_A'])

@pytest.mark.parametrize('formal',[False,True])
def test_superposition(formal):
    q=fixture(formal=formal); o=run_multi_cv(q); refs=[(run_general_cv if type(c.request) is CVRequest else run_activity_cv)(c.request) for c in q.couples]
    np.testing.assert_array_equal(o['current_A'],refs[0]['current_A']+refs[1]['current_A'])
    for c,ref in zip(q.couples,refs):
        r=o['reactions'][c.request.reaction.reaction_id]; np.testing.assert_array_equal(r['profiles_mol_m3'],ref['profiles_mol_m3']); assert r['profiles_mol_m3'].min()>=0 and r['surface_mol_m3'].min()>=0
        np.testing.assert_allclose(r['inventory_mol']-r['inventory_mol'][0],r['reaction_extent_mol'][:,None]*[-1,1],atol=1e-17,rtol=1e-7)
    np.testing.assert_allclose(o['faradaic_charge_C'],o['ionic_charge_change_C'],atol=1e-12,rtol=1e-7)

def test_equilibrium():
    q=fixture()
    for c in q.couples:
        r=c.request; r.species[1].initial_concentration=p('B',1,'mol/m3',Basis.ENVIRONMENT); ga,gb=[r.activity_coefficients[s.species_id].quantity.si_value for s in r.species]; beta=r.reaction.electrons*F/(R*298.15)
        r.reaction.potential=p('E0',float(.248-np.log(ga/gb)/beta),'V')
    o=run_multi_cv(q)
    for r in o['reactions'].values(): assert abs(r['reaction_flux_mol_m2_s'][1])<1e-14
    assert abs(o['current_A'][1])<1e-13

@pytest.mark.parametrize('case',['shared','duplicate_reaction','phase','reference','grid','assumptions','charge','atoms','standard','missing_gamma','version'])
def test_reject(case):
    q=fixture(); a,b=[c.request for c in q.couples]
    if case=='shared': q.couples[1].request=a; q.couples[1].request.reaction.reaction_id='shared'; q.couples[0].request=fixture().couples[0].request
    elif case=='duplicate_reaction': b.reaction.reaction_id=a.reaction.reaction_id
    elif case=='phase': b.species[0].phase='oil'
    elif case=='reference': q.couples[1].waveform_reference='other'
    elif case=='grid': b.grid_points=80
    elif case=='assumptions': q.assumptions=[]
    elif case=='charge': b.species[1].charge=2
    elif case=='atoms': b.species[1].atoms={'Y':1}
    elif case=='standard': q.couples[1].standard_state='molality'
    elif case=='missing_gamma': b.activity_coefficients={}
    elif case=='version': q.model_version='unknown'
    with pytest.raises(ValueError): run_multi_cv(q)

@pytest.mark.parametrize('axis',['mesh','time'])
def test_refinement(axis):
    qs=[fixture(n,.005) for n in (60,120,240)] if axis=='mesh' else [fixture(240,dt) for dt in (.04,.02,.01)]
    runs=[run_multi_cv(q) for q in qs]; t=runs[0]['time_s']
    for key in ['total','synthetic_pair','second']:
        currents=[o['current_A'] if key=='total' else o['reactions'][key]['current_A'] for o in runs]; aligned=[np.interp(t,o['time_s'],i) for o,i in zip(runs,currents)]
        errors=[np.linalg.norm(aligned[i+1]-aligned[i])/np.linalg.norm(aligned[i+1]) for i in (0,1)]
        peaks=[max(abs(min(currents[2])-min(currents[1]))/abs(min(currents[2])),abs(max(currents[2])-max(currents[1]))/abs(max(currents[2])))]; print(axis,key,errors,peaks)
        assert errors[1]<errors[0] and errors[1]<.01 and peaks[0]<.01
