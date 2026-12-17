import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from electrochem.api.formulation_review import attach
from electrochem.presolver.formulation_intelligence.handoff import verify_bundle


def test_round_trip_preserves_the_original_json_and_requires_new_consent():
    fixture = Path(__file__).resolve().parents[1] / 'examples/formulation_intelligence/synthetic.json'
    app = FastAPI()
    attach(app)
    payload = dict(example='uploaded', input=fixture.read_text(), candidate_id='', manifest_sha256='',
                   consent=False, assumed_consent=False)
    with TestClient(app) as client:
        response = client.post('/v1/formulation/review', json=payload)
        assert response.status_code == 200
        reviewed = verify_bundle(response.json())
        assert reviewed['report']['candidates'][0]['status'] == 'READY_FOR_REVIEW'
        assert 'selection' not in reviewed
        payload.update(candidate_id='closed-synthetic', manifest_sha256=reviewed['report']['manifest_sha256'],
                       consent=True, assumed_consent=True)
        response = client.post('/v1/formulation/review', json=payload)
        assert response.status_code == 200
        assert verify_bundle(response.json())['handoff']['status'] == 'EXPLORATORY_READY'

        changed = json.loads(payload['input'])
        changed['report']['request']['objective'] = 'Changed objective'
        response = client.post('/v1/formulation/review', json={**payload, 'input': json.dumps(changed)})
        assert response.status_code == 422
