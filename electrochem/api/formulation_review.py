"""Read-only formulation review for the authenticated Beta workbench."""

import json

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from ..orchestration.interpretation import pairs
from ..presolver.formulation_intelligence.contracts import FormulationRequest
from ..presolver.formulation_intelligence.examples import historical_request, synthetic_request
from ..presolver.formulation_intelligence.handoff import confirm, replay_bundle, review, verify_bundle
from ..presolver.formulation_intelligence.migration import from_legacy_intake
from .service import body


def _invalid_constant(value):
    raise ValueError(f'Invalid JSON constant {value}')


def _review(data):
    example, text = data['example'], data['input']
    if example == 'uploaded':
        raw = json.loads(text, object_pairs_hook=pairs, parse_constant=_invalid_constant)
        if not isinstance(raw, dict):
            raise ValueError('Expected a formulation JSON object')
        if 'bundle_sha256' in raw:
            raw = verify_bundle(raw)['report']['request']
        request = from_legacy_intake(raw) if raw.get('status') == 'INTAKE_ONLY' else FormulationRequest.from_dict(raw)
    elif not text and example in ('historical', 'synthetic'):
        request = historical_request() if example == 'historical' else synthetic_request()
    else:
        raise ValueError('Choose a bundled example or submit a typed formulation')
    if len(request.candidates) > 8 or any(
        len(item.ingredients) > 20 or len(item.evidence) > 100 or len(item.screens) > 20
        for item in request.candidates
    ):
        raise ValueError('Review accepts up to 8 candidates, with 20 constituents, 100 evidence records and 20 screens each')
    report = review(request)
    selection = None
    if data['candidate_id']:
        selection = confirm(report, data['candidate_id'], expected_sha256=data['manifest_sha256'],
                            consent=data['consent'], assumed_consent=data['assumed_consent'])
    elif data['consent'] or data['assumed_consent'] or data['manifest_sha256']:
        raise ValueError('Select a reviewed candidate before confirming consent')
    return replay_bundle(report, selection)


def attach(app):
    @app.post('/v1/formulation/review')
    async def formulation_review(request: Request):
        payload = await body(request, dict(example=str, input=str, candidate_id=str, manifest_sha256=str,
                                           consent=bool, assumed_consent=bool))
        try:
            return await run_in_threadpool(_review, payload)
        except (ValueError, KeyError, TypeError, ArithmeticError, RecursionError) as error:
            raise HTTPException(422, 'Formulation review refused: ' + str(error)[:300]) from error
