"""Lossless legacy adapter. Normalized quantities are metadata, never solver inputs."""
import copy, hashlib, json
from dataclasses import dataclass, field
from typing import Any
from .schemas import *
from ..model import validate, load_config
from ..alpha import run_simulation

@dataclass(kw_only=True)
class LegacyRequest(Record):
    execution_route: str="legacy_audit_only"
    legacy_config: dict[str,Any]
    formulation: Formulation
    experiment: Experiment
    reaction: Reaction
    phase: PhaseAssessment
    parameters: ParameterBundle
    policy: RunPolicy
    def __post_init__(self):
        super().__post_init__(); validate(self.legacy_config)
        if self.execution_route!="legacy_audit_only": raise ValueError("unsupported execution route")
    def to_legacy(self): return copy.deepcopy(self.legacy_config)

def adapt_config(config):
    c=copy.deepcopy(config); validate(c)
    e,el,cell,cv,r=(c[k] for k in ('electrolyte','electrode','cell','cv','redox'))
    def q(v,u,b=Basis.NONE): return Quantity(value=float(v),units=u,basis=b)
    source=Source(source_id='legacy_config',locator='supplied configuration',method='literal transcription',version='alpha')
    components=[Component(name=k,amount=q(v,'1',Basis(e['composition_basis']))) for k,v in sorted((e.get('components',{}) if e['type']=='microemulsion' else {}).items())]
    loading=None
    if 'redox_loading_mol_kg_mixture' in e: loading=q(e['redox_loading_mol_kg_mixture'],'mol/kg',Basis.MASS_LOADING)
    elif e['type']=='conventional': loading=q(e['redox_concentration_M'],'M',Basis.MIXTURE)
    elif 'redox_concentration_M_total' in e: loading=q(e['redox_concentration_M_total'],'M',Basis.MIXTURE)
    else: loading=q(e['nmpi_concentration_M_in_toluene'],'M',Basis.OIL)
    geom={k:q(obj[k],u) for obj,k,u in [(el,'radius_mm','mm'),(el,'width_mm','mm'),(el,'height_mm','mm'),(cell,'electrolyte_volume_mL','mL'),(cell,'diffusion_domain_um','um'),(cell,'electrode_spacing_mm','mm')] if k in obj and (obj is not el or (k=='radius_mm')==(el['geometry']=='planar_disk'))}
    from .coverage import parameter_coverage
    params=parameter_coverage(c)
    t=c.get('transport',{}); env={x['name']:float(x['fraction']) for x in (t.get('environments',[]) if t.get('mode')=='phase_resolved' else [])}
    ref=cv.get('reference_electrode','unspecified')
    return LegacyRequest(legacy_config=c,formulation=Formulation(components=components,temperature=q(e['temperature_K'],'K'),redox_loading=loading),experiment=Experiment(electrode_material=el.get('material','unspecified'),geometry=el['geometry'],reference_electrode=ref,start=q(cv['start_V'],'V'),vertex=q(cv['vertex_V'],'V'),end=q(cv['end_V'],'V'),scan_rate=q(cv['scan_rate_V_s'],'V/s'),cycles=int(cv.get('cycles',1)),geometry_inputs=geom,initial_reduced_fraction=r.get('initial_reduced_fraction')),reaction=Reaction(electrons=int(r['electrons']),reference_electrode=ref),phase=PhaseAssessment(transport_environment_fractions=env,electrode_environment=t.get('electrode_environment') if env else None,assumptions=['Configured environments are not observed phases.']),parameters=params,policy=RunPolicy(allow_exploratory=True))

def adapt_yaml(path): return adapt_config(load_config(path))

def adapt_result(result,run_id,parameters=None):
    if parameters is not None: parameters=parameters.validated_snapshot()
    def plain(v):
        if hasattr(v,'tolist'): return plain(v.tolist())
        if isinstance(v,dict): return {k:plain(x) for k,x in v.items()}
        if isinstance(v,(list,tuple)): return [plain(x) for x in v]
        return v
    return SimulationResultRecord(run_id=run_id,configuration_json=result.configuration_json,configuration_sha256=hashlib.sha256(result.configuration_json.encode()).hexdigest(),data=plain(result.data),numerical_quality=plain(result.numerical_quality),provenance=plain(result.provenance),parameters=parameters,readiness_reasons=['Legacy forward solve; typed parameters are audit metadata only, not resolved inputs; no independent experimental validation.'])

def run_legacy_request(request,run_id,mesh=None,dt=None):
    request=LegacyRequest.from_json(request.to_json())
    request.parameters.validated_snapshot()
    # Reject edited metadata rather than silently ignoring it or changing physics.
    if request.to_json()!=adapt_config(request.to_legacy()).to_json(): raise ValueError('legacy adapter metadata differs from original configuration')
    return adapt_result(run_simulation(request.to_legacy(),mesh=mesh,dt=dt),run_id,request.parameters)
