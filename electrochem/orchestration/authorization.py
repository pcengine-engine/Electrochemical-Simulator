"""Opt-in exploratory readiness for explicit inputs, not solver execution."""
from dataclasses import dataclass
from .interpretation import interpret, parse, walk
from ..domain.schemas import ParameterRecord, Evidence, Applicability

@dataclass(frozen=True, slots=True)
class Authorization:
    status: str
    configuration_sha256: str | None
    configuration_json: str | None = None
    evidence: tuple[tuple[str, str, str], ...] = ()
    reasons: tuple[str, ...] = ()
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False
    numerical_verification: str = 'NOT_ESTABLISHED'
    solver_execution: str = 'NOT_STARTED'


def authorize(raw, *, expected_sha256: str, formulation: str,
              exploratory_consent: bool = False, assumed_consent: bool = False):
    """Revalidate the exact snapshot; no promotion of any estimator output.

    Conditions and evidence are caller declarations, not authenticated facts.
    The decision is informational until a later orchestrator enforces it.
    """
    return _authorize_configuration(raw, expected_sha256=expected_sha256, formulation=formulation,
                                    exploratory_consent=exploratory_consent, assumed_consent=assumed_consent,
                                    verified_estimates={})


def _authorize_configuration(raw, *, expected_sha256, formulation, exploratory_consent,
                             assumed_consent, verified_estimates):
    """Cross-check common records and exact internally prequalified estimate snapshots."""
    def blocked(reason, digest=None):
        return Authorization('BLOCKED', digest, reasons=(reason,))
    try:
        result = interpret(raw)
        digest = result.configuration_sha256
        if not result.proposal or result.errors or result.missing or result.unresolved:
            return blocked('invalid or incomplete scientific request', digest)
        if exploratory_consent is not True or digest != expected_sha256:
            return blocked('explicit consent and matching configuration hash required', digest)
        if type(formulation) is not str or not formulation.strip():
            return blocked('explicit formulation required', digest)
        config = parse(result.normalized_request_json, 'json')
        phase = config['species'][0]['phase']
        temperature = ParameterRecord.from_dict(config['temperature']).quantity.si_value
        conditions = dict(formulation=formulation, phase=phase, temperature_K=temperature)
        entries = []
        for path, obj in walk(config):
            if not isinstance(obj, dict) or not {'name','quantity','evidence'} <= obj.keys():
                continue
            p = ParameterRecord.from_dict(obj)
            if (not p.active or p.conflicts or not p.quantity
                    or p.applicability not in (Applicability.TARGET, Applicability.MATCHED)
                    or p.usage != 'computational'):
                return blocked('unqualified parameter: '+path, digest)
            if path in verified_estimates:
                if p.evidence != Evidence.ESTIMATED or p.to_json() != verified_estimates[path]:
                    return blocked('prequalified estimate record differs: '+path, digest)
            elif (p.origin != 'supplied' or p.dependencies or p.dependency_roles
                    or p.evidence not in (Evidence.MEASURED, Evidence.LITERATURE, Evidence.ASSUMED)):
                return blocked('unqualified parameter: '+path, digest)
            if p.evidence == Evidence.ASSUMED and assumed_consent is not True:
                return blocked('assumed input requires explicit consent: '+path, digest)
            if not p.source or any(p.source.conditions.get(k) != v for k,v in conditions.items()):
                return blocked('missing or incompatible declared conditions: '+path, digest)
            if path.startswith('/species/'):
                species = config['species'][int(path.split('/')[2])]['species_id']
            elif path.startswith('/activity_coefficients/'):
                species = path.split('/',2)[2].replace('~1','/').replace('~0','~')
            else:
                species = None
            if species is not None and p.chemical_id != species:
                return blocked('species identity mismatch: '+path, digest)
            entries.append((path,p.evidence.value,p.uncertainty.kind))
        if verified_estimates.keys() - {path for path, _, _ in entries}:
            return blocked('missing prequalified estimate record', digest)
        return Authorization('EXPLORATORY_READY',digest,result.normalized_request_json,tuple(entries))
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RecursionError):
        return blocked('invalid authorization input')
