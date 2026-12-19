import numpy as np
import pytest
from electrochem.sensitivity_uncertainty import propagate,study,reference_request
from electrochem.sensitivity import sha

def test_covariance():
    assert propagate([[1,2]],[[1,.5],[.5,4]])[0,0]==19
    assert propagate([[1,-1]],[[1,1],[1,1]])[0,0]==0
@pytest.mark.parametrize('c', [[[1,2],[2,1]],[[1,0],[1,1]],[[1,float('nan')],[0,1]]])
def test_invalid_covariance(c):
    with pytest.raises(ValueError): propagate([[1,2]],c)
def test_gate():
    q=reference_request().to_json(); assert study(q,expected_sha256=sha(q))['status']=='BLOCKED'
    assert study(q,expected_sha256='0'*64,exploratory_consent=True,assumed_consent=True,uncertainty_consent=True)['status']=='BLOCKED'
def test_actual():
    import os,json
    q=reference_request().to_json(); r=study(q,expected_sha256=sha(q),exploratory_consent=True,assumed_consent=True,uncertainty_consent=True)
    assert r['status']=='SYNTHETIC_LINEARIZED_UNCERTAINTY_COMPLETE' and not r['predictive_authorized']
    for j in ('elasticity_5pct','elasticity_2_5pct'): np.testing.assert_allclose(np.array(r[j])[:,0],[1,1,0],atol=1e-8)
    for row in r['smaller_step_runs']:
        for side in ('low','high'): assert row[side]['physics']['passed']
    if os.getenv('STAGE8C_EXT_EVIDENCE'): open(os.environ['STAGE8C_EXT_EVIDENCE'],'w').write(json.dumps(r,allow_nan=False))
