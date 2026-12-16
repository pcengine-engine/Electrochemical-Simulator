"""Restricted, auditable CV inference and conductivity calibration.

Uncertainty is conditional local linear least squares, not experimental validation
or proof of global identifiability. Blank subtraction requires matched conditions.
"""
import copy,csv,io,json
import numpy as np
from scipy.optimize import least_squares
from .model import simulate,waveform,validate
from .constitutive import conductivity_from_ions


def read_cv(source):
    if hasattr(source,'read'):
        data=source.read()
        if isinstance(data,bytes):data=data.decode('utf-8-sig')
    else:
        with open(source,encoding='utf-8-sig') as f:data=f.read()
    rows=list(csv.DictReader(io.StringIO(data)))
    if len(rows)<10: raise ValueError('CV requires at least 10 rows')
    try: out={k:np.array([float(row[k]) for row in rows]) for k in ['time_s','potential_V','current_A']}
    except (KeyError,ValueError) as exc:raise ValueError('CSV requires numeric time_s,potential_V,current_A columns') from exc
    if not all(np.isfinite(v).all() for v in out.values()) or np.any(np.diff(out['time_s'])<=0): raise ValueError('CV data must be finite with strictly increasing time')
    return out


def matched_current(data,config,blank=None):
    trace=waveform(config);t=data['time_s']
    if t[0]<trace[0,0] or t[-1]>trace[-1,0]+1e-9: raise ValueError('Measured times must lie within the configured waveform')
    if not np.allclose(np.interp(t,trace[:,0],trace[:,1]),data['potential_V'],atol=1e-4,rtol=0):raise ValueError('Measured waveform mismatch exceeds 0.1 mV; check scan rate/reference')
    if blank is None:return data['current_A'].copy()
    bt=blank['time_s']
    if t[0]<bt[0] or t[-1]>bt[-1]:raise ValueError('Blank must cover measured time range without extrapolation')
    if not np.allclose(np.interp(t,bt,blank['potential_V']),data['potential_V'],atol=1e-4,rtol=0):raise ValueError('Blank potential waveform must match measurement')
    return data['current_A']-np.interp(t,bt,blank['current_A'])


def joint_fit(datasets,max_nfev=60):
    if len(datasets)<2: raise ValueError('Joint fitting requires at least two scan rates')
    rates={float(d['config']['cv']['scan_rate_V_s']) for d in datasets}
    if len(rates)<2:raise ValueError('Provide distinct scan rates')
    first=datasets[0]['config']
    for item in datasets[1:]:
        current=item['config']
        for path in [('electrolyte','temperature_K'),('cv','reference_electrode'),('electrode','material'),('redox','formal_potential_V')]:
            if first[path[0]][path[1]]!=current[path[0]][path[1]]:
                raise ValueError('Shared k0/loss fit requires matching temperature, reference, material and formal potential')
        if first.get('transport',{})!=current.get('transport',{}):
            raise ValueError('Partition and transport assumptions must be identical across scan rates')
    prepared=[]
    for item in datasets:
        c=copy.deepcopy(item['config']);validate(c)
        target=matched_current(item['data'],c,item.get('blank'))
        if item.get('blank') is not None:
            # Faradaic-only hypothesis after a matched blank correction.
            c['electrolyte'].setdefault('background',{})['cathodic_scale_A_m2']=0.
            c['electrode']['double_layer_capacitance_F_m2']=0.
            # Blank subtraction cannot undo resistance acting on the original
            # total current. Reject appreciable iR until raw-data joint blank
            # modeling is supplied, rather than silently changing that physics.
            from .model import effective_uncompensated_resistance
            if effective_uncompensated_resistance(c)*max(abs(item['data']['current_A']))>1e-4:
                raise ValueError('Blank-subtracted fitting requires negligible iR (<0.1 mV); fit raw currents or compensate experimentally')
        sigma=float(item.get('noise_sigma_A',max(float(np.std(target)),1e-10)))
        if not np.isfinite(sigma) or sigma<=0:raise ValueError('noise_sigma_A must be finite and positive')
        prepared.append((c,item['data'],target,sigma))
    base=prepared[0][0]
    x0=np.log([np.clip(base['electrode']['electron_transfer_k0_m_s'],1e-10,.01),np.clip(base['electrolyte'].get('chemical_loss_rate_s',.05),1e-7,10)])
    def evaluate(x,return_predictions=False):
        residuals=[];predictions=[]
        for c,data,target,sigma in prepared:
            cfg=copy.deepcopy(c);cfg['electrode']['electron_transfer_k0_m_s']=float(np.exp(x[0]));cfg['electrolyte']['chemical_loss_rate_s']=float(np.exp(x[1]))
            r=simulate(cfg);pred=np.interp(data['time_s'],r['time_s'],r['current_A'])
            residuals.extend((pred-target)/sigma)
            predictions.append({'time_s':data['time_s'].tolist(),'potential_V':data['potential_V'].tolist(),'observed_corrected_A':target.tolist(),'predicted_A':pred.tolist(),'scan_rate_V_s':cfg['cv']['scan_rate_V_s'],'config':cfg})
        return predictions if return_predictions else np.asarray(residuals)
    fit=least_squares(evaluate,x0,bounds=(np.log([1e-10,1e-8]),np.log([.1,100.])),max_nfev=max_nfev,xtol=1e-8,ftol=1e-8,gtol=1e-8)
    sv=np.linalg.svd(fit.jac,compute_uv=False);rank=int(np.linalg.matrix_rank(fit.jac));condition=float(sv[0]/sv[-1]) if sv[-1]>0 else None
    variance=float(np.dot(fit.fun,fit.fun)/max(len(fit.fun)-2,1));cov=variance*np.linalg.pinv(fit.jac.T@fit.jac)
    se=np.sqrt(np.maximum(np.diag(cov),0));ci=np.exp(np.column_stack((fit.x-1.96*se,fit.x+1.96*se))) if rank==2 and np.max(se)<100 else None
    at_bounds=bool(np.any(abs(fit.active_mask)>0))
    return {'success':bool(fit.success),'message':str(fit.message),'k0_m_s':float(np.exp(fit.x[0])),'loss_rate_s':float(np.exp(fit.x[1])),
            'datasets':evaluate(fit.x,True),'weighted_residual_norm':float(np.linalg.norm(fit.fun)),'jacobian_rank':rank,'jacobian_condition':condition,
            'parameter_order':['k0_m_s','loss_rate_s'],'conditional_95_percent_intervals':ci.tolist() if ci is not None else None,
            'log_parameter_covariance':cov.tolist(),'parameters_at_bounds':at_bounds,
            'identifiability_warning':bool(rank<2 or condition is None or condition>1e6 or at_bounds),
            'warning':'Local conditional uncertainty only, with residual-estimated variance. Fixed partition, diffusion, reference, geometry and noise assumptions can dominate. Full rank does not establish global identifiability. Blank subtraction assumes matched chemistry, electrode, reference and background.'}


def calibrate_conductivity(records):
    if len(records)<3:raise ValueError('At least three composition/temperature records required')
    x=[];y=[]
    for row in records:
        if not row.get('composition_id'):raise ValueError('Record composition_id and parameter provenance')
        estimate=conductivity_from_ions(row['ions'],row['temperature_K'],row.get('conducting_fraction',1),row.get('tortuosity',1),1)['effective_S_m']
        measured=float(row['measured_S_m'])
        if not np.isfinite(measured) or measured<=0 or estimate<=0:raise ValueError('Measured and estimated conductivity must be positive and finite')
        x.append(estimate);y.append(measured)
    x=np.array(x);y=np.array(y);h=float(x@y/(x@x));pred=h*x;resid=y-pred
    se=float(np.sqrt((resid@resid)/(len(x)-1)/(x@x)))
    return {'correlation_factor':h,'conditional_95_percent_interval':[max(0,h-1.96*se),h+1.96*se], 'rmse_S_m':float(np.sqrt(np.mean(resid**2))),'predicted_S_m':pred.tolist(),'residuals_S_m':resid.tolist(),'records':records,
            'warning':'One fitted global correlation factor; diffusivities and morphology are supplied per composition/temperature. Conditional normal approximation, no phase stability inference, no Arrhenius model or extrapolation validation.'}
