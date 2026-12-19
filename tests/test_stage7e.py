import pytest
from fastapi.testclient import TestClient
from electrochem.api import service as s
c=TestClient(s.app)
def payload():
    r=c.get('/v1/reference').json()
    return dict(raw=r['raw'],expected_sha256=r['configuration_sha256'],exploratory_consent=True,assumed_consent=True,qualification_consent=True)
def test_status(): assert c.get('/v1/status').json()['predictive_authorized'] is False
def test_interpret():
    p=payload(); r=c.post('/v1/interpret',json=dict(raw=p['raw'],format='json')); assert r.status_code==200 and r.json()['configuration_sha256']==p['expected_sha256']
@pytest.mark.parametrize('key',['exploratory_consent','assumed_consent','qualification_consent'])
def test_consent(key):
    p=payload();p[key]=False;assert c.post('/v1/qualify',json=p).status_code==422
@pytest.mark.parametrize('change',[{'expected_sha256':'0'*64},{'raw':'{}'}])
def test_block(change):
    p=payload();p.update(change);assert c.post('/v1/qualify',json=p).status_code==422
@pytest.mark.parametrize('raw',['{"raw":"x","raw":"y","format":"text"}','{"raw":NaN,"format":"text"}','{}'])
def test_envelope(raw): assert c.post('/v1/interpret',content=raw,headers={'content-type':'application/json'}).status_code==400
def test_size(): assert c.post('/v1/interpret',content='x'*(s.MAX_BODY+1),headers={'content-type':'application/json'}).status_code==413
def test_busy():
    p=payload();s.slot.acquire()
    try: assert c.post('/v1/qualify',json=p).status_code==429
    finally:s.slot.release()
def test_failure(monkeypatch):
    monkeypatch.setattr(s,'qualify',lambda **p:dict(status='INTEGRATION_FAILED',reason='private'));r=c.post('/v1/qualify',json=payload());assert r.status_code==503 and 'private' not in r.text
def test_actual():
    r=c.post('/v1/qualify',json=payload());assert r.status_code==200,r.text;out=r.json();assert out['baseline_parity'] and out['predictive_authorized'] is False and out['experimental_validity']=='NOT_VALIDATED'
