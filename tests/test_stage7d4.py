import pytest
from electrochem.orchestration import refinement as r
from electrochem.orchestration.reference_cv_authorization import reference_request
from electrochem.orchestration.interpretation import interpret
@pytest.fixture(scope='module')
def case():
 q=reference_request();return q,interpret(q).configuration_sha256
@pytest.mark.parametrize('consents', [dict(),dict(exploratory_consent=True,assumed_consent=True),dict(exploratory_consent=True,refinement_consent=True),dict(assumed_consent=True,refinement_consent=True)])
def test_consent(case,consents):
 q,h=case;assert r.optimize(q,expected_sha256=h,**consents)['status']=='BLOCKED'
def test_stale(case):
 q,h=case;assert r.optimize(q,expected_sha256='bad',exploratory_consent=True,assumed_consent=True,refinement_consent=True)['status']=='BLOCKED'
def test_witnesses():
 assert r.witnesses((100,.1,1e-4))==((200,.1,1e-4),(100,.05,1e-4),(200,.1,2e-4),(200,.05,1e-4))
def test_actual(case):
 q,h=case; a=r.optimize(q,expected_sha256=h,exploratory_consent=True,assumed_consent=True,refinement_consent=True);assert a['status']=='BOUNDED_REFINEMENT_PASS',a.get('reason');assert all(x['physics']['passed'] for x in a['runs']);assert not a['predictive_authorized'];assert a['selected']==[100,.1,1e-4]
