"""Integrated authorization boundary checks; synthetic only."""
import json
import hashlib
import pytest
from electrochem.orchestration.reference_cv_authorization import reference_request, authorize_reference_cv, FORMULATION
from electrochem.orchestration.interpretation import interpret
from electrochem.orchestration.authorization import authorize
from electrochem.domain.schemas import Evidence


def gate(raw, digest=None):
    return authorize_reference_cv(raw, expected_sha256=digest or interpret(raw).configuration_sha256, exploratory_consent=True, assumed_consent=True)


def test_snapshot_and_provenance():
    q=reference_request(); before=q.to_json(); r=gate(q)
    assert r.status=='EXPLORATORY_READY'
    assert q.to_json()==before
    assert r.configuration_json==interpret(q).normalized_request_json
    assert hashlib.sha256(r.configuration_json.encode()).hexdigest()==r.configuration_sha256
    assert json.loads(r.configuration_json)['species'][0]['diffusivity']['evidence']==Evidence.ESTIMATED.value
    assert not r.predictive_authorized and r.experimental_validity=='NOT_VALIDATED'
    assert r.solver_execution=='NOT_STARTED'
    assert authorize(r.configuration_json, expected_sha256=r.configuration_sha256, formulation=FORMULATION, exploratory_consent=True, assumed_consent=True).status=='BLOCKED'

@pytest.mark.parametrize('path,value',[(('species',0,'diffusivity','evidence'),'ASSUMED'),(('species',0,'diffusivity','source','locator'),'forged'),(('species',1,'initial_concentration','quantity','value'),1e-12),(('reaction','reference_electrode'),'real'),(('cycles',),2)])
def test_modified_snapshot(path,value):
    q=reference_request(); data=json.loads(q.to_json()); p=data
    for key in path[:-1]: p=p[key]
    p[path[-1]]=value
    assert gate(json.dumps(data),interpret(q).configuration_sha256).status=='BLOCKED'
    assert gate(json.dumps(data)).status=='BLOCKED'

@pytest.mark.parametrize('raw',['{}','{"model_version":1,"model_version":2}','{"temperature":NaN}'])
def test_malformed(raw):
    assert gate(raw,'invalid').status=='BLOCKED'
