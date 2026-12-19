#!/usr/bin/env python3
"""Run exploratory CV, mechanism comparison, fit, or simple inventory estimates."""
import argparse,copy,csv,json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from electrochem.model import load_config,simulate,save_outputs,diagnostics
from electrochem.analysis import battery_inventory


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--config',default='examples/nmpi_microemulsion.yaml')
    p.add_argument('--mode',choices=['single','compare','fit','inventory'],default='compare')
    p.add_argument('--out',default='results')
    p.add_argument('--experimental',help='CSV: time_s,potential_V,current_A')
    p.add_argument('--threshold-A',type=float,default=1e-8)
    args=p.parse_args();c=load_config(args.config);out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    if args.mode=='inventory':
        print(json.dumps(battery_inventory(c),indent=2));return
    if args.mode=='single':
        result=simulate(c);save_outputs(result,out,c)
        print(json.dumps(diagnostics(result,args.threshold_A),indent=2));return
    if args.mode=='compare':
        variants={
          'baseline':{},
          'chemical_loss':{'electrolyte.chemical_loss_rate_s':0.5},
          'interenvironment_transfer':{'electrolyte.partition.accessible_to_reservoir_forward_s':0.2,'electrolyte.partition.reservoir_to_accessible_reverse_s':0.002},
          'slow_electron_transfer':{'electrode.electron_transfer_k0_m_s':1e-8},
          'surface_blocking':{'electrode.kinetic_active_fraction':0.05},
          'cathodic_background':{'electrolyte.background.cathodic_scale_A_m2':1.0},
        }
        if c.get('transport',{}).get('mode')=='phase_resolved':
            variants['interenvironment_transfer']={f'transport.exchange.{j}.rate_s':edge['rate_s']*.1 for j,edge in enumerate(c['transport'].get('exchange',[]))}
            variants['blank_background']={'electrolyte.redox_concentration_M_total':0.,'electrolyte.redox_concentration_M':0.,'electrolyte.background.cathodic_scale_A_m2':1.0}
        summary={}
        for name,mods in variants.items():
            cfg=copy.deepcopy(c)
            for path,value in mods.items():
                node=cfg;keys=path.split('.')
                for key in keys[:-1]:
                    node=node[int(key)] if isinstance(node,list) else node.setdefault(key,{})
                if isinstance(node,list):node[int(keys[-1])]=value
                else:node[keys[-1]]=value
            res=simulate(cfg);save_outputs(res,out/name,cfg)
            summary[name]=diagnostics(res,args.threshold_A)
        (out/'comparison.json').write_text(json.dumps(summary,indent=2))
        print(json.dumps(summary,indent=2));return
    if not args.experimental: p.error('--experimental required for fit')
    with open(args.experimental,newline='',encoding='utf-8') as f:rows=list(csv.DictReader(f))
    exp_t=np.array([float(r['time_s']) for r in rows]);exp_i=np.array([float(r['current_A']) for r in rows]);exp_p=np.array([float(r['potential_V']) for r in rows])
    if len(exp_t)<10 or np.any(np.diff(exp_t)<=0):raise ValueError('experimental time must be increasing with >=10 rows')
    reference=simulate(c)
    if exp_t[0]<0 or exp_t[-1]>reference['time_s'][-1] or not np.allclose(np.interp(exp_t,reference['time_s'],reference['potential_V']),exp_p,atol=1e-4,rtol=0):
        raise ValueError('Measured waveform/time range must match configured CV within 0.1 mV before fitting')
    if not np.isfinite(exp_t).all() or not np.isfinite(exp_p).all() or not np.isfinite(exp_i).all(): raise ValueError('Measured data must be finite')
    # Fit only a limited, explicitly non-identifiable candidate model.
    def residual(logpars):
        cfg=copy.deepcopy(c)
        cfg['electrolyte']['chemical_loss_rate_s']=float(np.exp(logpars[0]))
        cfg['electrode']['electron_transfer_k0_m_s']=float(np.exp(logpars[1]))
        res=simulate(cfg)
        pred=np.interp(exp_t,res['time_s'],res['current_A'])
        return (pred-exp_i)/max(np.std(exp_i),1e-10)
    fit=least_squares(residual,np.log([0.05,float(c['electrode']['electron_transfer_k0_m_s'])]),bounds=(np.log([1e-6,1e-10]),np.log([100,1e-2])),max_nfev=35)
    c['electrolyte']['chemical_loss_rate_s']=float(np.exp(fit.x[0]));c['electrode']['electron_transfer_k0_m_s']=float(np.exp(fit.x[1]))
    res=simulate(c);save_outputs(res,out,c)
    potential_rmse=float(np.sqrt(np.mean((np.interp(exp_t,res['time_s'],res['potential_V'])-exp_p)**2)))
    report={'success':bool(fit.success),'fitted_loss_rate_s':c['electrolyte']['chemical_loss_rate_s'],'fitted_k0_m_s':c['electrode']['electron_transfer_k0_m_s'],'current_residual_norm':float(np.linalg.norm(fit.fun)),'potential_waveform_rmse_V':potential_rmse,'warning':'Two parameters fitted to one CV are not uniquely identifiable; validate across scan rates and blank CV. Potential waveform mismatch invalidates fit.'}
    (out/'fit.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))

if __name__=='__main__':main()
