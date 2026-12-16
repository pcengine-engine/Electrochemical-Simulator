"""Opt-in bounded chain qualification; declared conditions are not evidence approval."""
from dataclasses import dataclass
import math
from .dependency_graph import Node, Edge, resolve
from ..presolver.estimation import EstimateRequest
from ..domain.schemas import ParameterRecord
from ..constitutive import conductivity_from_ions, resistance_from_conductivity

@dataclass(frozen=True)
class Conditions:
    formulation: str
    phase: str
    temperature_K: float
    def __post_init__(self):
        if not self.formulation.strip() or not self.phase.strip() or not math.isfinite(self.temperature_K) or self.temperature_K <= 0:
            raise ValueError('invalid declared conditions')

@dataclass(frozen=True)
class Qualification:
    status: str
    records: tuple[str, ...] = ()
    conductivity_interval_S_m: tuple[float,float] | None = None
    resistance_interval_ohm: tuple[float,float] | None = None
    model_discrepancy: str = 'unknown'
    reason: str = ''
    predictive_authorized: bool = False
    experimental_validity: str = 'NOT_VALIDATED'


def qualify_chain(a: Node, b: Node, conditions: Conditions) -> Qualification:
    """Conservative box bounds conditional on the existing screening equations."""
    try:
        if a.model != 'conductivity' or b.model != 'resistance' or a.edges or b.edges != (Edge(a.identifier,'effective_S_m','kappa'),):
            raise ValueError('unsupported chain')
        ra, rb = (EstimateRequest.from_json(n.request_json) for n in (a,b))
        expected = {'formulation':conditions.formulation,'phase':conditions.phase,'temperature_K':conditions.temperature_K}
        pa,pb = ({p.name:p for p in r.inputs.parameters} for r in (ra,rb))
        keys = {i+'/'+k for i in ra.ions for k in ('charge','D','c')} | {'T','fraction','tortuosity','correlation'}
        if set(pa)!=keys or set(pb)!={'spacing','area','geometry_factor'}:
            raise ValueError('missing or extra dependencies')
        for p in (*pa.values(),*pb.values()):
            if not p.source or any(p.source.conditions.get(k)!=v for k,v in expected.items()):
                raise ValueError('missing or mismatched declared conditions: '+p.name)
        if pa['T'].quantity.si_value != conditions.temperature_K:
            raise ValueError('temperature mismatch')
        out=resolve((a,b))
        if any(o.status!='SCREENED' for o in out):
            raise ValueError('provider or binding refused')
        def bounds(p, minimum, strict=False, maximum=math.inf, fixed=False):
            q=p.quantity.si_value
            u=p.normalized_uncertainty()
            vals=(q,q) if u is None else (u['lower'],u['upper'])
            if any(not math.isfinite(x) or x<minimum or (strict and x==minimum) or x>maximum for x in vals):
                raise ValueError('invalid physical interval: '+p.name)
            if fixed and (vals[0]!=vals[1] or not q.is_integer() or q==0):
                raise ValueError('charge must be fixed nonzero integer')
            return None if u is None else vals
        t=bounds(pa['T'],0,True); f=bounds(pa['fraction'],0,True,1); tau=bounds(pa['tortuosity'],1); corr=bounds(pa['correlation'],0,True)
        ions=[]
        for i in ra.ions:
            ions.append((bounds(pa[i+'/charge'],-math.inf,fixed=True),bounds(pa[i+'/D'],0),bounds(pa[i+'/c'],0)))
        l=bounds(pb['spacing'],0,True); area=bounds(pb['area'],0,True); g=bounds(pb['geometry_factor'],0,True)
        ki=ri=None
        if all(x is not None for x in (t,f,tau,corr,*(v for ion in ions for v in ion))):
            def k(j):
                return conductivity_from_ions([dict(charge=z[0],diffusion_m2_s=d[j],concentration_mol_m3=c[j]) for z,d,c in ions],t[1-j],f[j],tau[1-j],corr[j])['effective_S_m']
            ki=(k(0),k(1))
            if not all(math.isfinite(x) for x in ki) or ki[0]<=0:
                raise ValueError('conductivity interval reaches singular resistance domain')
            if all(x is not None for x in (l,area,g)):
                ri=tuple(resistance_from_conductivity(ki[1-j],l[j],area[1-j],g[j]) for j in (0,1))
                if not all(math.isfinite(x) for x in ri): raise ValueError('nonfinite resistance interval')
        return Qualification('SCREENED',tuple(r for o in out for r in o.records),ki,ri)
    except (ValueError,ArithmeticError,AttributeError) as exc:
        return Qualification('UNRESOLVED',reason=str(exc))
