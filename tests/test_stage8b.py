import json
import pytest
from test_stage8a import record
from electrochem.scientific_interpretation import interpret_result

def run(record,**overrides):
    _,e,_=record
    args=dict(result_sha256=e.result_sha256,configuration_sha256=e.configuration_sha256); args.update(overrides)
    return interpret_result(e.result_json,**args)

def test_evidence(record):
    r=run(record); d=record[2]
    for claim in r['claims']:
        value=d
        for part in claim['evidence_path'].split('/')[1:]: value=value[int(part)] if isinstance(value,list) else value[part]
        assert claim['value']==value
    assert len({c['id'] for c in r['claims']})==len(r['claims'])

def test_deterministic(record):
    assert run(record)==run(record)
    json.dumps(run(record),allow_nan=False)

def test_limits(record):
    r=run(record); assert r['regime']=='UNCLASSIFIED' and r['stage8a_qualification']=='OPEN'
    assert r['experimental_validity']=='NOT_VALIDATED' and r['predictive_authorized'] is False
    assert r['uncertainty']=='NOT_QUANTIFIED'

@pytest.mark.parametrize('field',['result_sha256','configuration_sha256'])
def test_bad_hash(record,field):
    with pytest.raises(ValueError): run(record,**{field:'0'*64})
