import pytest
from electrochem.frontend_client import Backend
from test_stage7e5 import live
import time

def test_client_live(live):
    token=live.headers['Authorization'].split(' ',1)[1]
    with Backend(token,live.base_url.port) as b:
        assert b.status()['predictive_authorized'] is False
        r=b.reference(); q=b.interpret(r['raw'],'json')
        assert q['configuration_sha256']==r['configuration_sha256']
        with pytest.raises(ValueError): b.submit(r['raw'],r['configuration_sha256'],True,False,True)
        j=b.submit(q['normalized_request_json'],q['configuration_sha256'],True,True,True); k=j['id']
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            j=b.job(k)
            if j['state'] not in ('queued','running'):break
            time.sleep(.2)
        assert j['state']=='succeeded',j
        assert any(x['id']==k for x in b.history())
        assert b.job(k,'result')['predictive_authorized'] is False
        assert b.job(k,'metrics/baseline')
        assert b.job(k,'comparison')
        assert b'time_s,potential_V,current_A' in b.job(k,'export/baseline/csv')

def test_local_transport():
    with pytest.raises(ValueError): Backend('short')
    with Backend('x'*32) as b:
        with pytest.raises(ValueError): b.job('../status')
        with pytest.raises(ValueError): b.job('a'*32,'unknown')
