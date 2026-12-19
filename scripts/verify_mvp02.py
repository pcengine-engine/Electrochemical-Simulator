"""Generate reproducible verification evidence and explicitly synthetic examples.
Run from the project root: .venv/bin/python scripts/verify_mvp02.py
"""
import copy,csv,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from electrochem.model import load_config,simulate,save_outputs,diagnostics,F,area_m2
from electrochem.report import balance
from electrochem.inference import joint_fit,calibrate_conductivity
from electrochem.constitutive import conductivity_from_ions


def csv_out(path,r):
    keys=['time_s','potential_V','current_A']
    with path.open('w',newline='') as f:
        w=csv.writer(f);w.writerow(keys);w.writerows(zip(*(r[k] for k in keys)))


def main():
    out=Path('results/mvp02');out.mkdir(parents=True,exist_ok=True)
    c=load_config('examples/nmpi_mvp02.yaml')
    runs={};metrics={}
    for label,n,dt in [('coarse',80,.1),('space_refined',160,.1),('time_refined',160,.05)]:
        cfg=copy.deepcopy(c);cfg['numerics'].update(grid_points=n,time_step_s=dt)
        r=simulate(cfg);runs[label]=r
        metrics[label]={'grid_cells':n,'maximum_time_step_s':dt,'mass_balance_relative_error':balance(r),'peak_magnitude_A':float(max(abs(r['current_A'])))}
    a,b,d=(runs[k] for k in ['coarse','space_refined','time_refined'])
    metrics['space_relative_L2_current']=float(np.linalg.norm(a['current_A']-b['current_A'])/np.linalg.norm(b['current_A']))
    pred=np.interp(b['time_s'],d['time_s'],d['current_A'])
    metrics['time_relative_L2_current']=float(np.linalg.norm(pred-b['current_A'])/np.linalg.norm(pred))
    bench=load_config('examples/conventional.yaml');bench['electrode']['electron_transfer_k0_m_s']=.01;bench['numerics'].update(grid_points=800,time_step_s=.005)
    bench['transport']={'mode':'phase_resolved','reference_environment':'bulk','electrode_environment':'bulk','environments':[{'name':'bulk','fraction':1.,'partition_oxidized':1.,'partition_reduced':1.,'diffusion_oxidized_m2_s':8e-10,'diffusion_reduced_m2_s':8e-10}],'exchange':[]}
    r=simulate(bench);diag=diagnostics(r);expected=.4463*F*area_m2(bench['electrode'])*np.sqrt(F*8e-10*.1/(8.314462618*298.15))
    metrics['reversible_benchmark']={'peak_separation_V':diag['peak_separation_V'],'cathodic_peak_A':diag['cathodic_peak_A'],'randles_sevcik_A':float(expected),'magnitude_ratio':abs(diag['cathodic_peak_A'])/float(expected)}
    bench['cv']['scan_rate_V_s']=.2;fast=simulate(bench)
    metrics['scan_rate_doubling_ratio']=float(abs(fast['current_A'].min()/r['current_A'].min()))
    assert metrics['space_relative_L2_current']<.08 and metrics['time_relative_L2_current']<.03
    assert .055<diag['peak_separation_V']<.085 and abs(metrics['reversible_benchmark']['magnitude_ratio']-1)<.08
    save_outputs(r,out/'reversible_benchmark',dict(bench,cv=dict(bench['cv'],scan_rate_V_s=.1)))
    (out/'verification.json').write_text(json.dumps(metrics,indent=2,allow_nan=False))
    syn=Path('examples/synthetic_mvp02');syn.mkdir(exist_ok=True)
    base=copy.deepcopy(c);base['numerics'].update(grid_points=32,time_step_s=.25);base['cell']['resistance_mode']='manual';base['cell']['uncompensated_resistance_ohm']=0
    base['electrolyte']['chemical_loss_rate_s']=.08;base['electrode']['electron_transfer_k0_m_s']=2e-5;base['electrode']['double_layer_capacitance_F_m2']=.1;base['electrolyte']['background']['cathodic_scale_A_m2']=.02
    base['parameter_provenance']['source']='SYNTHETIC verification dataset; not experimental NMPI measurements'
    datasets=[];manifest={'status':'SYNTHETIC, not experimental validation','true_k0_m_s':2e-5,'true_loss_rate_s':.08,'datasets':[]};rng=np.random.default_rng(2026)
    for j,rate in enumerate([.05,.1]):
        truth=copy.deepcopy(base);truth['cv']['scan_rate_V_s']=rate;data=simulate(truth);blankcfg=copy.deepcopy(truth);blankcfg['electrolyte']['redox_concentration_M_total']=0;blank=simulate(blankcfg)
        data['current_A']=data['current_A']+rng.normal(0,2e-10,len(data['current_A']))
        guess=copy.deepcopy(truth);guess['electrode']['electron_transfer_k0_m_s']=1e-5;guess['electrolyte']['chemical_loss_rate_s']=.04
        cfgname=f'scan_{j}.json';csvname=f'scan_{j}.csv';blankname=f'blank_{j}.csv'
        (syn/cfgname).write_text(json.dumps(guess,indent=2));csv_out(syn/csvname,data);csv_out(syn/blankname,blank)
        manifest['datasets'].append({'config':cfgname,'csv':csvname,'blank':blankname,'noise_sigma_A':2e-10})
        datasets.append({'config':guess,'data':data,'blank':blank,'noise_sigma_A':2e-10})
    (syn/'joint_fit_input.json').write_text(json.dumps(manifest,indent=2))
    fit=joint_fit(datasets);assert fit['success'];assert abs(fit['k0_m_s']/2e-5-1)<.03;assert abs(fit['loss_rate_s']/.08-1)<.03
    (out/'synthetic_joint_fit.json').write_text(json.dumps(fit,indent=2,allow_nan=False))
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for ax,ds in zip(axes,fit['datasets']):
        ax.plot(ds['potential_V'],np.array(ds['observed_corrected_A'])*1e6,label='Synthetic + noise / matched blank')
        ax.plot(ds['potential_V'],np.array(ds['predicted_A'])*1e6,ls='--',label='Joint fit')
        ax.set(xlabel='Potential (V vs configured reference)',ylabel='Current (µA)',title=f"Synthetic {ds['scan_rate_V_s']} V/s");ax.legend(fontsize=7)
    fig.tight_layout();fig.savefig(out/'synthetic_joint_fit.png',dpi=160);fig.savefig(out/'synthetic_joint_fit.svg');plt.close(fig)
    records=[]
    for temp,conc in [(285.,50.),(298.15,100.),(315.,150.),(325.,200.)]:
        ions=[{'charge':z,'diffusion_m2_s':1e-9,'concentration_mol_m3':conc} for z in [-1,1]]
        prediction=conductivity_from_ions(ions,temp,.7,2)['effective_S_m']
        records.append({'composition_id':f'SYNTHETIC_salt_{conc}_mol_m3','temperature_K':temp,'measured_S_m':prediction*.6,'ions':ions,'conducting_fraction':.7,'tortuosity':2.,'provenance':'Synthetic fixed-D example; not measured NMPI conductivity'})
    (syn/'conductivity_records.json').write_text(json.dumps(records,indent=2))
    (out/'synthetic_conductivity_calibration.json').write_text(json.dumps(calibrate_conductivity(records),indent=2))
    print(json.dumps(metrics,indent=2));print('Synthetic joint fit and conductivity calibration passed.')

if __name__=='__main__':main()
