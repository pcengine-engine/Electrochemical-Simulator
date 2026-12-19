"""Execute a fixed-parameter equation audit and conditional Peng comparisons.

No fitting or adjustment against observed peak data occurs. Every grid/time run
uses the same physical config hash; only numerical settings change. Published
D is already CV-calibrated and absent physical inputs are explicitly assumed.
"""
import copy,csv,hashlib,inspect,json,sys,time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from electrochem.model import load_config,simulate,diagnostics,save_outputs,area_m2,F,R,effective_uncompensated_resistance,concentration_molm3
from electrochem.constitutive import effective_conductivity,equilibrium_effective_diffusion
from electrochem.report import balance
OUT=ROOT/'results/peng_audit'


def dump(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(obj,indent=2,allow_nan=False))


def physical_hash(c):
    spec=copy.deepcopy(c);spec.pop('numerics',None)
    return hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()


def trace_csv(path,r):
    path.parent.mkdir(parents=True,exist_ok=True)
    scalar={k:v for k,v in r.items() if np.asarray(v).ndim==1 and len(v)==len(r['time_s']) and k not in ('profile_time_s','x_m','phase_names')}
    with path.open('w',newline='') as f:
        writer=csv.writer(f,lineterminator='\n');writer.writerow(scalar);writer.writerows(zip(*scalar.values()))


def metrics(c,r):
    ru=effective_uncompensated_resistance(c);d=diagnostics(r,threshold_A=1e-10);current=r['faradaic_current_A']
    if 'reduced_inventory_mol' in r:
        nr=r['reduced_inventory_mol'];material=np.cumsum(-current[1:]*np.diff(r['time_s']))/(c['redox']['electrons']*F)-(nr[1:]-nr[0])-r['chemical_loss_inventory_mol'][1:]
        material_error=float(np.max(abs(material))/max(r['total_inventory_mol'][0],1e-30))
    else:material_error=None
    correction=r['interface_potential_V']-r['potential_V'];expected=-ru*r['current_A']
    cath=r['current_A'] < -1e-10;anod=r['current_A'] > 1e-10
    return {**d,'mass_balance_relative_error':balance(r),'faradaic_material_relative_error':material_error,'minimum_stored_concentration_mol_m3':float(r.get('phase_profiles',r['profiles']).min()),'electrical_residual_max_V':float(np.max(abs(correction-expected))),
            'cathodic_iR_sign_correct':bool(np.all(correction[cath]>=0)),'anodic_iR_sign_correct':bool(np.all(correction[anod]<=0)),
            'maximum_iR_drop_V':float(np.max(abs(correction))),'Ru_ohm':ru,'conductivity_S_m':effective_conductivity(c),
            'actual_dt_min_s':float(np.diff(r['time_s']).min()),'actual_dt_max_s':float(np.diff(r['time_s']).max()),
            'grid_cells':c['numerics']['grid_points'],'requested_dt_s':c['numerics']['time_step_s'],'electrode_boundary':c['numerics'].get('electrode_boundary','cell_center'),'physical_config_sha256':physical_hash(c)}


def theoretical_fixture():
    c=load_config(ROOT/'examples/conventional.yaml')
    c['electrolyte'].update(temperature_K=293.15,chemical_loss_rate_s=0.)
    c['electrode']['electron_transfer_k0_m_s']=.01
    c['cv'].update(start_V=-.1,vertex_V=.7,end_V=-.1,scan_rate_V_s=.01)
    c['redox'].update(formal_potential_V=.3,initial_reduced_fraction=1.)
    c['transport']={'mode':'phase_resolved','reference_environment':'bulk','electrode_environment':'bulk','environments':[{'name':'bulk','fraction':1.,'partition_oxidized':1.,'partition_reduced':1.,'diffusion_oxidized_m2_s':2e-11,'diffusion_reduced_m2_s':2e-11}],'exchange':[]}
    c['numerics'].update(grid_points=240,time_step_s=.05,electrode_boundary='linear_face')
    return c


def run_theory():
    c=theoretical_fixture();results={};scaling=[]
    for label,d,rate in [('D_half',1e-11,.01),('baseline',2e-11,.01),('D_double',4e-11,.01),('scan_half',2e-11,.005),('scan_double',2e-11,.02)]:
        cfg=copy.deepcopy(c);cfg['transport']['environments'][0].update(diffusion_oxidized_m2_s=d,diffusion_reduced_m2_s=d);cfg['cv']['scan_rate_V_s']=rate
        r=simulate(cfg);m=metrics(cfg,r);results[label]=m
        expected=.4463*F*area_m2(cfg['electrode'])*concentration_molm3(cfg['electrolyte'])*np.sqrt(F*d*rate/(R*293.15))
        m['randles_sevcik_anodic_A']=float(expected);m['anodic_magnitude_ratio_to_theory']=m['anodic_peak_A']/float(expected);m['theoretical_peak_separation_V']=2.218*R*293.15/F
        trace_csv(OUT/'theory'/label/'cv.csv',r);dump(OUT/'theory'/label/'config.json',cfg)
        scaling.append({'case':label,'D_m2_s':d,'scan_rate_V_s':rate,'anodic_A':m['anodic_peak_A'],'theory_A':float(expected)})
    baseline=results['baseline']['anodic_peak_A']
    for label,m in results.items():m['peak_ratio_to_baseline']=m['anodic_peak_A']/baseline
    checks={'reversible_peak_magnitude_within_3_percent':all(abs(m['anodic_magnitude_ratio_to_theory']-1)<.03 for m in results.values()),
            'reversible_peak_separation_within_3_mV':all(abs(m['peak_separation_V']-m['theoretical_peak_separation_V'])<.003 for m in results.values()),
            'sqrt_D_ratio_within_3_percent':all(abs(results[label]['peak_ratio_to_baseline']/factor-1)<.03 for label,factor in [('D_half',np.sqrt(.5)),('D_double',np.sqrt(2))]),
            'sqrt_scan_ratio_within_3_percent':all(abs(results[label]['peak_ratio_to_baseline']/factor-1)<.03 for label,factor in [('scan_half',np.sqrt(.5)),('scan_double',np.sqrt(2))])}
    # Independently execute a Cottrell potential-step benchmark using the same solver.
    step=copy.deepcopy(c);step['cv'].update(start_V=.3,vertex_V=.31,end_V=.3,scan_rate_V_s=.001)
    # A nearly constant, strongly oxidizing potential after starting from all Fc.
    step['cv'].update(start_V=.6,vertex_V=.60001,end_V=.6,scan_rate_V_s=.000001)
    sr=simulate(step);t=sr['time_s'];valid=(t>=1)&(t<=8)
    cottrell=F*area_m2(step['electrode'])*concentration_molm3(step['electrolyte'])*np.sqrt(2e-11/(np.pi*t[valid]))
    results['cottrell_step']={'relative_L2_after_1s':float(np.linalg.norm(sr['faradaic_current_A'][valid]-cottrell)/np.linalg.norm(cottrell))}
    checks['cottrell_current_within_3_percent_after_1s']=results['cottrell_step']['relative_L2_after_1s']<.03
    trace_csv(OUT/'theory/cottrell/cv.csv',sr);dump(OUT/'theory/cottrell/config.json',step)
    # Check finite-volume source at first step against the assembled linear system.
    from electrochem.multiphase import transport_operator
    from scipy.sparse import eye
    from scipy.sparse.linalg import splu
    n=60;dt=.25;dx=500e-6/n;mo=eye(n,format='csc')-dt*transport_operator(c,'oxidized',n,dx)
    rhs=np.zeros(n);rhs[0]=dt/dx;response=splu(mo).solve(rhs)
    results['boundary_flux_source']={'integral_response_dt_s':float(response.sum()*dx),'expected_dt_s':dt,'relative_error':float(abs(response.sum()*dx-dt)/dt)}
    checks['boundary_flux_integral_within_1e_minus_10']=results['boundary_flux_source']['relative_error']<1e-10
    # Activate NE → Ru independently, without supplying unknown Peng ionic mobilities.
    ne=copy.deepcopy(c);ne['electrolyte']['conductivity_model']={'mode':'nernst_einstein','ions':[{'charge':z,'diffusion_m2_s':1e-9,'concentration_mol_m3':100.} for z in [-1,1]],'conducting_fraction':.8,'tortuosity':2.,'correlation_factor':.7}
    ne['cell']['resistance_mode']='conductivity';nr=simulate(ne);results['synthetic_NE_coupling']=metrics(ne,nr)
    kappa=F*F/(R*293.15)*(2e-9*100)*.8/2*.7;expected_R=.003/(kappa*area_m2(ne['electrode']))
    checks['NE_conductivity_and_Ru_formula']=bool(np.isclose(effective_conductivity(ne),kappa,rtol=1e-12) and np.isclose(effective_uncompensated_resistance(ne),expected_R,rtol=1e-12))
    checks['iR_closure_and_sign']=bool(results['synthetic_NE_coupling']['electrical_residual_max_V']<1e-10 and results['synthetic_NE_coupling']['cathodic_iR_sign_correct'] and results['synthetic_NE_coupling']['anodic_iR_sign_correct'])
    trace_csv(OUT/'theory/NE_coupling/cv.csv',nr);dump(OUT/'theory/NE_coupling/config.json',ne)
    dump(OUT/'theory/results.json',{'tests':checks,'metrics':results,'status':'executed numerical verification; fixture is not experimental data'})
    with (OUT/'theory/scaling.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(scaling[0]),lineterminator='\n');w.writeheader();w.writerows(scaling)
    fig,axes=plt.subplots(1,2,figsize=(10,4))
    for ax,rows,xkey,label in [(axes[0],scaling[:3],'D_m2_s','sqrt(D) (m/s^0.5)'),(axes[1],[scaling[3],scaling[1],scaling[4]],'scan_rate_V_s','sqrt(scan rate)')]:
        x=np.sqrt([r[xkey] for r in rows]);ax.plot(x,[r['anodic_A']*1e6 for r in rows],'o-',label='Numerical');ax.plot(x,[r['theory_A']*1e6 for r in rows],'--',label='Randles–Sevcik');ax.set(xlabel=label,ylabel='Anodic peak (µA)');ax.legend()
    fig.tight_layout();fig.savefig(OUT/'theory/scaling.png',dpi=160);fig.savefig(OUT/'theory/scaling.svg');plt.close(fig)
    return checks


def run_peng():
    reference=json.loads((ROOT/'benchmarks/peng2021/reference.json').read_text());rows=[];validation=[];phase_results={}
    for record in reference['records']:
        name=record['case'];base=load_config(ROOT/f'benchmarks/peng2021/case_{name}.json');hash0=physical_hash(base);runs={}
        for boundary in ['cell_center','linear_face']:
            for cells in [60,120,240]:
                for dt in [.5,.25,.1,.05]:
                    cfg=copy.deepcopy(base);cfg['numerics'].update(grid_points=cells,time_step_s=dt,electrode_boundary=boundary)
                    assert physical_hash(cfg)==hash0
                    label=f'{boundary}_N{cells}_dt{dt:g}';folder=OUT/f'cases/{name}/{label}'
                    r=simulate(cfg);m=metrics(cfg,r);m['case']=name;runs[(boundary,cells,dt)]=r
                    trace_csv(folder/'cv.csv',r);dump(folder/'config.json',cfg);dump(folder/'metrics.json',m);rows.append(m)
                    if boundary=='linear_face' and cells==240 and dt==.05:
                        save_outputs(r,OUT/f'cases/{name}/finest',cfg);phase_results[name]=(cfg,r)
        finest=runs[('linear_face',240,.05)]
        for m in rows:
            if m['case']!=name:continue
            rr=runs[(m['electrode_boundary'],m['grid_cells'],m['requested_dt_s'])]
            interp=np.interp(rr['time_s'],finest['time_s'],finest['current_A'])
            m['relative_L2_to_finest_face']=float(np.linalg.norm(rr['current_A']-interp)/np.linalg.norm(interp))
        # A separate explicitly assumed uniform-slab path activates supplied κ → Ru.
        slab=copy.deepcopy(base);slab['cell']['resistance_mode']='conductivity'
        rs=simulate(slab);save_outputs(rs,OUT/f'cases/{name}/conductivity_slab',slab)
        dump(OUT/f'cases/{name}/resistance_paths.json',{'measured_EIS_graph_ohm':base['cell']['uncompensated_resistance_ohm'],'uniform_slab_ohm':effective_uncompensated_resistance(slab),'spacing_mm_assumed':3.,'geometry_factor_assumed':1.,'note':'Independent diagnostic paths, not a fit to voltammetry. Neither path recovers unknown instrument compensation.'})
        # Compare current density and interface-coordinate peak separation only conditionally.
        rr=copy.deepcopy(finest);rr['potential_V']=finest['interface_potential_V']
        dd=diagnostics(rr,threshold_A=1e-10)
        a=area_m2(base['electrode']);predpa=dd['anodic_peak_A']/a*.1;predpc=dd['cathodic_peak_A']/a*.1
        row={'case':name,'predicted_anodic_mA_cm2':predpa,'observed_anodic_mA_cm2':record['experimental_anodic_peak_mA_cm2'],'predicted_cathodic_mA_cm2':predpc,'observed_cathodic_mA_cm2':record['experimental_cathodic_peak_mA_cm2'],'predicted_separation_interface_V':dd['peak_separation_V'],'observed_separation_iR_corrected_V':record['experimental_separation_V'],'comparison_status':'CONDITIONAL, not independent validation: density/kinetics/waveform assumptions; CV-derived D; uncertain compensation','physical_config_sha256':hash0}
        row['anodic_residual_mA_cm2']=predpa-row['observed_anodic_mA_cm2'];row['cathodic_residual_mA_cm2']=predpc-row['observed_cathodic_mA_cm2'];row['separation_residual_V']=None if dd['peak_separation_V'] is None else dd['peak_separation_V']-row['observed_separation_iR_corrected_V']
        validation.append(row)
        fig,axes=plt.subplots(1,2,figsize=(11,4))
        for dt in [.5,.25,.1,.05]:
            data=[m for m in rows if m['case']==name and m['electrode_boundary']=='linear_face' and m['requested_dt_s']==dt]
            axes[0].plot([m['grid_cells'] for m in data],[m['relative_L2_to_finest_face'] for m in data],'o-',label=f'dt={dt:g} s')
        axes[0].set(xlabel='Cells',ylabel='Relative L2 vs finest face result',title=f'{name}: discretization differences');axes[0].legend()
        for boundary,ls in [('cell_center','--'),('linear_face','-')]:
            for cells in [60,120,240]:
                rr=runs[(boundary,cells,.05)];axes[1].plot(rr['potential_V'],rr['current_A']/a*.1,ls=ls,label=f'{boundary}, N={cells}')
        axes[1].set(xlabel='Applied potential (V vs SCE)',ylabel='Current density (mA/cm²)',title=f'{name}: boundary/grid comparison');axes[1].legend(fontsize=6)
        fig.tight_layout();fig.savefig(OUT/f'cases/{name}/convergence.png',dpi=160);fig.savefig(OUT/f'cases/{name}/convergence.svg');plt.close(fig)
        print(f'Executed {name}: 24 discretizations and conductivity-path run',flush=True)
    dump(OUT/'convergence.json',rows);dump(OUT/'validation.json',validation)
    for filename,data in [('convergence.csv',rows),('peak_comparison.csv',validation)]:
        with (OUT/filename).open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n');writer.writeheader();writer.writerows(data)
    fig,axes=plt.subplots(1,3,figsize=(13,4))
    for ax,(name,(cfg,r)) in zip(axes,phase_results.items()):
        a=area_m2(cfg['electrode']);ax.plot(r['potential_V'],r['current_A']/a*.1,label='Applied-coordinate model')
        ax.plot(r['interface_potential_V'],r['current_A']/a*.1,label='Interface-coordinate model')
        obs=next(x for x in validation if x['case']==name)
        ax.axhline(obs['observed_anodic_mA_cm2'],ls=':',color='k',label='Published peak levels');ax.axhline(obs['observed_cathodic_mA_cm2'],ls=':',color='k')
        ax.set(xlabel='Potential (V vs SCE)',ylabel='Current density (mA/cm²)',title=f'{name}: conditional, no raw CV supplied');ax.legend(fontsize=6)
    fig.tight_layout();fig.savefig(OUT/'conditional_cv.png',dpi=160);fig.savefig(OUT/'conditional_cv.svg');plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(12,4));labels=[v['case'] for v in validation]
    for ax,key,title in zip(axes,['anodic_residual_mA_cm2','cathodic_residual_mA_cm2','separation_residual_V'],['Anodic residual (mA/cm²)','Cathodic residual (mA/cm²)','Separation residual (V)']):
        ax.bar(labels,[v[key] if v[key] is not None else np.nan for v in validation]);ax.axhline(0,color='k',lw=.7);ax.set(title=title,xlabel='Case')
    fig.suptitle('Conditional peak residuals; no experimental uncertainty or pointwise raw CV available');fig.tight_layout();fig.savefig(OUT/'peak_residuals.png',dpi=160);fig.savefig(OUT/'peak_residuals.svg');plt.close(fig)
    return rows,validation


def main():
    OUT.mkdir(exist_ok=True,parents=True);start=time.time();checks=run_theory();rows,validation=run_peng()
    checks['all_zero_loss_mass_errors_below_1e_minus_9']=all(m['mass_balance_relative_error']<1e-9 for m in rows)
    checks['all_redox_charge_errors_below_1e_minus_8']=all(m['faradaic_material_relative_error']<1e-8 for m in rows)
    checks['all_iR_residuals_below_1e_minus_10V']=all(m['electrical_residual_max_V']<1e-10 for m in rows)
    checks['all_iR_signs_correct']=all(m['anodic_iR_sign_correct'] and m['cathodic_iR_sign_correct'] for m in rows)
    # Refinement is reported quantitatively, not labeled converged without a criterion.
    status={'executed_checks':checks,'all_stated_numerical_thresholds_passed':all(checks.values()),'case_discretization_runs':len(rows),'physical_parameters_fitted_in_this_audit':False,'validation_pass_claimed':False,'validation_status':'Conditional peak comparison only; missing independent inputs/raw CV prevents full experimental validation','elapsed_seconds':time.time()-start}
    dump(OUT/'execution_status.json',status)
    print(json.dumps(status,indent=2),flush=True)

if __name__=='__main__':main()
