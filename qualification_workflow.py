"""Application orchestration: actual verification, selection and exported solves.

No literature targets enter numerical qualification. A qualified reference does
not qualify an arbitrary forward mesh. The selected configuration is solved
again for its own export and retains the exact optimiser evidence.
"""
import copy,hashlib,io,json,zipfile
from dataclasses import asdict
from pathlib import Path
from electrochem.alpha import run_simulation
from electrochem.model import save_outputs
from electrochem.registry import save_registry
from electrochem.verification import VerificationRunner,VerificationPolicy,canonical,provenance
from electrochem.optimisation import MeshOptimizer


def configuration_digest(config):
    return hashlib.sha256(canonical(config).encode()).hexdigest()


def bundle_directory(folder):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(Path(folder).rglob('*')):
            if p.is_file():z.write(p,p.relative_to(folder))
    return buffer.getvalue()


def forward_export(config,folder,quality=None):
    result=run_simulation(config)
    out=Path(folder);out.mkdir(parents=True,exist_ok=True)
    save_outputs(result.data,out,config)
    exported_quality=copy.deepcopy(quality or result.numerical_quality)
    exported_quality['generic_diagnostics_file']='generic_diagnostics.json'
    if exported_quality.get('status')=='NUMERICALLY_VERIFIED':
        from electrochem.peaks import quantities
        cycle=int(exported_quality['analysis_cycle_index'])
        coordinate=exported_quality['verification_policy']['potential_coordinate']
        qois,peaks=quantities(result.data,potential_key=coordinate,cycle_index=cycle)
        metrics={'analysis_scope':'qualification_selected_cycle','cycle_index':cycle,'potential_coordinate':coordinate,'method':'resolution_aware_local_quadratic_time','qois':qois,'peaks':peaks,'configuration_sha256':configuration_digest(config)}
        (out/'qualification_cycle_metrics.json').write_text(json.dumps(metrics,indent=2,allow_nan=False))
        exported_quality['qualification_metrics_file']='qualification_cycle_metrics.json'
    (out/'numerical_quality.json').write_text(json.dumps(exported_quality,indent=2,allow_nan=False))
    (out/'run_provenance.json').write_text(json.dumps({**result.provenance,'configuration_sha256':configuration_digest(config),'workflow_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},indent=2))
    return result.data


def qualify(config,folder,policy=None,candidates=None):
    """Freeze inputs, independently verify, select a tested mesh and export it.

    FAILED/INCONCLUSIVE studies retain evidence and never create a verified
    forward export. An explicit UI action starts this potentially expensive job.
    """
    c=copy.deepcopy(config);out=Path(folder);out.mkdir(parents=True,exist_ok=True)
    p=policy or VerificationPolicy()
    if candidates is None:
        candidates=[{'grid_points':n,'time_step_s':dt} for n in [120,240,480] for dt in [.01,.005,.000625]]
    request={'configuration':c,'configuration_sha256':configuration_digest(c),'policy':asdict(p),'candidates':candidates,'provenance':provenance()}
    (out/'qualification_request.json').write_text(json.dumps(request,indent=2,allow_nan=False))
    save_registry(out/'equation_registry.yaml')
    runner=VerificationRunner(c,p,out/'verification');reference=runner.run()
    response={'status':reference['status'],'configuration_sha256':request['configuration_sha256'],'reference_status':reference['status'],'analysis_cycle_index':p.cycle_index,'experimental_accuracy':'NOT_VALIDATED'}
    if reference['status']=='VERIFIED':
        optimisation=MeshOptimizer(c,p,out/'optimisation').optimise(candidates,reference,runner.results)
        response.update(status=optimisation['status'],optimisation_status=optimisation['status'],reason=optimisation['reason'])
        if optimisation.get('selection'):
            selected=optimisation['selection']['configuration']
            quality={'status':'NUMERICALLY_VERIFIED','scope':'Selected tested configuration, conditional engineering estimates under saved numerical policy','experimental_accuracy':'NOT_VALIDATED','selected_configuration_sha256':configuration_digest(selected),'analysis_cycle_index':p.cycle_index,'verification_policy':asdict(p)}
            forward_export(selected,out/'selected',quality)
            response['selected_configuration_sha256']=configuration_digest(selected)
    else:response['reason']=reference.get('reasons',[])
    (out/'qualification_report.json').write_text(json.dumps(response,indent=2,allow_nan=False))
    return response
