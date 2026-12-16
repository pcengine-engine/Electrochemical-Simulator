"""Opt-in Stage 7B. No execution, estimation or evidence authentication."""
from dataclasses import dataclass, fields, MISSING
from typing import get_type_hints, get_origin, get_args
import json, math, re
import yaml
from ..domain.schemas import Record, Quantity, ParameterRecord, Basis
from ..general_cv import CVRequest, value, source_ok, F, R
from ..activity_cv import ActivityCVRequest, VERSION as ACTIVITY
from .selection import propose, RouteProposal, FORMAL

VERSION='input.interpretation.1'
@dataclass(frozen=True, slots=True)
class Extracted:
    path: str
    value_json: str
@dataclass(frozen=True, slots=True)
class Conversion:
    path: str
    original_json: str
    normalized_json: str
@dataclass(frozen=True, slots=True)
class Interpretation:
    original_input: str
    input_format: str
    normalized_request_json: str | None
    extracted: tuple[Extracted,...]
    conversions: tuple[Conversion,...]
    findings: tuple[str,...]
    errors: tuple[str,...]
    missing: tuple[str,...]
    unresolved: tuple[str,...]
    questions: tuple[str,...]
    proposal: RouteProposal | None
    configuration_sha256: str | None
    parser_version: str=VERSION
    schema_version: str='1.1'
    solver_execution: str='NOT_STARTED'
    numerical_screening: str='NOT_ESTABLISHED'
    physical_applicability: str='NOT_ASSESSED'
    experimental_validity: str='NOT_VALIDATED'
    property_estimation: str='NOT_STARTED'
    overall_readiness: str='NOT_ESTABLISHED'
    predictive_authorized: bool=False
    @property
    def request_validation(self): return 'VALIDATED_CONTRACT_ONLY' if self.proposal else 'BLOCKED'

def dump(v): return json.dumps(v,sort_keys=True,allow_nan=False)
def pairs(items):
    out={}
    for k,v in items:
        if type(k) is not str or k in out: raise ValueError('duplicate or non-string declaration: '+str(k))
        out[k]=v
    return out
class StrictLoader(yaml.SafeLoader): pass
def mapping(loader,node):
    return pairs([(loader.construct_object(k),loader.construct_object(v)) for k,v in node.value])
StrictLoader.add_constructor('tag:yaml.org,2002:map',mapping)
def parse(raw,fmt):
    if fmt=='json': return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite '+x)))
    if fmt=='yaml':
        for token in yaml.scan(raw):
            if isinstance(token,(yaml.tokens.AliasToken,yaml.tokens.AnchorToken,yaml.tokens.TagToken)): raise ValueError('YAML aliases, anchors and tags unsupported')
        return yaml.load(raw,Loader=StrictLoader)
    raise ValueError('unsupported format')
def walk(v,path=''):
    yield path,v
    if isinstance(v,dict):
        for k,x in v.items():
            if type(k) is not str: raise ValueError('non-string key')
            yield from walk(x,path+'/'+k.replace('~','~0').replace('/','~1'))
    elif isinstance(v,list):
        for i,x in enumerate(v): yield from walk(x,path+'/'+str(i))
    elif type(v) not in (str,int,float,bool,type(None)): raise ValueError('unsupported scalar')
    elif type(v) is float and not math.isfinite(v): raise ValueError('nonfinite value at '+path)

def required(t,v,path=''):
    if isinstance(t,type) and issubclass(t,Record) and isinstance(v,dict):
        hints=get_type_hints(t)
        for f in fields(t):
            p=path+'/'+f.name
            if f.name not in v:
                if f.default is MISSING and f.default_factory is MISSING or (t is ParameterRecord and f.name in ('applicability','source')): yield p
            else: yield from required(hints[f.name],v[f.name],p)
    elif get_origin(t) is list and isinstance(v,list):
        for i,x in enumerate(v): yield from required(get_args(t)[0],x,path+'/'+str(i))
    elif get_origin(t) is dict and isinstance(v,dict):
        for k,x in v.items(): yield from required(get_args(t)[1],x,path+'/'+k)
    elif v is not None:
        for a in get_args(t):
            if isinstance(a,type) and issubclass(a,Record): yield from required(a,v,path)

def scientific(q):
    r=q.reaction; errors=[]; missing=[]
    def check(path,fn):
        try: return fn()
        except (ValueError,TypeError,OverflowError,ZeroDivisionError) as e: errors.append(path+': '+str(e)); return None
    def need(path,ok):
        if not ok: missing.append(path)
    need('/reaction/reaction_id',bool(r.reaction_id.strip())); need('/reaction/source',source_ok(r.source)); need('/reaction/electrons',r.electrons is not None); need('/reaction/stoichiometry',r.stoichiometry is not None); need('/reaction/reference_electrode',bool(r.reference_electrode.strip()))
    def param(path,p,u,b=Basis.NONE,positive=False,nonnegative=False):
        if p.quantity is None: missing.append(path+'/quantity')
        if p.origin=='defaulted': errors.append(path+': defaulted physical input not accepted')
        return check(path,lambda:value(p,u,b,positive,nonnegative))
    T=param('/temperature',q.temperature,'K',positive=True)
    param('/area',q.area,'m2',positive=True); param('/length',q.length,'m',positive=True)
    cs=[]
    for i,s in enumerate(q.species):
        path=f'/species/{i}'
        need(path+'/identity_state',s.identity_state in ('user_confirmed','registry_confirmed')); need(path+'/identity_source',source_ok(s.identity_source)); need(path+'/charge',s.charge is not None)
        param(path+'/diffusivity',s.diffusivity,'m2/s',positive=True); cs.append(param(path+'/initial_concentration',s.initial_concentration,'mol/m3',Basis.ENVIRONMENT,nonnegative=True))
    if cs and None not in cs and (not math.isfinite(sum(cs)) or sum(cs)<=0): errors.append('invalid redox inventory')
    E0=param('/reaction/potential',r.potential,'V'); k=param('/reaction/rate_constant',r.rate_constant,'m/s',positive=True); alpha=param('/reaction/transfer_coefficient',r.transfer_coefficient,'1')
    if alpha is not None and not 0<alpha<1: errors.append('invalid transfer coefficient')
    start,vertex,end=[param('/'+n,getattr(q,n),'V') for n in ('start','vertex','end')]
    rate=param('/scan_rate',q.scan_rate,'V/s',positive=True); dt=param('/time_step',q.time_step,'s',positive=True)
    if not 2<=q.grid_points<=20000 or not 1<=q.cycles<=100: errors.append('unsupported grid or cycles')
    if None not in (start,vertex,end,rate,dt):
        def budget():
            if start!=end or start==vertex: raise ValueError('unsupported waveform')
            steps=2*q.cycles*max(2,math.ceil(abs(start-vertex)/rate/dt))
            if steps>100000 or q.grid_points*(steps+1)>5000000: raise ValueError('resource budget exceeded')
        check('/waveform',budget)
    beta=None
    if T is not None and r.electrons is not None:
        def thermal():
            x=r.electrons*F/(R*T)
            if not math.isfinite(x) or x<=0: raise ValueError('invalid thermal factor')
            return x
        beta=check('/temperature',thermal)
    if type(q) is ActivityCVRequest:
        c=param('/standard_concentration',q.standard_concentration,'mol/m3',Basis.ENVIRONMENT,positive=True)
        if c is not None and c!=1000: errors.append('only 1 mol/L standard state supported')
        gs={}
        for s in q.species:
            if s.species_id not in q.activity_coefficients: missing.append('/activity_coefficients/'+s.species_id)
            else: gs[s.species_id]=param('/activity_coefficients/'+s.species_id,q.activity_coefficients[s.species_id],'1',positive=True)
        if len(gs)==2 and None not in (*gs.values(),beta,E0,k,alpha) and r.stoichiometry and set(r.stoichiometry)==set(gs):
            def effective():
                a,b=sorted(gs,key=r.stoichiometry.get); la,lb=math.log(gs[a]),math.log(gs[b]); e=E0+(la-lb)/beta; kk=math.exp(math.log(k)+(1-alpha)*la+alpha*lb)
                if not math.isfinite(e) or not math.isfinite(kk) or kk<=0: raise ValueError('unrepresentable activity kinetics')
            check('/activity_coefficients',effective)
    return errors,missing

def interpret(raw,fmt='json'):
    """Accept exact typed requests or serialized existing schema; never run solver."""
    extracted=[]; conversions=[]; errors=[]; missing=[]; unresolved=[]; proposal=None; normalized=None
    findings=['Provenance declarations preserved, not authenticated; no registry resolution or estimation.']
    if type(raw) in (CVRequest,ActivityCVRequest): raw=raw.to_json(); fmt='typed'
    if type(raw) is not str: raise TypeError('expected text or supported typed request')
    try:
        if len(raw)>1000000: raise ValueError('input size limit')
        if fmt=='text':
            aliases={'temperature':'temperature','scan rate':'scan_rate','electrode area':'area','domain length':'length','time step':'time_step'}; seen=set()
            for i,line in enumerate(raw.splitlines(),1):
                if not line.strip(): continue
                m=re.fullmatch(r'\s*(temperature|scan rate|electrode area|domain length|time step)\s*[:=]\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)\s+([^\s]+)\s*',line,re.I)
                if not m: unresolved.append(f'line {i}: {line}'); continue
                key=aliases[m[1].lower()]; loc=f'line {i}: {key}'
                if key in seen: errors.append('duplicate declaration: '+key)
                seen.add(key); extracted.append(Extracted(loc,dump({'value':float(m[2]),'units':m[3]})))
                q=Quantity(value=float(m[2]),units=m[3],basis=Basis.NONE)
                expected={'temperature':'K','scan_rate':'V/s','area':'m2','length':'m','time_step':'s'}[key]
                if q.si_units!=expected or q.si_value<=0: errors.append(loc+': invalid dimension or value')
                conversions.append(Conversion(loc,dump(q.to_dict()),dump(q.normalized())))
            missing.append('complete structured CV request including explicit provenance and reaction identity')
        else:
            data=parse(raw,'json' if fmt=='typed' else fmt)
            for path,v in walk(data):
                if not isinstance(v,(dict,list)): extracted.append(Extracted(path,dump(v)))
            if not isinstance(data,dict): raise ValueError('expected request object')
            route=data.get('model_version'); cls={FORMAL:CVRequest,ACTIVITY:ActivityCVRequest}.get(route)
            if cls is None: raise ValueError('missing or unsupported model_version')
            missing.extend(required(cls,data))
            if not missing:
                q=cls.from_dict(data)
                for path,v in walk(q.to_dict()):
                    if isinstance(v,dict) and set(v)=={'schema_version','value','units','basis'}:
                        qty=Quantity.from_dict(v); conversions.append(Conversion(path,dump(v),dump(qty.normalized())))
                e,m=scientific(q); errors.extend(e); missing.extend(m)
                if not errors and not missing:
                    candidate=propose(q)
                    if candidate.status!='PROPOSED_ONLY': errors.extend(candidate.reasons)
                    else: proposal=candidate; normalized=q.to_json()
    except (ValueError,TypeError,KeyError,OverflowError,RecursionError,yaml.YAMLError) as e: errors.append(str(e))
    questions=tuple('Provide or clarify '+x for x in (*missing,*unresolved,*errors))
    return Interpretation(raw,fmt,normalized,tuple(extracted),tuple(conversions),tuple(findings),tuple(errors),tuple(missing),tuple(unresolved),questions,proposal,proposal.configuration_sha256 if proposal else None)
