"""Offline evidence qualification; no solver dispatch or predictive authorization."""
import numpy as np
from .uncertainty_qualification import sobol

def paired_intervals(a,b,h,seed=9271,reps=2000):
    a,b,h=map(np.asarray,(a,b,h)); original=sobol(a,b,h)
    rng=np.random.default_rng(seed); draws=[]
    for _ in range(reps):
        i=rng.integers(len(a),size=len(a)); draws.append(list(sobol(a[i],b[i],h[:,i]).values()))
    # Centered covariance estimator, independently derived from shared coordinates.
    v=np.var(np.concatenate([a,b]),axis=0,ddof=1)
    alt=np.mean((b-b.mean(0))*(h-h.mean(1,keepdims=True)),axis=1)/v
    return dict(original=original,centered_covariance=alt.tolist(),paired_bootstrap_95=np.quantile(draws,[.025,.975],axis=0).tolist(),reps=reps,seed=seed)

def sample_intervals(y,seed=9272,reps=2000):
    y=np.asarray(y,float)
    if y.ndim!=2 or len(y)<2 or not np.isfinite(y).all(): raise ValueError('invalid sample')
    rng=np.random.default_rng(seed); z=y[rng.integers(len(y),size=(reps,len(y)))]; q=np.quantile(z,[.05,.5,.95],axis=1)
    return dict(mean_ci=np.quantile(z.mean(1),[.025,.975],axis=0).tolist(),std_ci=np.quantile(z.std(1,ddof=1),[.025,.975],axis=0).tolist(),quantile_ci=np.quantile(q,[.025,.975],axis=1).tolist(),sampled_extrema=[y.min(0).tolist(),y.max(0).tolist()],guaranteed_bounds=None,interval_status='SAMPLED_NOT_GUARANTEED',reps=reps,seed=seed)
