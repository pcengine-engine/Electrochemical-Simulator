"""Independently read saved arrays, budgets, unit conversions and exports."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from electrochem.model import area_m2,F
from electrochem.peaks import quantities,cycle_bounds
from electrochem.verification import source_hashes,physical_hash,certificate_status
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/mvp03_alpha'

def main():
    rows=[];failures=[]
    gate=certificate_status('reports/mvp03/acceptance_results.json')
    if not gate['passed']:failures.append(gate['reason'])
    for folder in sorted((OUT/'literature_runs').iterdir()):
        if not (folder/'comparison.json').exists():continue
        checks=[]
        def check(name,value):
            checks.append({'check':name,'passed':bool(value)})
            if not value:failures.append(folder.name+': '+name)
        report=json.loads((folder/'verification_report.json').read_text());p=report['policy']
        check('current_source',report['provenance']['source_sha256']==source_hashes())
        comparison=json.loads((folder/'comparison.json').read_text())
        extension=None
        if (folder/'spatial_refinement/verification_addendum.json').exists():
            extension=json.loads((folder/'spatial_refinement/verification_addendum.json').read_text())
            check('refined_spatial_addendum_current_and_passed',extension['status']=='VERIFIED' and extension['source_sha256']==source_hashes())
            for q,est in extension['spatial']['qois'].items():
                values=est['values'];order=est['observed_order']
                independent_coarse=1.25*abs(values[-1]-values[-2])/(1-2**(-order)) if order else float('inf')
                check('coarse_side_GCI_at_960_'+q,est['accepted'] and np.isclose(est['gci_absolute'],independent_coarse,rtol=1e-10,atol=1e-25))
        check('all_independent_studies_passed',comparison['numerical_status']=='VERIFIED' and (report['status']=='VERIFIED' or (extension is not None and extension['status']=='VERIFIED')))
        check('unchanged_acceptance_targets',p['current_spatial_gci']==.01 and p['temporal_fraction']==.005 and p['domain_fraction']==.005 and p['potential_tolerance_V']==.001 and p['conservation_tolerance']==1e-6 and p['cycle_index']==3)
        dx=[report['runs'][label]['dx_m'] for label in report['domain']['labels']]
        check('domain_preserves_dx',np.allclose(dx,dx[0],rtol=1e-13,atol=0))
        for kind in ['spatial','temporal']:
            a,b=[report['runs'][label]['qois'] for label in report[kind]['labels'][-2:]]
            check(kind+'_fine_peak_potential_variation_le_1mV',all(abs(a[q]-b[q])<=.001 for q in ['anodic_potential_V','cathodic_potential_V']))
        datasets=[(label,record,folder/'runs'/label) for label,record in report['runs'].items()]
        if extension is not None:datasets.append(('space_N1920',extension['extra_run'],folder/'spatial_refinement/runs/space_N1920'))
        for label,record,dataset in datasets:
            r=dict(np.load(dataset/'result.npz',allow_pickle=False));c=record['configuration'];A=area_m2(c['electrode']);q,peaks=quantities(r,cycle_index=3)
            check(label+': frozen_physics',physical_hash(c)==report['physical_config_sha256'])
            check(label+': peak_and_charge_export',all(q[k] is not None and np.isclose(q[k],record['qois'][k],rtol=1e-11,atol=1e-20) for k in q))
            check(label+': finite_current_and_current_sum',np.isfinite(r['current_A']).all() and np.allclose(r['current_A'],r['faradaic_current_A']+r['background_current_A']+r['capacitive_current_A'],rtol=1e-12,atol=1e-20))
            check(label+': inventory_conservation',np.max(abs(r['total_inventory_mol']+r['chemical_loss_inventory_mol']-r['total_inventory_mol'][0]))/r['total_inventory_mol'][0]<=1e-6)
            ne=c['redox']['electrons'];charge=-np.sum(r['faradaic_current_A'][1:]*np.diff(r['time_s']))/(ne*F)
            delta=r['reduced_inventory_mol'][-1]-r['reduced_inventory_mol'][0]+r['chemical_loss_inventory_mol'][-1]
            check(label+': independent_flux_charge_balance',abs(charge-delta)/r['total_inventory_mol'][0]<=1e-6)
            eps=np.array([x['fraction'] for x in c['transport']['environments']]);dx=record['dx_m'];profile_inventory=np.sum(r['phase_profiles']*eps[None,None,:,None],axis=(1,2,3))*A*dx
            indices=np.searchsorted(r['time_s'],r['profile_time_s'])
            check(label+': concentration_profiles_match_inventory_and_units',np.allclose(profile_inventory,r['total_inventory_mol'][indices],rtol=1e-11,atol=1e-25))
            check(label+': cell_center_boundary_geometry',abs(r['x_m'][0]-dx/2)<1e-16 and abs(r['x_m'][-1]-(c['cell']['diffusion_domain_um']*1e-6-dx/2))<1e-16)
        raw=np.genfromtxt(folder/'third_cycle_cv.csv',delimiter=',',names=True)
        ref=dict(np.load(folder/'runs'/report['reference_run']/'result.npz',allow_pickle=False));start,end=cycle_bounds(ref,3)
        check('third_cycle_CSV_equals_actual_solver_arrays',all(np.array_equal(raw[k],ref[k][start:end+1]) for k in raw.dtype.names))
        rows.append({'case_rate':folder.name,'checks':checks,'passed':all(x['passed'] for x in checks)})
    # Controls receive an independent audit too; no reliance on just candidate residuals.
    controls=[]
    for path in sorted((OUT/'reference_qualification/optimisation/tested_runs').glob('*/run.json')):
        record=json.loads(path.read_text());r=np.genfromtxt(path.parent/'cv.csv',delimiter=',',names=True);res=record['residuals']
        ok=all(res[k]<=1e-6 for k in ['mass_balance_scaled','redox_charge_residual_scaled']) and all(res[k]<=1e-8 for k in ['bv_residual_scaled','linear_residual_scaled','face_residual_scaled']) and res['iR_residual_V']<=1e-9
        ok=ok and all(np.isclose(np.max(abs(r[k][1:])),v,rtol=1e-12,atol=1e-25) for k,v in res.items())
        controls.append({'run':record['label'],'passed':bool(ok)})
        if not ok:failures.append('optimisation control '+record['label'])
    if len(rows)!=18:failures.append(f'Only {len(rows)}/18 requested jobs available')
    result={'status':'PASSED' if not failures else 'FAILED','saved_dataset_jobs_checked':len(rows),'literature_checks':rows,'candidate_and_control_residual_checks':controls,'acceptance_certificate':gate,'failures':failures,'experimental_accuracy':'NOT_VALIDATED','command':'.venv/bin/python scripts/check_alpha_evidence.py'}
    (OUT/'independent_export_evidence_audit.json').write_text(json.dumps(result,indent=2));print(json.dumps({'status':result['status'],'jobs':len(rows),'optimiser_runs_checked':len(controls),'failures':failures},indent=2));return 0 if not failures else 1
if __name__=='__main__':raise SystemExit(main())
