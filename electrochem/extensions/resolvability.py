"""Exact synthetic sweep lookup; no interpolation or physical validity claim."""
import json
from pathlib import Path
from .startup_readiness import diagnose_startup, run_with_readiness

def assess(request, *, bounded=False, startup_step=None):
    d=diagnose_startup(request,bounded=bounded,startup_step=startup_step)
    return _annotate(d,startup_step)

def _annotate(d,startup_step):
    record=json.loads(Path(__file__).with_name('resolvability_map.json').read_text()).get(d['request_sha256']) if startup_step is None else None
    d['resolvability_map_match']=record
    if record and not record['all_checks_pass']:
        d['numerical_status']='NUMERICALLY_UNRESOLVED'
        d['reasons'].append('Exact synthetic sweep case failed at least one refinement criterion.')
    elif record:
        d['reasons'].append('Exact synthetic sweep case passed the three discrete refinement studies; startup-limit convergence is not established. No positive readiness authorization.')
    d['numerical_screening'] = ('PASSED_EXACT_TEST_CONFIGURATION' if record['all_checks_pass'] else 'FAILED') if record else 'NOT_ESTABLISHED'
    d['overall_readiness'] = d['numerical_status']
    d['numerical_screening_scope'] = 'EXACT_HISTORICAL_SYNTHETIC_REQUEST' if record else 'NO_EXACT_SWEEP_MATCH'
    return d

def inspect(request, *, bounded=False, startup_step=None):
    o=run_with_readiness(request,bounded=bounded,startup_step=startup_step)
    _annotate(o['diagnostics'],startup_step)
    return o
