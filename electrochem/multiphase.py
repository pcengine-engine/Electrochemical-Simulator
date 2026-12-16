"""Conservative planar transport in fixed homogenized environments.

Unknown y_alpha = epsilon_alpha*c_alpha is mol per total mixture volume.
Diffusion, detailed-balance exchange and EC loss are jointly backward Euler.
Only one selected environment contacts the working electrode; no phase geometry
or electrostatic field is inferred from feed fractions.
"""
import numpy as np
from scipy.sparse import diags, block_diag, kron, eye, csc_matrix
from scipy.sparse.linalg import splu
from scipy.optimize import brentq
from .constitutive import resolved_partition


def phase_parameters(c):
    spec=c['transport']; phases=spec['environments'];temp=c['electrolyte']['temperature_K']
    names=[p['name'] for p in phases];eps=np.array([p['fraction'] for p in phases],dtype=float)
    ko=np.array([resolved_partition(p['partition_oxidized'],temp) for p in phases])
    kr=np.array([resolved_partition(p['partition_reduced'],temp) for p in phases])
    return names,eps,ko,kr


def validate_phases(c):
    spec=c['transport'];phases=spec['environments']
    if not 1<=len(phases)<=8: raise ValueError('Use 1 to 8 environments')
    for j,phase in enumerate(phases):
        for key in ['name','fraction','partition_oxidized','partition_reduced','diffusion_oxidized_m2_s','diffusion_reduced_m2_s']:
            if key not in phase:raise ValueError(f'Missing required environment property: environments[{j}].{key}')
    names,eps,ko,kr=phase_parameters(c)
    if len(set(names))!=len(names) or any(not isinstance(n,str) or not n for n in names): raise ValueError('Environment names must be unique nonempty strings')
    if np.any(eps<=0) or not np.isclose(eps.sum(),1,atol=1e-8,rtol=0): raise ValueError('Environment fractions must be positive and sum to 1')
    ref=spec['reference_environment'];active=spec['electrode_environment']
    if ref not in names or active not in names: raise ValueError('Reference/electrode environment must exist')
    j=names.index(ref)
    if not np.isclose(ko[j],1) or not np.isclose(kr[j],1): raise ValueError('Reference environment partition coefficients must equal 1')
    for p in phases:
        for key in ['diffusion_oxidized_m2_s','diffusion_reduced_m2_s']:
            if float(p[key])<0: raise ValueError('Environment diffusivities must be nonnegative')
    seen=set()
    for edge in spec.get('exchange',[]):
        a,b=edge['from'],edge['to']
        if a not in names or b not in names or a==b: raise ValueError('Exchange edge must join two existing environments')
        pair=tuple(sorted((a,b)))
        if pair in seen: raise ValueError('Do not duplicate exchange edges')
        seen.add(pair)
        rates = edge.get('species_rates_s')
        if rates is not None and set(rates) != {'oxidized', 'reduced'}:
            raise ValueError('Supply relaxation rates for both redox species')
        values = rates.values() if rates is not None else (edge['rate_s'],)
        if any(not np.isfinite(rate) or rate < 0 for rate in values):
            raise ValueError('Exchange relaxation rates must be finite and nonnegative')
    red=c['redox']
    if 'oxidized_charge' in red and 'reduced_charge' in red:
        if not np.isclose(red['oxidized_charge']-red['reduced_charge'],red['electrons']): raise ValueError('Ox charge minus Red charge must equal electron count')
    for phase in phases:
        for species in ['oxidized','reduced']:
            part=phase['partition_'+species]
            if isinstance(part,dict) and part.get('mode')=='transfer_free_energy' and species+'_charge' in red and part.get('charge',0)!=red[species+'_charge']:
                raise ValueError('Partition transfer charge must match declared species charge')
    if c.get('numerics',{}).get('electrode_boundary')=='linear_face':
        contact=phases[names.index(active)]
        if min(contact['diffusion_oxidized_m2_s'],contact['diffusion_reduced_m2_s'])<=0:
            raise ValueError('linear_face requires positive contacting-environment diffusivities')
    if c['electrode'].get('double_layer_capacitance_F_m2',0)<0: raise ValueError('Capacitance must be nonnegative')
    if len(phases)*c['numerics'].get('grid_points',120)>8000: raise ValueError('At most 8000 environment/grid unknowns per species')


def exchange_generator(c, species):
    names,eps,ko,kr=phase_parameters(c);weights=eps*(ko if species=='oxidized' else kr)
    g=np.zeros((len(names),len(names)))
    for edge in c['transport'].get('exchange',[]):
        i=names.index(edge['from']);j=names.index(edge['to'])
        rate = edge['species_rates_s'][species] if 'species_rates_s' in edge else edge['rate_s']
        ij=rate*weights[j]/(weights[i]+weights[j]);ji=rate*weights[i]/(weights[i]+weights[j])
        g[j,i]+=ij;g[i,i]-=ij;g[i,j]+=ji;g[j,j]-=ji
    return g


def transport_operator(c, species, n, dx):
    blocks=[]
    for p in c['transport']['environments']:
        d=float(p['diffusion_'+species+'_m2_s']);q=d/dx**2
        main=np.full(n,-2*q);main[0]=main[-1]=-q
        blocks.append(diags([np.full(n-1,q),main,np.full(n-1,q)],[-1,0,1],format='csc'))
    return block_diag(blocks,format='csc')+kron(csc_matrix(exchange_generator(c,species)),eye(n),format='csc')


def simulate_phases(c, *, full_profiles=False):
    from .model import F,R,waveform,area_m2,concentration_molm3,background_density,effective_uncompensated_resistance,initial_reduced_fraction
    from .numerical import face_kinetics,check_positivity
    names,eps,ko,kr=phase_parameters(c);m=len(names);spec=c['transport'];num=c['numerics']
    n=int(num.get('grid_points',120));dx=c['cell']['diffusion_domain_um']*1e-6/n
    A=area_m2(c['electrode']);C=concentration_molm3(c['electrolyte']);ne=c['redox']['electrons']
    active=names.index(spec['electrode_environment']);idx=active*n
    f=initial_reduced_fraction(c['redox'])
    a=np.repeat((C*(1-f)*eps*ko/(eps@ko))[:,None],n,axis=1).ravel()
    b=np.repeat((C*f*eps*kr/(eps@kr))[:,None],n,axis=1).ravel()
    face=num.get('electrode_boundary','cell_center')=='linear_face';contact=spec['environments'][active]
    ro=dx/(2*contact['diffusion_oxidized_m2_s']) if face else 0.
    rr=dx/(2*contact['diffusion_reduced_m2_s']) if face else 0.
    initial=float((a.sum()+b.sum())*A*dx);initial_red=float(b.sum()*A*dx);loss=0.;charge_mol=0.
    kloss=c['electrolyte'].get('chemical_loss_rate_s',0)
    opO=transport_operator(c,'oxidized',n,dx);opR=transport_operator(c,'reduced',n,dx)-kloss*eye(m*n,format='csc')
    alpha=c['electrode'].get('transfer_coefficient',.5);k0=c['electrode']['electron_transfer_k0_m_s']*c['electrode'].get('kinetic_active_fraction',1)
    beta=ne*F/(R*c['electrolyte']['temperature_K']);E0=c['redox']['formal_potential_V'];Ru=effective_uncompensated_resistance(c)
    cap=A*c['electrode'].get('double_layer_capacitance_F_m2',0);bg=c['electrolyte'].get('background',{})
    trace=waveform(c);previous_t=trace[0,0];previous_E=trace[0,1];initial_E=None;cache={}
    keys=['time_s','potential_V','interface_potential_V','current_A','faradaic_current_A','background_current_A','capacitive_current_A','surface_oxidized_mol_m3','surface_reduced_mol_m3','accessible_reduced_inventory_mol','chemical_loss_inventory_mol','total_inventory_mol','reduced_inventory_mol','capacitive_charge_C','bv_residual_scaled','linear_residual_scaled','face_residual_scaled','mass_balance_scaled','redox_charge_residual_scaled','iR_residual_V','minimum_precheck_concentration_mol_m3','roundoff_correction_count','roundoff_correction_inventory_mol','kinetics_applied']
    out={k:[] for k in keys};profiles=[];times=[]
    reaction_fluxes = []
    xtol=float(num.get('potential_root_tolerance_V',1e-13));rtol=float(num.get('potential_root_rtol',4*np.finfo(float).eps))
    for step,(t,Eapp) in enumerate(trace):
        dt=float(t-previous_t);previous_t=t;linear=0.;bres=0.;fres=0.;count=0;added=0.
        if dt>0:
            key=round(dt,12)
            if key not in cache:
                MO=eye(m*n,format='csc')-dt*opO;MR=eye(m*n,format='csc')-dt*opR
                lo=splu(MO);lr=splu(MR);source=np.zeros(m*n);source[idx]=dt/dx
                cache[key]=(lo,lr,lo.solve(source),lr.solve(source),MO,MR,source)
            lo,lr,ha,hb,MO,MR,source=cache[key];abase=lo.solve(a);bbase=lr.solve(b)
            def kinetic(v):return face_kinetics(abase[idx],bbase[idx],ha[idx]+ro,hb[idx]+rr,k0,eps[active],alpha,beta,v-E0)
        else:
            def kinetic(v):return 0.,float(a[idx]/eps[active]),float(b[idx]/eps[active]),0.
        def electrical(v):
            flux,ca,cb,res=kinetic(v);i_f=-ne*F*A*flux;ib=A*background_density(v,bg);ic=cap*(v-previous_E)/dt if dt>0 else 0.
            return v-Eapp+Ru*(i_f+ib+ic)
        if Ru==0:Eint=float(Eapp)
        else:
            span=1.;low=Eapp-span;high=Eapp+span
            for _ in range(60):
                if electrical(low)<=0<=electrical(high):break
                span*=2;low=Eapp-span;high=Eapp+span
            else:raise ValueError(f'Unbracketed interfacial potential at t={t:g}')
            try:Eint=brentq(electrical,low,high,xtol=xtol,rtol=rtol,maxiter=150)
            except (ValueError,RuntimeError) as exc:raise ValueError(f'Nonlinear electrical solve failed at t={t:g}: {exc}') from exc
        flux,ca,cb,bres=kinetic(Eint);i_f=-ne*F*A*flux;ib=A*background_density(Eint,bg);ic=cap*(Eint-previous_E)/dt if dt>0 else 0.
        if dt>0:
            anew=abase-ha*flux;bnew=bbase+hb*flux
            residualO=MO@anew-(a-source*flux);residualR=MR@bnew-(b+source*flux)
            linear=float(max(np.max(abs(residualO)),np.max(abs(residualR)))/max(C,np.max(abs(a)),np.max(abs(b)),1e-30))
            anew,minO,nO,cO=check_positivity(anew,C,num.get('positivity_tolerance_mol_m3'))
            bnew,minR,nR,cR=check_positivity(bnew,C,num.get('positivity_tolerance_mol_m3'))
            a=anew;b=bnew;minimum=min(minO,minR);count=nO+nR;added=(cO+cR)*A*dx
            fres=float(max(abs(ca-(a[idx]-ro*flux)/eps[active]),abs(cb-(b[idx]+rr*flux)/eps[active]))/max(C/eps[active],1e-30))
            loss+=dt*kloss*b.sum()*A*dx;charge_mol+=flux*A*dt
        else:minimum=float(min(a.min(),b.min()))
        if initial_E is None:initial_E=Eint
        previous_E=Eint;inventory=float((a.sum()+b.sum())*A*dx);red_inventory=float(b.sum()*A*dx)
        mass_error=abs(inventory+loss-initial)/max(initial,1e-30)
        charge_error=abs(charge_mol-(red_inventory-initial_red)-loss)/max(initial,1e-30)
        vals=[t,Eapp,Eint,i_f+ib+ic,i_f,ib,ic,ca,cb,b.reshape(m,n)[active].sum()*A*dx,loss,inventory,red_inventory,cap*(Eint-initial_E),bres,linear,fres,mass_error,charge_error,Eint-Eapp+Ru*(i_f+ib+ic),minimum,count,added,int(dt>0)]
        for k,v in zip(keys,vals):out[k].append(float(v))
        if full_profiles:
            reaction_fluxes.append(flux)
        if full_profiles or step==0 or step%max(1,len(trace)//20)==0 or step==len(trace)-1:
            profiles.append(np.stack((a.reshape(m,n).T,b.reshape(m,n).T),axis=-1));times.append(t)
    out={k:np.asarray(v) for k,v in out.items()};yp=np.asarray(profiles)
    out['phase_profiles']=yp/eps[None,None,:,None];out['phase_names']=names
    accessible=yp[:,:,active,:];other=yp.sum(axis=2)-accessible
    out['profiles']=np.concatenate((accessible,other),axis=2);out['profile_time_s']=np.asarray(times);out['x_m']=(np.arange(n)+.5)*dx
    if full_profiles:
        out['reaction_flux_mol_m2_s'] = np.asarray(reaction_fluxes)
    if out['mass_balance_scaled'].max()>1e-7:raise ValueError('Conservation discrepancy exceeds 1e-7; no verification claim allowed')
    return out
