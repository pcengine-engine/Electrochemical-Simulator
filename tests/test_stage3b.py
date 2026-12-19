import pytest
from stage3b_harness import *
from electrochem.domain.schemas import Quantity

def fixture():
    s=Source(source_id='synthetic',locator='test fixture only',method='synthetic review',version='1')
    ids={k:k for k in REQUIRED[PropertyKind.DIFFUSIVITY]}
    q=PropertyRequest(kind=PropertyKind.DIFFUSIVITY,target_id='D',chemical_id='synthetic:X',basis=Basis.MIXTURE,dependency_ids=list(ids))
    scope=MatchScope(route_id='synthetic-route',identity=ChemicalIdentity(chemical_id=q.chemical_id,source=s,verification_state='verified',review=s),basis=q.basis,dependencies=ids,qualification=s)
    def p(name):return ParameterRecord(name=name,quantity=Quantity(value=1,units='m2/s',basis=Basis.NONE),evidence=Evidence.MEASURED,applicability=Applicability.TARGET,source=s,chemical_id=q.chemical_id)
    return q,scope,ParameterBundle(parameters=[p(k) for k in ids]),CuratedEvidence(request=q,scope=scope,property=p('D'))

@pytest.mark.parametrize('case',['valid','empty','route','identity','basis','dependency','applicability','conflict','units','unknown_related'])
def test_match(case):
    q,s,b,e=fixture(); records=[e]; routes=[s.route_id]; expected='unresolved'
    if case=='valid':expected='matched'
    elif case=='empty':records=[]
    elif case=='route':routes=[]
    elif case=='identity':s.identity.verification_state='unverified'
    elif case=='basis':s.basis=Basis.UNKNOWN
    elif case=='dependency':b.parameters.pop()
    elif case=='applicability':e.property.applicability=Applicability.PROXY
    elif case=='units':e.property.quantity.units='V'
    elif case=='unknown_related':b.parameters[0].quantity.basis=Basis.UNKNOWN
    elif case=='conflict':
        other=CuratedEvidence.from_json(e.to_json());other.property.quantity.value=2;records.append(other);expected='conflict'
    out=match(q,s,b,records,qualified_routes=routes)
    assert out.status==expected
    if expected=='matched':assert out.candidates[0].to_json()==e.to_json()

def test_no_production_qualification():
    q,s,b,e=fixture();assert match(q,s,b,[e]).status=='unresolved'
