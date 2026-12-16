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
    with open(path, encoding='utf-8') as f:
        cfg=json.load(f) if Path(path).suffix.lower()=='.json' else yaml.safe_load(f)
    validate(cfg)
    return cfg


def initial_reduced_fraction(redox):
    state=redox.get('initial_state')
    if state is None: return float(redox.get('initial_reduced_fraction',0.))
    if state not in ('oxidized','reduced','mixed'):raise ValueError('initial_state must be oxidized, reduced or mixed')
    if state=='mixed':
        if 'initial_reduced_fraction' not in redox or not 0<float(redox['initial_reduced_fraction'])<1:raise ValueError('Mixed state requires 0 < initial_reduced_fraction < 1')
        return float(redox['initial_reduced_fraction'])
    value=0. if state=='oxidized' else 1.
    if 'initial_reduced_fraction' in redox and float(redox['initial_reduced_fraction'])!=value:raise ValueError('Initial state and fraction disagree')
    return value

def validate(c):
    def finite(node):
        if isinstance(node, (list,tuple)):
            for value in node: finite(value)
        elif isinstance(node, dict):
            for value in node.values(): finite(value)
        elif isinstance(node, (float, int)) and not np.isfinite(node):
            raise ValueError('All numeric inputs must be finite')
    finite(c)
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

    if not 0<=initial_reduced_fraction(red)<=1: raise ValueError('initial_reduced_fraction must lie in [0,1]')
    boundary=c.get('numerics',{}).get('electrode_boundary','cell_center')
    if boundary not in ('cell_center','linear_face'): raise ValueError('electrode_boundary must be cell_center or linear_face')
    if boundary=='linear_face' and c.get('transport',{}).get('mode','legacy')!='phase_resolved': raise ValueError('linear_face boundary currently requires phase_resolved transport')
    if concentration_molm3(e)<0: raise ValueError('Redox concentration must be nonnegative')
    for key in ('electrons',):
        if float(red[key]) != int(red[key]): raise ValueError('electrons must be an integer')
    num=c.get('numerics',{})
    if num.get('mesh_kind','uniform')!='uniform':raise NotImplementedError('Only uniform meshes are implemented and eligible for Alpha verification')
    if float(num.get('grid_points',120)) != int(num.get('grid_points',120)): raise ValueError('grid_points must be integer')
    if int(num.get('grid_points',120))>2000: raise ValueError('grid_points must be <= 2000')
    if float(num.get('time_step_s',0.05))<=0: raise ValueError('time_step_s must be > 0')
    if float(cv.get('cycles',1)) != int(cv.get('cycles',1)): raise ValueError('cycles must be integer')
    if cv['start_V']==cv['vertex_V'] or cv['vertex_V']==cv['end_V']: raise ValueError('CV legs must have nonzero duration')
    if (cv['vertex_V']-cv['start_V'])*(cv['end_V']-cv['vertex_V'])>=0: raise ValueError('CV must reverse at vertex')
    if cv.get('cycles',1)>1 and cv['start_V']!=cv['end_V']: raise ValueError('Multiple cycles require end = start')
    duration=(abs(cv['vertex_V']-cv['start_V'])+abs(cv['end_V']-cv['vertex_V']))/cv['scan_rate_V_s']*cv.get('cycles',1)
    if duration/num.get('time_step_s',0.05)>200000: raise ValueError('Requested run exceeds 200000 steps; increase time step')
    for key in ('electrode_spacing_mm',):
        if key in cell: assert_positive(cell,key)
    for key,default in [('potential_root_tolerance_V',1e-13),('potential_root_rtol',8.881784197001252e-16)]:
        value=float(num.get(key,default))
        if not np.isfinite(value) or value<=0:raise ValueError(key+' must be finite and > 0')
    if num.get('potential_root_rtol',8.881784197001252e-16)<4*np.finfo(float).eps:raise ValueError('potential_root_rtol must be >= 4 machine epsilon')
    bg=e.get('background',{})
    if bg.get('cathodic_scale_A_m2',0)<0 or bg.get('cathodic_slope_V',0.1)<=0: raise ValueError('Invalid background scale/slope')

    from .constitutive import effective_conductivity
    effective_conductivity(c)
    effective_uncompensated_resistance(c)
    if c.get('transport',{}).get('mode','legacy') not in ('legacy','phase_resolved'): raise ValueError('Unsupported transport mode')
    if c.get('transport',{}).get('mode')=='phase_resolved':
        from .multiphase import validate_phases
        validate_phases(c)
    elif c.get('electrode',{}).get('double_layer_capacitance_F_m2',0)!=0:
        raise ValueError('Double layer current requires phase_resolved transport')


def assert_positive(obj,key):
    if key not in obj:raise ValueError('Missing required positive property: '+key)
    if float(obj[key])<=0: raise ValueError(f'{key} must be > 0')


def area_m2(e):
    if e['geometry']=='planar_disk': return np.pi*(float(e['radius_mm'])*1e-3)**2
    return float(e['width_mm'])*float(e['height_mm'])*1e-6


def concentration_molm3(e):
    if 'redox_loading_mol_kg_mixture' in e:
        if 'mixture_density_kg_m3' not in e: raise ValueError('Mass-specific loading requires mixture_density_kg_m3; weight fraction is not volume fraction')
        loading=float(e['redox_loading_mol_kg_mixture']);rho=float(e['mixture_density_kg_m3'])
        if not np.isfinite(loading) or not np.isfinite(rho) or loading<0 or rho<=0: raise ValueError('Invalid mass-specific loading or mixture density')
        return loading*rho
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
    from .constitutive import effective_conductivity, resistance_from_conductivity
    cell=c['cell'];mode=cell.get('resistance_mode','manual')
    if mode=='manual': return float(cell.get('uncompensated_resistance_ohm',0))
    if mode!='conductivity': raise ValueError('resistance_mode must be manual or conductivity')
    return resistance_from_conductivity(effective_conductivity(c),float(cell['electrode_spacing_mm'])*1e-3,area_m2(c['electrode']),float(cell.get('resistance_geometry_factor',1)))

def simulate(c):
    validate(c)
    if c.get('transport',{}).get('mode')=='phase_resolved':
        from .multiphase import simulate_phases
        return simulate_phases(c)
    e=c['electrolyte']; el=c['electrode']; cv=c['cv']; red=c['redox']; cell=c['cell']
    n=int(c.get('numerics',{}).get('grid_points',120)); L=float(cell['diffusion_domain_um'])*1e-6
    dx=L/n; A=area_m2(el); n_e=int(red['electrons']); temp=float(e['temperature_K'])
    beta=n_e*F/(R*temp); alpha=float(el.get('transfer_coefficient',0.5)); k0=float(el['electron_transfer_k0_m_s'])*float(el.get('kinetic_active_fraction',1))
    ctot=concentration_molm3(e); accessible=float(e.get('redox_accessible_fraction',1))
    initial_reduced=initial_reduced_fraction(red)
    a=np.full(n,ctot*accessible*(1-initial_reduced));b=np.full(n,ctot*accessible*initial_reduced)
    ra=np.full(n,ctot*(1-accessible)*(1-initial_reduced));rb=np.full(n,ctot*(1-accessible)*initial_reduced)
    k_loss=float(e.get('chemical_loss_rate_s',0))
    k_out=float(e.get('partition',{}).get('accessible_to_reservoir_forward_s',0))
    k_in=float(e.get('partition',{}).get('reservoir_to_accessible_reverse_s',0))
    E0=float(red['formal_potential_V']); Ru=effective_uncompensated_resistance(c)
    bg=e.get('background',{}); trace=waveform(c)
    result={'time_s':[],'potential_V':[],'interface_potential_V':[],'current_A':[],'faradaic_current_A':[],'background_current_A':[],'surface_oxidized_mol_m3':[],'surface_reduced_mol_m3':[],'accessible_reduced_inventory_mol':[],'chemical_loss_inventory_mol':[],'total_inventory_mol':[]}
    profiles=[]; profile_times=[]
    loss_inventory=0.
    previous=trace[0,0]
    for t,Eapp in trace:
        dt=float(t-previous);previous=t
        if dt<=0:
            Eint=Eapp
            if Ru and bg.get('cathodic_scale_A_m2',0):
                hi=Eapp+abs(A*background_density(Eapp,bg)*Ru)+1
                Eint=brentq(lambda v:v-Eapp+A*background_density(v,bg)*Ru,Eapp,hi)
            i_bg=A*background_density(Eint,bg)
            r=0.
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
                target=Eapp-ia*Ru
                if Ru and bg.get('cathodic_scale_A_m2',0):
                    lo=target; hi=target+abs(A*background_density(target,bg)*Ru)+1
                    Eint=brentq(lambda v:v-target+A*background_density(v,bg)*Ru,lo,hi)
                else: Eint=target
                ibg=A*background_density(Eint,bg)
                ca=max(0,abase[0]-ar[0]*r);cb=max(0,bbase[0]+br[0]*r)
                eta=Eint-E0
                # cathodic positive molar flux
                rc=k0*(ca*np.exp(np.clip(-alpha*beta*eta,-80,80))-cb*np.exp(np.clip((1-alpha)*beta*eta,-80,80)))
                return r-rc,Eint,ibg
            r=0. if upper==lower else brentq(lambda z:state(z)[0],lower,upper,xtol=1e-16)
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
        if len(result['time_s']) % max(1,len(trace)//20)==0 or t==trace[-1,0]:
            profiles.append(np.column_stack((a,b,ra,rb))); profile_times.append(t)
    result={k:np.asarray(v) for k,v in result.items()}
    result['profiles']=np.asarray(profiles); result['profile_time_s']=np.asarray(profile_times)
    result['x_m']=(np.arange(n)+0.5)*dx
    return result


def diagnostics(result,threshold_A=1e-8,current_key='current_A'):
    """First-cycle branch extrema, with explicit resolved/interior flags.

    Values are discrete extrema, never baseline-corrected or fitted. Endpoint
    maxima/minima are retained for compatibility but cannot define peak separation.
    """
    p=np.asarray(result['potential_V']);i=np.asarray(result[current_key])
    if len(p)<3 or len(i)!=len(p) or not np.isfinite(p).all() or not np.isfinite(i).all():
        raise ValueError('Peak extraction requires finite matching potential/current arrays')
    if not np.isfinite(threshold_A) or threshold_A<0:raise ValueError('Peak threshold must be finite and nonnegative')
    d=np.diff(p);sign=np.sign(d)
    if np.any(sign==0):raise ValueError('Peak extraction requires a waveform without repeated potential samples')
    turns=np.flatnonzero(sign[1:]!=sign[:-1])+1
    if not len(turns):raise ValueError('Peak extraction requires a scan reversal')
    turn=int(turns[0]);stop=int(turns[1]+1) if len(turns)>1 else len(p)
    forward=np.arange(turn+1);reverse=np.arange(turn,stop)
    reducing_forward=p[turn]<p[0]
    cath_segment=forward if reducing_forward else reverse
    anod_segment=reverse if reducing_forward else forward
    def extremum(indices,polarity):
        local=int(np.argmax(polarity*i[indices]));index=int(indices[local]);value=float(i[index])
        interior=0<local<len(indices)-1
        resolved=interior and polarity*value>threshold_A
        if resolved:
            left=polarity*i[indices[local-1]];right=polarity*i[indices[local+1]]
            resolved=polarity*value>=max(left,right) and polarity*value>min(left,right)
        return index,value,bool(resolved),not interior
    ci,cath,cresolved,cendpoint=extremum(cath_segment,-1)
    ai,anod,aresolved,aendpoint=extremum(anod_segment,1)
    return {'cathodic_peak_A':cath,'reverse_anodic_peak_A':float(np.max(i[reverse])),
            'anodic_peak_A':anod,'cathodic_peak_potential_V':float(p[ci]),'anodic_peak_potential_V':float(p[ai]),
            'peak_separation_V':float(p[ai]-p[ci]) if cresolved and aresolved else None,
            'cathodic_detected':bool(cath < -threshold_A),'anodic_detected':bool(anod>threshold_A),
            'cathodic_peak_resolved':cresolved,'anodic_peak_resolved':aresolved,
            'cathodic_extremum_at_endpoint':cendpoint,'anodic_extremum_at_endpoint':aendpoint,
            'cycle_index':1,'analysis_scope':'generic_first_cycle_discrete_extrema','method':'discrete_branch_extrema','potential_coordinate':'potential_V','first_cycle_end_index':stop-1,'current_series':current_key,'detection_threshold_A':threshold_A,
            'peak_ratio_if_detected':float(anod/abs(cath)) if anod>threshold_A and cath < -threshold_A else None,
            'warning':'First-cycle discrete extrema include background. Endpoint extrema are not resolved peaks; separation is omitted unless both peaks are interior and above threshold. No baseline subtraction or uncertainty estimation is applied.'}


def save_outputs(result,folder,config):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    import csv
    with open(folder/'cv.csv','w',newline='',encoding='utf-8') as f:
        w=csv.writer(f);series={k:v for k,v in result.items() if k not in ('profiles','profile_time_s','x_m','phase_profiles','phase_names')}
        w.writerow(series.keys());w.writerows(zip(*series.values()))
    with open(folder/'manifest.json','w',encoding='utf-8') as f:json.dump({'config':config,'model_version':'0.2.0','assumptions':['1D planar diffusion approximation','finite impermeable outer boundary','phenomenological two-pool exchange','no ionic migration','no double-layer current','background cathodic term is empirical','parameters are illustrative until calibrated']},f,indent=2)
    with open(folder/'diagnostics.json','w',encoding='utf-8') as f:json.dump(diagnostics(result),f,indent=2)
    with open(folder/'generic_diagnostics.json','w',encoding='utf-8') as f:json.dump(diagnostics(result),f,indent=2)
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots(figsize=(7,4.5));ax.plot(result['potential_V'],1e6*result['current_A']);ax.set(xlabel='Applied potential (V vs configured reference)',ylabel='Current (µA)',title='Simulated CV — exploratory');ax.grid(alpha=.2);fig.tight_layout();fig.savefig(folder/'cv.png',dpi=180);fig.savefig(folder/'cv.svg');plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4.5));ax.plot(result['time_s'],result['surface_oxidized_mol_m3'],label='Ox surface');ax.plot(result['time_s'],result['surface_reduced_mol_m3'],label='Red surface');ax.set(xlabel='Time (s)',ylabel='Surface concentration (mol/m³)');ax.legend();fig.tight_layout();fig.savefig(folder/'surface_concentrations.png',dpi=180);plt.close(fig)

    from .report import extra_outputs
    extra_outputs(result,folder,config)
