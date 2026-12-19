import pytest
from electrochem.orchestration import integrated_qualification as q
from electrochem.orchestration.reference_cv_authorization import reference_request
from electrochem.orchestration.interpretation import interpret
from electrochem.orchestration import refinement as r
@pytest.fixture(scope='module')
def case():
    raw=reference_request();return raw,interpret(raw).configuration_sha256
CONSENT=dict(exploratory_consent=True,assumed_consent=True,qualification_consent=True)
@pytest.mark.parametrize('missing',list(CONSENT))
def test_missing(case,missing):
    raw,h=case; c=dict(CONSENT);c.pop(missing);assert q.qualify(raw,expected_sha256=h,**c)['status']=='BLOCKED'
def test_stale(case):
    raw,h=case;assert q.qualify(raw,expected_sha256='bad',**CONSENT)['status']=='BLOCKED'
def test_mutated(case):
    raw,h=case;raw=reference_request();raw.grid_points=200;assert q.qualify(raw,expected_sha256=interpret(raw).configuration_sha256,**CONSENT)['status']=='BLOCKED'
def test_timeout(case,monkeypatch):
    import subprocess
    def fail(*a,**k):raise subprocess.TimeoutExpired('worker',1)
    monkeypatch.setattr(q.subprocess,'run',fail);raw,h=case;assert q.qualify(raw,expected_sha256=h,**CONSENT)['status']=='INTEGRATION_FAILED'
def test_retry(case,monkeypatch):
    # Fault injection into comparison only; actual solver and audit still run.
    original=r.compare; calls=0
    def fail_first(a,b):
        nonlocal calls
        calls+=1
        return dict(waveform=.02,cathodic=.02,anodic=.02) if calls<=4 else original(a,b)
    monkeypatch.setattr(r,'compare',fail_first);raw,h=case;out=r._search(raw,h)
    assert out['trials'][0]['status']=='REJECTED';assert out['status']=='BOUNDED_REFINEMENT_PASS';assert out['selected']!=(100,.1,1e-4)
def test_integrated(case):
    raw,h=case;out=q.qualify(raw,expected_sha256=h,**CONSENT);assert out['status']=='BOUNDED_INTEGRATION_PASS',out.get('reason');assert out['baseline_parity'];assert not out['predictive_authorized'];assert out['experimental_validity']=='NOT_VALIDATED'
