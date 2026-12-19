"""Save equation/input traceability and empirical composition-wiring probes.
Perturbations test software wiring only; never replace frozen benchmark inputs.
"""
import copy,csv,hashlib,inspect,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from electrochem.model import load_config,simulate,concentration_molm3,effective_uncompensated_resistance,area_m2
from electrochem.constitutive import effective_conductivity,equilibrium_effective_diffusion
OUT=ROOT/'results/peng_audit'


def walk(node,prefix=''):
    if isinstance(node,dict):
        for k,v in node.items():yield from walk(v,prefix+'.'+str(k) if prefix else str(k))
    elif isinstance(node,list):
        for j,v in enumerate(node):yield from walk(v,prefix+'.'+str(j))
    else:yield prefix,node


def role(path,c):
    phase=c.get('transport',{}).get('mode')=='phase_resolved';mass='redox_loading_mol_kg_mixture' in c['electrolyte'];conductive=c['cell'].get('resistance_mode','manual')=='conductivity'
    if path.startswith('parameter_provenance') or path=='name':return 'provenance_only','No equations; recorded in report'
    if path.startswith('numerics.'):return 'numerical_control','waveform, diffusion matrix and boundary concentration reconstruction'
    if path.startswith('electrolyte.components.'):
        e=c['electrolyte']
        if path.endswith('.toluene') and not mass and e.get('composition_basis')=='volume_fraction' and 'redox_concentration_M_total' not in e:
            return 'nominal_loading_input','C_total=1000*C_oil_M*nominal_oil_volume_fraction; not a morphology or partition law'
        return 'recipe_validation_only','Normalized mass/volume recipe; not mapped to phase fractions, D, K or conductivity. Coupled recipe edits can alter an explicitly used oil loading fraction.'
    if path in ['electrolyte.solvent','electrolyte.salt','electrolyte.redox_species','electrolyte.cosurfactant_identity','electrode.material','electrode.counter_material','cv.reference_electrode','cell.shape']:return 'metadata_only','Identity/reference label; no parameter database or conversion'
    if path.startswith('electrolyte.conductivity_provenance') or path.startswith('electrolyte.conductivity_source'):return 'provenance_only','No numeric effect'
    if path=='electrolyte.type' or path=='electrolyte.composition_basis':return 'loading_branch_or_validation','Controls conversion rules; does not infer microstructure'
    if path in ['electrolyte.redox_loading_mol_kg_mixture','electrolyte.mixture_density_kg_m3']:return 'current_and_inventory' if mass else 'inactive', 'C_total=mass-specific loading × mixture density; mol/kg-mixture is not mol/L'
    if path in ['electrolyte.redox_concentration_M','electrolyte.redox_concentration_M_total','electrolyte.nmpi_concentration_M_in_toluene']:return ('ignored_due_mass_loading' if mass else 'loading_input'),'Mass-specific loading takes precedence when present; otherwise explicit molarity/volume-basis loading'
    if path=='electrolyte.conductivity_S_m' or path.startswith('electrolyte.conductivity_model'):return ('current_via_Ru' if conductive else 'reported_property_only'),'kappa→Ru only when conductivity resistance mode is selected'
    if path=='cell.electrolyte_volume_mL':return 'inventory_only','Q_cell=nF*C_total*V; no replenishment of finite PDE layer'
    if path in ['cell.electrode_spacing_mm','cell.resistance_geometry_factor']:return ('current_via_Ru' if conductive else 'ignored_in_manual_Ru'),'Ru=g*spacing/(kappa*A) only in conductivity mode'
    if path=='cell.uncompensated_resistance_ohm':return ('ignored_in_conductivity_Ru' if conductive else 'current_via_Ru'),'E_interface=E_applied-I_total*Ru'
    if path=='cell.resistance_mode':return 'model_selection','Select supplied EIS/manual Ru or uniform-path conductivity Ru'
    if path=='cell.diffusion_domain_um':return 'transport_and_active_inventory','dx=L/N; simulated layer volume=A*L'
    if path.startswith('redox.diffusion_'):return ('ignored_in_phase_solver' if phase else 'transport'),'Phase solver uses per-environment diffusivities; legacy uses these fields'
    if path.startswith('redox.') and path.endswith('_charge'):return 'partition_charge_or_validation','Used in free-energy partition inputs or electron-count consistency; direct K has no separate charge field equation'
    if path.startswith('transport.environments.'):
        if path.endswith('.name'):return 'environment_identifier','Graph/selection key, not a material-property lookup'
        if '.diffusion_' in path:return 'transport','D_alpha*second spatial derivative of phase-weighted amount'
        if '.partition_' in path:return 'initial_equilibrium_and_exchange','Species-specific K gives epsilon*K weights, initial state and detailed-balance rates; reference K=1 fixed'
        if path.endswith('.fraction'):return 'phase_mass_balance','Phase-weighted y=epsilon*c, not weight fraction; supplied independently'
    if path.startswith('transport.exchange.'):return 'interphase_exchange','G_s with column sums zero and G_s*(epsilon*K_s)=0'
    if path.startswith('electrolyte.partition.') or path=='electrolyte.redox_accessible_fraction':return ('ignored_in_phase_solver' if phase else 'legacy_exchange_or_initialization'),'Phenomenological legacy pools only'
    if path.startswith('electrolyte.background.'):return 'empirical_current','Softplus background; onset/slope inactive when scale=0'
    if path=='electrolyte.chemical_loss_rate_s':return 'chemical_sink','Reduced-state loss; zero for ferrocene conservation audit'
    if path.startswith('cv.'):return 'waveform','Piecewise-linear potential trajectory and sample times'
    if path.startswith('electrode.'):return 'geometry_or_kinetics','Area, BV k0/alpha, kinetic activity and optional lumped Cdl'
    if path.startswith('redox.'):return 'redox_kinetics_or_initialization','nF current conversion, formal potential or initial redox population'
    if path.startswith('transport.'):return 'model_selection_or_identifier','Select phase model, reference environment and electrode-contacting environment'
    if path=='electrolyte.temperature_K':return 'kinetics_and_NE','nF/RT and NE conductivity; no automatic Arrhenius scaling'
    return 'unclassified_manual_review','Inspect before claiming this input is active'


def main():
    inputs=[];probes=[]
    for label,path in [('Peng_A','benchmarks/peng2021/case_A.json'),('Peng_C','benchmarks/peng2021/case_C.json'),('Peng_E','benchmarks/peng2021/case_E.json'),('NMPI_existing','examples/nmpi_mvp02.yaml')]:
        c=load_config(ROOT/path)
        for key,value in walk(c):
            scope,eq=role(key,c);inputs.append({'configuration':label,'input_path':key,'value':json.dumps(value),'scope':scope,'equation_or_effect':eq})
        quick=copy.deepcopy(c);quick['numerics'].update(grid_points=60,time_step_s=.25);base=simulate(quick)
        modifications=[]
        components=quick['electrolyte']['components'];names=list(components)
        if len(names)>=2:
            def recipe(cfg):
                e=cfg['electrolyte']['components'];delta=min(.01,e[names[1]]/2);e[names[0]]+=delta;e[names[1]]-=delta
            modifications.append(('normalized_feed_composition',recipe))
        modifications.extend([
            ('conductivity_at_current_resistance_mode',lambda cfg:cfg['electrolyte'].update(conductivity_S_m=cfg['electrolyte']['conductivity_S_m']*1.1)),
            ('total_cell_volume_inventory_only',lambda cfg:cfg['cell'].update(electrolyte_volume_mL=cfg['cell']['electrolyte_volume_mL']*1.1)),
            ('legacy_redox_diffusivity',lambda cfg:cfg['redox'].update(diffusion_oxidized_m2_s=cfg['redox']['diffusion_oxidized_m2_s']*1.1)),
            ('actual_environment_diffusivity',lambda cfg:cfg['transport']['environments'][0].update(diffusion_oxidized_m2_s=cfg['transport']['environments'][0]['diffusion_oxidized_m2_s']*1.1)),
            ('electrode_material_name_metadata',lambda cfg:cfg['electrode'].update(material='metadata_probe_material'))])
        for name,modify in modifications:
            cfg=copy.deepcopy(quick);modify(cfg);r=simulate(cfg);relative=float(np.linalg.norm(r['current_A']-base['current_A'])/max(np.linalg.norm(base['current_A']),1e-30))
            probes.append({'configuration':label,'probe':name,'relative_L2_current_change':relative,'bitwise_identical_current':bool(np.array_equal(r['current_A'],base['current_A'])),'parameter_refit':False,'purpose':'Wiring sensitivity only; does not alter frozen predictions'})
    with (OUT/'input_traceability.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(inputs[0]),lineterminator='\n');w.writeheader();w.writerows(inputs)
    (OUT/'input_sensitivity.json').write_text(json.dumps(probes,indent=2))
    from electrochem import model,constitutive,multiphase
    from electrochem.report import physics_metadata
    from electrochem.analysis import battery_inventory
    bindings=[
        ('CV waveform','Piecewise linear E(t), duration=abs(deltaE)/scan_rate',model.waveform,'cv start/vertex/end, scan rate, cycles, dt','time_s,potential_V','test_cycles; saved actual_dt fields','Time interpolation and sample resolution affect extrema'),
        ('Mass-specific loading','C_total=loading_mol_kg_mixture*rho_kg_m3',model.concentration_molm3,'mass-specific loading, measured/assumed mixture density','mol/m3, initial inventory','test_mass_basis_is_not_volume_basis','Peng mixture densities absent; common 1000 kg/m3 is explicit assumption'),
        ('Phase equilibrium','c_ref=C_total/sum(epsilon*K)',constitutive.equilibrium_distribution,'volume fractions, species-specific K','phase concentrations','test_partition_mass_balance; test_partition_equilibrium_no_electrode_perturbation','No Peng phase K or environment fractions measured'),
        ('Transfer free energy','K=(gamma_ref/gamma_target)*exp(-(DG0+zF*dPhi)/RT)',constitutive.transfer_partition_coefficient,'DG0, activity coefficients, charge, phase potential, T','K_target/ref','test_transfer_standard_states; test_partition_transfer_and_finite_validation; test_transfer_electrochemical_potential_balance','No predicted phase electrostatics/thermodynamics'),
        ('Conservative exchange','k_ab=lambda*w_b/(w_a+w_b); G*w=0',multiphase.exchange_generator,'epsilon*K for each species, exchange graph/rates','generator G_s','test_detailed_balance','No independently measured Peng exchange rates; not invented'),
        ('Diffusion and EC','dy/dt=D*d2y/dx2+G*y-delta_sR*k_loss*y_R',multiphase.transport_operator,'D_alpha, epsilon, K, exchange, dx, loss','phase concentration profiles','test_diffusion_neumann; test_export_phase_units_and_implicit_ec','Finite insulating domain; constant homogenized coefficients'),
        ('Electrode flux / BV','r=k0*(cO_face*exp(-alpha*beta*eta)-cR_face*exp((1-alpha)*beta*eta))',multiphase.simulate_phases,'k0, alpha, E0, T, n, face concentrations','faradaic_current_A, surface fields','test_ferrocene_initialization_and_face_boundary; theory/results.json','No per-case calibrated kinetics; exponential clipping at ±80'),
        ('Half-cell boundary','yO_face=yO_0-r*dx/(2DO); yR_face=yR_0+r*dx/(2DR)',multiphase.simulate_phases,'flux, dx, contacting D, epsilon','surface concentrations, flux bounds','test_ferrocene_initialization_and_face_boundary; boundary_flux_source','Optional numerical correction; old cell-centre approximation retained and compared'),
        ('Conductivity','kappa_eff=F^2/(RT)*sum(z^2 D c)*H*epsilon/tau',constitutive.conductivity_from_ions,'ion data, T, morphology/correlation','S/m','test_conductivity_units_and_geometry; synthetic_NE_coupling','Peng comparison uses measured graph kappa; no guessed ion mobility law'),
        ('Resistance','Ru=g*spacing/(kappa*A)',model.effective_uncompensated_resistance,'mode, supplied EIS R or kappa, g, spacing, area','Ru, interface potential','test_conductivity_coupling; saved resistance_paths.json','3 mm uniform slab path is assumed, not cell geometry inferred from weight fractions'),
        ('iR closure','E_int=E_app-(IF+Ibg+IC)*Ru',multiphase.simulate_phases,'Ru, total current, applied potential','interface_potential_V','test_coupled_mass_charge_nonnegative; all saved electrical residuals/sign checks','Published data already corrected; compensation protocol not reconstructable'),
        ('Capacitance and empirical background','IC=A*Cdl*dE_int/dt; Ibg=-A*j_scale*softplus(z)',multiphase.simulate_phases,'Cdl, background parameters, potential, dt','capacitive_current_A,background_current_A','test_capacitive_blank_ramp_and_volume_scope','Both disabled in fixed Peng comparison; background not mechanistic HER'),
        ('Mass / charge accounting','N_O+N_R+N_P=N0; deltaN_R+N_P=-sum(IF*dt)/(nF)',multiphase.simulate_phases,'phase-weighted concentrations, flux, initial redox state, loss','total/reduced/product inventories','test_coupled_mass_charge_nonnegative; test_ferrocene_initialization_and_face_boundary','Redox-equivalent accounting, not full ionic electroneutrality or counter-electrode model'),
        ('Peak extraction','First-cycle branch extrema; separation only for resolved interior peaks',model.diagnostics,'potential/current trace, threshold','peak currents, potentials, separation, flags','test_first_cycle_and_endpoint_detection','No capacitive/blank correction, continuous fitting or experimental uncertainty'),
        ('Homogenized D limit','D_eff=sum(epsilon*K*D)/sum(epsilon*K)',constitutive.equilibrium_effective_diffusion,'independently justified phase fractions,K,D','fast-exchange long-wave effective D','test_mass_basis_is_not_volume_basis; test_fast_exchange_diffusion_limit','Not a universal fitted D(composition); not applied again inside phase PDE'),
        ('Mass-to-volume conversion','phi_i=(w_i/rho_i)/sum(w_j/rho_j)',constitutive.volume_fractions_from_mass,'normalized weight fractions, component densities, explicit additive-volume assumption','feed volume fractions','test_mass_basis_is_not_volume_basis','Nonideal volume changes omitted; not used to assign Peng environments')]
    bindings.extend([
        ('Initial redox populations','yO=(1-fR)*C*epsilon*KO/sum(epsilon*KO); yR=fR*C*epsilon*KR/sum(epsilon*KR)',multiphase.simulate_phases,'initial reduced fraction, loading, epsilon, KO, KR','initial O/R phase inventories','test_ferrocene_initialization_and_face_boundary; test_initial_state_legacy_and_invalid_face','Default remains all oxidized; Fc oxidation-first benchmarks explicitly start all reduced'),
        ('Legacy split model','dcO/dt=DO*d2cO/dx2-exchange; dcR/dt=DR*d2cR/dx2-exchange-k_loss*cR',model.simulate,'legacy D, accessible fraction, two-pool rates, EC rate','legacy CV and pool concentrations','test_conservation_no_loss; test_loss_reduces_inventory; test_initial_state_legacy_and_invalid_face','Legacy pools immobile; exchange and decay split; new face reconstruction not available in legacy mode'),
        ('Empirical background density','jbg=-j_scale*log(1+exp(clip((Eonset-Eint)/slope,-80,80)))',model.background_density,'background scale, onset and slope','background current density A/m2','test_ir_and_export; test_coupled_mass_charge_nonnegative','Not HER or solvent-breakdown chemistry; disabled for fixed Peng cases'),
        ('Cell inventory bound','N=C_total*V_cell; Q=nF*N; capacity_mAh=Q/3.6',battery_inventory,'nominal concentration, total cell volume, n','nominal single-side capacity','test_loading_and_nominal_concentration','Not accessible CV charge or full-cell capacity; changing cell volume does not set PDE transport length'),
        ('Geometric area','A_disk=pi*(radius_mm*1e-3)^2; A_rectangle=width_mm*height_mm*1e-6',model.area_m2,'supported planar dimensions','area m2 and current/inventory multiplier','Randles-Sevcik and Cottrell benchmarks use this area; saved source area equals 0.07065 cm2','No disk-edge, radial or porous transport physics')])
    equations=[]
    for name,eq,fn,ins,outs,tests,errors in bindings:
        file=Path(inspect.getsourcefile(fn)).relative_to(ROOT);line=inspect.getsourcelines(fn)[1]
        equations.append({'equation':name,'relation':eq,'implementation':f'{file}:{line} ({fn.__name__})','inputs':ins,'outputs':outs,'executed_test_or_evidence':tests,'remaining_errors_or_limits':errors})
    with (OUT/'equation_traceability.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(equations[0]),lineterminator='\n');w.writeheader();w.writerows(equations)
    (OUT/'equation_traceability.json').write_text(json.dumps(equations,indent=2))
    unknown=[r for r in inputs if r['scope']=='unclassified_manual_review']
    print(json.dumps({'input_rows':len(inputs),'equations':len(equations),'wiring_probes':len(probes),'unclassified':unknown},indent=2))

if __name__=='__main__':main()
