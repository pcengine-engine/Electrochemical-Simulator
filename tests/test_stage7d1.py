import importlib,json
import numpy as np
import pytest
from electrochem.orchestration.reference_cv_authorization import reference_request
from electrochem.orchestration.interpretation import interpret
from electrochem.general_cv import run_general_cv
m=importlib.import_module('electrochem.orchestration.dispatch')

def call(q,**kw):
    args=dict(expected_sha256=interpret(q).configuration_sha256,exploratory_consent=True,assumed_consent=True); args.update(kw)
    return m.dispatch(q,**args)

@pytest.fixture(scope='module')
def executed():
    q=reference_request(); return q,call(q)

def test_positive(executed):
    q,r=executed; assert r.status=='EXECUTED_EXPLORATORY',r.reason
    assert r.configuration_json==q.to_json() and r.interval and not r.predictive_authorized
    assert r.experimental_validity=='NOT_VALIDATED' and r.numerical_verification=='NOT_ESTABLISHED'
    assert r.estimated_path=='/species/0/diffusivity'

def test_parity(executed):
    q,r=executed; direct=run_general_cv(q); out=json.loads(r.result_json)
    for k,v in direct.items():
        if isinstance(v,np.ndarray): np.testing.assert_array_equal(out[k],v)
        else: assert out[k]==v
    assert call(q).result_sha256==r.result_sha256

@pytest.mark.parametrize('kind',['stale','consent','assumed','changed','malformed','route'])
def test_block_before_solver(monkeypatch,kind):
    def forbidden(*a): pytest.fail('solver entered')
    monkeypatch.setattr(m,'run_general_cv',forbidden)
    q=reference_request(); kw={}
    if kind=='stale': kw['expected_sha256']='stale'
    elif kind=='consent': kw['exploratory_consent']=False
    elif kind=='assumed': kw['assumed_consent']=1
    elif kind=='changed': q.grid_points+=1
    elif kind=='malformed': q='{}'
    elif kind=='route': q.model_version='unsupported'
    assert call(q,**kw).status=='BLOCKED'

def test_solver_failure(monkeypatch):
    def fail(q): raise ValueError('numerical failure')
    monkeypatch.setattr(m,'run_general_cv',fail)
    r=call(reference_request()); assert r.status=='EXECUTION_FAILED' and r.result_json is None

def test_bad_output(monkeypatch):
    monkeypatch.setattr(m,'run_general_cv',lambda q:{})
    assert call(reference_request()).status=='EXECUTION_FAILED'
