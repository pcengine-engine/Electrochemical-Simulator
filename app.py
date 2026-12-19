"""PHYSIMESH MVP 0.3 Alpha guided scientific workbench."""
import copy, hashlib, io, json, tempfile, zipfile
from pathlib import Path
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
from electrochem.model import load_config, validate, simulate, save_outputs, diagnostics, area_m2, concentration_molm3, initial_reduced_fraction
from electrochem.analysis import battery_inventory
from electrochem.constitutive import effective_conductivity, resolved_partition
from electrochem.model import effective_uncompensated_resistance
from electrochem.inference import matched_current, joint_fit, calibrate_conductivity
from electrochem.orchestration.heldout_cv import read_scan_csv, scan_rates
from electrochem.workbench.heldout import render_heldout
from qualification_workflow import forward_export, qualify, bundle_directory, configuration_digest
from electrochem.verification import VerificationPolicy

st.set_page_config(page_title='PHYSIMESH • MVP 0.3 Alpha',layout='wide')

def widget_key(name):
    return str(st.session_state.get('config_epoch',0))+'_'+name

def selectbox(label,options,**kwargs):
    kwargs['key']=widget_key(str(kwargs.get('key',label)))
    return st.selectbox(label,options,**kwargs)

def replace_config(config):
    epoch=st.session_state.get('config_epoch',0)+1
    st.session_state.clear()
    st.session_state.config=config
    st.session_state.config_epoch=epoch

st.title('PHYSIMESH Electrochemical Simulation')
st.caption('PhysiCore Engine · MVP 0.3 Alpha · Forward results need independent numerical verification; no experimental validation')
if 'config' not in st.session_state: st.session_state.config=load_config('examples/mvp03_alpha.yaml')
with st.sidebar:
    st.header('Configuration')
    uploaded=st.file_uploader('Reload exported configuration JSON',type=['json'])
    if uploaded and st.button('Load configuration'):
        try:
            loaded=json.load(uploaded);validate(loaded);replace_config(loaded);st.rerun()
        except Exception as exc: st.error(str(exc))
    preset=selectbox('Example',['Conventional','NMPI 80/5/15','NMPI MVP 0.2 coupled','MVP 0.3 Alpha planar reference'],index=3)
    if st.button('Load example'):
        replace_config(load_config({'Conventional':'examples/conventional.yaml','NMPI 80/5/15':'examples/nmpi_microemulsion.yaml','NMPI MVP 0.2 coupled':'examples/nmpi_mvp02.yaml','MVP 0.3 Alpha planar reference':'examples/mvp03_alpha.yaml'}[preset]));st.rerun()
c=copy.deepcopy(st.session_state.config);e=c['electrolyte'];el=c['electrode'];cell=c['cell'];cv=c['cv'];red=c['redox'];num=c['numerics']
def number(node,key,label,minimum=None,integer=False,prefix=""):
    value=int(node.get(key,1)) if integer else float(node.get(key,0))
    kwargs={'value':value,'key':widget_key(prefix+key)}
    if minimum is not None: kwargs['min_value']=int(minimum) if integer else float(minimum)
    if not integer: kwargs['format']='%.8g'
    node[key]=st.number_input(label,**kwargs)
def text(node,key,label,default=''):
    node[key]=st.text_input(label,value=node.get(key,default),key=widget_key(key))

st.header('1 · Electrolyte')
e['type']=selectbox('Electrolyte type',['conventional','microemulsion'],index=['conventional','microemulsion'].index(e['type']))
st.header('2 · Composition and species')
text(e,'solvent','Solvent identity (metadata)','water')
text(e,'salt','Supporting salt identity (metadata; conductivity supplied below)','unspecified')
text(e,'redox_species','Redox species identity (metadata)','NMPI' if e['type']=='microemulsion' else 'Ox/Red')
def mass_loading_inputs(node):
    number(node,'redox_loading_mol_kg_mixture','Redox loading (mol/kg of total mixture)',0)
    node.setdefault('mixture_density_kg_m3',1000.)
    number(node,'mixture_density_kg_m3','Mixture density (kg/m³); record measured or assumed provenance',.000001)
    st.caption('Total mol/m³ = mol/kg-mixture × kg/m³. This does not convert feed weight fractions into environment volume fractions.')

confirmed=True
if e['type']=='microemulsion':
    components=e.setdefault('components',{'water':0.8,'toluene':0.05,'sls':0.15})
    if 'sls' in components:
        st.warning('80% water / 5% toluene / 15% SLS is an illustrative recipe, not a proven stable microemulsion. Percent basis must be selected explicitly.')
    else: st.info('Preserve the recorded experimental preparation basis. Feed fractions do not automatically supply diffusion, conductivity, partition or phase-volume data.')
    known_mass=e.get('composition_basis')=='mass_fraction' and 'redox_loading_mol_kg_mixture' in e
    options=['Select basis','mass_fraction'] if known_mass else ['Select basis','volume_fraction','mass_fraction']
    basis=selectbox('Recipe basis',options,index=0)
    confirmed=basis!='Select basis';e['composition_basis']=basis
    if set(components).issubset({'water','toluene','sls','cosurfactant'}): components.setdefault('cosurfactant',0.)
    for k in list(components): number(components,k,k+' fraction',0)
    st.caption('Recipe inputs normalize the preparation record. Only explicit loading conversions affect concentration; no undocumented composition-property law is applied.')
    text(e,'cosurfactant_identity','Cosurfactant identity (metadata)','1-butanol included in S stock' if '1_butanol' in components else 'none')
    if 'redox_loading_mol_kg_mixture' in e: mass_loading_inputs(e)
    elif basis=='volume_fraction':
        loading_options=['Total prepared molarity']
        if 'toluene' in components:
            loading_options.append('Stock molarity in toluene')
        prefer_stock='redox_concentration_M_total' not in e and len(loading_options)>1
        loading=selectbox('Volume recipe redox loading',loading_options,index=int(prefer_stock))
        if loading=='Stock molarity in toluene':
            e.pop('redox_concentration_M_total',None)
            e.setdefault('nmpi_concentration_M_in_toluene',0.01)
            number(e,'nmpi_concentration_M_in_toluene','Redox concentration in toluene (M)',0)
        else:
            e.setdefault('redox_concentration_M_total',e.get('nmpi_concentration_M_in_toluene',0.01)*components.get('toluene',0.))
            number(e,'redox_concentration_M_total','Measured/prepared total redox concentration (M)',0,prefix='volume_')
    else:
        e.setdefault('redox_concentration_M_total',0.0005);number(e,'redox_concentration_M_total','Measured/prepared total redox concentration (M); required for mass basis',0)
else:
    if 'redox_loading_mol_kg_mixture' in e: mass_loading_inputs(e)
    else:
        e.setdefault('redox_concentration_M',0.001);number(e,'redox_concentration_M','Total redox concentration (M)',0)
number(e,'temperature_K','Temperature (K)',1)
cm=e.setdefault('conductivity_model',{'mode':'measured'})
mode_index=2 if cm.get('mode')=='nernst_einstein' else (1 if e.get('conductivity_provenance')=='Measured input' else 0)
mode=selectbox('Conductivity source',['Illustrative input','Measured input','Nernst–Einstein estimate'],index=mode_index)
e['conductivity_provenance']=mode
if mode=='Nernst–Einstein estimate':
    cm['mode']='nernst_einstein'
    st.caption('Independent ions. Enter actual ionic concentrations, not automatically the redox concentration. Correlation and morphology parameters require calibration.')
    ions=cm.setdefault('ions',[{'charge':1.,'diffusion_m2_s':1e-9,'concentration_mol_m3':100.},{'charge':-1.,'diffusion_m2_s':1e-9,'concentration_mol_m3':100.}])
    table=st.data_editor(ions,num_rows='dynamic',key=widget_key('ion_table'))
    cm['ions']=table.to_dict('records') if hasattr(table,'to_dict') else table
    for key,label,minimum in [('correlation_factor','Correlation factor',.000001),('conducting_fraction','Conducting volume fraction',.000001),('tortuosity','Tortuosity',1.)]:
        cm.setdefault(key,1.);number(cm,key,label,minimum,prefix='conductivity_')
    try: e['conductivity_S_m']=effective_conductivity(c)
    except Exception as exc: st.error(str(exc))
else:
    cm['mode']='measured';number(e,'conductivity_S_m','Conductivity (S/m)',1e-12)
text(e,'conductivity_source','Conductivity source / measurement conditions (provenance)','Illustrative until independently measured')
with st.expander('Conductivity calibration across compositions and temperatures'):
    st.caption('Upload a JSON list of measured records: composition_id, temperature_K, measured_S_m, ions, conducting_fraction and tortuosity. Fits one global correlation factor; no phase-stability inference.')
    records=st.file_uploader('Conductivity calibration records JSON',type=['json'])
    if records and st.button('Calibrate conductivity'):
        try: st.session_state.calibration=calibrate_conductivity(json.loads(records.getvalue()))
        except Exception as exc: st.error(str(exc))
    if 'calibration' in st.session_state:
        st.json(st.session_state.calibration)
        st.download_button('Export conductivity calibration',json.dumps(st.session_state.calibration,indent=2),'conductivity_calibration.json')
        st.caption('Enter the fitted correlation factor above to apply it; inspect residuals and measurement provenance first.')
st.header('3 · Electrodes')
text(el,'material','Working electrode material (metadata)')
text(el,'counter_material','Counter electrode material (metadata; counter kinetics unsupported)','platinum')
el['geometry']=selectbox('Planar approximation geometry',['planar_disk','planar_rectangle'],index=['planar_disk','planar_rectangle'].index(el['geometry']))
st.info('Only planar 1D transport is solved. Disk edge, cylindrical, spherical, porous and flow physics are unsupported. Material changes require calibrated k0 and diffusion values.')
if el['geometry']=='planar_disk': number(el,'radius_mm','Disk radius (mm)',0.001)
else:
    el.setdefault('width_mm',3);el.setdefault('height_mm',3)
    number(el,'width_mm','Width (mm)',0.001);number(el,'height_mm','Height (mm)',0.001)
number(el,'electron_transfer_k0_m_s','Butler–Volmer k0 (m/s)',1e-12)
number(el,'transfer_coefficient','Transfer coefficient α',0.001)
number(el,'kinetic_active_fraction','Kinetic activity fraction',0.001)
st.header('4 · Quantity and cell')
number(cell,'electrolyte_volume_mL','Total electrolyte volume (mL); inventory only',0.001)
text(cell,'shape','Cell shape (metadata)','vial')
number(cell,'electrode_spacing_mm','Electrode spacing (mm)',0.001)
number(cell,'diffusion_domain_um','Impermeable planar domain thickness (µm)',0.001)
resistance=selectbox('Resistance model',['Independent Ru input','Uniform slab estimate spacing/(conductivity × area)'],index=int(cell.get('resistance_mode','manual')=='conductivity'))
cell['resistance_mode']='conductivity' if resistance.startswith('Uniform') else 'manual'
if cell['resistance_mode']=='conductivity':
    cell.setdefault('resistance_geometry_factor',1.);number(cell,'resistance_geometry_factor','Calibrated resistance geometry factor',.000001)
else: number(cell,'uncompensated_resistance_ohm','Uncompensated resistance (Ω)',0)
st.caption('Spacing affects the slab estimate only; no spatial potential field. Total volume does not set transport length.')
st.header('5 · Cyclic voltammetry and mechanism')
text(cv,'reference_electrode','Reference electrode (metadata; enter all potentials on this scale)')
for key,label in [('start_V','Start (V)'),('vertex_V','Vertex (V)'),('end_V','End (V)'),('scan_rate_V_s','Scan rate (V/s)')]: number(cv,key,label)
number(cv,'cycles','Cycles',1,True)
number(red,'formal_potential_V','Formal potential (V vs selected reference)')
number(red,'electrons','Electron count',1,True)
state_options=['fraction','oxidized','reduced','mixed']
initial_mode=selectbox('Initial redox state',state_options,index=state_options.index(red.get('initial_state','fraction')))
if initial_mode=='fraction':
    red.pop('initial_state',None);red.setdefault('initial_reduced_fraction',0.)
    number(red,'initial_reduced_fraction','Initial reduced fraction (Fc starts reduced; ferrocenium starts oxidized)',0)
elif initial_mode=='mixed':
    red['initial_state']='mixed'
    if not 0<red.get('initial_reduced_fraction',0)<1:red['initial_reduced_fraction']=.5
    number(red,'initial_reduced_fraction','Initial reduced fraction (mixed state)',0)
else:
    red['initial_state']=initial_mode;red['initial_reduced_fraction']=0. if initial_mode=='oxidized' else 1.
    st.caption('Initial reduced fraction = '+str(red['initial_reduced_fraction']))
transport=c.setdefault('transport',{'mode':'legacy'})
transport['mode']=selectbox('Transport solver',['legacy','phase_resolved'],index=int(transport.get('mode')=='phase_resolved'))
if transport['mode']=='legacy':
    for key in ['diffusion_oxidized_m2_s','diffusion_reduced_m2_s']: number(red,key,key+' (m²/s)',1e-15)
    el['double_layer_capacitance_F_m2']=0.
else:
    st.caption('Phase-resolved here means fixed, homogenized environments on the same planar grid. Environment fractions are independent of feed fractions. No resolved droplets, micelles or electric potential field.')
    templates=load_config('examples/nmpi_mvp02.yaml')['transport'] if e['type']=='microemulsion' else {'environments':[{'name':'bulk','fraction':1.,'partition_oxidized':1.,'partition_reduced':1.,'diffusion_oxidized_m2_s':red['diffusion_oxidized_m2_s'],'diffusion_reduced_m2_s':red['diffusion_reduced_m2_s']}],'reference_environment':'bulk','electrode_environment':'bulk','exchange':[]}
    for key,value in templates.items(): transport.setdefault(key,copy.deepcopy(value))
    count=st.number_input('Number of transport environments',min_value=1,max_value=8,value=len(transport['environments']))
    phases=transport['environments'][:count]
    while len(phases)<count:
        phases.append({'name':'environment_'+str(len(phases)+1),'fraction':1/count,'partition_oxidized':1.,'partition_reduced':1.,'diffusion_oxidized_m2_s':1e-10,'diffusion_reduced_m2_s':1e-10})
    names=[p['name'] for p in phases]
    transport['reference_environment']=selectbox('Partition reference environment',names,index=names.index(transport['reference_environment']) if transport['reference_environment'] in names else 0)
    transport['electrode_environment']=selectbox('Environment contacting electrode',names,index=names.index(transport['electrode_environment']) if transport['electrode_environment'] in names else 0)
    red.setdefault('oxidized_charge',0);red.setdefault('reduced_charge',red['oxidized_charge']-red['electrons'])
    number(red,'oxidized_charge','Oxidized species charge (illustrative if unknown)')
    number(red,'reduced_charge','Reduced species charge; must differ by electron count')
    for j,phase in enumerate(phases):
        with st.expander('Environment: '+phase['name']):
            number(phase,'fraction','Environment volume fraction',.000001,prefix=f'phase_{j}_')
            for species in ['oxidized','reduced']:
                number(phase,'diffusion_'+species+'_m2_s',species+' effective diffusivity (m²/s)',0,prefix=f'phase_{j}_')
                key='partition_'+species
                if phase['name']==transport['reference_environment']:
                    phase[key]=1.;st.caption(species+' reference K = 1')
                else:
                    old=phase[key];oldmode=old.get('mode','coefficient') if isinstance(old,dict) else 'coefficient'
                    kmode=selectbox(species+' partition input',['coefficient','transfer_free_energy'],index=int(oldmode=='transfer_free_energy'),key=f'kmode_{j}_{species}')
                    kp=copy.deepcopy(old) if isinstance(old,dict) else {'mode':'coefficient','value':old}
                    kp['mode']=kmode;prefix=f'K_{j}_{species}_'
                    if kmode=='coefficient':
                        kp.setdefault('value',1.);number(kp,'value',species+' K target/reference',1e-15,prefix=prefix)
                    else:
                        for k,label,default,minimum in [('delta_g_standard_J_mol','Transfer standard free energy (J/mol)',0.,None),('gamma_reference','Reference activity coefficient',1.,1e-10),('gamma_target','Target activity coefficient',1.,1e-10),('delta_phi_V','Fixed target-reference phase potential (V)',0.,None)]:
                            kp.setdefault(k,default);number(kp,k,label,minimum,prefix=prefix)
                        kp['charge']=red[species+'_charge']
                    phase[key]=kp
                    try: st.caption(f"Resolved {species} K: {resolved_partition(kp,e['temperature_K']):.6g}")
                    except Exception as exc: st.error(str(exc))
    transport['environments']=phases
    edges=st.data_editor(pd.DataFrame(transport.get('exchange',[]),columns=['from','to','rate_s']),num_rows='dynamic',key=widget_key('exchange_table'),column_config={'from':st.column_config.SelectboxColumn(options=names,required=True),'to':st.column_config.SelectboxColumn(options=names,required=True),'rate_s':st.column_config.NumberColumn(min_value=0.,required=True)})
    transport['exchange']=edges.to_dict('records') if hasattr(edges,'to_dict') else edges
    st.caption('Exchange table columns: from, to, rate_s. One edge per pair. rate_s is the pair relaxation rate; forward/reverse rates are derived separately for Ox and Red by detailed balance.')
    el.setdefault('double_layer_capacitance_F_m2',0.)
    number(el,'double_layer_capacitance_F_m2','Constant double-layer capacitance (F/m²); 0 disables',0)
mechanism=selectbox('Reaction mechanism',['E (reversible limit at fast k0)','EC (Red → inactive product)'],index=int(e.get('chemical_loss_rate_s',0)>0))
if mechanism.startswith('EC'): number(e,'chemical_loss_rate_s','First order EC loss (s⁻¹)',0)
else: e['chemical_loss_rate_s']=0.0
if transport['mode']=='legacy' and e['type']=='microemulsion':
    number(e,'redox_accessible_fraction','Initially accessible fraction',0.001)
    partition=e.setdefault('partition',{})
    for key in ['accessible_to_reservoir_forward_s','reservoir_to_accessible_reverse_s']: partition.setdefault(key,0.0);number(partition,key,key+' (s⁻¹)',0)
elif transport['mode']=='legacy': e['redox_accessible_fraction']=1.;e['partition']={}
provenance=c.setdefault('parameter_provenance',{})
text(provenance,'source','Parameter source and calibration status','Illustrative; no experimental validation')
with st.expander('Numerics and illustrative background'):
    number(num,'grid_points','Finite volume cells',10,True);number(num,'time_step_s','Maximum time step (s)',1e-6)
    if transport['mode']=='phase_resolved':
        num['electrode_boundary']=selectbox('Electrode concentration reconstruction',['cell_center','linear_face'],index=int(num.get('electrode_boundary','cell_center')=='linear_face'))
    else: num['electrode_boundary']='cell_center'
    bg=e.setdefault('background',{})
    for key,default in [('cathodic_scale_A_m2',0.),('cathodic_onset_V',-1.8),('cathodic_slope_V',0.1)]: bg.setdefault(key,default);number(bg,key,key)
    st.caption('Empirical background is a hypothesis tool, not validated HER kinetics. Set scale to zero for a blank-free model.')
st.header('6 · Governing equations and review')
st.latex(r'\partial_t c_i=D_i\partial_{xx}c_i+S_{exchange,i}-\delta_{i,R} k_{loss}c_{Red}')
st.latex(r'r=k^0[c_{Ox,s}e^{-\alpha nF\eta/RT}-c_{Red,s}e^{(1-\alpha)nF\eta/RT}],\quad I_F=-nFAr')
st.latex(r'E_{int}=E_{app}-I_{total}R_u,\quad \kappa_{NE}=F^2\sum z_i^2D_ic_i/(RT)')
if transport['mode']=='phase_resolved':
    st.latex(r'y_{s,\alpha}=\epsilon_\alpha c_{s,\alpha}')
    st.latex(r'\begin{aligned}\partial_t y_{s,\alpha}&=D_{s,\alpha}\partial_{xx}y_{s,\alpha}\\&+\sum_\beta(k_{\beta\alpha}y_{s,\beta}-k_{\alpha\beta}y_{s,\alpha})\\&-\delta_{s,R}k_{loss}y_{R,\alpha}\end{aligned}')
    st.latex(r'k_{\alpha\beta}\epsilon_\alpha K_{s,\alpha}=k_{\beta\alpha}\epsilon_\beta K_{s,\beta},\quad I_C=A C_{dl}\,dE_{int}/dt')
    st.caption('Formal potential E0 must apply to the selected contacting environment; no automatic conversion between environment formal potentials. All environments may diffuse. Partition coefficients and fixed phase-potential offsets are external parameters; no Poisson/electroneutral field or net ionic charge distribution is solved.')
else: st.caption('Legacy reservoir pools are immobile; empirical exchange is not linked to equilibrium K.')
st.caption('Insulating x=L; reactive x=0 in one contacting environment. '+('Half-cell Fick reconstruction supplies surface concentrations.' if num.get('electrode_boundary')=='linear_face' else 'First-cell concentrations approximate surface values.')+' No reference conversion. Example parameters are illustrative.')
valid=confirmed
try:
    validate(c)
    st.json({'nominal_redox_mol_m3':concentration_molm3(e),'active_domain_volume_mL':area_m2(el)*cell['diffusion_domain_um'], 'conductivity_S_m':effective_conductivity(c),'Ru_ohm':effective_uncompensated_resistance(c),**battery_inventory(c)})
    if area_m2(el)*cell['diffusion_domain_um']>cell['electrolyte_volume_mL']: raise ValueError('Active domain volume exceeds total electrolyte volume')
except Exception as exc: st.error(f'Configuration: {exc}');valid=False
st.download_button('Save configuration JSON',json.dumps(c,indent=2),'simulation_config.json')
st.header('7 · Run')
auto_update=st.checkbox('Automatically rerun after input changes',value=True)
st.caption('After the first run, valid input changes trigger a fresh forward solve. Independent verification is a separate explicit job.')
changed='run' in st.session_state and st.session_state.run[1]!=c
if 'qualification' in st.session_state and st.session_state.qualification[0]!=configuration_digest(c):
    del st.session_state['qualification']
run_clicked=st.button('Run scientific CV simulation',type='primary',disabled=not valid)
if valid and (run_clicked or (auto_update and changed)):
    st.session_state.pop('run',None)
    try:
        with st.spinner('Solving diffusion, kinetics and reactions…'):
            with tempfile.TemporaryDirectory() as tmp:
                result=forward_export(c,tmp)
                st.session_state.run=(result,copy.deepcopy(c),bundle_directory(tmp))
    except Exception as exc: st.error(f'Simulation failed: {exc}')
with st.expander('Independent numerical verification and mesh optimisation'):
    st.caption('Runs separate grid, time, domain and solver studies, then actually tests candidate meshes. May be expensive for slow or multi-cycle CV. Requires phase_resolved transport and linear_face boundary. No fitting or experimental targets are used.')
    verification_cycle=st.number_input('Peak cycle for numerical verification',min_value=1,max_value=int(cv['cycles']),value=1,key=widget_key('verification_cycle_'+str(cv['cycles'])))
    if st.button('Verify and optimise current configuration',disabled=not valid or transport['mode']!='phase_resolved' or num.get('electrode_boundary')!='linear_face'):
        st.session_state.pop('qualification',None)
        try:
            with st.spinner('Executing independent verification and tested mesh selection…'):
                with tempfile.TemporaryDirectory() as tmp:
                    report=qualify(c,tmp,policy=VerificationPolicy(cycle_index=int(verification_cycle)))
                    st.session_state.qualification=(configuration_digest(c),report,bundle_directory(tmp))
        except Exception as exc: st.error(f'Qualification failed: {exc}')
    if 'qualification' in st.session_state:
        _,report,evidence=st.session_state.qualification
        st.json(report)
        st.caption('This bundle contains the selected tested configuration and its own exported solve. Current forward results keep their independent status. Experimental accuracy is not validated.')
        st.download_button('Download numerical qualification and selected simulation',evidence,'physimesh_alpha_qualification.zip','application/zip')
if 'run' in st.session_state:
    r,used,bundle=st.session_state.run
    st.header('8 · Results')
    st.info('Numerical accuracy has not been independently assessed for this exact forward configuration. Results remain exploratory until a matching verification report passes.')
    if used!=c: st.warning('Inputs changed. Results below belong to the last run; rerun to update.')
    st.caption('Cathodic current negative; oxidation positive. Missing oxidation peaks do not establish a mechanism. Compare blank and EC runs using saved configurations.')
    import matplotlib.pyplot as plt
    fig,ax=plt.subplots();turn=np.flatnonzero(np.diff(np.sign(np.diff(r['potential_V']))))[0]+1
    ax.plot(r['potential_V'][:turn+1],r['current_A'][:turn+1]*1e6,label='Forward')
    ax.plot(r['potential_V'][turn:],r['current_A'][turn:]*1e6,label='Reverse / later cycles')
    ax.set(xlabel='Potential (V vs '+used['cv']['reference_electrode']+')',ylabel='Current (µA)');ax.legend();st.pyplot(fig);plt.close(fig)
    st.line_chart({'Time (s)':r['time_s'],'Total (µA)':r['current_A']*1e6,'Faradaic (µA)':r['faradaic_current_A']*1e6},x='Time (s)')
    if 'phase_profiles' in r:
        curves={'Distance (µm)':r['x_m']*1e6}
        for j,name in enumerate(r['phase_names']):
            curves[name+' Ox (mol/m³ phase)']=r['phase_profiles'][-1,:,j,0]
            curves[name+' Red (mol/m³ phase)']=r['phase_profiles'][-1,:,j,1]
        st.line_chart(curves,x='Distance (µm)')
        st.caption('Profile units are mol per phase volume; aggregate profile exports separately use mol per total volume.')
    else: st.line_chart({'Distance (µm)':r['x_m']*1e6,'Ox (mol/m³)':r['profiles'][-1,:,0],'Red (mol/m³)':r['profiles'][-1,:,1]},x='Distance (µm)')
    st.caption('Generic peak preview: cycle 1, discrete branch extrema. Qualification downloads contain separately labelled selected-cycle metrics.')
    st.json(diagnostics(r));st.metric('Conductivity (S/m), last run',effective_conductivity(used))
    st.header('9 · Export')
    st.download_button('Download report, configuration, CSV and PNG/SVG figures',bundle,'physimesh_mvp03_alpha_results.zip','application/zip')

with st.expander('Experimental CV import, matched blank correction and joint scan-rate fitting'):
    analysis = st.radio('CV analysis', ['Joint fit', 'Held-out validation'], horizontal=True)
    heldout = analysis == 'Held-out validation'
    example = heldout and st.radio('Experiment source', ['Upload scans', 'Synthetic reference'], horizontal=True) == 'Synthetic reference'
    datasets = []
    uploads_valid = valid
    if not example:
        st.caption('CSV columns are time_s, potential_V and current_A. Use the same reference, temperature, chemistry and electrode across rates.')
        upload_label = 'CV scans' if heldout else 'Measured CV files (at least two scan rates for joint fitting)'
        uploads = st.file_uploader(upload_label, type=['csv'], accept_multiple_files=True)
        for index, upload in enumerate(uploads or []):
            cfg = copy.deepcopy(c)
            csv_bytes = upload.getvalue()
            key = f'{upload.name}:{hashlib.sha256(csv_bytes).hexdigest()}:{index}'
            cfg['cv']['scan_rate_V_s'] = st.number_input(
                'Scan rate for ' + upload.name + ' (V/s)', min_value=.000001,
                value=cv['scan_rate_V_s'], format='%.8g', key=widget_key(f'exp_rate_{key}'),
            )
            blank = st.file_uploader('Matched blank for ' + upload.name + ' (optional)', type=['csv'], key=widget_key(f'blank_{key}'))
            item = {'label': upload.name, 'config': cfg, 'csv_bytes': csv_bytes}
            try:
                item['data'] = read_scan_csv(csv_bytes)
                if blank is not None:
                    item['blank_bytes'] = blank.getvalue()
                    item['blank'] = read_scan_csv(item['blank_bytes'])
                corrected = matched_current(item['data'], cfg, item.get('blank'))
                if not heldout:
                    preview = pd.DataFrame({**item['data'], 'current_A': corrected})
                    current_label = 'Blank-corrected current (A)' if blank is not None else 'Raw current (A)'
                    chart = alt.Chart(preview).mark_line().encode(
                        x=alt.X('potential_V:Q', title='Applied potential (V)', scale=alt.Scale(zero=False)),
                        y=alt.Y('current_A:Q', title=current_label),
                        order=alt.Order('time_s:Q'),
                    )
                    st.altair_chart(chart)
                datasets.append(item)
            except (ValueError, UnicodeError) as exc:
                uploads_valid = False
                st.error(f'{upload.name} · {exc}')
    if heldout:
        render_heldout(datasets, example=example, uploads_valid=uploads_valid)
    else:
        st.caption('Fits k0 and EC loss with fixed partition and transport inputs.')
        if st.button('Joint fit k0 and EC loss', disabled=not uploads_valid or len(scan_rates(datasets)) < 2):
            try:
                with st.spinner('Fitting across scan rates…'):
                    st.session_state.fit = joint_fit(datasets)
            except Exception as exc:
                st.error(str(exc))
        if 'fit' in st.session_state:
            fit = st.session_state.fit
            st.json({k:v for k,v in fit.items() if k!='datasets'})
            st.caption('Fit results belong to the configurations embedded in the fit download. Input changes do not refit automatically.')
            for data in fit['datasets']:
                st.line_chart({'Time (s)':data['time_s'],'Observed corrected (A)':data['observed_corrected_A'],'Predicted (A)':data['predicted_A']},x='Time (s)')
            st.download_button('Export joint fit, uncertainty and figure data',json.dumps(fit,indent=2,allow_nan=False),'joint_fit.json')
