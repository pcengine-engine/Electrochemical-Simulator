import sqlite3
import pytest
from electrochem.uncertainty_resume import batch, reference_request, sha

def test_resume(tmp_path):
    raw=reference_request().to_json(); digest=sha(raw); p=tmp_path/'runs.db'
    with pytest.raises(ValueError): batch(p,raw,digest)
    a=batch(p,raw,digest,consent=True,limit=2,n=2)
    assert a['completed']==1 and a['new_runs']==2
    b=batch(p,raw,digest,consent=True,limit=2,n=2)
    assert b['completed']==2 and b['new_runs']==1
    c=batch(p,raw,digest,consent=True,limit=2,n=2)
    assert c['new_runs']==0 and c['status']=='COMPLETE'
    with sqlite3.connect(p) as db: db.execute("UPDATE samples SET raw='{}' WHERE idx=0")
    with pytest.raises(ValueError,match='corrupt'): batch(p,raw,digest,consent=True,n=2)
