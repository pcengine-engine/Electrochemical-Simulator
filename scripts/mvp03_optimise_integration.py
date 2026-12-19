"""Execute deterministic optimiser against the actually verified Alpha reference."""
import json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from electrochem.model import load_config
from electrochem.verification import VerificationPolicy,VerificationRunner
from electrochem.optimisation import MeshOptimizer


def main():
    folder=ROOT/'reports/mvp03/verified_reference';report=json.loads((folder/'verification_report.json').read_text())
    label=report['reference_run'];raw=np.genfromtxt(folder/'runs'/label/'cv.csv',delimiter=',',names=True);results={label:{k:raw[k] for k in raw.dtype.names}}
    policy=VerificationPolicy.from_dict(report['policy']);config=load_config(ROOT/'examples/mvp03_alpha.yaml')
    candidates=[{'grid_points':n,'time_step_s':dt} for n in [120,240,480] for dt in [.01,.005,.000625]]
    (ROOT/'examples/mvp03_mesh_candidates.json').write_text(json.dumps(candidates,indent=2))
    optimiser=MeshOptimizer(config,policy,ROOT/'reports/mvp03/optimisation')
    actual=optimiser.optimise(candidates,report,results)
    first=actual.get('selection');print('First selection',actual['status'],first['configuration']['numerics'] if first else actual['reason'],flush=True)
    # Execute selection in a permuted candidate order using the same tested-run
    # cache; evidence is reused explicitly, and no new acceptance is invented.
    repeat=optimiser.optimise(list(reversed(candidates)),report,results)
    second=repeat.get('selection')
    stable=first is not None and second is not None and first['configuration_sha256']==second['configuration_sha256']
    # Restore original-order complete report and retain repeat result separately.
    (ROOT/'reports/mvp03/optimisation/optimisation_report.json').write_text(json.dumps(actual,indent=2))
    (ROOT/'reports/mvp03/optimisation/reversed_order_report.json').write_text(json.dumps(repeat,indent=2))
    check={'executed':True,'stable_under_candidate_permutation':stable,'first_status':actual['status'],'second_status':repeat['status'],'candidate_count':len(candidates),'selected_configuration_sha256':first['configuration_sha256'] if first else None,'cost_model':actual['cost_model'],'source':'actual tested candidate/control solves; repeat explicitly reuses identical-configuration run cache'}
    (ROOT/'reports/mvp03/optimisation/determinism_check.json').write_text(json.dumps(check,indent=2))
    assert actual['status']=='VERIFIED' and stable,check
    assert first['deterministic_work_units']==min(r['deterministic_work_units'] for r in actual['candidates'] if r['accepted'])
    refusal=MeshOptimizer(config,policy,ROOT/'reports/mvp03/optimisation_refusal').optimise([{'grid_points':10,'time_step_s':.2},{'grid_points':120,'time_step_s':.01,'kind':'graded'}],report,results)
    assert refusal['status']=='INCONCLUSIVE' and refusal['selection'] is None,refusal
    assert not any(c.get('accepted',False) for c in refusal['candidates'])
    # Execute independent nonlinear-tolerance controls with nonzero Ru/background.
    c=load_config(ROOT/'examples/mvp03_alpha.yaml');c['cell']['uncompensated_resistance_ohm']=500.;c['electrolyte']['background'].update(cathodic_onset_V=0.,cathodic_scale_A_m2=.1);c['electrode']['double_layer_capacitance_F_m2']=.2
    runner=VerificationRunner(c,policy,ROOT/'reports/mvp03/nonlinear_tolerance_demo');labels=[]
    for tol in policy.potential_root_tolerances_V:
        name=f'tolerance_{tol:g}';runner.evaluate(runner.physics.configuration(n=120,dt=.01,root_tol=tol),name);labels.append(name)
    study=runner._differences(labels,policy.nonlinear_fraction,'Isolated tolerance study with Ru=500 ohm, empirical background and constant Cdl; other independent studies not claimed for this illustrative configuration')
    (ROOT/'reports/mvp03/nonlinear_tolerance_demo/study.json').write_text(json.dumps({'study_scope':'NONLINEAR_TOLERANCE_ONLY','experimental_validation':False,**study},indent=2))
    assert study['status']=='VERIFIED',study
    print(json.dumps(check,indent=2));print('Nonzero-Ru/background tolerance study:',study['status'])

if __name__=='__main__':main()
