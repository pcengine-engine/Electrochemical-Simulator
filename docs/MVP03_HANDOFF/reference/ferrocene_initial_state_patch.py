"""1D planar finite-volume CV model with optional reservoir exchange and EC loss.

Conventions: x=0 electrode, x=L insulating boundary; r>0 reduction Ox -> Red.
Current cathodic is negative. All concentrations mol/m3; time s; distances m.
Exploratory two-pool exchange is a phenomenological approximation, NOT a
thermodynamically validated microemulsion phase equilibrium calculation.
"""
from __future__ import annotations
import copy
import json
from pathlib import Path
import numpy as np
import yaml
from scipy.sparse import diags
from scipy.sparse.linalg import splu
from scipy.optimize import brentq

F=96485.33212
R=8.314462618


def load_config(path):
    with open(path, encoding='utf-8') as f: cfg=yaml.safe_load(f)
    validate(cfg)
    return cfg


def validate(c):
    e=c['electrolyte']; cv=c['cv']; el=c['electrode']; cell=c['cell']; red=c['redox']
    if e['type'] not in ('conventional','microemulsion'):
        raise ValueError('electrolyte.type must be conventional or microemulsion')
    if e['type']=='microemulsion':
        fractions=e['components']
        if any(float(v)<0 for v in fractions.values()) or abs(sum(map(float,fractions.values()))-1)>1e-6:
            raise ValueError('component fractions must be nonnegative and sum to 1')
        if e.get('composition_basis') not in ('volume_fraction','mass_fraction'):
            raise ValueError('microemulsion composition_basis required')
    if el['geometry'] not in ('planar_disk','planar_rectangle'):
        raise NotImplementedError('Only planar_disk and planar_rectangle currently solved; no false geometry support')
    if el['geometry']=='planar_disk':
        assert_positive(el,'radius_mm')
    else:
        assert_positive(el,'width_mm'); assert_positive(el,'height_mm')
    for obj,keys in [(e,['temperature_K','conductivity_S_m']), (el,['electron_transfer_k0_m_s']), (cell,['electrolyte_volume_mL','diffusion_domain_um']), (cv,['scan_rate_V_s']), (red,['diffusion_oxidized_m2_s','diffusion_reduced_m2_s'])]:
        for key in keys: assert_positive(obj,key)
    if int(red['electrons'])<1: raise ValueError('electrons must be positive integer')
    if int(c.get('numerics',{}).get('grid_points',120))<10: raise ValueError('grid_points >= 10 required')
    if not 0<float(e.get('redox_accessible_fraction',1))<=1: raise ValueError('accessible fraction in (0,1]')
    if not 0<float(el.get('kinetic_active_fraction',1))<=1: raise ValueError('kinetic_active_fraction in (0,1]')
    if not 0<float(el.get('transfer_coefficient',0.5))<1: raise ValueError('transfer coefficient in (0,1)')
    if float(e.get('chemical_loss_rate_s',0))<0: raise ValueError('chemical loss rate >= 0')
    for key in ('accessible_to_reservoir_forward_s','reservoir_to_accessible_reverse_s'):
        if float(e.get('partition',{}).get(key,0))<0: raise ValueError('exchange rates >= 0')
    if int(cv.get('cycles',1))<1: raise ValueError('cycles >= 1')
    if float(cell.get('uncompensated_resistance_ohm',0))<0: raise ValueError('Ru >= 0')
    if cell.get('resistance_mode','manual') not in ('manual','conductivity'):raise ValueError('Invalid resistance_mode')
    if cell.get('resistance_mode','manual')=='conductivity':
        assert_positive(cell,'electrode_spacing_mm')
        spec=e.get('conductivity_model',{})
        if spec.get('mode','measured')=='nernst_einstein':
            from .constitutive import conductivity_from_ions
            conductivity_from_ions(spec['ions'],float(e['temperature_K']),float(spec.get('conducting_fraction',1)),float(spec.get('tortuosity',1)),float(spec.get('correlation_factor',1)))


def assert_positive(obj,key):
    if float(obj[key])<=0: raise ValueError(f'{key} must be > 0')


def area_m2(e):
    if e['geometry']=='planar_disk': return np.pi*(float(e['radius_mm'])*1e-3)**2
    return float(e['width_mm'])*float(e['height_mm'])*1e-6


def concentration_molm3(e):
    if e['type']=='conventional': return float(e['redox_concentration_M'])*1000
    # Volume fraction based loading only. Mass fractions need density and actual
    # preparation volumes; refuse to infer concentration from them.
    if e['composition_basis']!='volume_fraction':
        if 'redox_concentration_M_total' not in e:
            raise ValueError('mass fraction mixture requires redox_concentration_M_total')
        return float(e['redox_concentration_M_total'])*1000
    if 'redox_concentration_M_total' in e: return float(e['redox_concentration_M_total'])*1000
    return float(e['nmpi_concentration_M_in_toluene'])*float(e['components']['toluene'])*1000


def waveform(c):
    cv=c['cv']; rate=float(cv['scan_rate_V_s']); start=float(cv['start_V']); vertex=float(cv['vertex_V']); end=float(cv['end_V'])
    dt_target=float(c.get('numerics',{}).get('time_step_s',0.05))
    segments=[]; elapsed=0.
    for _ in range(int(cv.get('cycles',1))):
        for a,b in ((start,vertex),(vertex,end)):
            duration=abs(b-a)/rate
            n=max(2,int(np.ceil(duration/dt_target)))
            t=np.linspace(elapsed,elapsed+duration,n+1)
            p=np.linspace(a,b,n+1)
            if segments: t=t[1:];p=p[1:]
            segments.extend(zip(t,p));elapsed+=duration
    return np.array(segments,dtype=float)


def diffusion_matrix(D,dx,dt,n):
    q=D*dt/dx**2
    main=np.full(n,1+2*q);main[0]=main[-1]=1+q
    off=np.full(n-1,-q)
    return splu(diags([off,main,off],[-1,0,1],shape=(n,n),format='csc'))


def background_density(E,bg):
    scale=float(bg.get('cathodic_scale_A_m2',0))
    if scale==0:return 0.
    slope=max(float(bg.get('cathodic_slope_V',0.1)),1e-6)
    # Smooth phenomenological cathodic current, NOT a mechanistic HER model
    z=np.clip((float(bg.get('cathodic_onset_V',-1.8))-E)/slope,-80,80)
    return -scale*np.logaddexp(0,z)


def effective_uncompensated_resistance(c):
    """Use measured or NE-estimated conductivity when enabled; otherwise preserve v0.1 Ru."""
    cell=c['cell']; mode=cell.get('resistance_mode','manual')
    if mode=='manual':return float(cell.get('uncompensated_resistance_ohm',0))
    if mode!='conductivity':raise ValueError('resistance_mode must be manual or conductivity')
    from .constitutive import conductivity_from_ions,resistance_from_conductivity
    e=c['electrolyte']; spec=e.get('conductivity_model',{})
    if spec.get('mode','measured')=='nernst_einstein':
        conductivity=conductivity_from_ions(spec['ions'],float(e['temperature_K']),
            float(spec.get('conducting_fraction',1)),float(spec.get('tortuosity',1)),
            float(spec.get('correlation_factor',1)))['effective_S_m']
    elif spec.get('mode','measured')=='measured':
        conductivity=float(e['conductivity_S_m'])
    else:raise ValueError('conductivity_model.mode must be measured or nernst_einstein')
    return resistance_from_conductivity(conductivity,float(cell['electrode_spacing_mm'])*1e-3,
        area_m2(c['electrode']),float(cell.get('resistance_geometry_factor',1)))

def simulate(c):
    validate(c)
    e=c['electrolyte']; el=c['electrode']; cv=c['cv']; red=c['redox']; cell=c['cell']
    n=int(c.get('numerics',{}).get('grid_points',120)); L=float(cell['diffusion_domain_um'])*1e-6
    dx=L/n; A=area_m2(el); n_e=int(red['electrons']); temp=float(e['temperature_K'])
    beta=n_e*F/(R*temp); alpha=float(el.get('transfer_coefficient',0.5)); k0=float(el['electron_transfer_k0_m_s'])*float(el.get('kinetic_active_fraction',1))
    ctot=concentration_molm3(e); accessible=float(e.get('redox_accessible_fraction',1))
    a=np.full(n,ctot*accessible);b=np.zeros(n)
    ra=np.full(n,ctot*(1-accessible));rb=np.zeros(n)
    if red.get('initial_state')=='reduced':
        a,b=b,a
        ra,rb=rb,ra
    k_loss=float(e.get('chemical_loss_rate_s',0))
    k_out=float(e.get('partition',{}).get('accessible_to_reservoir_forward_s',0))
    k_in=float(e.get('partition',{}).get('reservoir_to_accessible_reverse_s',0))
    E0=float(red['formal_potential_V']); Ru=effective_uncompensated_resistance(c)
    bg=e.get('background',{}); trace=waveform(c)
    result={'time_s':[],'potential_V':[],'interface_potential_V':[],'current_A':[],'faradaic_current_A':[],'background_current_A':[],'surface_oxidized_mol_m3':[],'surface_reduced_mol_m3':[],'accessible_reduced_inventory_mol':[],'chemical_loss_inventory_mol':[],'total_inventory_mol':[]}
    loss_inventory=0.
    previous=trace[0,0]
    for t,Eapp in trace:
        dt=float(t-previous);previous=t
        if dt<=0:
            jbg=background_density(Eapp,bg)
            i_bg=jbg*A
            r=0.;Eint=Eapp-i_bg*Ru
        else:
            lua=diffusion_matrix(float(red['diffusion_oxidized_m2_s']),dx,dt,n)
            lub=diffusion_matrix(float(red['diffusion_reduced_m2_s']),dx,dt,n)
            abase=lua.solve(a);bbase=lub.solve(b)
            src=np.zeros(n);src[0]=dt/dx
            ar=lua.solve(src);br=lub.solve(src)
            # a_surface=abase[0]-ar[0]*r, b_surface=bbase[0]+br[0]*r
            lower=-bbase[0]/max(br[0],1e-30)
            upper=abase[0]/max(ar[0],1e-30)
            def state(r):
                ia=-n_e*F*A*r
                Eint=Eapp-ia*Ru
                ibg=A*background_density(Eint,bg)
                Eint=Eapp-(ia+ibg)*Ru
                ca=max(0,abase[0]-ar[0]*r);cb=max(0,bbase[0]+br[0]*r)
                eta=Eint-E0
                # cathodic positive molar flux
                rc=k0*(ca*np.exp(np.clip(-alpha*beta*eta,-80,80))-cb*np.exp(np.clip((1-alpha)*beta*eta,-80,80)))
                return r-rc,Eint,ibg
            r=brentq(lambda z:state(z)[0],lower,upper,xtol=1e-14)
            _,Eint,i_bg=state(r)
            a=abase-ar*r;b=bbase+br*r
            a=np.maximum(a,0);b=np.maximum(b,0)
            # Exact two-pool exchange for each species, preserves total inventory
            if k_out+k_in>0:
                q=k_out+k_in; frac=(1-np.exp(-q*dt))/q
                for active,res in ((a,ra),(b,rb)):
                    flow=(k_out*active-k_in*res)*frac
                    active-=flow;res+=flow
            # Chemical sink for reduced species in both environments
            if k_loss>0:
                decay=np.exp(-k_loss*dt)
                removed=(b.sum()+rb.sum())*dx*A*(1-decay)
                loss_inventory+=removed;b*=decay;rb*=decay
        i_f=-n_e*F*A*r
        inventory=(a.sum()+b.sum()+ra.sum()+rb.sum())*dx*A
        vals=[t,Eapp,Eint,i_f+i_bg,i_f,i_bg,a[0],b[0],b.sum()*dx*A,loss_inventory,inventory]
        for key,val in zip(result,vals):result[key].append(float(val))
    return {k:np.asarray(v) for k,v in result.items()}


def diagnostics(result,threshold_A=1e-8):
    p=result['potential_V'];t=result['time_s'];i=result['current_A']
    turning=int(np.argmin(p)) if p[0]>p.max()-1e-10 else int(np.argmax(p))
    # More robust: first direction change
    d=np.diff(p); turns=np.where(np.sign(d[1:])!=np.sign(d[:-1]))[0]
    if len(turns):turning=int(turns[0]+1)
    f=i[:turning+1];r=i[turning+1:]
    cath=float(np.min(f)) if len(f) else float('nan')
    anod=float(np.max(r)) if len(r) else float('nan')
    return {'cathodic_peak_A':cath,'reverse_anodic_peak_A':anod,'anodic_detected':bool(anod>threshold_A),'detection_threshold_A':threshold_A,'peak_ratio_if_detected':float(anod/abs(cath)) if anod>threshold_A and cath<0 else None,'warning':'Peak extrema include baseline; subtract blank and capacitive current before scientific interpretation.'}


def save_outputs(result,folder,config):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    import csv
    with open(folder/'cv.csv','w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);w.writerow(result.keys());w.writerows(zip(*result.values()))
    with open(folder/'manifest.json','w',encoding='utf-8') as f:json.dump({'config':config,'model_version':'0.1.0','assumptions':['1D planar diffusion approximation','finite impermeable outer boundary','phenomenological two-pool exchange','no ionic migration','no double-layer current','background cathodic term is empirical','parameters are illustrative until calibrated']},f,indent=2)
    with open(folder/'diagnostics.json','w',encoding='utf-8') as f:json.dump(diagnostics(result),f,indent=2)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(7,4.5));ax.plot(result['potential_V'],1e6*result['current_A']);ax.set(xlabel='Applied potential (V vs configured reference)',ylabel='Current (µA)',title='Simulated CV — exploratory');ax.grid(alpha=.2);fig.tight_layout();fig.savefig(folder/'cv.png',dpi=180);fig.savefig(folder/'cv.svg');plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4.5));ax.plot(result['time_s'],result['surface_oxidized_mol_m3'],label='Ox surface');ax.plot(result['time_s'],result['surface_reduced_mol_m3'],label='Red surface');ax.set(xlabel='Time (s)',ylabel='Surface concentration (mol/m³)');ax.legend();fig.tight_layout();fig.savefig(folder/'surface_concentrations.png',dpi=180);plt.close(fig)
