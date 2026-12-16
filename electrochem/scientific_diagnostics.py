"""Read-only Stage 8A diagnostics for the exact synthetic reference baseline."""
import hashlib
import json
import numpy as np
from .general_cv import CVRequest
from .model import F, R
from .orchestration.reference_cv_authorization import reference_request
from .orchestration.scientific_verification import audit
from .api.advanced_postprocess import analyze
from .orchestration.convergence import _variant, LEVELS
from .orchestration.refinement import CANDIDATES
from .api.scientific_results import validate


def diagnose(raw: str, *, result_sha256: str, configuration_sha256: str) -> dict:
    """Require independently retained fingerprints; hashes are not signatures."""
    if not isinstance(raw, str) or len(raw.encode()) > 64*1024**2:
        raise ValueError('invalid result size')
    sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
    if sha(raw) != result_sha256:
        raise ValueError('result fingerprint mismatch')
    o = json.loads(raw)
    base = reference_request().to_json()
    allowed = {_variant(base, level).to_json() for level in (*LEVELS, *CANDIDATES)}
    q = CVRequest.from_json(o['configuration_json'])
    if o['configuration_json'] not in allowed or sha(q.to_json()) != configuration_sha256:
        raise ValueError('unsupported configuration or fingerprint')
    validate(raw, {"result_sha256": result_sha256}, configuration_sha256)
    verification = audit(q, o)
    if not verification['passed']:
        raise ValueError('physics audit failed')
    v = lambda p: p.quantity.si_value
    t, e, i, j, s = (np.asarray(o[k], dtype=float) for k in ('time_s','potential_V','current_A','reaction_flux_mol_m2_s','surface_mol_m3'))
    species = sorted(q.species, key=lambda x:q.reaction.stoichiometry[x.species_id])
    D = np.array([v(x.diffusivity) for x in species]); c = np.array([v(x.initial_concentration) for x in species])
    T, L, A = map(v,(q.temperature,q.length,q.area)); r=q.reaction
    k, alpha, e0 = map(v,(r.rate_constant,r.transfer_coefficient,r.potential))
    beta=r.electrons*F/(R*T)
    # Initial sample is a prescribed initial state, not a solved boundary flux.
    valid=(s[:,0]>0)&(s[:,1]>0); valid[0]=False
    eq=np.zeros(len(t)); eq[valid]=e0+(np.log(s[valid,0])-np.log(s[valid,1]))/beta
    forward=k*np.exp(-alpha*beta*(e[1:]-e0))*s[1:,0]
    reverse=k*np.exp((1-alpha)*beta*(e[1:]-e0))*s[1:,1]
    cv=analyze(t,e,i)
    red=next(b['minimum'] for b in cv['branches'] if b['direction']=='decreasing')
    ox=next(b['maximum'] for b in cv['branches'] if b['direction']=='increasing')
    cv['sampled_peak_current_ratio']=float(ox['current_A']/abs(red['current_A'])) if red['current_A']<0<ox['current_A'] else None
    cv['extrema_are_sampled_not_fitted']=True
    return dict(schema_version='8A.1',scope='synthetic formal CV numerical variant',configuration_sha256=configuration_sha256,result_sha256=result_sha256,experimental_validity='NOT_VALIDATED',predictive_authorized=False,cv=cv,
        thermodynamics=dict(time_s=t.tolist(),equilibrium_potential_V=[float(x) if ok else None for x,ok in zip(eq,valid)],overpotential_V=[float(x-y) if ok else None for x,y,ok in zip(e,eq,valid)],convention='surface concentration formal Nernst; undefined for zero concentration or initial sample'),
        kinetics=dict(time_s=t[1:].tolist(),forward_flux_mol_m2_s=forward.tolist(),reverse_flux_mol_m2_s=reverse.tolist(),net_reduction_flux_mol_m2_s=j[1:].tolist()),
        transport=[dict(species_id=x.species_id,diffusivity_m2_s=float(D[a]),domain_diffusion_time_s=float(L**2/D[a]),domain_damkohler=float(k*L/D[a]),surface_gradient_mol_m4=(j[1:]*(1 if a==0 else -1)/D[a]).tolist(),minimum_surface_mol_m3=float(s[:,a].min()),maximum_surface_depletion_fraction=float(1-s[:,a].min()/c[a]) if c[a]>0 else None,diffusion_scale_at_end_m=float(np.sqrt(D[a]*t[-1]))) for a,x in enumerate(species)],
        numerical=dict(physics_audit=verification,discrete_charge_C=float(np.sum(i[1:]*np.diff(t))),convergence='NOT_ESTABLISHED_BY_THIS_RECORD'),
        applicability=dict(regime='UNCLASSIFIED',randles_sevcik='NOT_APPLICABLE: reversible semi-infinite assumptions not established',cottrell='NOT_APPLICABLE: triangular waveform is not a potential step',limitations=['domain length is a declared numerical scale, not a measured diffusion layer','no universal regime thresholds','no experimental or predictive validation','no model discrepancy estimate']))
