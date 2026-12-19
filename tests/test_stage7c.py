from pathlib import Path
from dataclasses import FrozenInstanceError
import json
import pytest
from electrochem.orchestration.evidence import review, digest, screen_diffusivity
from electrochem.domain.schemas import ParameterRecord

ROOT=Path(__file__).resolve().parents[1]/'examples/stage7b'
@pytest.mark.parametrize('name',['formal','activity'])
def test_inventory(name):
    raw=(ROOT/(name+'.json')).read_text()
    r=review(raw)
    assert r.status=='DECLARATIONS_INVENTORIED' and r.entries
    assert r.interpretation.original_input==raw
    assert r.interpretation.proposal.status=='PROPOSED_ONLY'
    assert not r.predictive_authorized and r.solver_execution=='NOT_STARTED'
    for e in r.entries:
        assert digest(e.record_json)==e.record_sha256
        assert ParameterRecord.from_json(e.record_json).source is not None
        assert e.status=='DECLARED_ONLY'
    with pytest.raises(FrozenInstanceError): r.status='approved'

@pytest.mark.parametrize('name',['incomplete','rejected'])
def test_blocked(name):
    r=review((ROOT/(name+'.json')).read_text())
    assert r.status=='BLOCKED_INPUT' and not r.entries
    assert r.interpretation.normalized_request_json is None

def test_text():
    assert review('Temperature: 25 degC', 'text').status=='BLOCKED_INPUT'

def test_wrong_screen_type():
    with pytest.raises(TypeError): screen_diffusivity({})

@pytest.mark.parametrize('domain,status',[('homogeneous_liquid','PROXY_ONLY'),('structured_microemulsion','UNRESOLVED')])
def test_screen(domain,status):
    from test_stage3e import request
    q=request(); q.domain=domain
    r=screen_diffusivity(q)
    assert r.status==status and not r.solver_assignment_authorized
    assert r.request_sha256==digest(r.request_json)
    assert r.result_sha256==digest(r.result_json)
    p=ParameterRecord.from_json(r.result_json)
    assert (p.quantity is None)==(status=='UNRESOLVED')

def test_registry_membership_not_approval():
    from electrochem.provenance_registry.gate import load_registry
    path=Path(__file__).resolve().parents[1]/'electrochem/provenance_registry/registry.json'
    raw=json.loads((ROOT/'formal.json').read_text())
    raw['temperature']['source']['source_id']=load_registry(path).datasets[0].id
    r=review(json.dumps(raw))
    e=next(e for e in r.entries if e.path=='/temperature')
    assert e.registry_identifier_present and e.status=='DECLARED_ONLY'
    assert r.property_resolution=='NOT_AUTHORIZED'
