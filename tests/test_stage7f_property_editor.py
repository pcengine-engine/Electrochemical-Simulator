import pytest
from test_stage7f_evidence import setup
from electrochem.property_editor import record, append
from electrochem.formulation_evidence import assess

def make(d,**kw):
    args=dict(name='viscosity',evidence='measured',value=1,units='mPa s',source_id='fixture',locator='test',method='synthetic',version='1',bind=True)
    args.update(kw); return record(d,**args)

def test_bound_normalized():
    d,h=setup(); p=make(d,lower=.9,upper=1.1); r=assess(d,[p]); assert r['properties'][0]['context_bound']; assert r['properties'][0]['normalized_value']==.001; assert r['properties'][0]['normalized_uncertainty']['lower']==pytest.approx(.0009); assert p['applicability']=='unknown'; assert not r['execution_authorized']
def test_unbound():
    d,h=setup(); assert not assess(d,[make(d,bind=False)])['properties'][0]['context_bound']
def test_changed_context():
    d,h=setup(); p=make(d); d['formulation']['temperature']['value']=310; assert not assess(d,[p])['properties'][0]['context_bound']
def test_duplicate():
    d,h=setup(); p=make(d); old=[p];
    with pytest.raises(ValueError): append(d,old,p)
    assert old==[p]
@pytest.mark.parametrize('kw',[dict(locator=''),dict(value=float('nan')),dict(lower=2,upper=3),dict(evidence='unresolved'),dict(bind='yes'),dict(units='invalid')])
def test_invalid(kw):
    d,h=setup()
    with pytest.raises(ValueError): make(d,**kw)
def test_unresolved():
    d,h=setup(); p=record(d,name='diffusivity',evidence='unresolved'); assert p['quantity'] is None; assert not assess(d,[p])['execution_authorized']
