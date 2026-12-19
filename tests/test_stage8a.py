import hashlib,json
import numpy as np
import pytest
from electrochem.scientific_diagnostics import diagnose
from electrochem.orchestration.reference_cv_authorization import reference_request
from electrochem.orchestration.dispatch import dispatch
from electrochem.model import F,R

@pytest.fixture(scope='module')
def record():
    q=reference_request(); h=hashlib.sha256(q.to_json().encode()).hexdigest()
    e=dispatch(q,expected_sha256=h,exploratory_consent=True,assumed_consent=True)
    assert e.status=='EXECUTED_EXPLORATORY'
    return q,e,diagnose(e.result_json,result_sha256=e.result_sha256,configuration_sha256=h)

def test_thermodynamics(record):
    q,e,d=record; o=json.loads(e.result_json); s=np.array(o['surface_mol_m3']); eq=d['thermodynamics']['equilibrium_potential_V']; assert eq[0] is None
    for a in (1,2000,4000):
        assert eq[a]==pytest.approx(R*300/F*np.log(s[a,0]/s[a,1]))
        assert d['thermodynamics']['overpotential_V'][a]==pytest.approx(o['potential_V'][a]-eq[a])

def test_kinetics(record):
    _,e,d=record; k=d['kinetics']; np.testing.assert_allclose(np.array(k['forward_flux_mol_m2_s'])-k['reverse_flux_mol_m2_s'],json.loads(e.result_json)['reaction_flux_mol_m2_s'][1:],rtol=1e-9,atol=1e-30)

def test_transport(record):
    q,e,d=record; j=np.array(json.loads(e.result_json)['reaction_flux_mol_m2_s'][1:]); a,b=d['transport']; assert a['domain_diffusion_time_s']==pytest.approx(1e-8/a['diffusivity_m2_s']); assert a['domain_damkohler']==pytest.approx(1e-11/a['diffusivity_m2_s']); np.testing.assert_allclose(a['surface_gradient_mol_m4'],j/a['diffusivity_m2_s']); assert b['maximum_surface_depletion_fraction'] is None

def test_limits(record):
    _,_,d=record; assert d['numerical']['physics_audit']['passed']; assert not d['predictive_authorized']; assert d['experimental_validity']=='NOT_VALIDATED'; assert d['applicability']['regime']=='UNCLASSIFIED'; json.dumps(d,allow_nan=False)

@pytest.mark.parametrize('kind',['hash','config','physics'])
def test_reject(record,kind):
    _,e,_=record; raw=e.result_json; h=e.result_sha256; c=e.configuration_sha256
    if kind=='hash': h='0'*64
    elif kind=='config': c='0'*64
    else:
        o=json.loads(raw); o['current_A'][100]=1.; raw=json.dumps(o); h=hashlib.sha256(raw.encode()).hexdigest()
    with pytest.raises(ValueError): diagnose(raw,result_sha256=h,configuration_sha256=c)
