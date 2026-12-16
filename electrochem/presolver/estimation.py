"""Offline screening only; no evidence approval or solver assignment."""
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
from ..domain.schemas import Record, ParameterRecord, ParameterBundle, Quantity, Source, Evidence, Applicability, Basis
from .. import constitutive as c

@dataclass(kw_only=True)
class EstimateRequest(Record):
    model: str
    inputs: ParameterBundle
    assumptions: list[str]=field(default_factory=list)
    environments: list[str]=field(default_factory=list)
    ions: list[str]=field(default_factory=list)
    reference: str|None=None
    target: str|None=None
    chemical_id: str|None=None

MODELS={'conductivity','partition','resistance','distribution','feed_volume','fast_exchange_diffusion'}

def estimate(request: EstimateRequest) -> list[ParameterRecord]:
    r=EstimateRequest.from_json(request.to_json())
    by={p.name:p for p in r.inputs.parameters}
    used=[]
    def get(name,unit,basis=Basis.NONE):
        p=by.get(name)
        if not p or not p.active or p.conflicts or p.quantity is None or p.evidence==Evidence.UNRESOLVED: raise ValueError('missing or unresolved: '+name)
        if p.quantity.si_units!=unit or p.quantity.basis!=basis: raise ValueError('unit or basis mismatch: '+name)
        if not p.source or not all(x.strip() for x in (p.source.source_id,p.source.locator,p.source.method,p.source.version)):raise ValueError('missing provenance: '+name)
        if p.applicability in (Applicability.OUTSIDE,Applicability.UNKNOWN):raise ValueError('input applicability unknown or outside: '+name)
        used.append(name);return p.quantity.si_value
    def output(name,value,unit,basis=Basis.NONE):
        return ParameterRecord(name=name,quantity=Quantity(value=value,units=unit,basis=basis),evidence=Evidence.ESTIMATED,applicability=Applicability.PROXY,source=Source(source_id='constitutive:'+r.model,locator='electrochem/constitutive.py',method=r.model,version=hashlib.sha256(Path(c.__file__).read_bytes()).hexdigest(),conditions={'request':r.to_dict()}),assumptions=r.assumptions,limitations=['Screening only; not approved evidence or solver input','Uncertainty not propagated'],dependencies=list(dict.fromkeys(used)),chemical_id=r.chemical_id,applicability_reason='Unvalidated screening model')
    try:
        if r.model not in MODELS:raise ValueError('unsupported model')
        if not r.assumptions or not all(x.strip() for x in r.assumptions):raise ValueError('explicit assumptions required')
        if r.model=='conductivity':
            if not r.ions or len(set(r.ions))!=len(r.ions):raise ValueError('unique ion identities required')
            ions=[]
            for i in r.ions:
                z=get(i+'/charge','1'); d=get(i+'/D','m2/s'); a=get(i+'/c','mol/m3',Basis.ENVIRONMENT)
                if not z.is_integer() or not z or any(by[i+'/'+k].chemical_id!=i for k in ('charge','D','c')):raise ValueError('ion identity or charge mismatch')
                ions.append(dict(charge=z,diffusion_m2_s=d,concentration_mol_m3=a))
            v=c.conductivity_from_ions(ions,get('T','K'),get('fraction','1',Basis.VOLUME),get('tortuosity','1'),get('correlation','1'))
            r.assumptions.append(v['assumptions']);return [output(k,x,'S/m') for k,x in v.items() if k!='assumptions']
        if r.model=='partition':
            if not r.chemical_id or not r.reference or not r.target or r.reference==r.target or 'compatible_standard_states' not in r.assumptions:raise ValueError('species, direction and standard states required')
            z=get('charge','1')
            if not z.is_integer():raise ValueError('integer charge required')
            v=c.resolved_partition(dict(mode='transfer_free_energy',delta_g_standard_J_mol=get('dG','J/mol'),gamma_reference=get('gamma_ref','1'),gamma_target=get('gamma_target','1'),charge=z,delta_phi_V=get('dphi','V')),get('T','K'))
            return [output('K',v,'1')]
        if r.model=='resistance':return [output('R',c.resistance_from_conductivity(get('kappa','S/m'),get('spacing','m'),get('area','m2'),get('geometry_factor','1')),'ohm')]
        if not r.environments or len(set(r.environments))!=len(r.environments):raise ValueError('unique environments/components required')
        if r.model=='feed_volume':
            v=c.volume_fractions_from_mass({i:get(i+'/w','1',Basis.MASS) for i in r.environments},{i:get(i+'/density','kg/m3') for i in r.environments},assumption='additive_component_volumes' if 'additive_component_volumes' in r.assumptions else '')
            return [output(i+'/volume_fraction',x,'1',Basis.VOLUME) for i,x in v.items()]
        if not r.chemical_id or r.reference not in r.environments or 'local_equilibrium' not in r.assumptions:raise ValueError('species, reference and equilibrium assumption required')
        f={i:get(i+'/fraction','1',Basis.VOLUME) for i in r.environments}; k={i:get(i+'/K','1') for i in r.environments}
        if k[r.reference]!=1 or any(not 1e-20<x<1e20 for x in k.values()):raise ValueError('invalid reference or partition range')
        if r.model=='distribution':return [output(i+'/c',x,'mol/m3',Basis.ENVIRONMENT) for i,x in c.equilibrium_distribution(get('total','mol/m3',Basis.MIXTURE),f,k).items()]
        if 'fast_exchange_long_wave' not in r.assumptions:raise ValueError('fast exchange limit required')
        return [output('D_eff',c.equilibrium_effective_diffusion(f,k,{i:get(i+'/D','m2/s') for i in r.environments}),'m2/s')]
    except (ValueError,ArithmeticError) as exc:
        return [ParameterRecord(name=r.model,quantity=None,evidence=Evidence.UNRESOLVED,limitations=[str(exc)],assumptions=r.assumptions,source=Source(source_id='constitutive:'+r.model,locator='electrochem/constitutive.py',method='screening refusal',version=hashlib.sha256(Path(c.__file__).read_bytes()).hexdigest(),conditions={'request':r.to_dict()}))]
