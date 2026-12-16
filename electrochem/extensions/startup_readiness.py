"""Opt-in startup diagnostics; never authorizes prediction or changes integration."""
import hashlib
import json
import math
from pathlib import Path
from .network_cv import NetworkRequest, VERSION, run_network
from ..general_cv import value, Basis, ASSUMPTIONS, source_ok
from ..model import F, R


def _hash(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def physical_key(q):
    # Exact declared physical records, excluding only numerical resolution.
    d=json.loads(q.to_json())
    for p in d['pairs']:
        for k in ('grid_points','time_step','length'): p.pop(k)
        p['species'].sort(key=lambda s:s['species_id'])
    d['pairs'].sort(key=lambda p:p['reaction']['reaction_id'])
    return _hash(d)


def _exp(x):
    try:
        y=math.exp(x)
        return y if y>0 and math.isfinite(y) else None
    except OverflowError:
        return None


def _signed_difference(a,b):
    if a==b: return 0.0
    hi,lo=max(a,b),min(a,b)
    magnitude=_exp(hi+math.log(-math.expm1(lo-hi)))
    return None if magnitude is None else math.copysign(magnitude,a-b)


def diagnose_startup(request, *, bounded=False, startup_step=None):
    q=NetworkRequest.from_json(request.to_json())
    if q.model_version!=VERSION or q.standard_state!='conditional_concentration_formal' or not q.waveform_reference.strip() or not 1<=len(q.pairs)<=2: raise ValueError('unsupported network')
    p=q.pairs[0]; T=value(p.temperature,'K',positive=True); A=value(p.area,'m2',positive=True); E=value(p.start,'V'); L=value(p.length,'m',positive=True); dt=value(p.time_step,'s',positive=True); v=value(p.vertex,'V'); rate=value(p.scan_rate,'V/s',positive=True)
    if not (2<=p.grid_points<=20000 and 1<=p.cycles<=100 and E!=v and E==value(p.end,'V')): raise ValueError('unsupported waveform/grid')
    dx=L/p.grid_points; duration=abs(E-v)/rate; h=duration/max(2,math.ceil(duration/dt))
    if startup_step is not None:
        if not bounded or not math.isfinite(startup_step) or not 0<startup_step<=dt: raise ValueError('invalid startup step')
        stop=min(.1,duration); h=stop/math.ceil(stop/startup_step)
    rows=[]; species={}; edges=set(); ids=set(); warnings=[]
    for pair in q.pairs:
        r=pair.reaction
        if pair.model_version!='cv.single_pair.1' or set(pair.assumptions)!=ASSUMPTIONS or any(getattr(pair,k)!=getattr(p,k) for k in ('temperature','area','length','start','vertex','end','scan_rate','time_step','grid_points','cycles')): raise ValueError('inconsistent experiment')
        if r.kinetic_model!='concentration_bv' or r.activity_convention!='concentration_formal' or r.potential_kind!='formal' or r.reference_electrode!=q.waveform_reference or not source_ok(r.source) or not r.reaction_id.strip() or r.electrons is None: raise ValueError('unsupported reaction')
        if len(pair.species)!=2 or r.stoichiometry is None or set(r.stoichiometry)!={s.species_id for s in pair.species} or sorted(r.stoichiometry.values())!=[-1,1]: raise ValueError('unsupported stoichiometry')
        a,b=sorted(pair.species,key=lambda s:r.stoichiometry[s.species_id]); edge=frozenset((a.species_id,b.species_id))
        if edge in edges or r.reaction_id in ids: raise ValueError('duplicate reaction')
        edges.add(edge); ids.add(r.reaction_id)
        for s in (a,b):
            if s.identity_state not in ('user_confirmed','registry_confirmed') or not source_ok(s.identity_source) or s.charge is None or (s.species_id in species and species[s.species_id]!=s): raise ValueError('invalid species record')
            species[s.species_id]=s
        if a.charge-b.charge!=r.electrons: raise ValueError('charge imbalance')
        k=value(r.rate_constant,'m/s',positive=True); alpha=value(r.transfer_coefficient,'1'); E0=value(r.potential,'V')
        if not 0<alpha<1: raise ValueError('invalid alpha')
        eta=r.electrons*F*(E-E0)/(R*T); logs=[-alpha*eta,(1-alpha)*eta]; terms=[]; directions=[]
        for s,logamp,direction in zip((a,b),logs,('reduction','oxidation')):
            D=value(s.diffusivity,'m2/s',positive=True); C=value(s.initial_concentration,'mol/m3',Basis.ENVIRONMENT,nonnegative=True); lk=math.log(k)+logamp; lt=math.log(D)-2*lk; ll=.5*(math.log(D)+math.log(h)); ldx=math.log(dx)
            lf=lk+math.log(C) if C else -math.inf; terms.append(lf)
            # Scale comparisons are descriptive, not universal qualification criteria.
            directions.append(dict(direction=direction,species_id=s.species_id,initial_concentration_mol_m3=C,diffusivity_m2_s=D,log_amplification=logamp,amplification=_exp(logamp),log_k_eff_m_s=lk,k_eff_m_s=_exp(lk),flux_magnitude_mol_m2_s=_exp(lf) if C else 0.,log_tau_s=lt,tau_s=_exp(lt),diffusion_length_m=_exp(ll),requested_diffusion_length_m=_exp(.5*(math.log(D)+math.log(dt))),dt_over_tau=_exp(math.log(h)-lt),log_dt_over_tau=math.log(h)-lt,dx_over_diffusion_length=_exp(ldx-ll),dx_over_kinetic_length=_exp(ldx-math.log(D)+lk)))
            if C and math.log(h)>lt: warnings.append(f'{r.reaction_id}: {direction} first step exceeds indicative kinetic-diffusion timescale; resolution not established')
            if ldx>ll: warnings.append(f'{r.reaction_id}: {direction} cell exceeds first-step diffusion length; resolution not established')
        flux=_signed_difference(*terms); current=None if flux is None else -r.electrons*F*A*flux
        if current is not None and not math.isfinite(current): current=None
        rows.append(dict(reaction_id=r.reaction_id,electrons=r.electrons,dimensionless_overpotential=eta,directions=directions,startup_flux_mol_m2_s=flux,startup_current_A=current))
    if len({s.phase for s in species.values()})!=1 or not any(value(s.initial_concentration,'mol/m3',Basis.ENVIRONMENT,nonnegative=True)>0 for s in species.values()): raise ValueError('invalid phase or inventory')
    key=physical_key(q); registry=json.loads(Path(__file__).with_name('startup_envelope.json').read_text()); matched=registry['physical_cases'].get(key); exact=registry['exact_requests'].get(_hash(json.loads(q.to_json()))) if startup_step is None else None
    status='NUMERICALLY_UNRESOLVED' if matched=='common_reactant_failed' else 'EXPLORATORY_ONLY'
    reasons=['No startup-resolved, source-bound acceptance envelope established for this request.']
    if matched == 'common_reactant_failed':
        reasons.insert(0, 'The common-reactant benchmark failed the 1% criteria at its original mesh and time resolutions.')
    if exact: reasons.append('Exact historical benchmark match: '+exact+'; not a startup qualification certificate.')
    elif matched: reasons.append('Physical benchmark match only; numerical configuration not certified.')
    else: reasons.append('Outside exact demonstrated benchmark records; no interpolation of qualification.')
    currents=[r['startup_current_A'] for r in rows]; total=None
    if all(x is not None for x in currents):
        try: total=math.fsum(currents)
        except OverflowError: pass
    if total is None: reasons.append('Startup current not representable in float64; inspect logarithmic coefficients.')
    return dict(diagnostic_version='startup.readiness.1',numerical_status=status,experimental_validity='NOT_VALIDATED',solver_execution='NOT_RUN',physical_applicability='NOT_ASSESSED',requested_step_s=dt,first_step_s=h,cell_size_m=dx,initial_output_current_A=0.,startup_current_A=total,reactions=rows,scale_observations=warnings,reasons=reasons,physical_key=key,benchmark_match=matched,exact_benchmark=exact,request_sha256=_hash(json.loads(q.to_json())))


def run_with_readiness(request, *, bounded=False, startup_step=None):
    """Explicit inspection path; no solver exception is swallowed or guard bypassed."""
    diagnostic=diagnose_startup(request,bounded=bounded,startup_step=startup_step)
    result=run_network(request,bounded=bounded,startup_step=startup_step)
    diagnostic['solver_execution']='COMPLETED'
    return {'diagnostics':diagnostic,'scenario':result}
