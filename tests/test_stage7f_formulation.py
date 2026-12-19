import pytest
from electrochem.formulation_intake import review

def q(v,u,b='not_applicable'): return dict(value=v,units=u,basis=b)
def inputs():
    return [dict(components=[dict(name=n,amount=q(v,'%','mass_fraction')) for n,v in [('water',80),('toluene',5),('SLS',15)]],temperature=q(25,'degC')),dict(electrode_material='carbon',geometry='planar',reference_electrode='Ag/AgCl',start=q(0,'V'),vertex=q(-1,'V'),end=q(0,'V'),scan_rate=q(100,'mV/s'),cycles=1),dict(terms=[dict(species_id='Ox',coefficient=-1),dict(species_id='Red',coefficient=1)],electrons=1,reference_electrode='Ag/AgCl'),[]]
def test_intake_only():
    d=review(*inputs()); assert d['phase_assessment']=='unknown' and not d['execution_authorized'] and not d['predictive_authorized']; assert d['formulation']['temperature']['units']=='degC'; assert len(d['questions'])>=4
@pytest.mark.parametrize('case',['fraction','basis','duplicate','reference','charge','waveform','nonfinite','stoichiometry'])
def test_reject(case):
    f,e,r,p=inputs()
    if case=='fraction': f['components'][0]['amount']['value']=70
    if case=='basis': f['components'][0]['amount']['basis']='volume_fraction'
    if case=='duplicate': f['components'][1]['name']='water'
    if case=='reference': r['reference_electrode']='SHE'
    if case=='charge':
        for t in r['terms']: t['charge']=0
    if case=='waveform': e['vertex']=q(0,'V')
    if case=='nonfinite': f['temperature']['value']=float('nan')
    if case=='stoichiometry': r['terms'][1]['coefficient']=-1
    with pytest.raises(ValueError): review(f,e,r,p)
