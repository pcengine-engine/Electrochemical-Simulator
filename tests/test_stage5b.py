import numpy as np
import pytest
from test_stage5a import req,p
from electrochem.general_cv import run_general_cv
from electrochem.activity_cv import ActivityCVRequest,run_activity_cv,VERSION,REQUIRED,nernst,F,R,face_kinetics
from electrochem.domain.schemas import Basis

def request(ga=1.,gb=1.):
    q=req(); q.model_version=VERSION; q.assumptions=sorted(REQUIRED)
    q.reaction.potential_kind='standard'; q.reaction.activity_convention='constant_gamma_concentration_standard'; q.reaction.kinetic_model='activity_bv'
    return ActivityCVRequest(**vars(q),standard_state='concentration',standard_concentration=p('cstd',1,'M',Basis.ENVIRONMENT),quotient='product_over_reactant',waveform_reference='theoretical',activity_coefficients={s.species_id:p('gamma',g,'1') for s,g in zip(q.species,(ga,gb))})

def test_ideal():
    q=request(); q=ActivityCVRequest.from_json(q.to_json()); a=run_activity_cv(q); b=run_general_cv(req())
    for k in ('time_s','current_A','profiles_mol_m3','surface_mol_m3','inventory_mol'): np.testing.assert_array_equal(a[k],b[k])

def test_nonideal():
    q=request(2.,.4); o=run_activity_cv(q); c=o['surface_mol_m3']; a=o['surface_activities']; E=o['potential_V']; beta=F/(R*298.15)
    np.testing.assert_allclose(a,c*np.array([2.,.4])/1000)
    r=.01*1000*(a[:,0]*np.exp(-.5*beta*E)-a[:,1]*np.exp(.5*beta*E))
    np.testing.assert_allclose(o['reaction_flux_mol_m2_s'][1:],r[1:],atol=1e-12,rtol=1e-8)
    assert o['equilibrium_potential_V'][0] is None
    for i in range(1,len(E)):
        if min(a[i])>0: assert o['equilibrium_potential_V'][i]==pytest.approx(np.log(a[i,0]/a[i,1])/beta)
    assert c.min()>=0 and o['profiles_mol_m3'].min()>=0
    assert np.max(abs(o['balance_residual_mol']))<1e-17
    np.testing.assert_allclose(np.cumsum(o['current_A'][1:]*np.diff(o['time_s'])),-F*(o['inventory_mol'][1:,1]-o['inventory_mol'][0,1]),atol=1e-12)

def test_equilibrium_and_limits():
    beta=F/(R*298.15); ga,gb=2.,.4; E=nernst(.1,beta,ga*3/1000,gb*2/1000); shift=.1+np.log(ga/gb)/beta; k=.01*np.sqrt(ga*gb)
    f,*_=face_kinetics(3,2,10,10,k,1,.5,beta,E-shift); assert abs(f)<1e-15
    for e,expected in [(-10,.3),(10,-.2)]:
        f,*_=face_kinetics(3,2,10,10,k,1,.5,beta,e-shift); assert f==pytest.approx(expected)
    with pytest.raises(ValueError): nernst(0,beta,0,1)

@pytest.mark.parametrize('case',['missing_gamma','zero_gamma','wrong_units','wrong_basis','reference','quotient','standard','formal','kinetics','assumptions','phase','charge','version','missing_k','conflicting_gamma'])
def test_refusal(case):
    q=request(); key=q.species[0].species_id
    if case=='missing_gamma': del q.activity_coefficients[key]
    elif case=='zero_gamma': q.activity_coefficients[key]=p('g',0,'1')
    elif case=='wrong_units': q.activity_coefficients[key]=p('g',1,'V')
    elif case=='wrong_basis': q.standard_concentration=p('c',1,'M',Basis.MIXTURE)
    elif case=='reference': q.waveform_reference='other'
    elif case=='quotient': q.quotient='inverse'
    elif case=='standard': q.standard_state='molality'
    elif case=='formal': q.reaction.potential_kind='formal'
    elif case=='kinetics': q.reaction.kinetic_model='concentration_bv'
    elif case=='assumptions': q.assumptions=[]
    elif case=='phase': q.species[1].phase='oil'
    elif case=='charge': q.species[1].charge=3
    elif case=='version': q.model_version='other'
    elif case=='missing_k': q.reaction.rate_constant.quantity=None
    elif case=='conflicting_gamma': q.activity_coefficients[key].conflicts=['conflict']
    with pytest.raises(ValueError): run_activity_cv(q)

def test_asymmetric_two_electron():
    q=request(.3,1.7); q.reaction.electrons=2; q.species[1].charge=1; q.reaction.transfer_coefficient=p('alpha',.27,'1'); q.reaction.potential=p('E0',.04,'V')
    o=run_activity_cv(q); a=o['surface_activities']; beta=2*F/(R*298.15); v=o['potential_V']-.04
    expected=10*(a[:,0]*np.exp(-.27*beta*v)-a[:,1]*np.exp(.73*beta*v))
    np.testing.assert_allclose(o['reaction_flux_mol_m2_s'][1:],expected[1:],atol=1e-11,rtol=1e-7)
    np.testing.assert_allclose(np.cumsum(o['current_A'][1:]*np.diff(o['time_s'])),-2*F*(o['inventory_mol'][1:,1]-o['inventory_mol'][0,1]),atol=1e-12)

def test_equilibrium_in_actual_first_step():
    q=request(2.,.4); q.species[1].initial_concentration=p('b',2,'mol/m3',Basis.ENVIRONMENT)
    # First step potential is 0.248 V; choose standard potential for exact equilibrium there.
    beta=F/(R*298.15); q.reaction.potential=p('E0',float(.248-np.log(2/.8)/beta),'V')
    o=run_activity_cv(q); assert abs(o['reaction_flux_mol_m2_s'][1])<1e-14
    assert o['equilibrium_potential_V'][1]==pytest.approx(o['potential_V'][1])
