import numpy as np
import pytest
from electrochem.uncertainty_campaigns import batch,design,reference_request,sha

def test_design():
 d=design('sobol',2); assert len(d)==16
 for j in range(6):
  a=np.array(d[0][0]); b=np.array(d[2][0]); a[j]=b[j]; assert np.array_equal(a,d[4+2*j][0])
 assert len(design('convergence'))==7
 with pytest.raises(ValueError): design('sobol',2,correlation=np.eye(6))

def test_correlated_resume(tmp_path):
 q=reference_request().to_json(); p=tmp_path/'db'; kw=dict(kind='correlated',n=2,correlation=np.eye(6),consent=True,limit=1)
 assert batch(p,q,sha(q),**kw)['completed']==1
 assert batch(p,q,sha(q),**kw)['completed']==2
 assert batch(p,q,sha(q),**kw)['new_runs']==0
