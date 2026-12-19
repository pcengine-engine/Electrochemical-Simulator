import numpy as np
import pytest
from test_stage5dv7 import request
from test_stage5dv import audit,p
from electrochem.extensions.activity_network import *

def make_activity(gamma=1.,n=60,dt=.02,L=.0006):
    q=request(n=n,dt=dt,L=L); ids=list(dict.fromkeys(s.species_id for pair in q.pairs for s in pair.species))
    for pair in q.pairs:
        pair.model_version=VERSION; pair.assumptions=sorted(REQUIRED); r=pair.reaction; r.potential_kind='standard'; r.kinetic_model='activity_bv'; r.activity_convention='constant_gamma_concentration_standard'
    return ActivityNetworkRequest(model_version=VERSION,pairs=q.pairs,standard_state='concentration',standard_concentration=p('standard',1000.,'mol/m3',Basis.ENVIRONMENT),quotient='product_over_reactant',waveform_reference=q.waveform_reference,activity_coefficients={i:p('gamma',1. if gamma==1 else g,'1') for i,g in zip(ids,[2.,.5,1.5])})

def test_ideal():
    q=make_activity(); a=run_activity_network(q); b=run_network(request(n=60,dt=.02)); c=run_activity_network(q,bounded=True)
    for key,v in b.items():
        if isinstance(v,np.ndarray): np.testing.assert_array_equal(a[key],v)
    for key,v in c.items():
        if isinstance(v,np.ndarray) and key in a: np.testing.assert_array_equal(v,a[key])
    assert a['numerical_screening']=='NOT_ESTABLISHED'

def test_equilibrium():
    q=make_activity(2.); E=.048
    for pair in q.pairs:
        r=pair.reaction; x,y=sorted(pair.species,key=lambda s:r.stoichiometry[s.species_id]); ax=value(x.initial_concentration,'mol/m3',Basis.ENVIRONMENT)*value(q.activity_coefficients[x.species_id],'1'); ay=value(y.initial_concentration,'mol/m3',Basis.ENVIRONMENT)*value(q.activity_coefficients[y.species_id],'1'); r.potential=p('E',E-math.log(ax/ay)*R*value(pair.temperature,'K')/(r.electrons*F),'V')
    o=run_activity_network(q); assert np.max(abs(o['reaction_flux_mol_m2_s'][1]))<1e-14
    np.testing.assert_allclose(o['equilibrium_potential_V'][1],[E,E],atol=1e-12)
@pytest.mark.parametrize('bad',['missing','extra','zero','state','quotient','reference','formal','standard','guard'])
def test_reject(bad):
    q=make_activity(); i=next(iter(q.activity_coefficients))
    if bad=='missing': del q.activity_coefficients[i]
    elif bad=='extra': q.activity_coefficients['extra']=q.activity_coefficients[i]
    elif bad=='zero': q.activity_coefficients[i]=p('gamma',0.,'1')
    elif bad=='state': q.standard_state='molality'
    elif bad=='quotient': q.quotient='inverse'
    elif bad=='reference': q.waveform_reference='other'
    elif bad=='formal': q.pairs[0].reaction.potential_kind='formal'
    elif bad=='standard': q.standard_concentration=p('standard',1.,'mol/m3',Basis.ENVIRONMENT)
    else:
        for pair in q.pairs: pair.grid_points=20000
    with pytest.raises(ValueError): run_activity_network(q)
