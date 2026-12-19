from dataclasses import replace
from pathlib import Path
import pytest
from electrochem.provenance_registry import *
from electrochem.provenance_registry.gate import VERSION

def item(i,role='validation candidate',**kw):
    d=dict(id=i,path=i+'.csv',sha256=fingerprint(i),role=role,source_family=i,campaign=i,batch=i,laboratory=i,instrument=i,experiment=i,chemistry='synthetic fixture',origin='synthetic',metadata={'measured_quantities':['current_A'],'conditions':{'T':298},'cell_setup':'fixture'})
    d.update(kw); return Dataset(**d)
F=Fingerprints(*[fingerprint(i) for i in range(5)])
def check(r,ids=('v',),**kw): return assess(r,ids,current=kw.pop('current',F),frozen=F,**kw)
def test_candidate():
    d=check(Registry((item('v'),))); assert d['status']=='VALIDATION_CANDIDATE' and d['experimental_validity']=='NOT_VALIDATED' and d['solver_execution']=='NOT_RUN'
@pytest.mark.parametrize('field',['source_family','campaign','batch','experiment','sha256'])
def test_overlap(field):
    c=item('c','calibration'); v=item('v',**{field:getattr(c,field)}); assert check(Registry((c,v)))['status']=='BLOCKED_LINEAGE'
def test_derivative():
    c=item('c','calibration'); v=item('v',parents=('c',),transformations=('resampled',)); assert v.sha256!=c.sha256; assert check(Registry((c,v)))['status']=='BLOCKED_LINEAGE'
def test_dependency():
    c=item('c'); v=item('v',source_family='c'); r=Registry((c,v),(Dependency('c','D','estimation','fixture','fixture'),)); assert check(r)['status']=='BLOCKED_LINEAGE'; assert check(r,('c',))['status']=='CALIBRATION_ONLY'
@pytest.mark.parametrize('kw',[{'campaign':None},{'parents':('missing',)},{'parents':('v',)},{'metadata':{}},{'batch':'unknown'}])
def test_missing(kw): assert check(Registry((item('v',**kw),)))['status']=='INSUFFICIENT_PROVENANCE'
@pytest.mark.parametrize('role',['synthetic','numerical verification','literature replay','insufficient provenance'])
def test_nonexperimental(role): assert check(Registry((item('v',role),)))['experimental_validity']=='NOT_VALIDATED'
@pytest.mark.parametrize('field',['solver_source','configuration','parameters','protocol','policy'])
def test_fingerprints(field):
    r=Registry((item('v'),)); prior=check(r); d=check(r,current=replace(F,**{field:fingerprint('changed')}),prior=prior); assert not d['fingerprint_matches'][field] and not d['prior_match'] and d['status']=='INSUFFICIENT_PROVENANCE'
def test_retire():
    r=Registry((item('v'),)); prior=check(r); new=retire(r,'v','E0','fixture','fixture'); d=check(new,prior=prior); assert d['status']=='CALIBRATION_ONLY' and not d['prior_match']; assert r.datasets[0].role=='validation candidate'
def test_initial():
    r=load_registry(Path(__file__).parents[1]/'electrochem/provenance_registry/registry.json'); assert len(r.datasets)==422; assert assess(r)['status']=='NOT_VALIDATED'; assert all(assess(r,[d.id])['experimental_validity']=='NOT_VALIDATED' for d in r.datasets); assert not any(d.role in {'validation candidate','blind holdout'} for d in r.datasets)
def test_opt_in():
    import sys
    from electrochem.extensions import activity_screening, resolvability
    assert 'provenance_registry' not in activity_screening.assess.__code__.co_names
    assert 'provenance_registry' not in resolvability.assess.__code__.co_names
    assert check(Registry((item('v'),)))['numerical_screening']=='NOT_ASSESSED'
