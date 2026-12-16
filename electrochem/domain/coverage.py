"""Audit projection of legacy inputs; never feeds values back to the solver."""
from urllib.parse import quote
from .schemas import *
from ..model import area_m2, concentration_molm3, effective_uncompensated_resistance, initial_reduced_fraction
from ..constitutive import effective_conductivity, resolved_partition

MISSING=object()
def parameter_coverage(c):
    records=[]; phase=c.get('transport',{}).get('mode','legacy')=='phase_resolved'
    e,el,cell,r,t=(c[k] for k in ('electrolyte','electrode','cell','redox','transport')) if 'transport' in c else (c['electrolyte'],c['electrode'],c['cell'],c['redox'],{})
    def add(path,unit='1',default=MISSING,active=True,basis=Basis.NONE,rule='any',name=None,category=False,value=MISSING,deps=(),effective=False,chemical_id=None,usage=None):
        node=c
        try:
            for k in path: node=node[k]
        except (KeyError,IndexError,TypeError): node=MISSING
        supplied=node is not MISSING
        v=value if effective else node if supplied else default
        if v is MISSING:return
        loc='/'+'/'.join(str(k).replace('~','~0').replace('/','~1') for k in path)
        ident=name or loc
        origin='effective' if effective else 'supplied' if supplied else 'defaulted'
        if not active and not category:
            try: float(v)
            except (ValueError,TypeError):
                records.append(ParameterRecord(name=ident,quantity=None,evidence=Evidence.UNRESOLVED,configuration_path=loc,origin=origin,active=False,usage="inactive",limitations=["Unused raw value retained in legacy configuration."]))
                return
        if not active: rule="any"
        records.append(ParameterRecord(name=ident,quantity=None if category else Quantity(value=float(v),units=unit,basis=basis), categorical_value=str(v) if category else None,evidence=Evidence.ASSUMED if not effective else Evidence.CALCULATED,source=Source(source_id='legacy_config',locator=loc,method='existing solver helper' if effective else origin,version='alpha'),configuration_path=loc,origin=origin,active=active,physical_rule=rule,expected_unit=None if category else UNITS[unit][0],dependencies=list(deps),chemical_id=chemical_id,usage=usage or ("computational" if active else "inactive"),dependency_roles={d:"computational" for d in deps},limitations=['Legacy audit only; not independently resolved or validated.']))
    def a(section,key,*args,**kw):add((section,key),*args,**kw)
    a('electrolyte','type',category=True); a('electrolyte','temperature_K','K',rule='positive')
    mass='redox_loading_mol_kg_mixture' in e; total='redox_concentration_M_total' in e; conv=e['type']=='conventional'; oil=not mass and not conv and not total
    loading='redox_loading_mol_kg_mixture' if mass else 'redox_concentration_M' if conv else 'redox_concentration_M_total' if total else 'nmpi_concentration_M_in_toluene'
    for k,u,b in [('redox_loading_mol_kg_mixture','mol/kg',Basis.MASS_LOADING),('redox_concentration_M','M',Basis.MIXTURE),('redox_concentration_M_total','M',Basis.MIXTURE),('nmpi_concentration_M_in_toluene','M',Basis.OIL)]:a('electrolyte',k,u,active=k==loading,basis=b,rule='nonnegative')
    a('electrolyte','mixture_density_kg_m3','kg/m3',active=mass,rule='positive');a('electrolyte','composition_basis',category=True,active=oil)
    for k in sorted(e.get('components',{})) if not conv else ():add(('electrolyte','components',k),basis=Basis(e['composition_basis']),active=oil and k=='toluene',rule='fraction')
    deps=['/electrolyte/'+loading]+(['/electrolyte/mixture_density_kg_m3'] if mass else ['/electrolyte/components/toluene'] if oil else [])
    add(('effective','concentration'),'mol/m3',basis=Basis.MIXTURE,rule='nonnegative',effective=True,value=concentration_molm3(e),deps=deps)
    a('electrolyte','redox_accessible_fraction',default=1,active=not phase,rule='positive_fraction');a('electrolyte','chemical_loss_rate_s','1/s',0,rule='nonnegative')
    for k in ('accessible_to_reservoir_forward_s','reservoir_to_accessible_reverse_s'):add(('electrolyte','partition',k),'1/s',0,active=not phase,rule='nonnegative')
    bg=e.get('background',{}); enabled=bg.get('cathodic_scale_A_m2',0)!=0
    for k,u,d,rule in [('cathodic_scale_A_m2','A/m2',0,'nonnegative'),('cathodic_onset_V','V',-1.8,'any'),('cathodic_slope_V','V',.1,'positive')]:add(('electrolyte','background',k),u,d,active=enabled or k=='cathodic_scale_A_m2',rule=rule)
    if enabled:add(('effective','background_slope'),'V',effective=True,value=max(float(bg.get('cathodic_slope_V',.1)),1e-6),rule='positive',deps=['/electrolyte/background/cathodic_slope_V'])
    ne=e.get('conductivity_model',{}).get('mode','measured')=='nernst_einstein'; ru=cell.get('resistance_mode','manual')=='conductivity'
    a('electrolyte','conductivity_S_m','S/m',active=ru and not ne,rule='positive')
    p=('electrolyte','conductivity_model');add(p+('mode',),default='measured',category=True,active=ru)
    for k,rule in [('conducting_fraction','positive_fraction'),('tortuosity','at_least_one'),('correlation_factor','positive')]:add(p+(k,),default=1,active=ru and ne,rule=rule)
    for i,ion in enumerate(e.get('conductivity_model',{}).get('ions',[]) if ne else []):
        for k,u,b,rule in [('charge','1',Basis.NONE,'any'),('diffusion_m2_s','m2/s',Basis.NONE,'nonnegative'),('concentration_mol_m3','mol/m3',Basis.UNKNOWN,'nonnegative')]:add(p+('ions',i,k),u,basis=b,active=ne,rule=rule,name=f'ion/{quote(str(ion.get("chemical_id") or i),safe="")}/{k}',chemical_id=ion.get('chemical_id'),usage='computational' if ru else 'validation_only')
    add(('effective','conductivity'),'S/m',effective=True,value=effective_conductivity(c),active=ru,rule='positive',deps=[x.name for x in records if x.configuration_path.startswith('/electrolyte/conductivity_model') and ne]+(['/electrolyte/temperature_K'] if ne else ['/electrolyte/conductivity_S_m']))
    a('electrode','geometry',category=True);disk=el['geometry']=='planar_disk'
    for k in ('radius_mm','width_mm','height_mm'):a('electrode',k,'mm',active=disk==(k=='radius_mm'),rule='positive')
    add(('effective','area'),'m2',effective=True,value=area_m2(el),rule='positive',deps=['/electrode/radius_mm'] if disk else ['/electrode/width_mm','/electrode/height_mm'])
    a('electrode','kinetic_active_fraction',default=1,rule='positive_fraction');a('electrode','electron_transfer_k0_m_s','m/s',rule='positive');a('electrode','transfer_coefficient',default=.5,rule='open_fraction');a('electrode','double_layer_capacitance_F_m2','F/m2',0,active=phase,basis=Basis.AREA,rule='nonnegative')
    add(('effective','kinetic_rate'),'m/s',effective=True,value=float(el['electron_transfer_k0_m_s'])*float(el.get('kinetic_active_fraction',1)),rule='positive',deps=['/electrode/electron_transfer_k0_m_s','/electrode/kinetic_active_fraction'])
    a('cell','electrolyte_volume_mL','mL',active=False,rule='positive');a('cell','diffusion_domain_um','um',rule='positive');a('cell','electrode_spacing_mm','mm',active=ru,rule='positive');a('cell','resistance_geometry_factor',default=1,active=ru,rule='positive');a('cell','resistance_mode',default='manual',category=True);a('cell','uncompensated_resistance_ohm','ohm',0,active=not ru,rule='nonnegative')
    add(('effective','resistance'),'ohm',effective=True,value=effective_uncompensated_resistance(c),rule='nonnegative',deps=['/effective/conductivity','/effective/area','/cell/electrode_spacing_mm','/cell/resistance_geometry_factor'] if ru else ['/cell/uncompensated_resistance_ohm'])
    for k in ('start_V','vertex_V','end_V'):a('cv',k,'V')
    a('cv','scan_rate_V_s','V/s',rule='positive');a('cv','cycles',default=1,rule='positive_integer');a('redox','electrons',rule='positive_integer');a('redox','formal_potential_V','V');a('redox','initial_state',category=True);a('redox','initial_reduced_fraction',default=0,active=r.get('initial_state') in (None,'mixed'),rule='fraction')
    add(('effective','initial_reduced_fraction'),effective=True,value=initial_reduced_fraction(r),rule='fraction',deps=['/redox/initial_state'] if r.get('initial_state') in ('oxidized','reduced') else ['/redox/initial_reduced_fraction'])
    for s in ('oxidized','reduced'):
        a('redox','diffusion_'+s+'_m2_s','m2/s',active=not phase,rule='positive');a('redox',s+'_charge',active=False)
    a('transport','mode',default='legacy',category=True)
    for k in ('reference_environment','electrode_environment'):a('transport',k,category=True,active=phase)
    for i,env in enumerate(t.get('environments',[]) if phase else []):
        p=('transport','environments',i); prefix='environment/'+quote(env['name'],safe='')+'/'
        add(p+('name',),category=True,active=phase,name=prefix+'name');add(p+('fraction',),active=phase,rule='positive_fraction',name=prefix+'fraction')
        for s in ('oxidized','reduced'):
            add(p+('diffusion_'+s+'_m2_s',),'m2/s',active=phase,rule='nonnegative',name=prefix+s+'/diffusion')
            k='partition_'+s; spec=env[k]; ident=prefix+s+'/partition'; pp=p+(k,)
            if isinstance(spec,dict):
                mode=spec.get('mode','coefficient');add(pp+('mode',),default='coefficient',category=True,active=phase,name=ident+'/mode')
                for key,u,d,rule in [('value','1',MISSING,'positive'),('delta_g_standard_J_mol','J/mol',MISSING,'any'),('gamma_reference','1',1,'positive'),('gamma_target','1',1,'positive'),('charge','1',0,'any'),('delta_phi_V','V',0,'any')]:add(pp+(key,),u,d,active=phase and (mode=='coefficient')==(key=='value'),rule=rule,name=ident+'/'+key)
            else:add(pp,active=phase,rule='positive',name=ident+'/configured')
            if phase:add(('effective',ident),effective=True,value=resolved_partition(spec,e['temperature_K']),rule='positive',name=ident+'/effective',deps=[x.name for x in records if x.name.startswith(ident+'/') and x.active]+(['/electrolyte/temperature_K'] if isinstance(spec,dict) and spec.get('mode')=='transfer_free_energy' else []))
    for i,edge in enumerate(t.get('exchange',[]) if phase else []):
        p=('transport','exchange',i);prefix='exchange/'+quote(edge['from'],safe='')+'/'+quote(edge['to'],safe='')+'/'
        for k in ('from','to'):add(p+(k,),category=True,active=phase,name=prefix+k)
        add(p+('rate_s',),'1/s',active=phase,rule='nonnegative',name=prefix+'rate')
    for x in records:
        if x.name.endswith('/partition/effective'):
            x.dependencies.append('/transport/reference_environment'); x.dependency_roles['/transport/reference_environment']='contextual'
        if not x.active and (x.name in ('/electrolyte/conductivity_S_m','/cell/electrolyte_volume_mL','/cell/uncompensated_resistance_ohm','/electrolyte/redox_accessible_fraction','/redox/diffusion_oxidized_m2_s','/redox/diffusion_reduced_m2_s','/cell/electrode_spacing_mm') or x.name.startswith('/electrolyte/partition/')): x.usage='validation_only'
        if x.name.startswith('/electrolyte/conductivity_model') and ne and not ru: x.usage='validation_only'
        if x.name=='/effective/conductivity' and not ru: x.usage='validation_only'
        if x.name=='/electrolyte/conductivity_S_m' and ne: x.usage='validation_only'
        if x.name=='/electrolyte/background/cathodic_slope_V' and not enabled: x.usage='validation_only'
        if x.name=='/electrode/double_layer_capacitance_F_m2' and not phase: x.usage='validation_only'
        if x.name.startswith('/electrolyte/components/') and not x.active: x.usage='validation_only'
        if x.name=='/electrolyte/composition_basis' and not conv and not oil: x.usage='validation_only'
        if x.name in ('/redox/oxidized_charge','/redox/reduced_charge') and phase: x.usage='validation_only'
        for d in x.dependencies:
            if d.endswith('/mode'): x.dependency_roles[d]='contextual'
        if x.name=='/effective/conductivity' and ne:
            x.dependencies=[d for d in x.dependencies if not d.endswith('/mode')]
            x.dependency_roles={d:x.dependency_roles[d] for d in x.dependencies}
    return ParameterBundle(parameters=records)
