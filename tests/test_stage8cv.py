import numpy as np
import pytest
from electrochem.uncertainty_qualification import sample,sobol,convergence

def test_sampling():
    c=np.eye(6); c[0,1]=c[1,0]=.7
    a=sample(2048,42,c); assert np.array_equal(a,sample(2048,42,c)); assert np.all((a>=.95)&(a<=1.05)); assert .6<np.corrcoef(a.T)[0,1]<.8

def test_invalid():
    c=np.eye(6); c[0,1]=c[1,0]=2
    with pytest.raises(ValueError): sample(128,42,c)

def test_sobol():
    a=sample(2048,42); b=sample(2048,43); f=lambda x:(x[:,0]+2*x[:,1])[:,None]; h=[]
    for j in range(6):
        x=a.copy(); x[:,j]=b[:,j]; h.append(f(x))
    s=sobol(f(a),f(b),h); np.testing.assert_allclose(np.array(s['first'])[:,0],[.2,.8,0,0,0,0],atol=.06); np.testing.assert_allclose(np.array(s['total'])[:,0],[.2,.8,0,0,0,0],atol=.06)

def test_prefix():
    y=np.tile([[.99],[1.01]],(64,1)); assert convergence(y,[1])['prefix_screen_pass']
    y[64:]*=2; assert not convergence(y,[1])['prefix_screen_pass']
