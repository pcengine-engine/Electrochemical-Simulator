import numpy as np
import pytest
from electrochem.nonlinear_uncertainty import run, summarize, study, reference_request, sha

def test_statistics():
    s=summarize([[1,2],[3,4]]); np.testing.assert_allclose(s['mean'],[2,3]); np.testing.assert_allclose(s['std'],[2**.5]*2); np.testing.assert_allclose(s['mean_standard_error'],[1,1])
@pytest.mark.parametrize('f',[[1]*5,[1]*5+[1.1],[1]*5+[float('nan')]])
def test_bounds(f):
    with pytest.raises(ValueError): run(f)
def test_gate():
    q=reference_request().to_json(); assert study(q,expected_sha256=sha(q))['status']=='BLOCKED'
    assert study(q,expected_sha256='0'*64,exploratory_consent=True,assumed_consent=True,nonlinear_consent=True)['status']=='BLOCKED'
def test_actual_scaling():
    a=run([1]*6); b=run([1.05,1,1,1,1.05,1]); np.testing.assert_allclose(np.array(b['metrics'])/a['metrics'],[1.05**2,1.05**2,1],rtol=1e-8)
