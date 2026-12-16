"""Bounded conditional uncertainty; no experimental authorization."""
from dataclasses import dataclass, asdict
import json, hashlib, math
from pathlib import Path
import numpy as np
from electrochem.domain.schemas import Quantity, Basis
from electrochem.provenance_registry_v2.gate import hash_record
VERSION='uncertainty.1'
AXES=('mesh','time','domain','startup_grid','solver_tolerance')
@dataclass(frozen=True)
class UncertainQuantity:
    name: str
    value: float
    unit: str
    basis: str
    source_type: str
    category: str
    evidence_ids: tuple[str,...]
    conditions: str
    form: str='unknown'
    bounds: tuple[float,float]|None=None
    standard: float|None=None
    distribution: str|None=None
    distribution_parameters: tuple[float,float]|None=None

@dataclass(frozen=True)
class NumericalEvidence:
    configuration_sha256: str
    route: str
    axis: str
    outcome: str
    metrics: dict
    thresholds: dict
    evidence_id: str
    execution_mode: str='default'

def registry_ids():
    p=Path(__file__).parents[1]/'provenance_registry_v2'/'registry_snapshot.json'
    return {d['id'] for d in json.loads(p.read_text())['registry']['datasets']}

def validate(q, unit, basis, ids):
    if q.unit!=unit or q.basis!=basis: raise ValueError('unit/basis mismatch; canonical units required')
    Quantity(value=q.value,units=q.unit,basis=Basis(q.basis))
    if not q.name or not q.conditions or q.source_type not in ('measured','literature-derived','calculated','estimated','assumed','unresolved') or q.category not in ('epistemic','measurement','numerical','model-form'): raise ValueError('invalid metadata')
    if not q.evidence_ids or not set(q.evidence_ids)<=ids: raise ValueError('unresolved provenance link')
    if q.form not in ('unknown','bounds','standard','distribution'): raise ValueError('invalid form')
    if (q.bounds is not None)!=(q.form=='bounds') or (q.standard is not None)!=(q.form=='standard') or (q.distribution is not None)!=(q.form=='distribution') or (q.distribution_parameters is not None)!=(q.form=='distribution'): raise ValueError('inconsistent uncertainty form')
    if q.form=='bounds':
        a,b=q.bounds
        if not all(map(math.isfinite,(a,b))) or not a<=q.value<=b or a>=b: raise ValueError('invalid bounds')
    if q.form=='standard' and (not math.isfinite(q.standard) or q.standard<=0): raise ValueError('invalid standard uncertainty')
    if q.form=='distribution':
        a,b=q.distribution_parameters
        if not all(map(math.isfinite,(a,b))) or q.distribution not in ('uniform','normal') or (q.distribution=='uniform' and not a<b) or (q.distribution=='normal' and b<=0): raise ValueError('invalid distribution')
        mean=(a+b)/2 if q.distribution=='uniform' else a
        if not math.isclose(mean,q.value,rel_tol=1e-12,abs_tol=0): raise ValueError('nominal must match supplied distribution mean')

def propagate_affine(quantities, coefficients, *, units, bases, output_unit, method, intercept=0., covariance=None, correlation=None, dependence_evidence=(), samples=None, seed=None):
    """Exact affine box extrema, covariance, or explicit joint sampling. Coefficients supplied by caller in output/input units."""
    qs=tuple(quantities); ids=registry_ids(); result=dict(version=VERSION,method=method,output_unit=output_unit,inputs=[asdict(q) for q in qs],status='NOT_QUANTIFIED',limitations=['Conditional on affine model and fixed omitted inputs; no confidence level or experimental accuracy implied.'])
    try:
        n=len(qs); w=np.asarray(coefficients,float)
        if not 1<=n<=16 or w.shape!=(n,) or not np.isfinite(w).all() or not math.isfinite(intercept) or len(units)!=n or len(bases)!=n or len({q.name for q in qs})!=n: raise ValueError('invalid affine specification')
        for q,u,b in zip(qs,units,bases): validate(q,u,b,ids)
        if any(q.source_type=='unresolved' or q.category!='epistemic' for q in qs): raise ValueError('unsupported or unresolved uncertainty category')
        if len({q.category for q in qs})!=1: raise ValueError('mixed uncertainty categories unsupported')
        x=np.array([q.value for q in qs]); result.update(nominal=float(intercept+w@x),coefficients=w.tolist(),intercept=intercept,category=qs[0].category)
        expected={'interval':'bounds','covariance':'standard','sampling':'distribution'}[method]
        if any(q.form!=expected for q in qs): raise ValueError('missing or incompatible uncertainty form')
        if method=='interval':
            if covariance is not None or correlation is not None or samples is not None or seed is not None: raise ValueError('incompatible method inputs')
            b=np.array([q.bounds for q in qs]); terms=w[:,None]*b
            result.update(interval=[float(intercept+terms.min(axis=1).sum()),float(intercept+terms.max(axis=1).sum())],assumptions='Cartesian box; each named input appears once; no probability assigned')
        else:
            if not dependence_evidence or not set(dependence_evidence)<=ids: raise ValueError('explicit dependence evidence required')
            def matrix(a):
                m=np.asarray(a,float)
                if m.shape!=(n,n) or not np.isfinite(m).all() or not np.allclose(m,m.T,rtol=1e-12,atol=0): raise ValueError('invalid matrix')
                return m
            def corrcheck(m):
                if not np.allclose(np.diag(m),1,rtol=1e-12,atol=0) or np.max(abs(m))>1 or np.linalg.eigvalsh(m).min() < -1e-12: raise ValueError('invalid correlation')
            if method=='covariance':
                if correlation is not None or samples is not None or seed is not None: raise ValueError('incompatible method inputs')
                m=matrix(covariance); s=np.array([q.standard for q in qs]); c=m/np.outer(s,s); corrcheck(c)
                result.update(standard_uncertainty=float(np.sqrt(max(0,w@m@w))),covariance=m.tolist(),assumptions='Explicit covariance in canonical input units; affine propagation')
            else:
                if covariance is not None or type(samples)!=int or not 2<=samples<=10000 or type(seed)!=int or not 0<=seed<2**64: raise ValueError('invalid sampling controls')
                c=matrix(correlation); corrcheck(c); rng=np.random.default_rng(seed); families={q.distribution for q in qs}; pars=np.array([q.distribution_parameters for q in qs])
                if families=={'normal'}: draws=rng.multivariate_normal(pars[:,0],c*np.outer(pars[:,1],pars[:,1]),size=samples,check_valid='raise')
                elif families=={'uniform'} and np.array_equal(c,np.eye(n)): draws=rng.uniform(pars[:,0],pars[:,1],size=(samples,n))
                else: raise ValueError('only joint normal or explicitly independent uniform supported')
                y=intercept+draws@w; result.update(sample_mean=float(y.mean()),sample_standard_deviation=float(y.std(ddof=1)),sample_extrema=[float(y.min()),float(y.max())],samples=samples,seed=seed,correlation=c.tolist(),assumptions='Sample extrema are not bounds or confidence intervals')
            result['dependence_evidence']=list(dependence_evidence)
        json.dumps(result,allow_nan=False); result['status']='QUANTIFIED_CONDITIONAL'
    except (ValueError,TypeError,KeyError,OverflowError,np.linalg.LinAlgError) as e:
        result={k:v for k,v in result.items() if k in ('version','method','output_unit','inputs','status','limitations')}; result['reason']=str(e)
    return result

def readiness(configuration_sha256,route,*,numerical=(),execution_mode='default',input_result=None,solver_execution='NOT_RUN',model_limitations=()):
    # Evidence is caller-attached, not a certificate. No positive screening inferred from it.
    matches=[asdict(e) for e in numerical if e.configuration_sha256==configuration_sha256 and e.route==route and e.execution_mode==execution_mode and e.axis in AXES and e.evidence_id in registry_ids() and e.outcome in ('FAILED','PASSED')]
    failed=any(e['outcome']=='FAILED' for e in matches)
    coverage={a:[e for e in matches if e['axis']==a] for a in AXES}
    return dict(version=VERSION,configuration_sha256=configuration_sha256,route=route,execution_mode=execution_mode,solver_execution=solver_execution,numerical_screening='FAILED' if failed else 'NOT_ESTABLISHED',numerical_sensitivity={a: v or 'NOT_ESTABLISHED' for a,v in coverage.items()},numerical_sensitivity_coverage='PARTIAL' if matches else 'NOT_ESTABLISHED',input_uncertainty_coverage='PARTIALLY_QUANTIFIED' if input_result and input_result.get('status')=='QUANTIFIED_CONDITIONAL' else 'NOT_QUANTIFIED',measurement_uncertainty='NOT_QUANTIFIED',model_form_applicability='NOT_ASSESSED',model_limitations=list(model_limitations),experimental_validity='NOT_VALIDATED',overall_readiness='NUMERICALLY_UNRESOLVED' if failed else 'EXPLORATORY_ONLY',limitations=['Attached numerical observations are not error bounds or GCI; no positive screening inferred.'])

def assess_area(request, area, *, method, numerical=(), **kwargs):
    from electrochem.general_cv import CVRequest, run_general_cv, value, VERSION as ROUTE
    if type(request) is not CVRequest or request.model_version!=ROUTE: raise ValueError('unsupported solver route')
    q=CVRequest.from_json(request.to_json()); key=hash_record(q.to_dict()); A=value(q.area,'m2',positive=True)
    if area.name!='area' or area.value!=A or area.unit!='m2' or area.basis!=Basis.NONE.value: raise ValueError('area record does not match request')
    if area.category!='epistemic': raise ValueError('area adapter supports epistemic input uncertainty only')
    # Normal distributions have unbounded negative support; no clipping or silent truncation.
    
    options=dict(units=['m2'],bases=[Basis.NONE.value],output_unit='A',method=method,**kwargs)
    pre=propagate_affine([area],[1.],**dict(options,output_unit='m2'))
    if pre['status']=='QUANTIFIED_CONDITIONAL' and (area.form=='bounds' and area.bounds[0]<=0 or area.form=='distribution' and (area.distribution!='uniform' or area.distribution_parameters[0]<=0)):
        pre={'status':'NOT_QUANTIFIED','reason':'area support must be strictly positive','inputs':[asdict(area)]}
    if pre['status']!='QUANTIFIED_CONDITIONAL': return dict(outputs={},input_assessment=pre,readiness=readiness(key,ROUTE,numerical=numerical,input_result=pre))
    try: o=run_general_cv(q)
    except (ValueError, ArithmeticError, RuntimeError) as e:
        return dict(outputs={},input_assessment=pre,execution_error=str(e),readiness=readiness(key,ROUTE,numerical=numerical,solver_execution='FAILED'))
    I=o['current_A']; outputs={name:propagate_affine([area],[float(v/A)],**options) for name,v in [('minimum_sampled_current_A',I.min()),('maximum_sampled_current_A',I.max())]}
    return dict(outputs=outputs,configuration=q.to_dict(),input_assessment=pre,readiness=readiness(key,ROUTE,numerical=numerical,input_result=pre,solver_execution='COMPLETED',model_limitations=['Homogeneous planar formal single pair; area only; all other parameters fixed, uncertainty unquantified.']))

def assess_existing_readiness(request, *, bounded=False, startup_step=None, numerical=(), input_result=None):
    """Read-only integration of preserved network screening; never runs a solver."""
    from electrochem.extensions.network_cv import NetworkRequest
    from electrochem.extensions.activity_network import ActivityNetworkRequest
    if type(request) is NetworkRequest:
        from electrochem.extensions.resolvability import assess
        old=assess(request,bounded=bounded,startup_step=startup_step)
    elif type(request) is ActivityNetworkRequest:
        from electrochem.extensions.activity_screening import assess
        old=assess(request,startup_step=startup_step)
    else: raise ValueError('unsupported readiness route')
    mode=json.dumps({'bounded':bounded,'startup_step':startup_step},sort_keys=True)
    d=readiness(hash_record(request.to_dict()),request.model_version,numerical=numerical,execution_mode=mode,input_result=input_result)
    d['preserved_readiness']=old
    if old['overall_readiness']=='NUMERICALLY_UNRESOLVED' or old['numerical_screening']=='FAILED':
        d['overall_readiness']='NUMERICALLY_UNRESOLVED'; d['numerical_screening']='FAILED'
    elif d['numerical_screening']!='FAILED': d['numerical_screening']=old['numerical_screening']
    return d
