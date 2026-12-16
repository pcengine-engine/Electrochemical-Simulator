"""Opt-in bounded single-pair perturbations; no qualification promotion."""
from dataclasses import dataclass, asdict
import math
import numpy as np
from .assessment import UncertainQuantity, validate, registry_ids, readiness
from electrochem.general_cv import CVRequest, run_general_cv, value
from electrochem.activity_cv import ActivityCVRequest, run_activity_cv
from electrochem.provenance_registry_v2.gate import hash_record
from electrochem.domain.schemas import Quantity, Basis, Uncertainty
VERSION='uncertainty.nonlinear.1'
@dataclass(frozen=True)
class Perturbation:
    quantity: UncertainQuantity
    configuration_sha256: str
    parameter_sha256: str
    step: float

def parameters(q):
    if type(q) is CVRequest and q.model_version=='cv.single_pair.1': activity=False
    elif type(q) is ActivityCVRequest and q.model_version=='cv.single_pair.activity.1': activity=True
    else: raise ValueError('unsupported solver route')
    d={f'diffusivity:{s.species_id}':(s.diffusivity,'m2/s',True) for s in q.species}
    d.update(rate_constant=(q.reaction.rate_constant,'m/s',True),potential=(q.reaction.potential,'V',False))
    if activity: d.update({f'activity:{s.species_id}':(q.activity_coefficients[s.species_id],'1',True) for s in q.species})
    return d

def stable(a,b,tol):
    # Componentwise comparison; zero derivatives must agree exactly up to roundoff floor.
    a,b=np.asarray(a),np.asarray(b)
    return bool(np.all(abs(a-b)<=tol*np.maximum(abs(a),abs(b))+1e-14))

def outputs(o):
    t,E,I,r=(o[k] for k in ('time_s','potential_V','current_A','reaction_flux_mol_m2_s'))
    a,b=int(I.argmin()),int(I.argmax()); both=I[a]<0<I[b]
    return {'current_waveform':I,'reaction_flux_waveform':r,'cathodic_peak_current':np.array(I[a]) if I[a]<0 else None,'anodic_peak_current':np.array(I[b]) if I[b]>0 else None,'cathodic_peak_potential':np.array(E[a]) if I[a]<0 else None,'anodic_peak_potential':np.array(E[b]) if I[b]>0 else None,'peak_separation':np.array(abs(E[b]-E[a])) if both else None,'integrated_charge':np.array(np.dot(I[1:],np.diff(t)))}
UNITS={'current_waveform':'A','reaction_flux_waveform':'mol/m2/s','cathodic_peak_current':'A','anodic_peak_current':'A','cathodic_peak_potential':'V','anodic_peak_potential':'V','peak_separation':'V','integrated_charge':'C'}

def assess(request, perturbations, *, method='sensitivity', covariance=None, correlation=None, dependence_evidence=(), samples=None, seed=None, max_runs=40, stability_rtol=.1, numerical=()):
    """Finite differences and conditional propagation. All runs logged, no silent resampling."""
    parameters(request); q=type(request).from_json(request.to_json()); key=hash_record(q.to_dict()); ps=tuple(perturbations); ids=registry_ids(); mapping=parameters(q)
    result=dict(version=VERSION,configuration=q.to_dict(),configuration_sha256=key,method=method,inputs=[asdict(p) for p in ps],runs=[],outputs={},status='NOT_QUANTIFIED',budget=max_runs,stability_rtol=stability_rtol,dependence_evidence=list(dependence_evidence),limitations=['Fixed omitted inputs; synthetic or declared uncertainty only; no numerical error bound.','Sampled extrema are not bounds. Peak potentials are discrete sampled extrema; local derivatives may be discontinuous.'])
    def finish(reason=None):
        if reason: result['reason']=reason
        completed=any(r['status']=='COMPLETED' for r in result['runs']); failed=any(r['status']=='FAILED' for r in result['runs'])
        result['readiness']=readiness(key,q.model_version,numerical=numerical,solver_execution='PARTIAL' if completed and (failed or any(r['status']=='BUDGET_BLOCKED' for r in result['runs'])) else 'COMPLETED' if completed else 'FAILED' if failed else 'NOT_RUN',input_result={'status':'QUANTIFIED_CONDITIONAL'} if result['status']=='PARTIALLY_QUANTIFIED' else None,model_limitations=result['limitations'])
        result['readiness']['parameter_sensitivity_status']=result.get('sensitivity_status','NOT_ESTABLISHED'); return result
    try:
        if method not in ('sensitivity','covariance','sampling','bounds') or not 1<=len(ps)<=6 or len({p.quantity.name for p in ps})!=len(ps) or type(max_runs)!=int or not 1<=max_runs<=128 or not math.isfinite(stability_rtol) or not 0<stability_rtol<=1: raise ValueError('invalid assessment controls')
        names=[]; x=[]; positive=[]; units=[]
        for p in ps:
            u=p.quantity; rec,unit,pos=mapping[u.name]; nominal=value(rec,unit,positive=pos)
            validate(u,unit,Basis.NONE.value,ids)
            if u.category!='epistemic' or u.source_type=='unresolved' or u.value!=nominal or p.configuration_sha256!=key or p.parameter_sha256!=hash_record(rec.to_dict()): raise ValueError('parameter/configuration/provenance mismatch')
            if not math.isfinite(p.step) or not math.isfinite(nominal+p.step) or p.step<=0 or nominal+p.step==nominal or nominal+p.step/2==nominal: raise ValueError('invalid perturbation step')
            if pos and u.form=='bounds' and u.bounds[0]<=0: raise ValueError('nonphysical bounds')
            names.append(u.name); x.append(nominal); positive.append(pos); units.append(unit)
        x=np.array(x); n=len(x); positive=np.array(positive); draws=None; C=None
        if method in ('covariance','sampling'):
            if not dependence_evidence or not set(dependence_evidence)<=ids: raise ValueError('explicit dependence evidence required')
            if method=='covariance':
                if any(p.quantity.form!='standard' for p in ps) or correlation is not None or samples is not None or seed is not None: raise ValueError('explicit standard uncertainties and covariance required')
                C=np.asarray(covariance,float)
                if C.shape!=(n,n): raise ValueError('invalid covariance shape')
                s=np.array([p.quantity.standard for p in ps]); corr=C/np.outer(s,s)
            else:
                if covariance is not None or any(p.quantity.form!='distribution' for p in ps) or type(samples)!=int or not 2<=samples<=100 or type(seed)!=int or not 0<=seed<2**64: raise ValueError('explicit sampling controls required')
                corr=np.asarray(correlation,float)
            if corr.shape!=(n,n) or not np.isfinite(corr).all() or not np.allclose(corr,corr.T,rtol=1e-12,atol=0) or not np.allclose(np.diag(corr),1,rtol=1e-12,atol=0) or np.max(abs(corr))>1 or np.linalg.eigvalsh(corr).min()<-1e-12: raise ValueError('invalid dependence matrix')
            if method=='sampling':
                rng=np.random.default_rng(seed); pars=np.array([p.quantity.distribution_parameters for p in ps]); families={p.quantity.distribution for p in ps}
                if families=={'normal'}: draws=rng.multivariate_normal(pars[:,0],corr*np.outer(pars[:,1],pars[:,1]),size=samples,check_valid='raise')
                elif families=={'uniform'} and np.array_equal(corr,np.eye(n)): draws=rng.uniform(pars[:,0],pars[:,1],size=(samples,n))
                else: raise ValueError('unsupported joint distribution')
            result.update(covariance=None if C is None else C.tolist(),correlation=corr.tolist(),samples=samples,seed=seed)
        elif any(v is not None for v in (covariance,correlation,samples,seed)): raise ValueError('incompatible propagation controls')
        if method=='bounds':
            if any(p.quantity.form!='bounds' for p in ps): raise ValueError('explicit bounds required')
            # One-at-a-time endpoints only, not joint extrema.
            draws=[]
            for j,p in enumerate(ps):
                for v in p.quantity.bounds:
                    z=x.copy(); z[j]=v; draws.append(z)
        steps=2*q.cycles*max(2,math.ceil(abs(value(q.start,'V')-value(q.vertex,'V'))/value(q.scan_rate,'V/s',positive=True)/value(q.time_step,'s',positive=True)))
        if (steps+1)*q.grid_points*max_runs>20_000_000 or steps>10000: raise ValueError('assessment work budget exceeded')
    except (ValueError,TypeError,KeyError,ArithmeticError,np.linalg.LinAlgError) as e: return finish(str(e))
    def run(z,label):
        row={'label':label,'values':z.tolist()}; result['runs'].append(row)
        if not np.isfinite(z).all(): row.update(status='REJECTED',reason='nonfinite sample'); return None
        if np.any(z[positive]<=0): row.update(status='REJECTED',reason='nonpositive physical sample',parameters=[name for name,v,pos in zip(names,z,positive) if pos and v<=0]); return None
        if sum(r['status'] in ('COMPLETED','FAILED') for r in result['runs'][:-1])>=max_runs: row.update(status='BUDGET_BLOCKED'); return None
        try:
            r=type(q).from_json(q.to_json()); m=parameters(r)
            for name,v,old,unit in zip(names,z,x,units):
                if v!=old:
                    rec=m[name][0]; rec.quantity=Quantity(value=float(v),units=unit,basis=Basis.NONE); rec.uncertainty=Uncertainty(); rec.assumptions=list(rec.assumptions)+['Stage 6C-V hypothetical perturbation; not a measured parameter']
            row.update(configuration=r.to_dict(),configuration_sha256=hash_record(r.to_dict()))
            o=(run_activity_cv if type(r) is ActivityCVRequest else run_general_cv)(r); out=outputs(o)
            if any(v is not None and not np.isfinite(v).all() for v in out.values()): raise ValueError('nonfinite output')
            row.update(status='COMPLETED',outputs={k:None if v is None else v.tolist() for k,v in out.items()}); return o,out
        except (ValueError,ArithmeticError,RuntimeError,np.linalg.LinAlgError) as e: row.update(status='FAILED',reason=str(e)); return None
    base=run(x,'nominal')
    if base is None: return finish('nominal execution unavailable')
    o,y=base; result.update(time_s=o['time_s'].tolist(),potential_V=o['potential_V'].tolist()); jac={k:[] for k in y}; good={k:True for k in y}; result['differences']=[]
    for j,p in enumerate(ps):
        ds=[]
        for h in (p.step,p.step/2):
            plus=x.copy(); minus=x.copy(); plus[j]+=h; minus[j]-=h
            one=positive[j] and minus[j]<=0
            a=run(plus,f'{names[j]}:+{h}'); b=base if one else run(minus,f'{names[j]}:-{h}')
            den=plus[j]-(x[j] if one else minus[j]); d={k:None if a is None or b is None or a[1][k] is None or b[1][k] is None else (a[1][k]-b[1][k])/den for k in y}; ds.append(d)
            result['differences'].append(dict(parameter=names[j],step=h,method='forward' if one else 'central',derivatives={k:None if v is None else v.tolist() for k,v in d.items()}))
        for k in y:
            a,b=ds[0][k],ds[1][k]; ok=a is not None and b is not None and stable(a,b,stability_rtol); good[k]&=ok; jac[k].append(b)
    result['sensitivity_status']='STABLE' if all(good.values()) else 'PARTIAL_OR_UNSTABLE'
    sampled=[]
    if draws is not None:
        for i,z in enumerate(draws):
            r=run(np.asarray(z),f'sample:{i}');
            if r is not None: sampled.append(r[1])
        result['sample_accounting']={s:sum(r['label'].startswith('sample:') and r['status']==s for r in result['runs']) for s in ('COMPLETED','REJECTED','FAILED','BUDGET_BLOCKED')}
    for k,v in y.items():
        entry=dict(unit=UNITS[k],nominal=None if v is None else v.tolist(),derivative_units={name:f'({UNITS[k]})/({u})' for name,u in zip(names,units)},stable=good[k],status='NOT_QUANTIFIED',method=method)
        if all(a is not None for a in jac[k]): entry['jacobian']=np.stack(jac[k],axis=-1).tolist()
        if method=='covariance' and good[k]:
            J=np.stack(jac[k],axis=-1); entry.update(standard_uncertainty=np.sqrt(np.maximum(0,np.einsum('...i,ij,...j->...',J,C,J))).tolist(),status='PARTIALLY_QUANTIFIED',limitations='First-order local approximation; omitted inputs fixed')
        if draws is not None and sampled and all(a[k] is not None for a in sampled):
            arr=np.stack([a[k] for a in sampled]); entry.update(observed_extrema=[arr.min(axis=0).tolist(),arr.max(axis=0).tolist()],limitations='Observed evaluated points only; not bounds')
            if method=='sampling' and len(sampled)==len(draws): entry.update(sample_mean=arr.mean(axis=0).tolist(),sample_standard_deviation=arr.std(axis=0,ddof=1).tolist(),status='PARTIALLY_QUANTIFIED')
        result['outputs'][k]=entry
    if any(e['status']=='PARTIALLY_QUANTIFIED' for e in result['outputs'].values()): result['status']='PARTIALLY_QUANTIFIED'
    return finish()
