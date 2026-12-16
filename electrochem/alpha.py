"""Backwards-compatible Alpha forward API; simulation alone is UNVERIFIED."""
import copy
from dataclasses import dataclass
from .model import simulate,validate
from .verification import canonical,provenance


@dataclass
class SimulationResult:
    configuration_json: str
    data: dict
    numerical_quality: dict
    provenance: dict


def run_simulation(config,mesh=None,dt=None):
    """Run a forward solve with mandatory diagnostics; no disabling switch."""
    c=copy.deepcopy(config)
    if mesh is not None:
        if isinstance(mesh,dict):
            if mesh.get('kind','uniform')!='uniform':raise NotImplementedError('Graded meshes are not implemented or verified in this Alpha')
            n=mesh['cells']
        else:n=mesh
        if int(n)!=n:raise ValueError('Mesh cells must be integer')
        c.setdefault('numerics',{})['grid_points']=int(n)
    if dt is not None:c.setdefault('numerics',{})['time_step_s']=float(dt)
    validate(c);result=simulate(c)
    return SimulationResult(canonical(c),result,{'status':'UNVERIFIED','reason':'A forward solve does not establish independent grid/time/domain accuracy; run VerificationRunner','diagnostics_enabled':True,'experimental_accuracy':'NOT_VALIDATED'},provenance())
