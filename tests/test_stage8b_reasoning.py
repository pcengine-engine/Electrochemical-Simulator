import json
import pytest
from test_stage8a import record
from electrochem.interpretation_reasoning import interpret, _reason

def test_full_waveform(record):
    _,e,d=record
    r=interpret(e.result_json,result_sha256=e.result_sha256,configuration_sha256=e.configuration_sha256)
    for c in r['claims']:
        v=d
        for p in c['evidence_path'].split('/')[1:]: v=v[int(p)] if isinstance(v,list) else v[p]
        assert v==c['value']
    a=r['directional_evidence']; assert a['reduction_consistent']>0 and a['oxidation_consistent']>0
    assert a['opposite_sign_convention_violations']==0
    assert sum(a[k] for k in ('reduction_consistent','oxidation_consistent','neutral_or_zero','opposite_sign_convention_violations'))==a['defined_samples']
    assert r['hypotheses'][-2]['status']=='CONTRADICTED_IN_MODEL'
    assert r['regime']=='UNCLASSIFIED' and not r['predictive_authorized']
    json.dumps(r,allow_nan=False)

def test_alignment(record):
    import copy
    d=copy.deepcopy(record[2]); d['kinetics']['time_s'][0]=-1
    with pytest.raises(ValueError): _reason(d)

def test_contradiction(record):
    import copy
    d=copy.deepcopy(record[2]); i=next(i for i,x in enumerate(d['thermodynamics']['overpotential_V']) if i and x is not None and x<0)
    d['kinetics']['net_reduction_flux_mol_m2_s'][i-1]=-1
    r=_reason(d); assert r['directional_evidence']['opposite_sign_convention_violations']>=1
    assert r['hypotheses'][-1]['status']=='UNRESOLVED'
