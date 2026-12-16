"""Reproducible scientific diagnostics and supplementary exports."""
import csv, hashlib, json, platform
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
import numpy as np
from . import __version__
from .analysis import battery_inventory
from .constitutive import effective_conductivity
from .model import effective_uncompensated_resistance, initial_reduced_fraction, F, area_m2

def optional_streamlit_version():
    """Frontend metadata is optional for backend-only exports."""
    try:
        return version("streamlit")
    except PackageNotFoundError:
        return None


def numerical_method(config):
    """Label the route actually executed, including boundary reconstruction."""
    phase=config.get('transport',{}).get('mode','legacy')=='phase_resolved'
    if not phase:return 'legacy_cell_center_BE_split_exact_exchange_exponential_EC'
    if config.get('numerics',{}).get('electrode_boundary','cell_center')=='linear_face':return 'stable_face_Schur_v03'
    return 'phase_cell_center_Schur_backward_Euler'


def balance(r):
    initial=r['total_inventory_mol'][0]
    return float(np.max(np.abs(r['total_inventory_mol']+r['chemical_loss_inventory_mol']-initial))/max(initial,1e-30))

def extra_outputs(r,folder,c):
    import matplotlib.pyplot as plt
    with (folder/'profiles.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['time_s','x_m','oxidized_mol_m3','reduced_mol_m3','reservoir_oxidized_mol_m3','reservoir_reduced_mol_m3'])
        for t,p in zip(r['profile_time_s'],r['profiles']):
            for x,row in zip(r['x_m'],p): w.writerow([t,x,*row])
    fig,ax=plt.subplots()
    for j,label in enumerate(['Ox','Red','reservoir Ox','reservoir Red']): ax.plot(r['x_m']*1e6,r['profiles'][-1,:,j],label=label)
    ax.set(xlabel='Distance from electrode (µm)',ylabel='Final concentration (mol/m³)');ax.legend();fig.tight_layout();fig.savefig(folder/'profiles.png');fig.savefig(folder/'profiles.svg');plt.close(fig)
    fig,ax=plt.subplots();ax.plot(r['time_s'],r['current_A']*1e6);ax.set(xlabel='Time (s)',ylabel='Current (µA)');fig.tight_layout();fig.savefig(folder/'current.png');plt.close(fig)
    config_text=json.dumps(c,sort_keys=True)
    project=Path(__file__).resolve().parents[1]
    source_hashes={str(path.relative_to(project)):hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted((project/'electrochem').glob('*.py'))}
    source_hashes['app.py']=hashlib.sha256((project/'app.py').read_bytes()).hexdigest()
    meta=json.loads((folder/'manifest.json').read_text());meta.update(software_version=__version__,numerical_method=numerical_method(c),solver_mode=c.get('transport',{}).get('mode','legacy'),electrode_boundary=c.get('numerics',{}).get('electrode_boundary','cell_center'),generic_diagnostics={'file':'generic_diagnostics.json','compatibility_alias':'diagnostics.json','cycle_index':1,'method':'discrete_branch_extrema','scope':'generic_first_cycle_not_qualification_metrics'},config_sha256=hashlib.sha256(config_text.encode()).hexdigest(),source_sha256=source_hashes,python=platform.python_version(),dependencies={k:(optional_streamlit_version() if k == "streamlit" else version(k)) for k in ['numpy','scipy','matplotlib','streamlit','pyyaml']},status='Forward export: configuration-specific numerical status is in numerical_quality.json when supplied; experimental validation is not established')
    (folder/'manifest.json').write_text(json.dumps(meta,indent=2));(folder/'config.json').write_text(json.dumps(c,indent=2))
    summary={'relative_mass_balance_error':balance(r),'inventory':battery_inventory(c),'conductivity_S_m':effective_conductivity(c),'uncompensated_resistance_ohm':effective_uncompensated_resistance(c),'conductivity_provenance':c['electrolyte'].get('conductivity_provenance','illustrative input')}
    charge=np.cumsum(-r['faradaic_current_A'][1:]*np.diff(r['time_s']))/(c['redox']['electrons']*F)
    if 'reduced_inventory_mol' in r:
        discrep=charge-(r['reduced_inventory_mol'][1:]-r['reduced_inventory_mol'][0])-r['chemical_loss_inventory_mol'][1:]
        summary['relative_faradaic_material_balance_error']=float(np.max(abs(discrep))/max(r['total_inventory_mol'][0],1e-30))
        capcharge=np.cumsum(r['capacitive_current_A'][1:]*np.diff(r['time_s']))
        summary['capacitive_charge_max_error_C']=float(np.max(abs(capcharge-r['capacitive_charge_C'][1:])))
    residual=r['interface_potential_V']-r['potential_V']+r['current_A']*effective_uncompensated_resistance(c)
    summary['electrical_closure_max_error_V']=float(np.max(abs(residual)))
    summary['parameter_provenance']=c.get('parameter_provenance',{'status':'illustrative until documented'})
    summary['solver_mode']=c.get('transport',{}).get('mode','legacy')
    summary['initial_reduced_fraction']=initial_reduced_fraction(c['redox'])
    summary['electrode_boundary']=c.get('numerics',{}).get('electrode_boundary','cell_center')
    if 'roundoff_correction_count' in r:
        summary['roundoff_correction_count']=int(r['roundoff_correction_count'].sum())
        summary['roundoff_inventory_added_mol']=float(r['roundoff_correction_inventory_mol'].sum())
        summary['maximum_equation_residuals']={k:float(np.max(abs(r[k]))) for k in ['bv_residual_scaled','linear_residual_scaled','face_residual_scaled','mass_balance_scaled','redox_charge_residual_scaled','iR_residual_V']}
        summary['positivity_note']='Roundoff corrections, if any, are explicitly exported; larger negatives fail the solve.'
    summary['generic_diagnostics_scope']={'cycle_index':1,'method':'discrete_branch_extrema','file':'generic_diagnostics.json','not_qualification_cycle_metrics':True}
    (folder/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    methods=physics_metadata(c)
    meta['assumptions']=methods['assumptions'];meta['governing_equations']=methods['equations'];meta['parameter_provenance']=summary['parameter_provenance'];meta['resolved_physics']=methods
    (folder/'manifest.json').write_text(json.dumps(meta,indent=2,allow_nan=False))
    (folder/'equations.json').write_text(json.dumps(methods,indent=2,allow_nan=False))
    text='# PHYSIMESH MVP 0.3 Alpha simulation report\n\nExploratory; no experimental validation.\n\nReference: '+c['cv']['reference_electrode']+'; cathodic current is negative; no reference conversion.\n\n## Governing equations\n\n'+'\n\n'.join(methods['equations'])+'\n\n## Assumptions and limitations\n\n'+'\n\n'.join(methods['assumptions'])+'\n\n## Numerical diagnostics and provenance (generic peaks: cycle 1 discrete extrema; qualification-cycle metrics are separate)\n\n```json\n'+json.dumps(summary,indent=2)+'\n```\n\nRaw data: cv.csv; aggregate profiles: profiles.csv; phase concentrations where enabled: phase_profiles.csv. Reproduce using config.json and dependency versions in manifest.json.\n'
    (folder/'report.md').write_text(text)
    if 'phase_profiles' in r:
        with (folder/'phase_profiles.csv').open('w',newline='') as f:
            w=csv.writer(f);w.writerow(['time_s','x_m','environment','oxidized_mol_m3_phase','reduced_mol_m3_phase'])
            for t,profiles in zip(r['profile_time_s'],r['phase_profiles']):
                for x,row in zip(r['x_m'],profiles):
                    for name,values in zip(r['phase_names'],row):w.writerow([t,x,name,*values])
        fig,ax=plt.subplots()
        for j,name in enumerate(r['phase_names']):
            ax.plot(r['x_m']*1e6,r['phase_profiles'][-1,:,j,0],label=name+' Ox')
            ax.plot(r['x_m']*1e6,r['phase_profiles'][-1,:,j,1],label=name+' Red',ls='--')
        ax.set(xlabel='Distance (µm)',ylabel='Concentration (mol/m³ phase)');ax.legend();fig.tight_layout()
        fig.savefig(folder/'phase_profiles.png',dpi=160);fig.savefig(folder/'phase_profiles.svg');plt.close(fig)


def physics_metadata(c):
    phase=c.get('transport',{}).get('mode')=='phase_resolved'
    equations=['r=k0*f_kin*(c_O,s*exp(-alpha*nF*eta/RT)-c_R,s*exp((1-alpha)*nF*eta/RT)); I_F=-nFAr',
               'eta=E_interface-E0; E_interface=E_applied-Ru*(I_F+I_background+I_capacitive)',
               'kappa_NE=F^2/(RT)*sum(z_i^2*D_i*c_i); kappa_eff=kappa_NE*H*epsilon/tau',
               'Ru=g*spacing/(kappa_eff*A) when conductivity mode is selected; otherwise supplied Ru',
               'Q_inventory=nF*C_total*V_total; simulated layer volume=A*L; mass-specific loading uses C_total=loading_mol_per_kg_mixture*density_kg_m3',
               'I_background=-A*j_scale*softplus(clip((E_onset-E_interface)/slope,-80,80))']
    assumptions=['Finite planar layer, zero flux at x=L; disk geometry uses area only, no edge or radial physics.',
                 ('Half-cell Fick reconstruction supplies face concentrations; refine space and time independently.' if c.get('numerics',{}).get('electrode_boundary')=='linear_face' else 'First-cell concentrations approximate the electrode surface; refine space and time independently.'),
                 'No phase stability prediction, Poisson/Nernst-Planck field, migration, mechanistic HER or full battery model.',
                 'Background current is empirical and does not consume modeled redox material. Names of materials/species do not supply calibrated parameters.',
                 'All example parameters are illustrative; absence of an oxidation peak is not a uniquely established mechanism.',
                 'Conductivity and fixed phase potentials do not establish charge regulation or electroneutrality. Species charge is accounted through the effective electrode reaction only.']
    if phase:
        from .multiphase import phase_parameters,exchange_generator
        names,eps,ko,kr=phase_parameters(c)
        if c.get('numerics',{}).get('electrode_boundary')=='linear_face':
            equations+=['y_O,face=y_O,first-r*dx/(2D_O); y_R,face=y_R,first+r*dx/(2D_R); c_face=y_face/epsilon_contact']
        equations+=['y_s,alpha=epsilon_alpha*c_s,alpha; dy_s/dt=D_s*d2y_s/dx2+G_s*y_s-delta_s,R*k_loss*y_R',
                    'w_s,alpha=epsilon_alpha*K_s,alpha; k_alpha_to_beta=lambda*w_beta/(w_alpha+w_beta); G_s*w_s=0',
                    'c_s,reference=C_s,total/sum(epsilon_alpha*K_s,alpha); initial Red fraction f_R, initial Ox fraction 1-f_R, both partition-equilibrated',
                    'K=(gamma_ref/gamma_target)*exp(-(DeltaG0+zF*DeltaPhi)/(RT)) when transfer-free-energy input selected',
                    'I_capacitive=A*Cdl*(E_interface_new-E_interface_old)/dt; EC product increment=dt*k_loss*A*dx*sum(y_R,new)']
        assumptions+=['Homogenized, fixed volume fractions are independent of nominal feed composition; only one selected environment contacts electrode.',
                      'Diffusion/exchange/EC sink jointly backward Euler; species-specific exchange obeys detailed balance. Environment diffusion coefficients include any unresolved geometry effects.',
                      'E0 must be supplied for the contacting environment; no automatic formal-potential conversion between environments.',
                      'No spatial EC product field. Constant capacitance is a lumped optional circuit element, not an explicit double-layer model.',
                      'Legacy aggregate profiles use mol/total-volume; phase_profiles.csv uses mol/phase-volume. Initial faradaic flux is set to zero at t=0.']
        return {'equations':equations,'assumptions':assumptions,'environment_names':names,'environment_fractions':eps.tolist(),'K_oxidized':ko.tolist(),'K_reduced':kr.tolist(),'exchange_generator_oxidized_s':exchange_generator(c,'oxidized').tolist(),'exchange_generator_reduced_s':exchange_generator(c,'reduced').tolist(),'conductivity_S_m':effective_conductivity(c),'resistance_ohm':effective_uncompensated_resistance(c)}
    assumptions+=['Legacy immobile reservoir model retained with phenomenological two-pool rates and split exact local decay; no double-layer current.']
    equations+=['dc_O/dt=D_O*d2c_O/dx2-k_out*c_O+k_in*c_res,O; dc_R/dt=D_R*d2c_R/dx2-k_loss*c_R-k_out*c_R+k_in*c_res,R']
    return {'equations':equations,'assumptions':assumptions,'conductivity_S_m':effective_conductivity(c),'resistance_ohm':effective_uncompensated_resistance(c)}
