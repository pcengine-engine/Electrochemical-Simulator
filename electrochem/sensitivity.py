"""Offline synthetic sensitivity benchmark; never a general execution authorization."""
import hashlib, json, math
import numpy as np
from .general_cv import run_general_cv
from .domain.schemas import Evidence, Source, Uncertainty
from .orchestration.reference_cv_authorization import reference_request, authorize_reference_cv
from .orchestration.scientific_verification import audit
from .api.advanced_postprocess import analyze

POLICY='synthetic-cv.sensitivity.v1'
PARAMETERS=('area','rate_constant','oxidized_diffusivity')
STEP=.05

def sha(s): return hashlib.sha256(s.encode()).hexdigest()

def elasticity(low, high, xlow, xhigh):
    if not all(math.isfinite(x) for x in (low,high,xlow,xhigh)) or not 0<xlow<xhigh: raise ValueError('invalid difference')
    if low<=0 or high<=0: return None
    return math.log(high/low)/math.log(xhigh/xlow)

def _parameter(q,name):
    return {'area':q.area,'rate_constant':q.reaction.rate_constant,'oxidized_diffusivity':q.species[0].diffusivity}[name]

def _run(name=None, factor=1.):
    q=reference_request()
    if name is not None:
        p=_parameter(q,name); p.quantity.value*=factor
        p.evidence=Evidence.ASSUMED; p.uncertainty=Uncertainty()
        p.source=Source(source_id=POLICY,locator='synthetic perturbation of fixed reference',method='one factor at a time',version='1',conditions=p.source.conditions.copy())
        p.limitations=['hypothetical perturbation; not a qualified property estimate']
    o=run_general_cv(q); a=audit(q,o)
    if not a['passed']: raise ValueError('physics audit failed')
    t,e,i=(o[k] for k in ('time_s','potential_V','current_A')); cv=analyze(t,e,i)
    metrics=dict(cathodic_peak_magnitude_A=float(-min(i)),anodic_peak_A=float(max(i)),charge_recovery_ratio=cv['charge_recovery_ratio'])
    if any(v is None or not math.isfinite(v) for v in metrics.values()): raise ValueError('undefined metric')
    raw=json.dumps(o,default=lambda x:x.tolist(),sort_keys=True,allow_nan=False)
    return dict(configuration_json=q.to_json(),configuration_sha256=sha(q.to_json()),result_sha256=sha(raw),metrics=metrics,physics=a,time_s=t.tolist(),potential_V=e.tolist(),current_A=i.tolist())

def study(raw,*,expected_sha256,exploratory_consent=False,assumed_consent=False,sensitivity_consent=False):
    """Fixed seven-run offline benchmark. No arbitrary requests or API dispatch."""
    out=dict(policy=POLICY,status='BLOCKED',experimental_validity='NOT_VALIDATED',predictive_authorized=False,model_discrepancy='UNKNOWN',numerical_uncertainty='NOT_ESTABLISHED_FOR_PERTURBATIONS')
    if sensitivity_consent is not True: return out
    a=authorize_reference_cv(raw,expected_sha256=expected_sha256,exploratory_consent=exploratory_consent,assumed_consent=assumed_consent)
    if a.status!='EXPLORATORY_READY': return out
    base=_run(); rows=[]
    for name in PARAMETERS:
        x=_parameter(reference_request(),name).quantity.si_value
        lo,hi=_run(name,1-STEP),_run(name,1+STEP)
        rows.append(dict(parameter=name,nominal_si=x,relative_step=STEP,low=lo,high=hi,elasticities={k:elasticity(lo['metrics'][k],hi['metrics'][k],x*(1-STEP),x*(1+STEP)) for k in base['metrics']}))
    out.update(status='SYNTHETIC_SENSITIVITY_COMPLETE',baseline=base,studies=rows,uncertainty_status='NOT_PROPAGATED',limitations=['fixed numerical grid; perturbation convergence not established','local finite differences, not global ranking','no probability distribution or confidence interval','diffusivity perturbation is hypothetical, not a new Stokes-Einstein estimate'])
    return out
