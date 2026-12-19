"""Replay, freeze and compile through the current solver's exact authorization gate."""

from dataclasses import dataclass
from hmac import compare_digest
import json

from ...orchestration.interpretation import interpret
from ...orchestration.reference_cv_authorization import authorize_reference_cv, reference_request
from ..qualification import digest
from .contracts import VERSION, FormulationRequest
from .examples import historical_request, synthetic_request
from .planner import recommend


@dataclass(frozen=True)
class Selection:
    snapshot_json: str
    sha256: str


def canonical(snapshot):
    return json.dumps(snapshot, sort_keys=True, separators=(',', ':'), allow_nan=False)


def review(request):
    synthetic = request.to_dict() == synthetic_request().to_dict()
    return recommend(request, _synthetic=synthetic)


def _replay(report):
    request = FormulationRequest.from_dict(report['request'])
    rebuilt = review(request)
    if canonical(rebuilt) != canonical(report):
        raise ValueError('Formulation report differs from its reproducible snapshot')
    return request, rebuilt


def confirm(report, candidate_id, *, expected_sha256, consent, assumed_consent=False):
    if consent is not True or type(assumed_consent) is not bool:
        raise ValueError('Explicit candidate confirmation is required')
    _, rebuilt = _replay(report)
    if not compare_digest(rebuilt['manifest_sha256'], expected_sha256):
        raise ValueError('Formulation manifest changed before confirmation')
    selected = next((row for row in rebuilt['candidates'] if row['candidate_id'] == candidate_id), None)
    if not selected or selected['status'] != 'READY_FOR_REVIEW':
        raise ValueError('Only a candidate ready for review can be confirmed')
    payload = {'version': VERSION, 'candidate_id': candidate_id, 'report': rebuilt, 'consent': True,
               'assumed_consent': assumed_consent}
    return Selection(snapshot_json=canonical(payload), sha256=digest(payload))


def _verify_selection(selection, report):
    payload = json.loads(selection.snapshot_json)
    if canonical(payload['report']) != canonical(report):
        raise ValueError('Selection belongs to a different report')
    rebuilt = confirm(report, payload['candidate_id'], expected_sha256=report['manifest_sha256'],
                      consent=payload['consent'], assumed_consent=payload['assumed_consent'])
    if rebuilt != selection:
        raise ValueError('Selection differs from its reproducible snapshot')
    return payload


def compile_solver_request(selection, *, expected_sha256):
    def refusal(reason):
        return {'status': 'BLOCKED', 'reason': reason, 'experimental_validity': 'NOT_VALIDATED',
                'predictive_authorized': False, 'solver_execution': 'NOT_STARTED'}

    try:
        payload = json.loads(selection.snapshot_json)
        if not compare_digest(digest(payload), selection.sha256) or not compare_digest(selection.sha256, expected_sha256):
            return refusal('Selection digest mismatch')
        request, report = _replay(payload['report'])
        _verify_selection(selection, report)
        if not request.policy.allow_exploratory or not request.policy.verification_requested:
            return refusal('The resource policy must permit the bounded exploratory verification route')
        if request.to_dict() != synthetic_request().to_dict():
            return refusal('Current solver authorization accepts only the exact closed synthetic CV reference')
        proposal = interpret(reference_request())
        gate = authorize_reference_cv(
            proposal.normalized_request_json, expected_sha256=proposal.configuration_sha256,
            exploratory_consent=payload['consent'], assumed_consent=payload['assumed_consent'],
        )
        if gate.status != 'EXPLORATORY_READY':
            return refusal(gate.reason)
        return {
            'version': VERSION, 'status': 'EXPLORATORY_READY', 'selection_sha256': selection.sha256,
            'route': reference_request().model_version, 'raw': gate.configuration_json,
            'expected_sha256': gate.configuration_sha256, 'exploratory_consent': True,
            'assumed_consent': True,
            'experimental_validity': gate.experimental_validity, 'predictive_authorized': gate.predictive_authorized,
            'solver_execution': gate.solver_execution, 'numerical_verification': gate.numerical_verification,
        }
    except (TypeError, ValueError, KeyError, AttributeError, ArithmeticError, RecursionError):
        return refusal('Invalid selection snapshot')


def replay_bundle(report, selection=None):
    _, verified = _replay(report)
    bundle = {'report': verified}
    if selection is not None:
        _verify_selection(selection, verified)
        bundle['selection'] = {'snapshot_json': selection.snapshot_json, 'sha256': selection.sha256}
        bundle['handoff'] = compile_solver_request(selection, expected_sha256=selection.sha256)
    return {**bundle, 'bundle_sha256': digest(bundle)}


def verify_bundle(bundle):
    """Rebuild an exported bundle and reject changes to either snapshot or results."""
    selection = Selection(**bundle['selection']) if 'selection' in bundle else None
    rebuilt = replay_bundle(bundle['report'], selection)
    if canonical(bundle) != canonical(rebuilt):
        raise ValueError('Formulation bundle differs from its reproducible snapshot')
    return rebuilt


def main():
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', help='Formulation request, evidence bundle, or historical/synthetic example')
    parser.add_argument('--confirm', metavar='CANDIDATE')
    parser.add_argument('--assumed-consent', action='store_true')
    args = parser.parse_args()
    try:
        examples = {'historical': historical_request, 'synthetic': synthetic_request}
        raw = examples[args.input]().to_dict() if args.input in examples else json.loads(
            Path(args.input).read_text(encoding='utf-8'))
        if args.assumed_consent and not args.confirm:
            raise ValueError('Assumption consent requires candidate confirmation')
        if 'bundle_sha256' in raw:
            if args.confirm:
                raise ValueError('Confirm a request directly, or replay an unchanged evidence bundle')
            bundle = verify_bundle(raw)
        else:
            report = review(FormulationRequest.from_dict(raw))
            selection = confirm(report, args.confirm, expected_sha256=report['manifest_sha256'], consent=True,
                                assumed_consent=args.assumed_consent) if args.confirm else None
            bundle = replay_bundle(report, selection)
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        parser.error(str(exc))
    print(json.dumps(bundle, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
