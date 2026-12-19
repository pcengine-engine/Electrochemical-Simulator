import {api,type ChemicalIdentity,type Experiment,type PropertyProfile} from './api';

export interface MicroInputs {
  compound:string; water:string; oil:string; electrolyte:string; surfactant:string;
}
type Quantity={value:number;units:string;basis:string};
type Phase={identity:string;fraction:Quantity;viscosity?:Quantity;density?:Quantity};
type Screening={viscosity_Pa_s:number;radius_m:number;diffusivity_m2_s:number;solvent:{density_kg_m3?:number}};
const q=(value:number,units:string,basis='not_applicable'):Quantity=>({value,units,basis});
function value(profile:PropertyProfile,key:string,units:Record<string,number>){
  const raw=profile.fields[key]?.value;
  const match=raw?.match(/^([-+\d.eE]+)\s*(.*)$/);
  const factor=match&&units[match[2]];
  if(!match||factor===undefined||factor===null||!Number.isFinite(Number(match[1])*factor))throw new Error('Missing usable presolver property: '+key);
  return Number(match[1])*factor;
}
export async function evaluateMicroemulsion(identity:ChemicalIdentity,inputs:MicroInputs,template:Experiment){
  const configuration=structuredClone(template.configuration);
  const electrode=String(configuration.electrode_phase);
  const context={temperature:'298.15 K',scan:'0.05 V/s'};
  const water=await api.compoundProperties(identity.canonical_id,{...context,solvent:inputs.water,electrolyte:inputs.electrolyte});
  const oil=await api.compoundProperties(identity.canonical_id,{...context,solvent:inputs.oil,electrolyte:electrode==='oil'?inputs.electrolyte:''});
  const profile=electrode==='oil'?oil:water;
  const pair=profile.pair;
  if(!pair)throw new Error('The presolver could not construct a charge-balanced redox pair for this compound.');
  const profiles={water,oil};
  for(const phase of ['water','oil'] as const){
    const screening=profiles[phase].screening as Screening;
    const previous=configuration[phase] as Phase;
    configuration[phase]={identity:inputs[phase].trim(),fraction:previous.fraction,
      viscosity:q(screening.viscosity_Pa_s,'Pa s'),
      ...(screening.solvent.density_kg_m3?{density:q(screening.solvent.density_kg_m3,'kg/m3')}:{})};
  }
  configuration.surfactant_identity=inputs.surfactant.trim();
  delete configuration.cosurfactant_identity;
  delete configuration.cosurfactant_concentration;
  const logP=profile.descriptors.XLogP;
  const octanol=/^(?:1[- ]?octanol|n[- ]?octanol|octanol)$/i.test(inputs.oil.trim())&&/^water$/i.test(inputs.water.trim());
  const partition=typeof logP==='number'?10**logP:NaN;
  for(const [i,species] of (['oxidized','reduced'] as const).entries()){
    const diffusion=species==='oxidized'?'oxD':'redD';
    const neutralOctanol=octanol&&pair.charges[i]===0&&pair.direction===(species==='oxidized'?'reduction':'oxidation')&&partition>=1e-4&&partition<=1e4;
    configuration[species]={identity:pair[species],charge:pair.charges[i],
      initial_mixture_concentration:q(value(profile,species,{mM:1,'mol/m3':1,M:1000}),'mol/m3','mixture_volume'),
      water_diffusivity:q(value(water,diffusion,{'m2/s':1}),'m2/s'),
      oil_diffusivity:q(value(oil,diffusion,{'m2/s':1}),'m2/s'),
      oil_over_water_partition:q(neutralOctanol?partition:1,'1'),water_basis_transfer:q(1e-8,'m/s')};
  }
  const formal=value(profile,'formal',{V:1,mV:.001});
  const rate=value(profile,'kinetic',{'m/s':1});
  const scan=value(profile,'scan',{'V/s':1,'mV/s':.001});
  const extent=.25;
  configuration.electrons=pair.charges[0]-pair.charges[1];
  configuration.formal_potential=q(formal,'V');
  configuration.reference_electrode=profile.context.reference;
  configuration.temperature=q(298.15,'K');
  configuration.electrode_area=q(value(profile,'area',{cm2:1,m2:1e4}),'cm2');
  configuration.rate_constant=q(rate,'m/s');
  configuration.transfer_coefficient=q(value(profile,'alpha',{'':1,'1':1}),'1');
  configuration.start=q(formal+extent,'V');
  configuration.vertex=q(formal-extent,'V');
  configuration.scan_rate=q(scan,'V/s');
  configuration.grid_points=48;
  configuration.time_step=q(2*extent/scan/150,'s');
  const maxDiffusion=Math.max(...Object.values(profiles).map(p=>(p.screening as Screening).diffusivity_m2_s));
  configuration.length=q(Math.max(.0002,6*Math.sqrt(maxDiffusion*4*extent/scan)),'m');
  const formulation='microemulsion-'+identity.canonical_id.replace(':','-')+'-'+String(configuration.model_version);
  const notes=['Phase diffusivities use the generalized presolver separately for the aqueous and oil solvents. Review both viscosities and the supporting electrolyte applicability.',
    'Phase fractions, surfactant concentration, droplet geometry, interfacial tension and film transfer are editable hypothetical starting values.',
    'Partition is assumed equal (K = 1) unless a neutral identified species has an applicable octanol/water XLogP. Charged species and other oils require independent partition data.',
    'The redox pair, formal potential and kinetics may be hypothetical. The microemulsion solver requires a descending and return scan and an explicitly declared exploratory configuration.'];
  configuration.source={source_id:formulation,locator:identity.locator,version:profile.version,
    method:'Generalized compound presolver, separate aqueous and oil solvent profiles; electrolyte: '+inputs.electrolyte+'. '+notes.join(' '),
    conditions:{formulation,morphology:configuration.model_version,temperature_K:298.15,evidence:'assumed'}};
  return {draft:{configuration,formulation,numerics:'explicit',assumed_consent:false,exploratory_consent:false} as Experiment,profiles,notes};
}
