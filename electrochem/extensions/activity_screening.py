"""Exact historical activity-route screening; no interpolation or readiness promotion."""
import hashlib,json
from pathlib import Path
from .activity_network import ActivityNetworkRequest,run_activity_network,effective_request

def assess(request, *, startup_step=None):
 q=ActivityNetworkRequest.from_json(request.to_json()); effective_request(q)
 key=hashlib.sha256(q.to_json().encode()).hexdigest()
 record=json.loads(Path(__file__).with_name('activity_screening.json').read_text()).get(key) if startup_step is None else None
 return dict(solver_execution='NOT_RUN',numerical_screening=('PASSED_EXACT_TEST_CONFIGURATION' if record['passed'] else 'FAILED') if record else 'NOT_ESTABLISHED',overall_readiness='NUMERICALLY_UNRESOLVED' if record and not record['passed'] else 'EXPLORATORY_ONLY',physical_applicability='NOT_ASSESSED',experimental_validity='NOT_VALIDATED',screening_record=record)

def inspect(request, *, bounded=False,startup_step=None):
 d=assess(request,startup_step=startup_step); o=run_activity_network(request,bounded=bounded,startup_step=startup_step); d['solver_execution']='COMPLETED'; o.update(d); return o
