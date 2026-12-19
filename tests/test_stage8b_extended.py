import json
from fastapi.testclient import TestClient
from test_stage8a import record
from test_stage7e2_persistence import payload,wait
from electrochem.interpretation_extended import interpret
from electrochem.api.interpretation_app import create_app


def test_extended_claims(record):
    _,e,d=record
    r=interpret(e.result_json,result_sha256=e.result_sha256,configuration_sha256=e.configuration_sha256)
    for c in r['claims']:
        v=d
        for p in c['evidence_path'].split('/')[1:]: v=v[int(p)] if isinstance(v,list) else v[p]
        assert v==c['value']
    assert len({c['id'] for c in r['claims']})==len(r['claims'])
    assert r['hypotheses'][0]['status']=='UNRESOLVED'
    assert r['hypotheses'][1]['status']=='OUT_OF_SCOPE'
    assert r['confidence']['probability'] is None
    assert not r['predictive_authorized']
    json.dumps(r,allow_nan=False)


def test_api(tmp_path):
    with TestClient(create_app(tmp_path/'jobs.db','x'*32)) as c:
        assert c.get('/v1/jobs/no/interpretation/baseline').status_code==401
        c.headers['Authorization']='Bearer '+'x'*32
        k=c.post('/v1/jobs',json=payload(c)).json()['id']; assert wait(c,k)['state']=='succeeded'
        for role in ('baseline','optimized'):
            url=f'/v1/jobs/{k}/interpretation/{role}'
            r=c.get(url); assert r.status_code==200,r.text
            d=r.json(); assert d['stage8a_qualification']=='OPEN' and not d['predictive_authorized']
            assert c.get(url).json()==d
        assert c.get(f'/v1/jobs/{k}/interpretation/invalid').status_code==404
        with c.app.state.store.lock:
            c.app.state.store.db.execute('UPDATE jobs SET result_hash=? WHERE id=?',('0'*64,k)); c.app.state.store.db.commit()
        assert c.get(f'/v1/jobs/{k}/interpretation/baseline').status_code==503
