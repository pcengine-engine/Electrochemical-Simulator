"""Extend inconclusive spatial studies while retaining the original 960-cell reference.

One extra N=1920 solve establishes a four-level 240/480/960/1920 range.
Coarse-side GCI is explicitly evaluated at N=960. Time/domain studies already
hold that same N=960 or dx960 fixed. No physical parameter or threshold changes.
"""
import argparse,copy,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from electrochem.convergence import richardson,curve_gci
from electrochem.verification import VerificationPolicy,canonical,source_hashes,certificate_status
from scripts.qualify_borah_benchmarks import CompactRunner
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/mvp03_alpha'
_integral=np.trapezoid if hasattr(np,'trapezoid') else np.trapz


def coarse_side_estimates(records,arrays,scales,policy):
    """Evaluate the penultimate/reference grid, not just the new finest grid."""
    qois={};ratio=scales[-2]/scales[-1]
    for q in records[0]['qois']:
        est=richardson([r['qois'][q] for r in records],scales,policy.order_relative_tolerance)
        absolute=q.endswith('_V');limit=policy.potential_tolerance_V if q.endswith('_potential_V') else (policy.separation_tolerance_V if q=='peak_separation_V' else policy.current_spatial_gci)
        if est['status']=='ASYMPTOTIC':
            # |e_coarse| = r^p |e_fine| under the same asymptotic model.
            error=est['gci_absolute']*ratio**est['observed_order'];relative=error/abs(records[-2]['qois'][q])
            evaluated={**est,'fine_grid_gci_absolute':est['gci_absolute'],'fine_grid_gci_relative':est['gci_relative'],'gci_absolute':error,'gci_relative':relative,'reference_grid_cells':records[-2]['configuration']['numerics']['grid_points'],'gci_evaluation':'coarse_side_at_original_960_reference','coarse_factor':ratio**est['observed_order']}
            accepted=(error if absolute else relative)<=limit
        else:evaluated=est;accepted=False
        evaluated.update(accepted=bool(accepted),acceptance_limit=limit,limit_kind='absolute_V' if absolute else 'relative',values=[r['qois'][q] for r in records]);qois[q]=evaluated
    curve=curve_gci(arrays,scales,policy.order_relative_tolerance)
    if curve['status']=='ASYMPTOTIC':
        fine_norm=np.sqrt(_integral(arrays[-1]['current_A']**2,arrays[-1]['time_s']));ref_norm=np.sqrt(_integral(arrays[-2]['current_A']**2,arrays[-2]['time_s']))
        curve['fine_grid_gci_relative']=curve['gci_relative'];curve['gci_relative']*=float(fine_norm/ref_norm)*ratio**curve['observed_order'];curve['gci_evaluation']='coarse_side_at_original_960_reference'
    curve.update(acceptance_limit=policy.curve_fraction,accepted=curve['status']=='ASYMPTOTIC' and curve.get('gci_relative',float('inf'))<=policy.curve_fraction)
    return {'status':'VERIFIED' if all(x['accepted'] for x in qois.values()) and curve['accepted'] else 'INCONCLUSIVE','qois':qois,'full_curve':curve,'spatial_cells':[r['configuration']['numerics']['grid_points'] for r in records],'refinement_scales':scales,'reference_grid_cells':960,'note':'Original N120 evidence retained; stable-order range refined without changing tolerance. Error estimates explicitly evaluated at original N960, matching unchanged time/domain reference.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    for name in ['ME3_50mV_s','ME3_100mV_s']:
        folder=OUT/'literature_runs'/name;base=json.loads((folder/'verification_report.json').read_text());policy=VerificationPolicy.from_dict(base['policy']);output=folder/'spatial_refinement';output.mkdir(exist_ok=True)
        c=copy.deepcopy(base['runs']['space_N960']['configuration']);c['numerics']['grid_points']=1920
        request={'configuration':c,'source_sha256':source_hashes(),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        reuse=args.resume and (output/'request.json').exists() and canonical(json.loads((output/'request.json').read_text()))==canonical(request) and (output/'runs/space_N1920/run.json').exists()
        (output/'request.json').write_text(json.dumps(request,indent=2))
        if reuse:
            extra=json.loads((output/'runs/space_N1920/run.json').read_text());r=dict(np.load(output/'runs/space_N1920/result.npz',allow_pickle=False))
        else:
            runner=CompactRunner(c,policy,output);extra,r=runner.evaluate(c,'space_N1920')
        records=[base['runs'][f'space_N{n}'] for n in [240,480,960]]+[extra]
        arrays=[dict(np.load(folder/'runs'/f'space_N{n}'/'result.npz',allow_pickle=False)) for n in [240,480,960]]+[r]
        spatial=coarse_side_estimates(records,arrays,[x['dx_m'] for x in records],policy)
        residuals=extra['residuals'];resok=all(residuals[k]<=policy.equation_tolerance for k in ['bv_residual_scaled','linear_residual_scaled','face_residual_scaled']) and all(residuals[k]<=policy.conservation_tolerance for k in ['mass_balance_scaled','redox_charge_residual_scaled']) and residuals['iR_residual_V']<=policy.electrical_tolerance_V
        potential_variation={q:abs(extra['qois'][q]-records[-2]['qois'][q]) for q in ['anodic_potential_V','cathodic_potential_V']}
        gate=certificate_status(policy.certificate_path)
        passed=spatial['status']=='VERIFIED' and all(base[k]['status']=='VERIFIED' for k in ['temporal','domain','nonlinear']) and not base['residual_failures'] and resok and all(v<=policy.potential_tolerance_V for v in potential_variation.values()) and gate['passed'] and base['provenance']['source_sha256']==source_hashes()
        result={'status':'VERIFIED' if passed else 'INCONCLUSIVE','original_status':base['status'],'original_report':'../verification_report.json','source_sha256':source_hashes(),'acceptance_gates':gate,'original_reference_run':'space_N960','spatial':spatial,'temporal':base['temporal'],'domain':base['domain'],'nonlinear':base['nonlinear'],'extra_run':extra,'extra_residuals_passed':bool(resok),'reference_vs_finer_peak_potential_variation_V':potential_variation,'physics_unchanged':True,'acceptance_thresholds_unchanged':True,'additional_execution_reused':bool(reuse),'experimental_accuracy':'NOT_VALIDATED'}
        (output/'verification_addendum.json').write_text(json.dumps(result,indent=2,allow_nan=False))
        comp=json.loads((folder/'comparison.json').read_text());comp.update(numerical_status=result['status'],original_numerical_status=base['status'],numerical_verification_basis='spatial_refinement/verification_addendum.json');comp['numerical_uncertainty']['spatial']=spatial
        (folder/'comparison.json').write_text(json.dumps(comp,indent=2,allow_nan=False))
        print(name,result['status'],'extra execution reused:',reuse,flush=True)
        for q,x in spatial['qois'].items():
            if not x['accepted']:print(q,x,flush=True)
    return 0
if __name__=='__main__':raise SystemExit(main())
