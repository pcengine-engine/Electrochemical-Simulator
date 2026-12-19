import pytest,yaml
from electrochem.presolver.qualification import *
from electrochem.presolver.qualification import _match
from electrochem.domain.schemas import Quantity

def fixture(kind):
    c=yaml.safe_load(open('examples/mvp03_alpha.yaml')); s=Source(source_id='synthetic',locator='test only',method='synthetic',version='1')
    i=Identity(chemical_id='synthetic:X',source=s,state='registry_confirmed'); rules,u=RULES[kind]
    q=PropertyRequest(kind=kind,target_id='test:'+kind.value,chemical_id=i.chemical_id,basis=Basis.MIXTURE,environment='bulk',reference_environment='bulk',dependency_ids=list(rules))
    def p(n,u,v):return ParameterRecord(name=n,quantity=Quantity(value=v,units=u,basis=Basis.MIXTURE if n=='loading' else Basis.NONE) if u else None,categorical_value=None if u else v,evidence=Evidence.MEASURED,applicability=Applicability.TARGET,source=s,chemical_id=i.chemical_id)
    vals={'temperature':298.15,'loading':1.,'environment':'bulk','reference_environment':'bulk','electrode_material':'glassy_carbon','reference_electrode':c['cv']['reference_electrode'],'formulation':'synthetic formulation','reaction':'synthetic reaction','partition':1.}
    b=ParameterBundle(parameters=[p(n,u,vals[n]) for n,u in rules.items()]); e=Candidate(request=q,identity=i,configuration_hash=ALPHA_HASH,dependency_hash=digest({p.name:p.to_dict() for p in b.parameters}),source=s,property=p(q.target_id,u,1. if u else 'phase_assessment'),phase=PhaseAssessment(macroscopic_phase_count=1,source=s) if kind==K.PHASE else None)
    return c,q,i,b,e

@pytest.mark.parametrize('kind',list(K))
@pytest.mark.parametrize('case',['valid','empty','conflict','units','conditions','identity','user_confirmed','basis','dependency','unapproved','outside','production','applicability','dependency_units'])
def test_qualification(kind,case):
    c,q,i,b,e=fixture(kind); records=[e]; route=ROUTE; expected='unresolved'; approved_i={digest(i.to_dict())}
    if case=='valid':expected='matched'
    elif case=='empty':records=[]
    elif case=='conflict':
        other=Candidate.from_json(e.to_json())
        if other.phase:other.phase.macroscopic_phase_count=2
        else:other.property.quantity.value=2.0
        records.append(other);expected='conflict'
    elif case=='units':
        e.property.quantity=Quantity(value=1,units='kg',basis=Basis.NONE);e.property.categorical_value=None
    elif case=='conditions':e.configuration_hash='0'*64
    elif case=='identity':i.state='user_entered'
    elif case=='user_confirmed':i.state='user_confirmed'
    elif case=='basis':q.basis=Basis.UNKNOWN
    elif case=='dependency':b.parameters.pop()
    elif case=='outside':route='other'
    elif case=='applicability':e.property.applicability=Applicability.PROXY
    elif case=='dependency_units':next(p for p in b.parameters if p.name=='temperature').quantity.units='V'
    if case=='production':assert match_production(c,route,q,i,b).status=='unresolved';return
    out=_match(c,route,q,i,b,records,approved_i,set() if case=='unapproved' else {digest(x.to_dict()) for x in records})
    assert out.status==expected
    if expected=='matched':assert out.candidates[0].to_json()==e.to_json()
