"""Derive additional diagnostics from executed runs; does not rerun or refit."""
import csv,hashlib,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from electrochem.model import load_config,simulate,diagnostics,F,R,area_m2,effective_uncompensated_resistance
OUT=ROOT/'results/peng_audit'


def main():
    convergence=json.loads((OUT/'convergence.json').read_text());eq=[];comparison=[];limits=[]
    for name in 'ACE':
        c=load_config(ROOT/f'benchmarks/peng2021/case_{name}.json');A=area_m2(c['electrode']);ru=c['cell']['uncompensated_resistance_ohm']
        fine=OUT/f'cases/{name}/finest';r=np.genfromtxt(fine/'cv.csv',delimiter=',',names=True)
        flux=-r['faradaic_current_A'][1:]/(F*A);eta=r['interface_potential_V'][1:]-c['redox']['formal_potential_V'];beta=F/(R*c['electrolyte']['temperature_K']);alpha=c['electrode']['transfer_coefficient'];k0=c['electrode']['electron_transfer_k0_m_s']
        reduction=k0*r['surface_oxidized_mol_m3'][1:]*np.exp(np.clip(-alpha*beta*eta,-80,80));oxidation=k0*r['surface_reduced_mol_m3'][1:]*np.exp(np.clip((1-alpha)*beta*eta,-80,80));residual=flux-(reduction-oxidation)
        scale=max(float(np.max(abs(flux))),1e-30)
        eq.append({'case':name,'BV_absolute_flux_residual_max_mol_m2_s':float(np.max(abs(residual))),'BV_residual_L2_relative_to_flux_L2':float(np.linalg.norm(residual)/np.linalg.norm(flux)),'BV_residual_max_relative_to_max_flux':float(np.max(abs(residual))/scale),'initial_sample_excluded':'Initial r=0 is prescribed; kinetic consistency is checked for all positive-time samples.'})
        def read(boundary,n,dt):
            return np.genfromtxt(OUT/f'cases/{name}/{boundary}_N{n}_dt{dt:g}/cv.csv',delimiter=',',names=True)
        # Relative L2 of successive runs, not error to an exact solution.
        for family,coarse,finer in [('space_60_to_120',read('linear_face',60,.05),read('linear_face',120,.05)),('space_120_to_240',read('linear_face',120,.05),r),('time_0.5_to_0.25',read('linear_face',240,.5),read('linear_face',240,.25)),('time_0.25_to_0.1',read('linear_face',240,.25),read('linear_face',240,.1)),('time_0.1_to_0.05',read('linear_face',240,.1),r)]:
            pred=np.interp(coarse['time_s'],finer['time_s'],finer['current_A']);l2=float(np.linalg.norm(coarse['current_A']-pred)/np.linalg.norm(pred))
            def dp(data):
                return diagnostics({'potential_V':data['interface_potential_V'],'current_A':data['current_A']},1e-10)['peak_separation_V']
            delta=abs(dp(coarse)-dp(finer)) if dp(coarse) is not None and dp(finer) is not None else None
            limits.append({'case':name,'successive_refinement':family,'relative_L2_current_difference':l2,'interface_peak_separation_change_V':delta,'assessment_target_current_1_percent':l2<.01,'assessment_target_separation_1mV':delta is not None and delta<=.001,'assessment_note':'Reporting targets assess resolution, not an exact-solution error bound; these are not pre-registered experimental acceptance tests.'})
        for mode,folder in [('supplied_EIS','finest'),('conductivity_slab','conductivity_slab')]:
            path=OUT/f'cases/{name}/{folder}';rr=np.genfromtxt(path/'cv.csv',delimiter=',',names=True);cfg=json.loads((path/'config.json').read_text());data={k:rr[k] for k in rr.dtype.names}
            da=diagnostics(data,1e-10);data['potential_V']=rr['interface_potential_V'];di=diagnostics(data,1e-10)
            comparison.append({'case':name,'resistance_path':mode,'Ru_ohm':effective_uncompensated_resistance(cfg),'anodic_mA_cm2':da['anodic_peak_A']/A*.1,'cathodic_mA_cm2':da['cathodic_peak_A']/A*.1,'separation_applied_V':da['peak_separation_V'],'separation_interface_V':di['peak_separation_V'],'validation_status':'conditional; source CV already iR-corrected and raw compensation protocol missing'})
    for filename,data in [('successive_refinement.csv',limits),('resistance_path_comparison.csv',comparison)]:
        with (OUT/filename).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n');w.writeheader();w.writerows(data)
    (OUT/'equation_residuals.json').write_text(json.dumps(eq,indent=2))
    (OUT/'resolution_assessment.json').write_text(json.dumps(limits,indent=2))
    # Inventory existing benchmark artifacts instead of presenting them as Peng data.
    prior=[]
    for rel in ['scripts/verify_mvp02.py','results/mvp02/reversible_benchmark/cv.csv','results/mvp02/reversible_benchmark/config.json','results/mvp02/verification.json','examples/synthetic_mvp02/scan_0.csv']:
        p=ROOT/rel;prior.append({'path':rel,'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'kind':'existing synthetic/numerical verification, NOT Peng experimental A/C/E'})
    (OUT/'prior_artifact_inventory.json').write_text(json.dumps(prior,indent=2))
    print(json.dumps({'BV_residuals':eq,'successive_refinement':limits,'resistance_paths':comparison},indent=2))

if __name__=='__main__':main()
