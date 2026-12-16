"""Bounded statistical qualification utilities; no predictive authorization."""
import numpy as np
from scipy.special import ndtr
from .nonlinear_uncertainty import summarize, FLAGS

def sample(n, seed, correlation=None):
    if type(n) is not int or not 2<=n<=2048: raise ValueError('sample budget')
    rng=np.random.default_rng(seed)
    if correlation is None: return rng.uniform(.95,1.05,(n,6))
    c=np.asarray(correlation,float)
    if c.shape!=(6,6) or not np.isfinite(c).all() or not np.allclose(c,c.T,atol=1e-12,rtol=0) or not np.allclose(c.diagonal(),1,atol=1e-12,rtol=0): raise ValueError('invalid latent correlation')
    v,u=np.linalg.eigh(c)
    if min(v)<-1e-12: raise ValueError('non PSD correlation')
    return .95+.1*ndtr(rng.standard_normal((n,6))@(u*np.sqrt(np.maximum(v,0))).T)

def sobol(a,b,hybrids):
    """Independent-input pick-freeze; hybrids are A with column j from B."""
    a,b,h=map(lambda x:np.asarray(x,float),(a,b,hybrids))
    if a.ndim!=2 or a.shape!=b.shape or len(a)<2 or h.shape!=(6,*a.shape) or not all(np.isfinite(x).all() for x in (a,b,h)): raise ValueError('invalid design')
    v=np.var(np.concatenate((a,b)),axis=0,ddof=1)
    if np.any(v<=0): raise ValueError('zero output variance')
    return dict(first=(1-np.mean((b-h)**2,axis=1)/(2*v)).tolist(),total=(np.mean((a-h)**2,axis=1)/(2*v)).tolist())

def convergence(y, nominal):
    y=np.asarray(y,float); nominal=np.asarray(nominal,float)
    if y.ndim!=2 or len(y)<128 or len(y)%2 or nominal.shape!=(y.shape[1],) or not np.isfinite(nominal).all() or np.any(nominal<=0): raise ValueError('invalid convergence evidence')
    a,b=summarize(y[:len(y)//2]),summarize(y)
    mean=np.abs(np.array(a['mean'])-b['mean'])/nominal
    std=np.abs(np.array(a['std'])-b['std'])/np.maximum(np.array(b['std']),1e-300)
    quant=np.max(np.abs(np.array(a['quantiles'])-b['quantiles'])/nominal,axis=0)
    return dict(mean_difference=mean.tolist(),std_relative_difference=std.tolist(),quantile_difference=quant.tolist(),prefix_screen_pass=bool(np.all(mean<=.005) and np.all(std<=.1) and np.all(quant<=.01)),**FLAGS,limitations='Prefix stability screen only; not proof of sampling convergence or tail accuracy.')
