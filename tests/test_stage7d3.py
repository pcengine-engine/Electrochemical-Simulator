import json,copy
import pytest
from electrochem.orchestration.reference_cv_authorization import reference_request
from electrochem.orchestration.interpretation import interpret
from electrochem.orchestration.dispatch import dispatch
from electrochem.orchestration.scientific_verification import audit,verify
@pytest.fixture(scope='module')
def case():
 q=reference_request(); h=interpret(q).configuration_sha256; e=dispatch(q,expected_sha256=h,exploratory_consent=True,assumed_consent=True); return q,h,json.loads(e.result_json)
def test_audit(case):
 q,h,o=case; a=audit(q,o); assert a['passed'],a
@pytest.mark.parametrize('key,index,value',[('current_A',[10],1e-18),('profiles_mol_m3',[10,0,0],-1e-12),('surface_mol_m3',[10,0],1e-10),('inventory_mol',[10,0],1e-15),('potential_V',[10],.5),('roundoff_added_mol',[10],1e-15)])
def test_tamper(case,key,index,value):
 q,h,o=case; o=copy.deepcopy(o); a=o[key]
 for i in index[:-1]:a=a[i]
 a[index[-1]]=value; assert not audit(q,o)['passed']
def test_gate(case):
 q,h,o=case; assert verify(q,expected_sha256=h)['status']=='BLOCKED'; assert verify(q,expected_sha256='bad',exploratory_consent=True,assumed_consent=True,verification_consent=True)['status']=='BLOCKED'
def test_verify(case):
 q,h,o=case; a=verify(q,expected_sha256=h,exploratory_consent=True,assumed_consent=True,verification_consent=True); assert a['status']=='BOUNDED_PHYSICS_PASS',a; assert not a['predictive_authorized']
