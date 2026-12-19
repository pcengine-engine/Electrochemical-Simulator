import pytest
from electrochem.orchestration.dependency_graph import Node, Edge, resolve
from test_stage3d import p, req, Basis
from electrochem.domain.schemas import ParameterRecord

def graph():
    a=req('conductivity',[p('X/charge',1,'1',chemical_id='X'),p('X/D',1e-9,'m2/s',chemical_id='X'),p('X/c',1,'mM',Basis.ENVIRONMENT,'X'),p('T',298,'K'),p('fraction',.5,'1',Basis.VOLUME),p('tortuosity',2,'1'),p('correlation',1,'1')],ions=['X'])
    b=req('resistance',[p('spacing',2,'mm'),p('area',1,'cm2'),p('geometry_factor',1,'1')])
    return Node('a','conductivity',a.to_json(),'synthetic cell'),Node('b','resistance',b.to_json(),'synthetic cell',(Edge('a','effective_S_m','kappa'),))

def test_chain():
    a,b=graph(); out=resolve((b,a)); assert out==resolve((a,b)); assert [x.status for x in out]==['SCREENED','SCREENED']
    upstream=ParameterRecord.from_json(out[0].records[1]); downstream=ParameterRecord.from_json(out[1].records[0]); assert downstream.quantity.value==pytest.approx(20/upstream.quantity.value); assert downstream.applicability.value=='proxy'
    assert downstream.source.conditions['request']['inputs']['parameters'][-1]['source']==upstream.to_dict()['source']

@pytest.mark.parametrize('case',['cycle','unknown','duplicate','overwrite'])
def test_invalid(case):
    from dataclasses import replace
    a,b=graph()
    if case=='cycle': a=replace(a,edges=(Edge('b','R','new'),))
    if case=='unknown': b=replace(b,edges=(Edge('z','R','kappa'),))
    if case=='duplicate': b=replace(b,edges=b.edges*2)
    if case=='overwrite': b=replace(b,edges=(Edge('a','effective_S_m','area'),))
    with pytest.raises(ValueError): resolve((a,b))

@pytest.mark.parametrize('case',['context','alias','missing'])
def test_refusal(case):
    from dataclasses import replace
    a,b=graph()
    if case=='context': b=replace(b,context='other')
    if case=='alias': b=replace(b,edges=(Edge('a','ideal_S_m','kappa'),))
    if case=='missing': a=replace(a,request_json=req('conductivity',[]).to_json())
    assert resolve((a,b))[-1].status=='UNRESOLVED'
