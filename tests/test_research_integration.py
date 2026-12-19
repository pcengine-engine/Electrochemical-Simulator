"""Integration routes exercise actual authenticated gateway service functions."""
import base64
import io
import json
from zipfile import ZipFile
from fastapi import FastAPI
from fastapi.testclient import TestClient
from electrochem.api.research_integration import attach
from electrochem.api import service


def client():
    app = FastAPI()
    attach(app)
    return TestClient(app)


def test_recognize_external_compound(tmp_path, monkeypatch):
    from electrochem.presolver import chemical_lookup

    monkeypatch.setenv('PHYSIMESH_CHEMICAL_DB', str(tmp_path / 'identity.sqlite'))
    candidate = {'canonical_id': 'pubchem:180', 'name': 'Acetone', 'formula': 'C3H6O'}
    monkeypatch.setattr(chemical_lookup, '_fetch', lambda mode, value: ([candidate], False))
    c = client()
    endpoint = '/v1/integration/formulation/recognize'
    first = c.post(endpoint, json={'query': 'acetone'})
    assert first.status_code == 200
    assert first.json()['source'] == 'pubchem'
    second = c.post(endpoint, json={'query': 'cid:180'})
    assert second.json()['source'] == 'sqlite_cache'
    assert second.json()['candidates'] == [candidate]


def test_formulation_roundtrip():
    c = client()
    examples = c.get('/v1/integration/formulation/examples').json()
    assert c.post('/v1/integration/formulation/recognize', json={'query':'propanol'}).json()['status'] == 'AMBIGUOUS'
    historical = c.post('/v1/integration/formulation/review', json={'request':examples['historical']}).json()
    assert historical['candidates'][0]['status'] == 'UNRESOLVED'
    report = c.post('/v1/integration/formulation/review', json={'request':examples['synthetic']}).json()
    args = {'request':examples['synthetic'],'candidate_id':'closed-synthetic','expected_sha256':report['manifest_sha256'], 'consent':True, 'assumed_consent':True}
    response = c.post('/v1/integration/formulation/freeze', json=args)
    assert response.status_code == 200, response.text
    bundle = response.json()['bundle']
    raw = response.json()['bundle_json']
    assert bundle['handoff']['status'] == 'EXPLORATORY_READY'
    assert c.post('/v1/integration/formulation/replay', json={'bundle_json':raw}).json() == bundle
    bundle['handoff']['raw'] = '{}'
    assert c.post('/v1/integration/formulation/replay', json={'bundle_json':json.dumps(bundle)}).status_code == 422


def test_heldout_api():
    c = client()
    example = c.get('/v1/integration/heldout/example').json()
    assert len(example['datasets']) == 4
    response = c.post('/v1/integration/heldout/validate', json={'experiment':example})
    assert response.status_code == 200, response.text
    output = response.json()
    assert output['report']['training_scan_rates_V_s'] == [.05,.15]
    assert output['report']['holdout_scan_rate_V_s'] == .1
    assert len(output['report']['holdout']) == 2
    assert output['predictive_authorized'] is False
    with ZipFile(io.BytesIO(base64.b64decode(output['bundle_base64']))) as archive:
        assert 'experiment.json' in archive.namelist()
        assert 'report.json' in archive.namelist()
    example['datasets'] = example['datasets'][:2]
    assert c.post('/v1/integration/heldout/validate', json={'experiment':example}).status_code == 422


def test_heldout_worker_busy():
    c = client()
    assert service.slot.acquire(False)
    try:
        response = c.post('/v1/integration/heldout/validate', json={'experiment':{}})
        assert response.status_code == 429
    finally:
        service.slot.release()
