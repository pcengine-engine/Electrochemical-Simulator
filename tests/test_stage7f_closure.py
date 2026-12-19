import pytest
from electrochem.formulation_evidence import assess
from electrochem.presolver.estimation import Basis
from test_stage3d import p,req
from test_stage7f_evidence import setup

@pytest.mark.parametrize('model',['conductivity','partition','resistance','distribution','feed_volume','fast_exchange_diffusion'])
def test_screening_routes(model):
    d,h=setup()
    ps=[p('X/charge',1,'1',chemical_id='X'),p('X/D',1e-9,'m2/s',chemical_id='X'),p('X/c',1,'mM',Basis.ENVIRONMENT,'X'),p('T',298.15,'K'),p('fraction',.5,'1',Basis.VOLUME),p('tortuosity',2,'1'),p('correlation',1,'1'),p('charge',0,'1'),p('dG',0,'J/mol'),p('gamma_ref',1,'1'),p('gamma_target',1,'1'),p('dphi',0,'V'),p('kappa',2,'S/m'),p('spacing',2,'mm'),p('area',1,'cm2'),p('geometry_factor',1,'1'),p('total',3,'mol/m3',Basis.MIXTURE)]
    for i,k in [('a',1),('b',2)]:
        ps += [p(i+'/fraction',.5,'1',Basis.VOLUME),p(i+'/K',k,'1'),p(i+'/D',k,'m2/s'),p(i+'/w',.5,'1',Basis.MASS),p(i+'/density',k,'kg/m3')]
    for x in ps:x.source.conditions['formulation_context_sha256']=h
    r=req(model,ps,ions=['X'],environments=['a','b'],reference='a',target='b',chemical_id='X',assumptions=['compatible_standard_states','local_equilibrium','fast_exchange_long_wave','additive_component_volumes']).to_dict()
    records=[x.to_dict() for x in ps]
    out=assess(d,records,r,model=model)
    assert all(x['evidence']=='estimated' for x in out['screening'])
    assert not out['execution_authorized'] and not out['predictive_authorized']
    r['inputs']['parameters'][0]['source']['conditions']['formulation_context_sha256']='stale'
    with pytest.raises(ValueError):assess(d,records,r,model=model)
