"""Frozen-parameter Borah/Hughson/Nann Figure-2 replay; no calibration.
Run from project root: .venv/bin/python scripts/qualify_borah_benchmarks.py
--case and --rate permit bounded jobs. --resume reuses matching saved executions.
"""
import argparse,copy,csv,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from electrochem.model import load_config,area_m2
from electrochem.verification import VerificationRunner,VerificationPolicy,source_hashes,canonical
from electrochem.peaks import cycle_bounds
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/mvp03_alpha';BENCH=ROOT/'benchmarks/borah2021'
CASES={'ME2':{'D_cm2_s':3.74e-7,'k0_cm_s':1.23e-3,'conductivity_mS_cm':7.51,'mass_fractions':{'toluene':.032,'water':.821,'SDS':.049,'butanol':.098},'vertex_V':.6},'ME2h':{'D_cm2_s':3.53e-6,'k0_cm_s':1.43e-3,'conductivity_mS_cm':6.72,'mass_fractions':{'toluene':.310,'water':.400,'SDS':.097,'butanol':.193},'vertex_V':.8},'ME3':{'D_cm2_s':5.35e-8,'k0_cm_s':6.80e-3,'conductivity_mS_cm':11.05,'mass_fractions':{'toluene':.013,'water':.720,'Triton_X100':.267},'vertex_V':.7}}
RATES=[10,25,50,100,250,500]

def config_for(name,rate):
    p=CASES[name];c=load_config(ROOT/'examples/mvp03_alpha.yaml');v=rate/1000.;D=p['D_cm2_s']*1e-4
    c['name']=f'Borah 2021 {name} {rate} mV/s — conditional literature replay, not independent experimental validation'
    c['electrolyte'].update(type='microemulsion',composition_basis='mass_fraction',components=p['mass_fractions'],redox_concentration_M_total=.010,redox_species='ferrocene/ferrocenium',conductivity_S_m=p['conductivity_mS_cm']*.1)
    c['electrolyte'].pop('redox_concentration_M',None)
    c['redox'].update(initial_state='reduced',initial_reduced_fraction=1.,formal_potential_V=.30,diffusion_oxidized_m2_s=D,diffusion_reduced_m2_s=D)
    c['electrode'].update(material='glassy carbon',radius_mm=1.5,electron_transfer_k0_m_s=p['k0_cm_s']*.01)
    c['cv'].update(start_V=-.1,vertex_V=p['vertex_V'],end_V=-.1,scan_rate_V_s=v,cycles=3,reference_electrode='Ag/AgCl, saturated KCl (source scale; no conversion)')
    total_time=6*(p['vertex_V']+.1)/v
    c['cell']['diffusion_domain_um']=6*np.sqrt(D*total_time)*1e6
    c['numerics'].update(grid_points=960,time_step_s=.0001/v)
    c['transport']['environments'][0].update(diffusion_oxidized_m2_s=D,diffusion_reduced_m2_s=D)
    c['parameter_provenance']={'source':'https://arxiv.org/abs/2106.10791','source_tables':'Table 1 mass recipes/conductivities; Table 2 apparent D and k0; SI electrochemical methods','literature_supplied':{'D_cm2_s':p['D_cm2_s'],'k0_cm_s':p['k0_cm_s'],'bulk_concentration_M':.010,'temperature_K':298.15,'disk_diameter_mm':3,'reference':'Ag/AgCl sat KCl','analysis_cycle':3,'instrument_iR_compensation_percent':85},'assumed':{'D_oxidized_equals_D_reduced':True,'formal_potential_V':.30,'formal_potential_note':'Common illustrative value fixed before comparisons; not fitted or inferred from target peaks','alpha':.5,'effective_remaining_Ru_ohm':0.,'Ru_note':'Residual uncompensated resistance and instrument control details unavailable; zero is a conditional omission, not a source measurement','double_layer_F_m2':0.,'single_effective_bulk_environment':True,'10mM_interpreted_as_total_bulk_concentration':True,'initial_state':'all ferrocene reduced','cell_volume_mL':20},'derived':{'D_m2_s':D,'k0_m_s':p['k0_cm_s']*.01,'domain_um':c['cell']['diffusion_domain_um'],'domain_rule':'6 sqrt(D × duration of all three cycles); checked independently at fixed dx'},'fitted_in_this_audit':False,'validation_caveat':'D and k0 were inferred by source authors from these CVs; comparisons are conditional replays, not independent property validation. No composition-to-property prediction.'}
    return c


class CompactRunner(VerificationRunner):
    """Retain actual full results as compressed NPZ instead of duplicate CSVs."""
    def evaluate(self,c,label):
        folder=self.output;self.output=None
        try:record,r=super().evaluate(c,label)
        finally:self.output=folder
        if folder:
            out=folder/'runs'/label;out.mkdir(parents=True,exist_ok=True)
            (out/'run.json').write_text(json.dumps(record,indent=2,allow_nan=False))
            np.savez_compressed(out/'result.npz',**{k:np.asarray(v) for k,v in r.items()})
        return record,r


def observed_peaks(case,rate,area):
    a=np.genfromtxt(BENCH/'digitized'/f'{case}_{rate}mV_s.csv',delimiter=',',names=True)
    density=a['current_density_mA_cm2'];p=a['potential_V_vs_AgAgCl'];ia=int(np.argmax(density));ic=int(np.argmin(density))
    # Do not synthesize time stamps from figure coordinates or fit an E0.
    return {'anodic_peak_A':float(density[ia]*area*10),'cathodic_peak_A':float(density[ic]*area*10),'anodic_potential_V':float(p[ia]),'cathodic_potential_V':float(p[ic]),'peak_separation_V':float(p[ia]-p[ic])},a


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=CASES);parser.add_argument('--rate',type=int,choices=RATES);parser.add_argument('--resume',action='store_true');args=parser.parse_args()
    jobs=OUT/'literature_runs';jobs.mkdir(parents=True,exist_ok=True);(BENCH/'configs').mkdir(exist_ok=True)
    (BENCH/'tabulated_parameters.json').write_text(json.dumps({'source':'https://arxiv.org/abs/2106.10791','tables':[1,2],'cases':CASES,'mass_basis_preserved':True,'independent_validation':False},indent=2))
    for name in ([args.case] if args.case else CASES):
        for rate in ([args.rate] if args.rate else RATES):
            label=f'{name}_{rate}mV_s';folder=jobs/label;c=config_for(name,rate);v=rate/1000.
            policy=VerificationPolicy(time_steps_s=tuple(x/v for x in [.0008,.0004,.0002,.0001]),spatial_dt_s=.0001/v,cycle_index=3)
            spec={'config':c,'policy':policy.__dict__,'source_sha256':source_hashes(),'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
            path=folder/'verification_report.json';reuse=False
            if args.resume and path.is_file() and (folder/'request.json').is_file():
                reuse=canonical(json.loads((folder/'request.json').read_text()))==canonical(spec)
            folder.mkdir(parents=True,exist_ok=True);(BENCH/'configs'/(label+'.json')).write_text(json.dumps(c,indent=2));(folder/'request.json').write_text(json.dumps(spec,indent=2))
            if reuse:
                report=json.loads(path.read_text());ref=report['reference_run'];r=dict(np.load(folder/'runs'/ref/'result.npz',allow_pickle=False));print(label,'REUSED_MATCHING_EXECUTION',report['status'],flush=True)
            else:
                runner=CompactRunner(c,policy,folder);report=runner.run()
                if 'reference_run' not in report:print(label,'FAILED',report.get('reasons'),flush=True);continue
                ref=report['reference_run'];r=runner.results[ref];print(label,'EXECUTED',report['status'],flush=True)
            obs,trace=observed_peaks(name,rate,area_m2(c['electrode']));pred=report['runs'][ref]['qois']
            errors={}
            for q in obs:
                if pred[q] is None:errors[q]={'status':'UNRESOLVED'};continue
                diff=pred[q]-obs[q];errors[q]={'predicted':pred[q],'figure_derived':obs[q],'signed_error':diff,'absolute_error':abs(diff),'relative_magnitude_error_percent':100*(abs(pred[q])-abs(obs[q]))/abs(obs[q]) if q.endswith('_A') else None}
            comparison={'case':name,'scan_rate_mV_s':rate,'numerical_status':report['status'],'experimental_validation_status':'CONDITIONAL_REPLAY_NOT_INDEPENDENT_VALIDATION','errors':errors,'observed_source':'Figure 2 vector traces; digitization_provenance.json','no_parameter_fitting':True,'missing_inputs':['independent E0','residual Ru after 85% compensation','individual Ox/Red diffusivities','raw blank-corrected CV and acquisition metadata','experimental uncertainty'],'numerical_uncertainty':{k:report[k] for k in ['spatial','temporal','domain','nonlinear']},'configuration_sha256':hashlib.sha256(canonical(c).encode()).hexdigest()}
            (folder/'comparison.json').write_text(json.dumps(comparison,indent=2,allow_nan=False))
            start,end=cycle_bounds(r,3)
            # Export actual third-cycle arrays; full three-cycle traces remain in NPZ.
            keys=['time_s','potential_V','interface_potential_V','current_A','faradaic_current_A']
            with (folder/'third_cycle_cv.csv').open('w',newline='') as f:
                w=csv.writer(f,lineterminator='\n');w.writerow(keys);w.writerows(zip(*(r[k][start:end+1] for k in keys)))
            fig,ax=plt.subplots(figsize=(6.5,4.5));ax.plot(trace['potential_V_vs_AgAgCl'],trace['current_density_mA_cm2'],label='Published Figure 2 (vector extraction)',lw=1.2);ax.plot(r['potential_V'][start:end+1],r['current_A'][start:end+1]/(area_m2(c['electrode'])*10),label='Predicted third cycle (fixed assumptions)',lw=1.2)
            ax.set(xlabel='Potential / V vs Ag/AgCl (sat KCl)',ylabel='Current density / mA cm⁻²',title=f'{name}, {rate} mV/s — numerical {report["status"]}');ax.legend(fontsize=8);fig.tight_layout();fig.savefig(OUT/'CV_COMPARISON_PLOTS'/(label+'.png'),dpi=160);plt.close(fig)
            # Independent fine-level differences, alongside GCI; never replace inconclusive GCI.
            variations={}
            for kind in ['spatial','temporal']:
                labels=report[kind]['labels'][-2:];a,b=[report['runs'][x]['qois'] for x in labels]
                variations[kind]={q:abs(a[q]-b[q]) if a[q] is not None and b[q] is not None else None for q in ['anodic_potential_V','cathodic_potential_V']}
            (folder/'fine_level_potential_variation.json').write_text(json.dumps(variations,indent=2))
    comparisons=[]
    for p in sorted(jobs.glob('*/comparison.json')):comparisons.append(json.loads(p.read_text()))
    (OUT/'literature_comparisons.json').write_text(json.dumps(comparisons,indent=2))
    with (OUT/'literature_peak_errors.csv').open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n');w.writerow(['case','scan_rate_mV_s','qoi','predicted','figure_derived','signed_error','relative_magnitude_error_percent','numerical_status','validation_status'])
        for row in comparisons:
            for q,e in row['errors'].items():w.writerow([row['case'],row['scan_rate_mV_s'],q,e.get('predicted'),e.get('figure_derived'),e.get('signed_error'),e.get('relative_magnitude_error_percent'),row['numerical_status'],row['experimental_validation_status']])
    print('Saved comparison jobs:',len(comparisons),flush=True)
if __name__=='__main__':main()
