import pytest
from electrochem.sensitivity import study,sha,elasticity
from electrochem.orchestration.reference_cv_authorization import reference_request

def test_elasticity():
    assert elasticity(4,9,2,3)==pytest.approx(2)
    assert elasticity(0,9,2,3) is None
    with pytest.raises(ValueError): elasticity(4,9,3,2)

def test_gate():
    q=reference_request().to_json()
    assert study(q,expected_sha256=sha(q))['status']=='BLOCKED'
    assert study(q,expected_sha256='0'*64,exploratory_consent=True,assumed_consent=True,sensitivity_consent=True)['status']=='BLOCKED'

def test_actual_study():
    import json, os
    q=reference_request().to_json(); r=study(q,expected_sha256=sha(q),exploratory_consent=True,assumed_consent=True,sensitivity_consent=True)
    assert r['status']=='SYNTHETIC_SENSITIVITY_COMPLETE' and not r['predictive_authorized']
    assert len(r['studies'])==3
    for row in r['studies']:
        for side in ('low','high'):
            s=row[side]; assert s['physics']['passed']; assert sha(s['configuration_json'])==s['configuration_sha256']
    a=r['studies'][0]['elasticities']; assert a['cathodic_peak_magnitude_A']==pytest.approx(1,abs=1e-9); assert a['anodic_peak_A']==pytest.approx(1,abs=1e-9); assert a['charge_recovery_ratio']==pytest.approx(0,abs=1e-9)
    if os.getenv('STAGE8C_EVIDENCE'): open(os.environ['STAGE8C_EVIDENCE'],'w').write(json.dumps(r,allow_nan=False))
