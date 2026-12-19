import numpy as np
from electrochem.uncertainty_closure import paired_intervals,sample_intervals

def test_additive():
    r=np.random.default_rng(9); a,b=r.normal(size=(2,4000,6)); f=lambda x:(x[:,0]+2*x[:,1])[:,None]; h=[]
    for j in range(6):
        c=a.copy();c[:,j]=b[:,j];h.append(f(c))
    o=paired_intervals(f(a),f(b),h,reps=100)
    assert np.allclose(np.array(o['centered_covariance'])[:2,0],[.2,.8],atol=.05)
    assert np.allclose(np.array(o['original']['total'])[:2,0],[.2,.8],atol=.05)

def test_interval():
    o=sample_intervals(np.arange(100.)[:,None],reps=100)
    assert o['mean_ci'][0][0]<49.5<o['mean_ci'][1][0]
    assert o['guaranteed_bounds'] is None

def test_authenticated_evidence(tmp_path):
    import hashlib
    from fastapi.testclient import TestClient
    from electrochem.api.uncertainty_evidence_app import create_app
    p=tmp_path/'evidence.json';p.write_text('{}'); token='a'*64
    with TestClient(create_app(tmp_path/'jobs.db',token,p,hashlib.sha256(p.read_bytes()).hexdigest())) as c:
        url='/v1/uncertainty/qualification'; headers={'Authorization':'Bearer '+token}
        assert c.get(url).status_code==401
        assert c.get(url,headers=headers).json()['predictive_authorized'] is False
        p.write_text('{"changed":true}'); assert c.get(url,headers=headers).status_code==503
