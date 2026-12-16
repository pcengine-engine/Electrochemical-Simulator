"""Opt-in bounded synthetic dispatch. Legacy direct solver API is unchanged."""
from dataclasses import dataclass
from hashlib import sha256
import json
import numpy as np
from .reference_cv_authorization import authorize_reference_cv
from .interpretation import interpret
from ..general_cv import CVRequest, VERSION, run_general_cv

@dataclass(frozen=True, slots=True)
class Execution:
    status: str
    reason: str
    configuration_sha256: str | None = None
    configuration_json: str | None = None
    result_json: str | None = None
    result_sha256: str | None = None
    estimated_path: str | None = None
    interval: tuple | None = None
    experimental_validity: str = 'NOT_VALIDATED'
    predictive_authorized: bool = False
    numerical_verification: str = 'NOT_ESTABLISHED'


def dispatch(raw, *, expected_sha256, exploratory_consent=False, assumed_consent=False):
    """Reauthorize at entry; no caller-provided decision or alternate solver."""
    try:
        a = authorize_reference_cv(raw, expected_sha256=expected_sha256,
            exploratory_consent=exploratory_consent, assumed_consent=assumed_consent)
        if a.status != 'EXPLORATORY_READY': return Execution('BLOCKED', a.reason)
        q = CVRequest.from_json(a.configuration_json)
        p = interpret(q)
        if (p.errors or p.missing or p.unresolved or not p.proposal or
            p.proposal.route != VERSION or p.configuration_sha256 != expected_sha256 or
            sha256(a.configuration_json.encode()).hexdigest() != expected_sha256):
            return Execution('BLOCKED', 'route or snapshot mismatch')
    except Exception as e:
        return Execution('BLOCKED', type(e).__name__)
    try:
        result = run_general_cv(q)
        if result['configuration_json'] != a.configuration_json or result['model_version'] != VERSION or result['validation_level'] != 'NOT_VALIDATED':
            raise ValueError('solver metadata mismatch')
        t = result['time_s']; n = len(t)
        shapes = {'time_s':(n,), 'potential_V':(n,), 'current_A':(n,), 'reaction_flux_mol_m2_s':(n,), 'surface_mol_m3':(n,2), 'profiles_mol_m3':(n,2,q.grid_points), 'inventory_mol':(n,2), 'balance_residual_mol':(n,2), 'roundoff_added_mol':(n,), 'x_m':(q.grid_points,)}
        if n<2 or not np.all(np.diff(t)>0): raise ValueError('invalid time axis')
        for k, shape in shapes.items():
            v=result[k]
            if v.shape!=shape or not np.isfinite(v).all(): raise ValueError('invalid output '+k)
        if result['species_ids'] != [s.species_id for s in sorted(q.species,key=lambda s:q.reaction.stoichiometry[s.species_id])]: raise ValueError('species mismatch')
        payload=json.dumps({k:v.tolist() if isinstance(v,np.ndarray) else v for k,v in result.items()},sort_keys=True,separators=(',',':'),allow_nan=False)
        return Execution('EXECUTED_EXPLORATORY','synthetic reference only; convergence not qualified',expected_sha256,a.configuration_json,payload,sha256(payload.encode()).hexdigest(),a.estimated_path,a.interval)
    except Exception as e:
        return Execution('EXECUTION_FAILED',type(e).__name__+': '+str(e),expected_sha256,a.configuration_json,estimated_path=a.estimated_path,interval=a.interval)
