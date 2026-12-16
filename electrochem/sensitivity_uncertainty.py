"""Offline synthetic local uncertainty propagation, not predictive authorization."""
import numpy as np
from .sensitivity import study as sensitivity_study, elasticity, _run, PARAMETERS, reference_request, authorize_reference_cv

def propagate(jac,cov):
    j=np.asarray(jac,float); c=np.asarray(cov,float)
    if j.ndim!=2 or c.shape!=(j.shape[1],j.shape[1]) or not np.isfinite(j).all() or not np.isfinite(c).all() or not np.allclose(c,c.T,rtol=0,atol=1e-14) or np.min(np.linalg.eigvalsh(c)) < -1e-14: raise ValueError('invalid covariance')
    return j@c@j.T

def study(raw,*,expected_sha256,exploratory_consent=False,assumed_consent=False,uncertainty_consent=False):
    out=dict(policy='synthetic-cv.uncertainty.v1',status='BLOCKED',experimental_validity='NOT_VALIDATED',predictive_authorized=False)
    if uncertainty_consent is not True or authorize_reference_cv(raw,expected_sha256=expected_sha256,exploratory_consent=exploratory_consent,assumed_consent=assumed_consent).status!='EXPLORATORY_READY': return out
    r=sensitivity_study(raw,expected_sha256=expected_sha256,exploratory_consent=True,assumed_consent=True,sensitivity_consent=True)
    if r['status']!='SYNTHETIC_SENSITIVITY_COMPLETE': return out
    keys=list(r['baseline']['metrics']); j=np.array([[s['elasticities'][k] for s in r['studies']] for k in keys]); rows=[]
    for name in PARAMETERS:
        lo,hi=_run(name,.975),_run(name,1.025)
        rows.append(dict(parameter=name,low=lo,high=hi,elasticities={k:elasticity(lo['metrics'][k],hi['metrics'][k],.975,1.025) for k in keys}))
    small=np.array([[s['elasticities'][k] for s in rows] for k in keys]); variance=.05**2/3; cov=np.eye(3)*variance; correlated=cov.copy(); correlated[1,2]=correlated[2,1]=.5*variance
    out.update(status='SYNTHETIC_LINEARIZED_UNCERTAINTY_COMPLETE',parameters=PARAMETERS,outputs=keys,elasticity_5pct=j.tolist(),elasticity_2_5pct=small.tolist(),step_difference=np.abs(j-small).tolist(),input_covariance=cov.tolist(),output_covariance=propagate(small,cov).tolist(),relative_std=np.sqrt(np.diag(propagate(small,cov))).tolist(),correlated_input_covariance=correlated.tolist(),correlated_relative_std=np.sqrt(np.diag(propagate(small,correlated))).tolist(),linearized_box_relative_halfwidth=(np.abs(small).sum(axis=1)*.05).tolist(),original_study=r,smaller_step_runs=rows,limitations=['hypothetical uniform relative input factors, not measured uncertainty','first order approximation only; box halfwidth is not a rigorous nonlinear bound','correlation 0.5 is assumed, not measured','numerical convergence, model discrepancy and experimental uncertainty unknown'])
    return out
