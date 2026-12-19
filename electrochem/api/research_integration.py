"""Authenticated local integration of formulation review and held-out CV."""
import base64
import json
import math
import os
import subprocess
import sys
from pathlib import Path

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from . import service
from ..presolver.formulation_intelligence.contracts import FormulationRequest
from ..presolver.formulation_intelligence.examples import historical_request, synthetic_request
from ..presolver.formulation_intelligence.handoff import confirm, replay_bundle, review, verify_bundle
from ..presolver.chemical_lookup import identify
from ..presolver.compound_properties import properties
from ..generalized.policy import MAX_GRID, MAX_HALF_STEPS, MAX_PROFILE_VALUES
from ..orchestration.heldout_cv import heldout_bundle, load_experiment, read_scan_csv, validate_heldout

EXAMPLE = Path(__file__).resolve().parents[2] / 'examples' / 'heldout_cv' / 'experiment.json'


def example_heldout():
    datasets, options = load_experiment(EXAMPLE)
    return {'datasets': [{'config': row['config'], 'label': row['label'],
                          'csv': row['csv_bytes'].decode('utf-8'),
                          **({'blank': row['blank_bytes'].decode('utf-8')} if 'blank_bytes' in row else {}),
                          **({'noise_sigma_A': row['noise_sigma_A']} if 'noise_sigma_A' in row else {})}
                         for row in datasets], **options}


def run_heldout(payload):
    if set(payload) != {'datasets', 'holdout_scan_rate_V_s', 'limits', 'data_origin'}:
        raise ValueError('Invalid held-out request envelope')
    if not isinstance(payload['datasets'], list) or not 3 <= len(payload['datasets']) <= 12:
        raise ValueError('Supply 3 to 12 scans for the local API; use the CLI for larger experiments')
    datasets = []
    for row in payload['datasets']:
        if not isinstance(row, dict) or set(row) - {'config', 'label', 'csv', 'blank', 'noise_sigma_A'}:
            raise ValueError('Invalid scan fields')
        item = {'config': row['config'], 'label': row.get('label', 'Scan'), 'csv_bytes': row['csv'].encode('utf-8')}
        cfg = item['config']
        cv, numerics = cfg['cv'], cfg['numerics']
        grid, dt = int(numerics['grid_points']), float(numerics['time_step_s'])
        span = abs(cv['vertex_V'] - cv['start_V']) + abs(cv['end_V'] - cv['vertex_V'])
        steps = math.ceil(span * cv.get('cycles', 1) / float(cv['scan_rate_V_s']) / dt) if dt > 0 else 0
        if not 0 < grid <= MAX_GRID or not 0 < steps <= 2 * MAX_HALF_STEPS or grid * (steps + 1) > MAX_PROFILE_VALUES:
            raise ValueError('Held-out scan exceeds the existing Beta numerical resource envelope')
        item['data'] = read_scan_csv(item['csv_bytes'])
        if 'blank' in row:
            item['blank_bytes'] = row['blank'].encode('utf-8')
            item['blank'] = read_scan_csv(item['blank_bytes'])
        if 'noise_sigma_A' in row:
            item['noise_sigma_A'] = row['noise_sigma_A']
        datasets.append(item)
    options = {name: payload[name] for name in ('holdout_scan_rate_V_s', 'limits', 'data_origin')}
    report = validate_heldout(datasets, **options)
    return {'report': report, 'bundle_base64': base64.b64encode(heldout_bundle(report, datasets)).decode('ascii'), **service.FLAGS}


def guarded_heldout(payload):
    if not service.slot.acquire(False):
        raise HTTPException(429, 'Scientific worker busy')
    try:
        if sys.platform != 'linux':
            raise HTTPException(503, 'The bounded research worker requires Linux')
        command = [sys.executable, '-m', 'electrochem.orchestration.worker_guard', str(os.getpid()),
                   'prlimit', '--as=2147483648:2147483648', '--', sys.executable,
                   '-m', 'electrochem.api.research_integration']
        env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
        try:
            process = subprocess.run(command, input=json.dumps(payload, allow_nan=False), text=True,
                                     capture_output=True, timeout=300, env=env, check=True)
            outcome = json.loads(process.stdout)
        except (subprocess.SubprocessError, OSError, ValueError) as exc:
            raise HTTPException(503, 'Held-out worker failed or exceeded its resource budget') from exc
        if 'error' in outcome:
            raise ValueError(outcome['error'])
        return outcome['result']
    finally:
        service.slot.release()


def checked(call):
    try:
        return call()
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError) as exc:
        raise HTTPException(422, str(exc)) from exc


def attach(app):
    @app.get('/v1/integration/formulation/examples')
    def formulation_examples():
        return {'historical': historical_request().to_dict(), 'synthetic': synthetic_request().to_dict()}

    @app.post('/v1/integration/formulation/recognize')
    async def recognize_chemical(request: Request):
        payload = await service.body(request, {'query': str})
        return await run_in_threadpool(checked, lambda: identify(payload['query']))

    @app.post('/v1/integration/formulation/properties')
    async def compound_properties(request: Request):
        payload = await service.body(request, {'chemical_id': str, 'context': dict})
        return await run_in_threadpool(checked, lambda: properties(**payload))

    @app.post('/v1/integration/formulation/review')
    async def review_formulation(request: Request):
        payload = await service.body(request, {'request': dict})
        return await run_in_threadpool(checked, lambda: review(FormulationRequest.from_dict(payload['request'])))

    @app.post('/v1/integration/formulation/freeze')
    async def freeze_formulation(request: Request):
        payload = await service.body(request, {'request': dict, 'candidate_id': str, 'expected_sha256': str,
                                               'consent': bool, 'assumed_consent': bool})
        def freeze():
            report = review(FormulationRequest.from_dict(payload.pop('request')))
            bundle = replay_bundle(report, confirm(report, **payload))
            return {'bundle': bundle, 'bundle_json': json.dumps(bundle, indent=2, allow_nan=False)}
        return await run_in_threadpool(checked, freeze)

    @app.post('/v1/integration/formulation/replay')
    async def replay_formulation(request: Request):
        payload = await service.body(request, {'bundle_json': str})
        return await run_in_threadpool(checked, lambda: verify_bundle(json.loads(payload['bundle_json'])))

    @app.get('/v1/integration/heldout/example')
    def heldout_example():
        return example_heldout()

    @app.post('/v1/integration/heldout/validate')
    async def heldout_validate(request: Request):
        payload = await service.body(request, {'experiment': dict})
        return await run_in_threadpool(checked, lambda: guarded_heldout(payload['experiment']))


if __name__ == '__main__':
    try:
        print(json.dumps({'result': run_heldout(json.load(sys.stdin))}, allow_nan=False))
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError) as exc:
        print(json.dumps({'error': str(exc)}, allow_nan=False))
