import pytest,time
from electrochem.workbench_monitor import progress,view,MILESTONES
from electrochem.frontend_client import Backend
from test_stage7e5 import live

def test_progress():
    j=dict(state='running',milestones=list(MILESTONES[:2]),created_at=10,finished_at=None,predictive_authorized=False,experimental_validity='NOT_VALIDATED')
    assert progress(j,15)['elapsed_s']==5
    for change in [dict(milestones=[MILESTONES[1]]),dict(state='succeeded'),dict(predictive_authorized=True)]:
        with pytest.raises(ValueError):progress(dict(j,**change),15)

def test_live_views(live):
    with Backend(live.headers['Authorization'].split(' ',1)[1],live.base_url.port) as api:
        r=api.reference(); k=api.submit(r['raw'],r['configuration_sha256'],True,True,True)['id']
        deadline=time.monotonic()+120
        while time.monotonic()<deadline:
            j=api.job(k); p=progress(j)
            if not p['active']:break
            time.sleep(.2)
        assert p['state']=='succeeded' and p['completed']==5
        for role in ('baseline','optimized'):
            m=api.request('GET',f'/v1/jobs/{k}/solutions/{role}').json(); species=m['metadata']['species_ids'][0]
            for name in ('cv','peaks','profile','contour','flux','conservation','convergence','surface','inventory'):
                r=view(api,k,role,name,0,3,species if name in ('profile','contour') else None)
                assert r['result_sha256']==m['result_sha256']
            with pytest.raises(ValueError):view(api,k,role,'cv',0,101)
