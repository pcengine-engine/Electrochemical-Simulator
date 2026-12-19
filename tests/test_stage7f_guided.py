import json, pytest
from electrochem.guided_input import fields,edit,evidence_rows,eligible,review_key
from electrochem.orchestration.reference_cv_authorization import reference_request
from electrochem.orchestration.interpretation import interpret
from dataclasses import asdict
@pytest.fixture
def ref():
    q=interpret(reference_request()); return dict(raw=q.normalized_request_json,configuration_sha256=q.configuration_sha256)
def test_reference(ref):
    q=asdict(interpret(ref['raw'])); assert eligible(q,ref)
    assert fields(ref['raw'])['temperature']==(300.,'K')
    assert json.loads(edit(ref['raw'],{'temperature':300.}))==json.loads(ref['raw'])
def test_edit_invalidates(ref):
    raw=edit(ref['raw'],{'temperature':310.}); p=json.loads(raw)['temperature']; assert p['source'] is None and p['evidence']=='unresolved' and p['applicability']=='unknown'
    assert not eligible(asdict(interpret(raw)),ref)
    assert review_key(raw,'json')!=review_key(ref['raw'],'json')
def test_evidence(ref):
    rows=evidence_rows(ref['raw']); assert any(r['evidence']=='estimated' and r['source'] for r in rows)
@pytest.mark.parametrize('changes',[{'temperature':float('nan')},{'temperature':True},{'unknown':1}])
def test_invalid(ref,changes):
    with pytest.raises(ValueError): edit(ref['raw'],changes)
def test_gate(ref):
    q=asdict(interpret(ref['raw']))
    for k in ('errors','missing','unresolved'):
        assert not eligible(dict(q,**{k:['problem']}),ref)
    assert not eligible(dict(q,normalized_request_json='{}'),ref)
